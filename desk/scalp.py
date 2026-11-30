"""⚡ 단타 가이더 — 1~3일 단타 기법을 스스로 고르고, 강등하고, 단계별 후보를 내는 챕터.

기법 목록 (사전 등록 2026-11-30 — 이 목록 밖의 규칙을 즉석에서 만들어 붙이지 않는다. 그렇게 하면 과거에만 맞는 규칙이 반드시 나온다)
 수급·단계형 (변수 3개씩, 주 1회 대표 변수 재선택)
  F   외국인 연속 순매수 N일 (3·5·7)            — Richards 2005, 김수경·변영태 2011 (외국인 순매수의 단기 가격 영향)
  FI  외국인·기관 동시 연속 순매수 N일 (2·3·5)   — 국내 '쌍끌이' 관행
  PB  우량주(외국인 보유율 상위 20%) N일 연속 하락 (2·3·4) — 단기 역추세 (Lehmann 1990, Jegadeesh 1990)
  BO  N일 고가 돌파 + 외국인 5일 순매수 (10·20·55)  — 돌파 추세추종 (터틀)
 대회 우승자·유명 트레이더 기법 (문헌·인터뷰의 기본값 그대로, 변수 탐색 없음)
  VB    변동성 돌파: 오늘 시가 + 0.5×(전일 고가−저가) 돌파 시 매수, 5일선 위 — Larry Williams (한국 자동매매에서 가장 흔한 형태)
  NR7   7일 중 가장 좁은 변동 다음 날, 전일 고가 돌파 시 매수 — Toby Crabel (1990)
  LEAD  주도주 신고가: 거래대금 상위 20위 + 60일 신고가 종가 + 상승 5%↑ + 정배열(5>20>60일선) — 키움 영웅전·알파스퀘어 대회 1위 인터뷰
  BASE  긴 횡보 후 첫 장대양봉: 직전 60일 고저폭 30% 이내 + 오늘 +8%↑ + 거래량 20일 평균 3배↑ — 키움 영웅전 816% 우승자 인터뷰
  CLOSE 종가베팅: +5~20% 상승·고가 근처(고가의 97%↑) 마감·거래대금 상위 30위 → 종가 매수 — 국내 단타 관행
  LIMIT 상한가 마감 다음 날 시가 매수 — 국내 '상따' 관행
  PULL  급등 후 눌림목: 최근 10일 내 +15%↑ 장대양봉(거래대금 상위 50위) 후 5일선~10일선 사이로 거래량 줄며 조정 — 국내 눌림목 관행
  BNF   25일선 이격 −15% 이하 역추세 — BNF(코테가와 다카시) 25일 이격도
  RSI2  200일선 위 + RSI(2) < 5 → 종가 매수 — Larry Connors
  VCP   변동성 수축 패턴 돌파 — Mark Minervini (미국 투자대회 2회 우승, 2026-12-01 추가 · 사용자 제공 쇼츠 '돈이 만든 세계')
        추세: 종가 > 50일선 > 150일선 > 200일선, 200일선 20일 전보다 상승, 52주 저점 +25% 이상, 52주 고점 −25% 이내
        수축: 직전 60~31일 고저폭 ≥ 12% > 30~11일 고저폭 > 최근 10일 고저폭(≤ 6%)  (영상: 20% → 10% → 5% 안쪽)
        거래량 마름: 최근 10일 평균 < 50일 평균의 60%
        단계: D-2 = 수축 완성·피벗(최근 10일 고가) 3~6% 아래, D-1 = 3% 이내, 즉시 = 거래량 50일 평균 1.5배↑로 피벗 돌파 마감 첫날
        미너비니 본인은 수 주 보유 스윙 — 여기서는 1~3일 채점, 긴 보유는 tools/vcp_test.py 에서 따로 확인
 체결: open=다음 장 시가 매수, close=그날 종가 매수, stop=다음 장 장중 그 가격 돌파 시 매수(안 닿으면 거래 없음)
 매도: N = 매수 다음 날 시가, 1·2·3 = 매수일 포함 1·2·3일째 종가(종가 매수는 다음 날부터 1·2·3일째) · 비용 왕복 0.25%

'추천' 통과 조건 (사전 등록)
  22변형 × 4매도 = 88개 검정 보정 → 탐색 구간(최근 120거래일 제외) 코스피 대비 초과 t ≥ 3.25
  + 탐색·확인 모두 코스피 대비 플러스 + 비용 뺀 순수익 전체·확인 모두 플러스 + 실전 강등 아님
  통과 기법이 없으면 '관찰 모드' — 후보는 보여 주되 매수라고 하지 않는다.
강등: 실전(이 챕터 신호를 저녁마다 채점) 신호일 20일 이상에서 순수익 t ≤ −2 → 60일 제외
단계: F·FI·PB 는 조건까지 남은 날 수, BO 는 고가까지 남은 거리(3/2/1%). 각 단계에 과거 '즉시' 도달 확률을 붙임.
"""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from .config import CFG

RULES = {
    "F":  {"label": "외국인 연속 순매수", "unit": "일 연속", "grid": [3, 5, 7], "entry": "open"},
    "FI": {"label": "외국인·기관 동시 연속 순매수", "unit": "일 연속", "grid": [2, 3, 5], "entry": "open"},
    "PB": {"label": "우량주 눌림 (보유율 상위 20% 연속 하락)", "unit": "일 연속 하락", "grid": [2, 3, 4], "entry": "open"},
    "BO": {"label": "고가 돌파 + 외국인 5일 순매수", "unit": "일 고가", "grid": [10, 20, 55], "entry": "open"},
    "VB":    {"label": "변동성 돌파 (래리 윌리엄스 k=0.5)", "unit": "", "grid": [0], "entry": "stop"},
    "NR7":   {"label": "NR7 후 전일 고가 돌파 (크래블)", "unit": "", "grid": [0], "entry": "stop"},
    "LEAD":  {"label": "주도주 신고가 (거래대금 상위·정배열)", "unit": "", "grid": [0], "entry": "open"},
    "BASE":  {"label": "긴 횡보 후 첫 장대양봉", "unit": "", "grid": [0], "entry": "open"},
    "CLOSE": {"label": "종가베팅 (+5~20%·고가 마감)", "unit": "", "grid": [0], "entry": "close"},
    "LIMIT": {"label": "상한가 다음 날 시가 매수", "unit": "", "grid": [0], "entry": "open"},
    "PULL":  {"label": "급등 후 눌림목", "unit": "", "grid": [0], "entry": "open"},
    "BNF":   {"label": "25일 이격 −15% 역추세 (BNF)", "unit": "", "grid": [0], "entry": "open"},
    "RSI2":  {"label": "RSI(2)<5 · 200일선 위 (코너스)", "unit": "", "grid": [0], "entry": "close"},
    "VCP":   {"label": "VCP 변동성 수축 돌파 (미너비니)", "unit": "", "grid": [0], "entry": "open"},
}
STAGED = ("F", "FI", "PB", "BO", "VCP")
HS = ("N", "1", "2", "3")
HLABEL = {"N": "다음 날 시가", "1": "1일", "2": "2일", "3": "3일"}
COST = 0.0025
LIQ, MINPX = 1e9, 1000
CONFIRM = 120
T_GATE = 3.25
LIVE_MIN_DAYS, BAN_DAYS = 20, 60
STAGES = {0: "즉시", 1: "D-1", 2: "D-2", 3: "D-3"}
# 추천 커트라인 (사전 등록 2026-11-30): 기법의 '가장 나은 매도 시점' 성적으로 등급을 매긴다
#   ✅ 통과  passes()                         — 추천 기법 후보
#   🟡 근접  최선 t > −2 (손실이 우연 수준)
#   ⚪ 약함  −3 < 최선 t ≤ −2
#   ⛔ 회피  최선 t ≤ −3 (확실한 손실) 또는 강등 → 후보판에서 숨기고 개수만 표시 (채점은 계속해 다시 올라올 수 있음)
# 같은 등급 안 순위: 추천 기법 > 외국인 보유율 상위 20%(유일하게 검증 통과한 종목 성격) > 즉시 도달 확률 > 과거 순수익 > 거래대금
BOARD_TOP = 10
MIN_EVENTS = 50
GRADES = {"pass": ("✅ 통과", 0), "near": ("🟡 근접", 1), "weak": ("⚪ 약함", 2), "avoid": ("⛔ 회피", 3)}


def best_h(stats: dict) -> tuple[str | None, dict | None]:
    xs = [(hz, s) for hz, s in stats.items() if hz in HS and s and s.get("t") is not None]
    return max(xs, key=lambda x: x[1]["t"]) if xs else (None, None)


def grade(v: str, stats: dict, banned: bool) -> str:
    if banned:
        return "avoid"
    if any(passes(stats.get(hz)) for hz in HS):
        return "pass"
    _, s = best_h(stats)
    if s is None:
        return "weak"
    if s["t"] <= -3:
        return "avoid"
    if s.get("events", 0) < MIN_EVENTS:      # 표본이 적으면 t 가 0 근처로 나와 '근접'처럼 보일 뿐 — 약함으로 묶는다
        return "weak"
    return "near" if s["t"] > -2 else "weak"


def vid(rule: str, p: int) -> str:
    return f"{rule}{p}" if p else rule


def rule_of(v: str) -> str:
    r = v.rstrip("0123456789")
    return r if r in RULES else v


def vlabel(v: str) -> str:
    r = rule_of(v)
    p = v[len(r):]
    return f"{RULES[r]['label']}" + (f" — {p}{RULES[r]['unit']}" if p else "")


def all_variants() -> list[str]:
    return [vid(r, p) for r, s in RULES.items() for p in s["grid"]]


def _run(b: pd.Series) -> pd.Series:
    x = b.astype(int)
    return x.groupby((x == 0).cumsum()).cumsum()


def _rsi(c: pd.Series, n: int) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def signals(df: pd.DataFrame, q80: pd.Series | None, vrank: pd.Series | None) -> dict[str, dict]:
    """변형별 {'stage': 0~3/NaN 시리즈 (0=오늘 마감 기준 신호), 'level': stop 매수 기준 시리즈(있을 때)}."""
    out = {}
    o, h, l, c, v = df["open"], df["high"], df["low"], df["close"], df["volume"]
    f = df["frgn_net"].fillna(0)
    i = df["inst_net"].fillna(0)
    fr, ir = _run(f > 0), _run(i > 0)
    both = pd.concat([fr, ir], axis=1).min(axis=1)
    down = _run(c < c.shift(1))
    quality = df["frgn_hold_pct"] >= (q80.reindex(df.index) if q80 is not None else np.inf)
    f5 = f.rolling(5).sum() > 0
    chg = c / c.shift(1) - 1
    ma = {n: c.rolling(n).mean() for n in (5, 10, 20, 25, 60, 200)}
    vr = vrank.reindex(df.index) if vrank is not None else pd.Series(np.inf, index=df.index)
    rng = h - l
    for rule in ("F", "FI", "PB", "BO"):
        for p in RULES[rule]["grid"]:
            if rule in ("F", "FI", "PB"):
                run = {"F": fr, "FI": both, "PB": down}[rule]
                k = p - run
                s = k.where((k >= 1) & (k <= 3))
                s = s.where(~(run == p), 0.0)
                if rule == "PB":
                    s = s.where(quality)
            else:
                hi = c.shift(1).rolling(p).max()
                dist = hi / c - 1
                first = (c > hi) & ~(c.shift(1) > hi.shift(1))
                s = pd.Series(np.select([first, (dist > 0) & (dist <= 0.01), (dist > 0.01) & (dist <= 0.02),
                                         (dist > 0.02) & (dist <= 0.03)], [0, 1, 2, 3], np.nan), index=df.index).where(f5)
            out[vid(rule, p)] = {"stage": s.astype(float)}
    zero = lambda cond: pd.Series(np.where(cond.fillna(False), 0.0, np.nan), index=df.index)  # noqa: E731
    out["VB"] = {"stage": zero(c > ma[5]), "k_range": 0.5 * rng}
    out["NR7"] = {"stage": zero(rng <= rng.rolling(7).min()), "level": h}
    out["LEAD"] = {"stage": zero((vr <= 20) & (c >= c.rolling(60).max()) & (chg >= 0.05) & (ma[5] > ma[20]) & (ma[20] > ma[60]))}
    base_rng = h.shift(1).rolling(60).max() / l.shift(1).rolling(60).min() - 1
    out["BASE"] = {"stage": zero((base_rng <= 0.30) & (chg >= 0.08) & (v >= 3 * v.shift(1).rolling(20).mean()))}
    out["CLOSE"] = {"stage": zero((chg >= 0.05) & (chg <= 0.20) & (c >= 0.97 * h) & (vr <= 30))}
    out["LIMIT"] = {"stage": zero(chg >= 0.29)}
    surge = ((chg >= 0.15) & (vr <= 50)).astype(int).rolling(10).max().shift(1).fillna(0) > 0
    surge_vol = v.where((chg >= 0.15) & (vr <= 50)).shift(1).rolling(10, min_periods=1).max()
    out["PULL"] = {"stage": zero(surge & (c <= ma[5]) & (c >= ma[10]) & (chg <= 0) & (v < 0.5 * surge_vol))}
    out["BNF"] = {"stage": zero(c <= 0.85 * ma[25])}
    out["RSI2"] = {"stage": zero((c > ma[200]) & (_rsi(c, 2) < 5))}
    out["VCP"] = {"stage": vcp_stage(df, ma)}
    return out


VCP_LEVELS = {  # 사전 등록 2026-12-01 — 단계적으로 느슨하게 (L0 = 단타 가이더에 들어간 원본)
    "L0": {"trend": "full", "dA": 0.12, "dC": 0.06, "order": "ABC", "dry": 0.60, "vol": 1.5},
    "L1": {"trend": "full", "dA": 0.12, "dC": 0.08, "order": "ABC", "dry": 0.75, "vol": 1.5},
    "L2": {"trend": "full", "dA": 0.10, "dC": 0.10, "order": "ABC", "dry": 0.90, "vol": 1.3},
    "L3": {"trend": "ma",   "dA": 0.10, "dC": 0.10, "order": "C",   "dry": None, "vol": 1.2},
    "L4": {"trend": "ma50_200", "dA": 0.0, "dC": 0.12, "order": "C", "dry": None, "vol": 1.2},
}


def vcp_stage(df: pd.DataFrame, ma: dict | None = None, level: str = "L0") -> pd.Series:
    """미너비니 VCP: 0=돌파 첫날, 1=피벗 3% 이내, 2=3~6% 아래, NaN=해당 없음. 수축·거래량은 전날까지로 판정."""
    p = VCP_LEVELS[level]
    h, l, c, v = df["high"], df["low"], df["close"], df["volume"]
    m50, m150, m200 = c.rolling(50).mean(), c.rolling(150).mean(), c.rolling(200).mean()
    if p["trend"] == "full":
        trend = (c > m50) & (m50 > m150) & (m150 > m200) & (m200 > m200.shift(20)) \
            & (c >= 1.25 * l.rolling(250, min_periods=200).min()) & (c >= 0.75 * h.rolling(250, min_periods=200).max())
    elif p["trend"] == "ma":
        trend = (c > m50) & (m50 > m150) & (m150 > m200)
    else:
        trend = (c > m50) & (m50 > m200)
    depth = lambda a, b: h.shift(a).rolling(b - a).max() / l.shift(a).rolling(b - a).min() - 1  # noqa: E731
    dA, dB, dC = depth(31, 61), depth(11, 31), depth(1, 11)
    contract = (dA >= p["dA"]) & (dC <= p["dC"]) & ((dA > dB) & (dB > dC) if p["order"] == "ABC" else (dC < dB) & (dC < dA))
    dry = (v.shift(1).rolling(10).mean() < p["dry"] * v.shift(1).rolling(50).mean()) if p["dry"] else True
    pivot = h.shift(1).rolling(10).max()
    setup = trend.shift(1, fill_value=False) & contract & dry
    brk = setup & (c > pivot) & (v >= p["vol"] * v.shift(1).rolling(50).mean())
    brk = brk & ~brk.shift(1, fill_value=False)
    gap = pivot / c - 1
    s = np.select([brk, setup & (gap >= 0) & (gap <= 0.03), setup & (gap > 0.03) & (gap <= 0.06)], [0, 1, 2], np.nan)
    return pd.Series(s, index=df.index, dtype=float)


def trade(o, h, l, c, j: int, entry: str, k_range: float | None = None, level: float | None = None) -> dict | None:
    """신호일 j (그날 마감 기준) → {'entry_idx', 'px', 'N','1','2','3': 순수익}. stop 이 안 닿으면 None."""
    n = len(c)
    if entry == "close":
        e_i, px = j, c[j]
    else:
        e_i = j + 1
        if e_i >= n or not o[e_i] > 0:
            return None
        if entry == "open":
            px = o[e_i]
        else:
            lvl = o[e_i] + k_range if k_range is not None else level
            if lvl is None or not lvl == lvl or h[e_i] < lvl:
                return None
            px = max(o[e_i], lvl)
    res = {"entry_idx": e_i, "px": float(px)}
    if e_i + 1 < n and o[e_i + 1] > 0:
        res["N"] = o[e_i + 1] / px - 1 - COST
    for d in (1, 2, 3):
        x = e_i + d - (0 if entry == "close" else 1)
        if x < n:
            res[str(d)] = c[x] / px - 1 - COST
    return res


def _kret(kd: dict, kc: dict, dates, e_i: int, entry: str, hz: str):
    """같은 창의 코스피 수익 (stop 매수는 그날 시가로 근사)."""
    try:
        e_px = kc[dates[e_i]] if entry == "close" else kd[dates[e_i]]
        if hz == "N":
            return kd[dates[e_i + 1]] / e_px - 1
        x = e_i + int(hz) - (0 if entry == "close" else 1)
        return kc[dates[x]] / e_px - 1
    except (KeyError, IndexError):
        return None


def _t(x) -> float | None:
    x = pd.Series(x, dtype=float).dropna()
    return None if len(x) < 5 or x.std() == 0 else float(x.mean() / x.std(ddof=1) * math.sqrt(len(x)))


def cross(frames: dict[str, pd.DataFrame]) -> tuple[pd.Series, pd.DataFrame]:
    h = pd.concat({c: df["frgn_hold_pct"] for c, df in frames.items() if "frgn_hold_pct" in df}, axis=1)
    val = pd.concat({c: df["close"] * df["volume"] for c, df in frames.items()}, axis=1)
    return h.quantile(0.8, axis=1), val.rank(axis=1, ascending=False)


def evaluate(frames: dict[str, pd.DataFrame], kospi: pd.DataFrame) -> dict:
    q80, vrank = cross(frames)
    kd, kc = kospi["open"].to_dict(), kospi["close"].to_dict()
    rows, reach = [], {}
    for code, df in frames.items():
        df = df[(df["open"] > 0) & (df["close"] > 0)].dropna(subset=["frgn_net"])
        if len(df) < 80:
            continue
        ok = (((df["close"] * df["volume"]).rolling(20).mean() >= LIQ) & (df["close"] >= MINPX)).values
        o, h, l, c = (df[x].values for x in ("open", "high", "low", "close"))
        dates = list(df.index)
        for v, sig in signals(df, q80, vrank[code] if code in vrank else None).items():
            entry = RULES[rule_of(v)]["entry"]
            s = sig["stage"].values
            t0 = s == 0
            kr = sig.get("k_range")
            lv = sig.get("level")
            for j in np.where(t0 & ok)[0]:
                tr = trade(o, h, l, c, j, entry, None if kr is None else kr.iloc[j], None if lv is None else lv.iloc[j])
                if not tr:
                    continue
                rows.append({"date": dates[j], "v": v, **{hz: tr.get(hz) for hz in HS},
                             **{"k" + hz: _kret(kd, kc, dates, tr["entry_idx"], entry, hz) for hz in HS}})
            if rule_of(v) in STAGED:
                for kk in (1, 2, 3):
                    idx = np.where((s == kk) & ok)[0]
                    idx = idx[idx + kk < len(s)]
                    if not len(idx):
                        continue
                    hit = np.zeros(len(idx), bool)
                    for d in range(1, kk + 1):
                        hit |= t0[idx + d]
                    a = reach.setdefault((v, kk), [0, 0])
                    a[0] += len(idx)
                    a[1] += int(hit.sum())
    T = pd.DataFrame(rows)
    dates = sorted(T["date"].unique()) if len(T) else []
    all_dates = sorted(kospi.index[kospi.index >= (min(dates) if dates else kospi.index[0])])
    cut = all_dates[-CONFIRM] if len(all_dates) > CONFIRM else all_dates[0]
    stats = {}
    for v in all_variants():
        g0 = T[T["v"] == v] if len(T) else T
        stats[v] = {"reach": {str(kk): (round(reach[(v, kk)][1] / reach[(v, kk)][0], 3) if reach.get((v, kk), [0])[0] else None)
                              for kk in (1, 2, 3)}}
        for hz in HS:
            g = g0.dropna(subset=[hz, "k" + hz]).copy() if len(g0) else g0
            if not len(g):
                stats[v][hz] = None
                continue
            g["ex"] = g[hz] - g["k" + hz]
            d = g.groupby("date")[[hz, "ex"]].mean()
            e, cf = d[d.index < cut], d[d.index >= cut]
            stats[v][hz] = {
                "events": int(len(g)), "days": int(len(d)), "net": float(d[hz].mean()), "hit": float((g[hz] > 0).mean()),
                "ex": float(d["ex"].mean()), "t": _t(d["ex"]), "t_explore": _t(e["ex"]),
                "ex_explore": float(e["ex"].mean()) if len(e) else None, "net_explore": float(e[hz].mean()) if len(e) else None,
                "ex_confirm": float(cf["ex"].mean()) if len(cf) else None, "net_confirm": float(cf[hz].mean()) if len(cf) else None,
                "t_confirm": _t(cf["ex"]), "n_confirm": int(len(cf)),
            }
    return {"stats": stats, "confirm_from": str(pd.Timestamp(cut).date()),
            "period": [str(pd.Timestamp(all_dates[0]).date()), str(pd.Timestamp(all_dates[-1]).date())]}


def passes(s: dict | None) -> bool:
    return bool(s and s["t_explore"] is not None and s["t_explore"] >= T_GATE and (s["ex_explore"] or 0) > 0
                and (s["ex_confirm"] or 0) > 0 and s["net"] > 0 and (s["net_confirm"] or 0) > 0)


# ── 상태 ──
def _load(name: str, default):
    p = CFG.state_dir / name
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default
    except Exception:
        return default


def _save(name: str, obj) -> None:
    CFG.state_dir.mkdir(parents=True, exist_ok=True)
    (CFG.state_dir / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


def live_stats(log: list[dict]) -> dict:
    out = {}
    df = pd.DataFrame([{"date": e["date"], "v": e["v"], **{"r" + hz: (e.get("out") or {}).get(hz) for hz in HS},
                        **{"k" + hz: (e.get("kospi") or {}).get(hz) for hz in HS}} for e in log if e.get("out")])
    if df.empty:
        return out
    for v, g in df.groupby("v"):
        out[v] = {}
        for hz in HS:
            x = g.dropna(subset=["r" + hz])
            if x.empty:
                continue
            d = x.groupby("date")[["r" + hz, "k" + hz]].mean()
            out[v][hz] = {"days": int(len(d)), "n": int(len(x)), "net": float(d["r" + hz].mean()),
                          "vs_kospi": float((d["r" + hz] - d["k" + hz]).mean()), "t": _t(d["r" + hz]),
                          "hit": float((x["r" + hz] > 0).mean())}
    return out


def select(ev: dict, today: str, weekday: int) -> dict:
    """스스로 판단: 대표 변수 재선택(월요일/처음), 강등, 챔피언. 바뀐 점은 이유와 함께 기록."""
    model = _load("scalp_model.json", {"active": {}, "banned": {}, "champion": None, "changes": []})
    live = live_stats(_load("scalp_log.json", []))
    ch = []
    for v, b in list(model["banned"].items()):
        if b["until"] <= today:
            del model["banned"][v]
            ch.append(f"{vlabel(v)} 제외 기간 끝 — 다시 후보")
    for v, L in live.items():
        for hz, s in L.items():
            if v not in model["banned"] and s["days"] >= LIVE_MIN_DAYS and s["t"] is not None and s["t"] <= -2:
                until = (pd.Timestamp(today) + pd.Timedelta(days=BAN_DAYS)).strftime("%Y-%m-%d")
                model["banned"][v] = {"until": until, "why": f"실전 {HLABEL[hz]} {s['days']}일 순수익 {s['net'] * 100:+.2f}% (t {s['t']:.2f})"}
                ch.append(f"강등: {vlabel(v)} — {model['banned'][v]['why']} → {until}까지 제외")
    for r, spec in RULES.items():
        cur = model["active"].get(r)
        if cur and weekday != 0 and cur not in model["banned"]:
            continue
        cands = [vid(r, p) for p in spec["grid"] if vid(r, p) not in model["banned"]]
        best = max(cands, key=lambda v: max(((ev["stats"][v].get(hz) or {}).get("t_explore") or -9) for hz in HS), default=None)
        if best and best != cur:
            if cur and len(spec["grid"]) > 1:
                ch.append(f"대표 변수: {RULES[r]['label']} {cur[len(r):]} → {best[len(r):]}{RULES[r]['unit']} (탐색 성적 기준)")
            model["active"][r] = best
    cand = [(ev["stats"][v][hz]["t_explore"], v, hz) for v in model["active"].values() if v not in model["banned"]
            for hz in HS if passes(ev["stats"][v].get(hz))]
    new = None
    if cand:
        _, v, hz = max(cand)
        new = {"v": v, "h": hz}
    if new != model["champion"]:
        old = model["champion"]
        was = f"{vlabel(old['v'])} {HLABEL[old['h']]}" if old else "없음(관찰 모드)"
        now = f"{vlabel(new['v'])} · {HLABEL[new['h']]} 매도" if new else "없음(관찰 모드) — 통과 기준을 넘는 단타 기법이 없음"
        ch.append(f"추천 기법: {was} → {now}")
        model["champion"] = new
    model["changes"] = ([{"date": today, "text": x} for x in ch] + model["changes"])[:60]
    model["live"] = live
    _save("scalp_model.json", model)
    return model


def build(frames: dict[str, pd.DataFrame], kospi: pd.DataFrame, names: dict, asof: str, today: str, weekday: int) -> dict:
    """아침 분석에서 호출: 평가 → 판단 → 후보판 → docs/data/scalp.json, 실전 기록에 '즉시' 추가."""
    ev = evaluate(frames, kospi)
    model = select(ev, today, weekday)
    q80, vrank = cross(frames)
    champ = model["champion"]
    board = {lab: [] for lab in STAGES.values()}
    log = _load("scalp_log.json", [])
    have = {(e["date"], e["v"], e["code"]) for e in log}
    for code, df in frames.items():
        if len(df) < 70 or df.index[-1].strftime("%Y-%m-%d") != asof:
            continue
        val = float((df["close"] * df["volume"]).tail(20).mean())
        last = df.iloc[-1]
        if val < LIQ or last["close"] < MINPX:
            continue
        sig = signals(df.tail(260), q80, vrank[code] if code in vrank else None)
        for r, v in model["active"].items():
            s = sig[v]["stage"].iloc[-1]
            if s != s:
                continue
            k = int(s)
            S = ev["stats"][v]
            entry = RULES[r]["entry"]
            g = grade(v, S, v in model["banned"])
            bh, bs = best_h(S)
            qa = q80.get(df.index[-1])
            hold = last.get("frgn_hold_pct")
            item = {"code": code, "name": names.get(code, (code, ""))[0], "v": v, "rule": vlabel(v), "stage": k, "entry": entry,
                    "close": float(last["close"]), "high": float(last["high"]), "chg": float(last["close"] / df["close"].iloc[-2] - 1),
                    "value": val, "reach": S["reach"].get(str(k)) if k else None,
                    "odds": {hz: ({"hit": S[hz]["hit"], "net": S[hz]["net"]} if S.get(hz) else None) for hz in HS},
                    "champ": bool(champ and champ["v"] == v), "banned": v in model["banned"],
                    "grade": g, "badge": GRADES[g][0], "best_h": bh, "best_net": bs["net"] if bs else None,
                    "best_t": bs["t"] if bs else None,
                    "quality": bool(hold == hold and qa == qa and hold is not None and qa is not None and hold >= qa)}
            if "k_range" in sig[v]:
                item["k_range"] = float(sig[v]["k_range"].iloc[-1])
                item["how"] = f"내일 시가 + {item['k_range']:,.0f}원 돌파 시 매수"
            elif "level" in sig[v]:
                item["level"] = float(sig[v]["level"].iloc[-1])
                item["how"] = f"내일 {item['level']:,.0f}원(오늘 고가) 돌파 시 매수"
            elif entry == "close":
                item["how"] = "오늘 종가 매수 기준 (다음 날부터 채점)"
            elif k == 0:
                item["how"] = "다음 장 시가 매수"
            board[STAGES[k]].append(item)
            if k == 0 and (asof, v, code) not in have:
                log.append({"date": asof, "v": v, "code": code, "name": item["name"], "ref": item["close"], "entry": entry,
                            "k_range": item.get("k_range"), "level": item.get("level"), "champ": item["champ"]})
    # 15시 종가베팅 잠정 확인용 후보군: 최근 20일 평균 거래대금 상위 150 (장중에 150종목만 빠르게 조회)
    pool = []
    for code, df in frames.items():
        if len(df) >= 25 and df.index[-1].strftime("%Y-%m-%d") == asof and df["close"].iloc[-1] >= MINPX:
            pool.append((float((df["close"] * df["volume"]).tail(20).mean()), code))
    pool = [{"code": c, "name": names.get(c, (c, ""))[0]} for _, c in sorted(pool, reverse=True)[:150]]
    hidden = {}
    for lab in board:
        shown = [x for x in board[lab] if x["grade"] != "avoid"]
        hid = [x for x in board[lab] if x["grade"] == "avoid"]
        hidden[lab] = {"n": len(hid), "rules": sorted({x["rule"] for x in hid})}
        shown.sort(key=lambda x: (GRADES[x["grade"]][1], not x["champ"], not x["quality"], -(x["reach"] or 0),
                                  -(x["best_net"] if x["best_net"] is not None else -9), -x["value"]))
        for i, x in enumerate(shown[:BOARD_TOP]):
            x["rank"] = i + 1
        board[lab] = shown[:BOARD_TOP]
        hidden[lab]["cut"] = max(0, len(shown) - BOARD_TOP)
    _save("scalp_log.json", log[-6000:])
    out = {"asof": asof, "generated": pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d %H:%M"),
           "mode": "추천" if champ else "관찰",
           "champion": ({**champ, "label": vlabel(champ["v"]), "hlabel": HLABEL[champ["h"]], "stats": ev["stats"][champ["v"]][champ["h"]]}
                        if champ else None),
           "gate": f"코스피 대비 초과 탐색 t ≥ {T_GATE} (84개 검정 보정) · 탐색/확인 모두 초과 플러스 · 비용 뺀 순수익 전체/확인 플러스 · 실전 강등 아님",
           "period": ev["period"], "confirm_from": ev["confirm_from"],
           "rules": [{"v": v, "rule": rule_of(v), "label": vlabel(v), "entry": RULES[rule_of(v)]["entry"],
                      "active": model["active"].get(rule_of(v)) == v, "banned": model["banned"].get(v),
                      "stats": ev["stats"][v], "live": model["live"].get(v, {}), "pass": {hz: passes(ev["stats"][v].get(hz)) for hz in HS},
                      "grade": GRADES[grade(v, ev["stats"][v], v in model["banned"])][0]}
                     for v in all_variants()],
           "board": board, "hidden": hidden, "pool": pool, "changes": model["changes"][:15],
           "cutline": "⛔ 회피(검증 최선 t ≤ −3·강등) 숨김 · 칸마다 상위 10 · 순위 = 등급 > 추천 기법 > 외국인 보유율 상위 20% > 도달 확률 > 과거 순수익 > 거래대금",
           "grades": {v: grade(v, ev["stats"][v], v in model["banned"]) for v in all_variants()}}
    (CFG.docs_data_dir / "scalp.json").write_text(json.dumps(out, ensure_ascii=False, default=float), encoding="utf-8")
    return out


def report(out: dict) -> str:
    """검증표 (reports/scalp_rules.md)."""
    P = lambda x: "—" if x is None or x != x else f"{x * 100:+.2f}%"  # noqa: E731
    T = lambda x: "—" if x is None else f"{x:.2f}"  # noqa: E731
    L = [f"# 단타 기법 검증 ({out['period'][0]} ~ {out['period'][1]}, 확인 구간 {out['confirm_from']}~)", "", out["gate"], "",
         "| 기법 | 매도 | 신호 | 순수익(비용 후) | 수익 비율 | 코스피 대비 | t | 탐색 t | 확인 코스피 대비 | 확인 순수익 | 통과 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in out["rules"]:
        for hz in HS:
            s = r["stats"].get(hz)
            if not s:
                continue
            L.append(f"| {r['label']} | {HLABEL[hz]} | {s['events']:,} | {P(s['net'])} | {s['hit'] * 100:.0f}% | {P(s['ex'])} | {T(s['t'])} | "
                     f"{T(s['t_explore'])} | {P(s['ex_confirm'])} | {P(s['net_confirm'])} | {'✅' if r['pass'][hz] else '—'} |")
    return "\n".join(L)


def text(s: dict, live: dict | None = None, head: str = "⚡ 단타 가이더") -> str:
    L = [f"{head} · 기준일 {s['asof']}"]
    c = s.get("champion")
    if c:
        st = c["stats"]
        L.append(f"추천 기법: {c['label']} · {c['hlabel']} 매도 — 과거 순수익 {st['net'] * 100:+.2f}% · 수익 비율 {st['hit'] * 100:.0f}% · 코스피 대비 {st['ex'] * 100:+.2f}%")
    else:
        L.append("관찰 모드 — 통과 기준을 넘는 단타 기법이 없어 '매수 추천'은 없습니다 (아래는 관찰 후보)")
    for lab in ("즉시", "D-1", "D-2", "D-3"):
        xs = s["board"].get(lab) or []
        if not xs:
            continue

        def one(x):
            lv = (live or {}).get(x["code"]) or {}
            extra = f" [{lv['status']}]" if lv.get("status") else ""
            r = f" 도달 {x['reach'] * 100:.0f}%" if x.get("reach") else ""
            return f"{x.get('rank', '')}.{'⭐' if x['champ'] else ''}{x['name']}{' 🛡' if x.get('quality') else ''} {x.get('badge', '')}{r}{extra}"
        L.append(f"{lab}: " + ", ".join(one(x) for x in xs[:5]))
    hd = sum((s.get("hidden") or {}).get(lab, {}).get("n", 0) for lab in ("즉시", "D-1", "D-2", "D-3"))
    if hd:
        L.append(f"⛔ 검증상 손실 기법 해당 {hd}종목은 숨김")
    if s.get("changes"):
        L.append("최근 스스로 바꾼 점: " + " / ".join(x["text"] for x in s["changes"][:3]))
    L.append("※ 모의 · 투자 권유 아님")
    return "\n".join(L)
