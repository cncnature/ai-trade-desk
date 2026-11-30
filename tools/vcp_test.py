"""미너비니 VCP 돌파 — 스윙 보유(1·3·5·10·20일) 검증 (단타 가이더의 1~3일 채점과 별도, 사전 등록 2026-12-01)
신호 = desk.scalp.vcp_stage 의 '즉시'(거래량 동반 피벗 돌파 마감 첫날) · 다음 날 시가 매수 · H일째 종가 매도 · 비용 0.25%
비교: 같은 창의 코스피, 같은 날 전 종목 평균 · 앞 70%/뒤 30% · 5개 보유기간 → 본페로니 t ≥ 2.58
+ D-1(피벗 3% 이내)에서 미리 피벗 가격 돌파 시 매수(stop)한 경우도 함께
    python tools/vcp_test.py → reports/vcp_test.md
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
        s = scalp.vcp_stage(df).values
        o, h, c = df["open"].values, df["high"].values, df["close"].values
        piv = df["high"].shift(1).rolling(10).max().values
        d = list(df.index)
        n = len(df)
        for j in range(n - 1):
            if not ok[j]:
                continue
            e = j + 1
            fw = {H: (c[e + H - 1] / o[e] - 1 - scalp.COST) if e + H - 1 < n else np.nan for H in HS}
            base.append({"date": d[j], **fw})
            for kind in ("brk", "pre"):
                if kind == "brk" and s[j] == 0:
                    px = o[e]
                elif kind == "pre" and s[j] == 1 and h[e] >= piv[j] > 0:   # 내일 피벗(최근 10일 고가) 돌파 시 매수
                    px = max(o[e], piv[j])
                else:
                    continue
                r = {"date": d[j], "kind": kind, "code": code}
                for H in HS:
                    x = e + H - 1
                    if x < n:
                        r[H] = c[x] / px - 1 - scalp.COST
                        try:
                            r[f"k{H}"] = r[H] - (kc[d[x]] / kd[d[e]] - 1)
                        except KeyError:
                            pass
                rows.append(r)
        if i % 300 == 0:
            print(f"  {i}/{len(store)} 신호 {len(rows)}", flush=True)
    R, B = pd.DataFrame(rows), pd.DataFrame(base).groupby("date")[list(HS)].mean()
    dates = sorted(B.index)
    cut = dates[int(len(dates) * 0.7)]
    P = lambda x: "—" if x is None or x != x else f"{x * 100:+.2f}%"  # noqa: E731
    T = lambda x: "—" if x is None else f"{x:.2f}"  # noqa: E731
    L = [f"# 미너비니 VCP 돌파 — 스윙 보유 검증 ({dates[0].date()} ~ {dates[-1].date()}, 확인 구간 {cut.date()}~)", "",
         "| 진입 | 보유 | 신호 | 순수익(비용 후) | 수익 비율 | 전종목 대비 | 코스피 대비 (t) | 탐색 코스피 대비 | 확인 코스피 대비 | 판정 |", "|---|---|---|---|---|---|---|---|---|---|"]
    name = {"brk": "돌파 마감 다음 날 시가", "pre": "D-1 에서 피벗 돌파 시(장중)"}
    for kind in ("brk", "pre"):
        g0 = R[R["kind"] == kind] if len(R) else R
        for H in HS:
            g = g0.dropna(subset=[H, f"k{H}"]).copy() if len(g0) else g0
            if not len(g):
                L.append(f"| {name[kind]} | {H}일 | 0 | — | — | — | — | — | — | — |")
                continue
            g["ex"] = g[H] - g["date"].map(B[H])
            dd = g.groupby("date")[[H, "ex", f"k{H}"]].mean()
            e, cf = dd[dd.index < cut], dd[dd.index >= cut]
            t = tstat(dd[f"k{H}"])
            ok = t is not None and t >= 2.58 and e[f"k{H}"].mean() > 0 and cf[f"k{H}"].mean() > 0 and dd[H].mean() > 0
            L.append(f"| {name[kind]} | {H}일 | {len(g):,} | {P(dd[H].mean())} | {(g[H] > 0).mean() * 100:.0f}% | {P(dd['ex'].mean())} | "
                     f"{P(dd[f'k{H}'].mean())} ({T(t)}) | {P(e[f'k{H}'].mean())} | {P(cf[f'k{H}'].mean())} | {'✅' if ok else '—'} |")
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "vcp_test.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
