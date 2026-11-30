"""후보 순위 방식 비교 — 보유율 '수준'(현재) vs '변화'(3번) vs 보완안 (사전 등록 2026-11-30, 결과 보기 전에 정함)

공통: 실제 운용과 같은 20종목 · 다음 날 시가 매수 · 10거래일 뒤 종가 매도 · 비용 0.25% · 겹치지 않는 10일 간격 표본
      대상 = 수급 파일 전 종목 중 20일 평균 거래대금 10억 원 이상
      앞 70% 탐색 / 뒤 30% 확인 (검증 게이트와 같은 비율)
V0 현재     : 외국인 보유율 수준 상위 20종목
V1 3번      : 외국인 보유율 20일 변화(%p) 상위 20종목 (전 종목)
V2 3번+보완  : 보유율 수준 상위 20% 종목군 안에서 20일 변화 상위 20종목 (검증된 종목군은 유지하고 순위만 변화로)
V3 전문가안  : V2 종목군에서 ① 20일 변동성 상위 20% 제외 ② 최근 5일 +15% 이상 급등 제외(추격 회피)
              ③ 점수 = 보유율 20일 변화 순위 + 외국인·기관 5일 순매수 강도 순위 + 저변동 순위 (같은 비중) 상위 20종목
판정: 새로 시험하는 V1~V3 세 개 → 본페로니 보정 t ≥ 2.39, 탐색·확인 모두 전 종목 대비 플러스, 그리고 V0 보다 나아야 교체
추가 표시: 매일 후보가 전날과 얼마나 바뀌는지(교체율), 코스피 대비
    python tools/rank_test.py → reports/rank_test.md
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from desk.data import NaverSource, flow_store, load_stock  # noqa: E402
from desk.factors import build_panel  # noqa: E402

TOPN, HOLD, COST, LIQ, EXP = 20, 10, 0.0025, 1e9, 0.7


def tstat(x):
    x = pd.Series(x).dropna()
    return None if len(x) < 5 or x.std() == 0 else float(x.mean() / x.std(ddof=1) * math.sqrt(len(x)))


def choose(g: pd.DataFrame, v: str) -> pd.DataFrame:
    g = g.dropna(subset=["frgn_hold"])
    if v == "V0":
        return g.nlargest(TOPN, "frgn_hold")
    if v == "V1":
        return g.dropna(subset=["frgn_hold_chg"]).nlargest(TOPN, "frgn_hold_chg")
    u = g[g["frgn_hold"] >= g["frgn_hold"].quantile(0.8)].dropna(subset=["frgn_hold_chg"])
    if v == "V2":
        return u.nlargest(TOPN, "frgn_hold_chg")
    u = u[(u["low_vol"] >= g["low_vol"].quantile(0.2)) & ~(u["ret5"] >= 0.15)]
    sc = u["frgn_hold_chg"].rank(pct=True) + u["flow_5d"].rank(pct=True).fillna(0.5) + u["low_vol"].rank(pct=True)
    return u.assign(sc=sc).nlargest(TOPN, "sc")


def main() -> int:
    src = NaverSource()
    store = flow_store() or {}
    frames = {}
    for i, code in enumerate(sorted(store)):
        try:
            frames[code] = load_stock(src, code, 1500)
        except Exception:
            pass
        if i % 300 == 0:
            print(f"  수집 {i}/{len(store)}", flush=True)
    panel = build_panel(frames, HOLD, COST)
    ret5 = {c: (df["close"] / df["close"].shift(5) - 1) for c, df in frames.items()}
    panel["ret5"] = [ret5[c].get(d, np.nan) for c, d in zip(panel["code"], panel["date"])]
    panel = panel[(panel["value_traded"] >= LIQ) & panel["frgn_hold"].notna()]
    k = src.ohlcv("KOSPI", 1500)
    kfwd = (k["close"].shift(-HOLD) / k["open"].shift(-1) - 1)
    dates = sorted(panel["date"].unique())
    valid = [d for d in dates if panel.loc[panel["date"] == d, "fwd"].notna().sum() > 100]
    sample = valid[::HOLD]
    split = sample[int(len(sample) * EXP)]
    by = dict(tuple(panel.groupby("date")))
    V = ["V0", "V1", "V2", "V3"]
    res = {v: [] for v in V}
    for d in sample:
        g = by[d].dropna(subset=["fwd"])
        uni = g["fwd"].mean()
        for v in V:
            p = choose(g, v)
            if len(p) >= 10:
                res[v].append((d, p["fwd"].mean(), uni, kfwd.get(pd.Timestamp(d), np.nan)))
    # 교체율: 최근 60거래일 매일 후보의 전날 대비 새 종목 비율
    turn = {}
    last = dates[-60:]
    for v in V:
        prev, ch = None, []
        for d in last:
            s = set(choose(by[d], v)["code"])
            if prev is not None and s:
                ch.append(len(s - prev) / len(s))
            prev = s
        turn[v] = float(np.mean(ch)) if ch else None
    P = lambda x: "—" if x is None or x != x else f"{x * 100:+.2f}%"  # noqa: E731
    T = lambda x: "—" if x is None else f"{x:.2f}"  # noqa: E731
    name = {"V0": "V0 현재 (보유율 수준)", "V1": "V1 3번 (보유율 20일 변화, 전 종목)",
            "V2": "V2 3번+보완 (수준 상위 20% 안에서 변화 순)", "V3": "V3 전문가안 (V2 + 급변동·추격 제외 + 수급·저변동 합성)"}
    L = [f"# 후보 순위 방식 비교 ({str(sample[0])[:10]} ~ {str(sample[-1])[:10]}, 10일 간격 {len(sample)}회, 확인 구간 {str(split)[:10]}~)", "",
         "| 방식 | 10일 순수익 | 전종목 대비 | t | 코스피 대비 | 탐색 초과 (t) | 확인 초과 (t) | 매일 교체율 | 판정 |", "|---|---|---|---|---|---|---|---|---|"]
    base = None
    out = {}
    for v in V:
        d = pd.DataFrame(res[v], columns=["date", "b", "u", "k"]).set_index("date")
        d["ex"], d["exk"] = d["b"] - d["u"], d["b"] - d["k"]
        e, c = d[d.index < split], d[d.index >= split]
        t = tstat(d["ex"])
        out[v] = d
        if v == "V0":
            base = d
            verdict = "기준"
        else:
            diff = (d["b"] - base["b"]).dropna()
            ok = t is not None and t >= 2.39 and e["ex"].mean() > 0 and c["ex"].mean() > 0 and diff.mean() > 0
            verdict = ("✅ 교체 가능" if ok else "—") + f" (V0 대비 {P(diff.mean())}, t {T(tstat(diff))})"
        L.append(f"| {name[v]} | {P(d['b'].mean())} | {P(d['ex'].mean())} | {T(t)} | {P(d['exk'].mean())} | "
                 f"{P(e['ex'].mean())} ({T(tstat(e['ex']))}) | {P(c['ex'].mean())} ({T(tstat(c['ex']))}) | "
                 f"{'—' if turn[v] is None else f'{turn[v] * 100:.0f}%'} | {verdict} |")
    # 오늘 기준 각 방식 후보 (참고)
    import json
    try:
        nm = {x["code"]: x["name"] for x in json.loads((ROOT / "data" / "flow" / "universe.json").read_text(encoding="utf-8"))}
    except Exception:
        nm = {}
    L += ["", f"## {str(dates[-1])[:10]} 기준 각 방식 후보 (참고)", ""]
    for v in V:
        L.append(f"- {name[v]}: " + ", ".join(nm.get(c, c) for c in choose(by[dates[-1]], v)["code"]))
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "rank_test.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
