"""매도 규칙 비교 — 같은 진입(현재 후보 방식: 외국인 보유율 수준 상위 20종목, 다음 날 시가 매수)에서 청산만 바꿈
사전 등록 2026-11-30 (결과 보기 전에 정함)

E0 순수 10일 보유 (검증한 규칙 그대로)                     ← 기준
E1 현재 운용: 목표 +5% · 손절 2×ATR · 10일 시간청산
E2 시스템 기본: 목표 3×ATR · 손절 2×ATR · 10일
E3 손절만 2×ATR · 10일 (이익은 끝까지)
E4 추적 손절(샹들리에): 진입 후 최고가 − 3×ATR 과 2×ATR 손절 중 높은 쪽 · 10일
E5 목표 +5% 만 (손절 없음) · 10일
E6 순수 20일 보유 (참고: 보유 기간만 늘림, 같은 10일 간격 표본이라 겹침 있음 — 판정 제외)
체결: 하루 안에 손절·목표가 둘 다 닿으면 손절 먼저, 시가가 이미 넘었으면 시가 체결. 비용 왕복 0.25%.
일찍 판 돈은 그 표본 기간 끝까지 현금(0%) — 같은 돈·같은 기간으로 비교
판정: E1~E5 다섯 개 → 본페로니 t ≥ 2.58 로 E0 보다 나을 때만 '바꿀 근거', 탐색·확인 모두 E0 이상
    python tools/exit_test.py → reports/exit_test.md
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
RULES = ["E0", "E1", "E2", "E3", "E4", "E5", "E6"]


def tstat(x):
    x = pd.Series(x).dropna()
    return None if len(x) < 5 or x.std() == 0 else float(x.mean() / x.std(ddof=1) * math.sqrt(len(x)))


def sim(bars: pd.DataFrame, atrp: float, rule: str) -> tuple[float, int, str] | None:
    """bars: 진입일부터의 일봉 (open/high/low/close). 반환 (수익, 보유일, 사유)."""
    n = 20 if rule == "E6" else HOLD
    if len(bars) < n:
        return None
    b = bars.iloc[:n]
    e = float(b["open"].iloc[0])
    if not e > 0:
        return None
    a = atrp if atrp == atrp and atrp > 0 else 0.03
    stop = e * (1 - 2 * a) if rule in ("E1", "E2", "E3", "E4") else None
    tgt = {"E1": e * 1.05, "E5": e * 1.05, "E2": e * (1 + 3 * a)}.get(rule)
    hi = e
    for i, (o, h, l, c) in enumerate(b[["open", "high", "low", "close"]].itertuples(index=False)):
        if rule == "E4":
            stop = max(stop, hi - 3 * a * e)
        if stop is not None and l <= stop:
            return min(o, stop) / e - 1 - COST, i + 1, "손절"
        if tgt is not None and h >= tgt:
            return max(o, tgt) / e - 1 - COST, i + 1, "목표"
        hi = max(hi, h)
    return float(b["close"].iloc[-1]) / e - 1 - COST, n, "시간"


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
    panel = panel[(panel["value_traded"] >= LIQ) & panel["frgn_hold"].notna() & panel["fwd"].notna()]
    dates = sorted(d for d, g in panel.groupby("date") if len(g) > 100)
    sample = dates[::HOLD]
    split = sample[int(len(sample) * EXP)]
    by = dict(tuple(panel.groupby("date")))
    k = src.ohlcv("KOSPI", 1500)
    kfwd = k["close"].shift(-HOLD) / k["open"].shift(-1) - 1
    rows, trades = [], []
    for d in sample:
        g = by[d]
        picks = g.nlargest(TOPN, "frgn_hold")
        uni = g["fwd"].mean()
        res = {r: [] for r in RULES}
        for _, p in picks.iterrows():
            df = frames[p["code"]]
            fut = df[df.index > d]
            for r in RULES:
                x = sim(fut, p["atr_pct"], r)
                if x:
                    res[r].append(x[0])
                    trades.append({"rule": r, "ret": x[0], "days": x[1], "why": x[2]})
        rows.append({"date": d, "uni": uni, "kospi": kfwd.get(pd.Timestamp(d), np.nan),
                     **{r: np.mean(v) if v else np.nan for r, v in res.items()}})
    R = pd.DataFrame(rows).set_index("date")
    T = pd.DataFrame(trades)
    P = lambda x: "—" if x is None or x != x else f"{x * 100:+.2f}%"  # noqa: E731
    TT = lambda x: "—" if x is None else f"{x:.2f}"  # noqa: E731
    name = {"E0": "E0 순수 10일 보유 (검증 규칙)", "E1": "E1 현재 운용 (+5% 목표 · 2×ATR 손절)", "E2": "E2 3×ATR 목표 · 2×ATR 손절",
            "E3": "E3 2×ATR 손절만", "E4": "E4 추적 손절 (최고가 − 3×ATR)", "E5": "E5 +5% 목표만", "E6": "E6 순수 20일 보유 (참고)"}
    L = [f"# 매도 규칙 비교 ({str(sample[0])[:10]} ~ {str(sample[-1])[:10]}, 10일 간격 {len(sample)}회 × 20종목, 확인 구간 {str(split)[:10]}~)", "",
         "| 규칙 | 10일 수익 (비용 후) | 전종목 대비 | 코스피 대비 | E0 대비 (t) | 탐색 E0 대비 | 확인 E0 대비 | 승률 | 평균 보유일 | 청산 사유 (목표/손절/시간) | 판정 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    e, c = R[R.index < split], R[R.index >= split]
    for r in RULES:
        diff = R[r] - R["E0"]
        t = tstat(diff)
        tr = T[T["rule"] == r]
        why = tr["why"].value_counts(normalize=True)
        de, dc = (e[r] - e["E0"]).mean(), (c[r] - c["E0"]).mean()
        if r == "E0":
            v = "기준"
        elif r == "E6":
            v = "참고"
        else:
            v = "✅ 바꿀 근거" if (t is not None and t >= 2.58 and de >= 0 and dc >= 0) else ("❌ 더 나쁨" if (t is not None and t <= -2) else "—")
        L.append(f"| {name[r]} | {P(R[r].mean())} | {P((R[r] - R['uni']).mean())} | {P((R[r] - R['kospi']).mean())} | "
                 f"{'—' if r == 'E0' else f'{P(diff.mean())} ({TT(t)})'} | {'—' if r == 'E0' else P(de)} | {'—' if r == 'E0' else P(dc)} | "
                 f"{(tr['ret'] > 0).mean() * 100:.0f}% | {tr['days'].mean():.1f} | "
                 f"{why.get('목표', 0) * 100:.0f}/{why.get('손절', 0) * 100:.0f}/{why.get('시간', 0) * 100:.0f}% | {v} |")
    # 낙폭: 표본별 수익을 이어 붙인 누적 곡선의 최대 낙폭
    L += ["", "| 규칙 | 누적 (표본 연결) | 최대 낙폭 | 최악 10일 |", "|---|---|---|---|"]
    for r in RULES[:-1]:
        eq = (1 + R[r].fillna(0)).cumprod()
        L.append(f"| {name[r]} | {P(eq.iloc[-1] - 1)} | {P((eq / eq.cummax() - 1).min())} | {P(R[r].min())} |")
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "exit_test.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
