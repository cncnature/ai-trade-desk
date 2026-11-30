"""10일 보유 vs 20일 보유 — 같은 20거래일 기간으로 비교 (사전 등록 2026-11-30, 결과 보기 전에 정함)

진입 종목은 현재 후보 방식 (외국인 보유율 수준 상위 20종목, 거래대금 10억 원 이상), 비용 왕복 0.25%
같은 20거래일 구간마다 (겹치지 않게, 시작점 0·10 두 가지로 각각 계산):
  A 10일 보유 ×2 : d 후보를 d+1 시가 매수 → d+10 종가 매도 → d+10 후보를 d+11 시가 매수 → d+20 종가 매도 (비용 2번)
  B 20일 보유    : d 후보를 d+1 시가 매수 → d+20 종가 매도 (비용 1번)
  C 10일 + 연장  : A 와 같되 d+10 에 아직 후보인 종목은 팔지 않고 계속 보유 (빠진 종목만 교체 — 비용은 교체분만)
판정: B·C 두 개 → 본페로니 t ≥ 2.24 로 A 보다 낫고, 탐색(앞 70%)·확인(뒤 30%) 모두 A 이상이면 '바꿀 근거'
    python tools/hold_test.py → reports/hold_test.md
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

TOPN, COST, LIQ, EXP = 20, 0.0025, 1e9, 0.7


def tstat(x):
    x = pd.Series(x).dropna()
    return None if len(x) < 5 or x.std() == 0 else float(x.mean() / x.std(ddof=1) * math.sqrt(len(x)))


def main() -> int:
    src = NaverSource()
    store = flow_store() or {}
    frames = {}
    for i, code in enumerate(sorted(store)):
        try:
            df = load_stock(src, code, 1500)
            frames[code] = df[(df["open"] > 0) & (df["close"] > 0)]
        except Exception:
            pass
        if i % 300 == 0:
            print(f"  수집 {i}/{len(store)}", flush=True)
    panel = build_panel(frames, 10, COST)
    panel = panel[(panel["value_traded"] >= LIQ) & panel["frgn_hold"].notna()]
    k = src.ohlcv("KOSPI", 1500)
    cal = [d for d in k.index if d >= panel["date"].min()]
    by = dict(tuple(panel.groupby("date")))
    O = {c: df["open"] for c, df in frames.items()}
    C = {c: df["close"] for c, df in frames.items()}
    pos = {d: i for i, d in enumerate(cal)}

    def px(s, i):
        return s.get(cal[i], np.nan) if i < len(cal) else np.nan

    def top(d):
        g = by.get(d)
        return [] if g is None else list(g.nlargest(TOPN, "frgn_hold")["code"])

    rows = []
    for off in (0, 10):
        for i in range(off, len(cal) - 21, 20):
            d0, d10 = cal[i], cal[i + 10]
            t0, t10 = top(d0), top(d10)
            if len(t0) < 10 or len(t10) < 10:
                continue
            leg = lambda names, a, b: [C[c].get(cal[b], np.nan) / O[c].get(cal[a], np.nan) - 1 - COST for c in names]  # noqa: E731
            a1, a2 = np.nanmean(leg(t0, i + 1, i + 10)), np.nanmean(leg(t10, i + 11, i + 20))
            A = (1 + a1) * (1 + a2) - 1
            B = np.nanmean(leg(t0, i + 1, i + 20))
            # C: 슬롯별 — 남는 종목은 20일 보유, 빠진 종목은 10일 매도 후 새 종목 10일
            keep = [c for c in t0 if c in set(t10)]
            drop = [c for c in t0 if c not in set(t10)]
            new = [c for c in t10 if c not in set(t0)][:len(drop)]
            slots = leg(keep, i + 1, i + 20)
            for j, c in enumerate(drop):
                r1 = C[c].get(cal[i + 10], np.nan) / O[c].get(cal[i + 1], np.nan) - 1 - COST
                r2 = (C[new[j]].get(cal[i + 20], np.nan) / O[new[j]].get(cal[i + 11], np.nan) - 1 - COST) if j < len(new) else 0.0
                slots.append((1 + r1) * (1 + r2) - 1)
            Cr = np.nanmean(slots)
            uni = np.nanmean([C[c].get(cal[i + 20], np.nan) / O[c].get(cal[i + 1], np.nan) - 1 for c in by[d0]["code"]])
            ko = k["close"].iloc[k.index.get_loc(cal[i + 20])] / k["open"].iloc[k.index.get_loc(cal[i + 1])] - 1
            rows.append({"off": off, "date": d0, "A": A, "B": B, "C": Cr, "uni": uni, "kospi": ko,
                         "kept": len(keep) / len(t0)})
    R = pd.DataFrame(rows).sort_values("date")
    split = R["date"].quantile(EXP)
    P = lambda x: "—" if x is None or x != x else f"{x * 100:+.2f}%"  # noqa: E731
    T = lambda x: "—" if x is None else f"{x:.2f}"  # noqa: E731
    name = {"A": "A 10일 보유 후 다시 매수 (지금 방식)", "B": "B 20일 보유", "C": "C 10일 + 아직 후보면 연장"}
    L = [f"# 10일 vs 20일 보유 — 같은 20거래일로 비교 ({R['date'].min().date()} ~ {R['date'].max().date()}, 확인 구간 {split.date()}~)", "",
         f"20일 구간 {len(R[R.off == 0])}개 (시작점 0) + {len(R[R.off == 10])}개 (시작점 10) · 10일 뒤에도 후보로 남은 비율 평균 {R['kept'].mean() * 100:.0f}%", "",
         "| 방식 | 시작점 | 20일 수익 (비용 후) | 전종목 대비 | 코스피 대비 | A 대비 (t) | 탐색 A 대비 | 확인 A 대비 | 판정 |", "|---|---|---|---|---|---|---|---|---|"]
    for off_label, sub in (("0", R[R.off == 0]), ("10", R[R.off == 10]), ("합침", R)):
        e, c = sub[sub["date"] < split], sub[sub["date"] >= split]
        for v in "ABC":
            diff = sub[v] - sub["A"]
            t = tstat(diff)
            if v == "A":
                verdict, dd = "기준", "—"
            else:
                dd = f"{P(diff.mean())} ({T(t)})"
                ok = t is not None and t >= 2.24 and (e[v] - e["A"]).mean() >= 0 and (c[v] - c["A"]).mean() >= 0
                verdict = "✅ 바꿀 근거" if ok else ("❌ 더 나쁨" if t is not None and t <= -2 else "—")
                if off_label != "합침":
                    verdict = "(참고)"
            L.append(f"| {name[v]} | {off_label} | {P(sub[v].mean())} | {P((sub[v] - sub['uni']).mean())} | {P((sub[v] - sub['kospi']).mean())} | "
                     f"{dd} | {'—' if v == 'A' else P((e[v] - e['A']).mean())} | {'—' if v == 'A' else P((c[v] - c['A']).mean())} | {verdict} |")
    L += ["", "| 방식 | 누적 (시작점 0 구간 연결) | 최대 낙폭 | 최악 20일 | 20일 수익 플러스 비율 |", "|---|---|---|---|---|"]
    s0 = R[R.off == 0]
    for v in "ABC":
        eq = (1 + s0[v]).cumprod()
        L.append(f"| {name[v]} | {P(eq.iloc[-1] - 1)} | {P((eq / eq.cummax() - 1).min())} | {P(s0[v].min())} | {(s0[v] > 0).mean() * 100:.0f}% |")
    L.append("\n(합친 판정은 시작점 0·10 구간이 서로 10일씩 겹치므로 t 가 실제보다 커 보일 수 있음 — 두 시작점이 같은 방향인지 함께 볼 것)")
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "hold_test.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
