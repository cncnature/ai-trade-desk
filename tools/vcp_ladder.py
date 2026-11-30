"""VCP 조건을 단계적으로 느슨하게 (L0 원본 → L4) — 표본 수와 성적을 같이 본다. 사전 등록 2026-12-01 (결과 보기 전에 정함)

단계 (desk/scalp.py VCP_LEVELS)
  L0 원본: 추세 템플릿 전체 · 수축 A≥12% > B > C ≤ 6% · 거래량 마름 60% · 돌파 거래량 1.5배
  L1     : C ≤ 8% · 마름 75%
  L2     : A ≥ 10% · C ≤ 10% · 마름 90% · 돌파 거래량 1.3배
  L3     : 추세는 이동평균 정배열(50>150>200)만 · 수축 순서는 '마지막이 가장 좁음'만 · 마름 조건 없음 · 1.2배
  L4     : 추세는 종가>50일>200일만 · 마지막 10일 고저폭 ≤ 12% 이고 앞 구간들보다 좁음 · 1.2배
매매: 돌파 마감 다음 날 시가 매수 → 1·3·5·10·20일째 종가 매도 · 비용 0.25% · 거래대금 10억 원↑
판정 기준 (사전 등록)
  · 5단계 × 5보유 = 25개 검정 → 코스피 대비 초과 t ≥ 3.0, 순수익 플러스, 탐색(앞 70%)·확인(뒤 30%) 모두 코스피 대비 플러스 → '통과'
  · 통과 단계가 있으면 그중 가장 엄격한(원본에 가까운) 단계를 단타 가이더 VCP 정의로 채택
  · 없으면 원본(L0)을 관찰용으로 유지 — 결과를 보고 단계를 더 만들지 않는다
  · 표본 200건 미만 단계는 성적이 좋아도 '판단 보류'
    python tools/vcp_ladder.py → reports/vcp_ladder.md
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from desk import scalp  # noqa: E402
from desk.data import NaverSource, flow_store, load_stock  # noqa: E402

HS = (1, 3, 5, 10, 20)
LV = list(scalp.VCP_LEVELS)
T_GATE, MIN_N = 3.0, 200


def tstat(x):
    x = pd.Series(x).dropna()
    return None if len(x) < 5 or x.std() == 0 else float(x.mean() / x.std(ddof=1) * math.sqrt(len(x)))


def main() -> int:
    src = NaverSource()
    store = flow_store() or {}
    k = src.ohlcv("KOSPI", 1500)
    kd, kc = k["open"].to_dict(), k["close"].to_dict()
    rows, base = [], []
    for i, code in enumerate(sorted(store)):
        try:
            df = load_stock(src, code, 1500)
        except Exception:
            continue
        df = df[(df["open"] > 0) & (df["close"] > 0)]
        if len(df) < 260:
            continue
        ok = (((df["close"] * df["volume"]).rolling(20).mean() >= scalp.LIQ) & (df["close"] >= scalp.MINPX)).values
        o, c, d, n = df["open"].values, df["close"].values, list(df.index), len(df)
        fw = {H: np.r_[c[H:] / o[1:n - H + 1] - 1 - scalp.COST, np.full(H, np.nan)] for H in HS}  # 신호일 j → 매수 j+1, 매도 j+H
        base.append(pd.DataFrame({"date": np.array(d)[ok], **{H: fw[H][ok] for H in HS}}))
        for lv in LV:
            s = scalp.vcp_stage(df, level=lv).values
            for j in np.where((s == 0) & ok)[0]:
                if j + 1 >= n:
                    continue
                r = {"date": d[j], "lv": lv, "code": code}
                for H in HS:
                    x = j + H
                    if x < n:
                        r[H] = fw[H][j]
                        try:
                            r[f"k{H}"] = r[H] - (kc[d[x]] / kd[d[j + 1]] - 1)
                        except KeyError:
                            pass
                rows.append(r)
        if i % 300 == 0:
            print(f"  {i}/{len(store)} 신호 {len(rows)}", flush=True)
    R = pd.DataFrame(rows)
    B = pd.concat(base).groupby("date")[list(HS)].mean()
    dates = sorted(B.index)
    cut = dates[int(len(dates) * 0.7)]
    P = lambda x: "—" if x is None or x != x else f"{x * 100:+.2f}%"  # noqa: E731
    T = lambda x: "—" if x is None else f"{x:.2f}"  # noqa: E731
    L = [f"# VCP 단계적 완화 ({dates[0].date()} ~ {dates[-1].date()}, 확인 구간 {cut.date()}~)", "",
         f"통과: 코스피 대비 t ≥ {T_GATE} · 순수익 플러스 · 탐색/확인 코스피 대비 플러스 · 표본 {MIN_N}건 미만은 판단 보류", "",
         "| 단계 | 보유 | 신호 | 신호 종목 수 | 순수익(비용 후) | 수익 비율 | 전종목 대비 | 코스피 대비 (t) | 탐색 | 확인 | 판정 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    passed = []
    for lv in LV:
        g0 = R[R["lv"] == lv] if len(R) else R
        for H in HS:
            g = g0.dropna(subset=[H, f"k{H}"]).copy() if len(g0) else g0
            if not len(g):
                L.append(f"| {lv} | {H}일 | 0 | 0 | — | — | — | — | — | — | — |")
                continue
            g["ex"] = g[H] - g["date"].map(B[H])
            dd = g.groupby("date")[[H, "ex", f"k{H}"]].mean()
            e, cf = dd[dd.index < cut], dd[dd.index >= cut]
            t = tstat(dd[f"k{H}"])
            good = t is not None and t >= T_GATE and dd[H].mean() > 0 and e[f"k{H}"].mean() > 0 and cf[f"k{H}"].mean() > 0
            verdict = ("✅ 통과" if len(g) >= MIN_N else "판단 보류(표본 부족)") if good else ("❌ 손실" if t is not None and t <= -3 else "—")
            if good and len(g) >= MIN_N:
                passed.append((lv, H))
            L.append(f"| {lv} | {H}일 | {len(g):,} | {g['code'].nunique()} | {P(dd[H].mean())} | {(g[H] > 0).mean() * 100:.0f}% | {P(dd['ex'].mean())} | "
                     f"{P(dd[f'k{H}'].mean())} ({T(t)}) | {P(e[f'k{H}'].mean())} | {P(cf[f'k{H}'].mean())} | {verdict} |")
    pick = min(passed, key=lambda x: LV.index(x[0]))[0] if passed else None
    L += ["", f"**채택 판정:** {f'{pick} 를 단타 가이더 VCP 정의로 채택 (통과 중 가장 엄격)' if pick else '통과 단계 없음 → 원본(L0) 관찰 유지'}"]
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "vcp_ladder.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
