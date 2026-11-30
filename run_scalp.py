"""⚡ 단타 가이더 — 시간별 갱신(--hourly)과 저녁 자체 평가(--eval). 무거운 평가·후보판은 아침 분석(run_daily)에서 만든다.

--hourly  (평일 07:00~20:00 매시, 서버 PC 신호 + 예약 예비)
   후보판 종목의 지금 가격으로 상태 갱신:
   · 즉시 종목: 전일 대비 +3% 이상이면 '추격 금지' (검증: 갭상승 종목 시가 매수 하루 평균 −1.11%), −3% 이하면 '급락 재확인'
   · 가격형 기법(우량주 눌림·고가 돌파)은 장중 가격으로 단계를 '잠정' 재계산 (확정은 장 마감 후)
   · 수급형 기법(외국인·기관 연속)은 장중 수급이 없어 장 마감 후 확정
   텔레그램: 07시대 첫 실행에 아침 목록, 이후엔 '즉시'에 새로 들어온 종목이 있을 때만
--eval    (평일 20:15, 저녁 평가와 함께)
   실전 기록(즉시 신호)의 1·2·3일 결과 채점 → 기법별 실전 성적 → 강등 판단은 다음 아침 분석이 반영
"""
from __future__ import annotations

import argparse
import json
import sys

import numpy as np
import pandas as pd

from desk import notify, scalp
from desk.config import CFG
from desk.data import NaverSource

CHASE = 0.03


def _j(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default
    except Exception:
        return default


def hourly(src=None, send: bool = True) -> dict:
    src = src or NaverSource()
    s = _j(CFG.docs_data_dir / "scalp.json", None)
    if not s:
        print("scalp.json 없음 — 아침 분석 후 갱신")
        return {}
    now = pd.Timestamp.now(tz="Asia/Seoul")
    today = now.strftime("%Y-%m-%d")
    items = {x["code"]: x for lab in ("즉시", "D-1", "D-2", "D-3") for x in s["board"].get(lab, [])}
    live = {}
    for code, x in items.items():
        try:
            df = src.ohlcv(code, 70)
        except Exception:
            continue
        if len(df) < 25:
            continue
        intraday = df.index[-1].strftime("%Y-%m-%d") == today and today > s["asof"]
        cur = float(df["close"].iloc[-1])
        prev = float(df["close"].iloc[-2]) if intraday else float(df["close"].iloc[-1])
        chg = cur / prev - 1 if intraday else 0.0
        d = {"cur": cur, "chg": round(chg, 4), "intraday": intraday}
        if x["stage"] == 0 and x.get("entry") == "stop":
            if intraday:
                op, hi = float(df["open"].iloc[-1]), float(df["high"].iloc[-1])
                lvl = op + x["k_range"] if x.get("k_range") is not None else x.get("level")
                d["level"] = lvl
                d["status"] = (f"돌파 — 매수 신호 ({lvl:,.0f}원)" if hi >= lvl else f"대기 — {lvl:,.0f}원 돌파 시 매수") if lvl else None
                if lvl and hi >= lvl:
                    d["prov_stage"] = 0
            else:
                d["status"] = x.get("how")
        elif x["stage"] == 0 and x.get("entry") == "close":
            d["status"] = "종가 매수 신호 (어제 종가 기준)"
        elif x["stage"] == 0:
            d["status"] = ("추격 금지 (+%.1f%%)" % (chg * 100)) if chg >= CHASE else (
                "급락 재확인 (%.1f%%)" % (chg * 100)) if chg <= -CHASE else ("매수 구간" if intraday else "오늘 시가 매수 대상")
        r = scalp.rule_of(x["v"])
        if intraday and r in ("PB", "BO"):
            p = int(x["v"][len(r):])
            closes = df["close"]
            if r == "PB":
                run = 0
                for a, b in zip(closes.values[::-1][:-1], closes.values[::-1][1:]):
                    if a < b:
                        run += 1
                    else:
                        break
                k = p - run
                d["prov_stage"] = 0 if run == p else (k if 1 <= k <= 3 else None)
            elif r == "BO":
                hi = float(closes.iloc[-p - 1:-1].max())
                dist = hi / cur - 1
                d["prov_stage"] = 0 if cur > hi else (1 if dist <= 0.01 else 2 if dist <= 0.02 else 3 if dist <= 0.03 else None)
        elif intraday and r in ("F", "FI"):
            d["note"] = "수급은 장 마감 후 확정"
        live[code] = d
    out = {"at": now.strftime("%Y-%m-%d %H:%M"), "asof": s["asof"], "items": live}
    (CFG.docs_data_dir / "scalp_live.json").write_text(json.dumps(out, ensure_ascii=False, default=float), encoding="utf-8")
    # 알림
    st = _j(CFG.state_dir / "scalp_alerts.json", {})
    if st.get("day") != today:
        st = {"day": today, "morning": False, "sent": []}
    msgs = []
    if not st["morning"] and now.hour <= 8:
        msgs.append(scalp.text(s, live, head="⚡ 단타 가이더 아침 목록" + (" (수급 자료 도착 전 — 08시대 갱신)" if s["asof"] < (now - pd.Timedelta(days=1)).strftime("%Y-%m-%d") else "")))
        st["morning"] = True
    new = [(c, d) for c, d in live.items() if d.get("prov_stage") == 0 and c not in st["sent"]]
    if new:
        msgs.append("⚡ 장중 신호: " + ", ".join(f"{'⭐' if items[c]['champ'] else ''}{items[c]['name']} {d['chg'] * 100:+.1f}% "
                                              f"({'돌파 매수' if items[c].get('entry') == 'stop' else '잠정 즉시, 마감 확정'})" for c, d in new))
        st["sent"] += [c for c, _ in new]
    CFG.state_dir.mkdir(parents=True, exist_ok=True)
    (CFG.state_dir / "scalp_alerts.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    if send:
        for m in msgs:
            notify.send(m)
    print(f"갱신 {len(live)}종목 · 알림 {len(msgs)}")
    return out


def evaluate(src=None, send: bool = True) -> dict:
    src = src or NaverSource()
    log = _j(CFG.state_dir / "scalp_log.json", [])
    try:
        k = src.ohlcv("KOSPI", 40)
    except Exception:
        k = None
    cache = {}
    graded = []
    kd = kc = None
    if k is not None:
        kd = {d.strftime("%Y-%m-%d"): v for d, v in k["open"].items()}
        kc = {d.strftime("%Y-%m-%d"): v for d, v in k["close"].items()}
    for e in log:
        if e.get("done"):
            continue
        if e["code"] not in cache:
            try:
                cache[e["code"]] = src.ohlcv(e["code"], 40)
            except Exception:
                cache[e["code"]] = None
        df = cache[e["code"]]
        if df is None:
            continue
        idx = df.index.strftime("%Y-%m-%d").tolist()
        if e["date"] not in idx:
            continue
        j = idx.index(e["date"])
        o, h, l, c = (df[x].values for x in ("open", "high", "low", "close"))
        entry = e.get("entry", "open")
        if entry == "stop" and j + 1 < len(df):
            tr = scalp.trade(o, h, l, c, j, entry, e.get("k_range"), e.get("level"))
            if tr is None:
                e["done"], e["out"] = True, {}
                e["note"] = "돌파 안 함 — 미체결"
                continue
        else:
            tr = scalp.trade(o, h, l, c, j, entry)
        if not tr:
            continue
        e.setdefault("out", {})
        e.setdefault("kospi", {})
        for hz in scalp.HS:
            if hz in e["out"] or hz not in tr:
                continue
            e["out"][hz] = float(tr[hz])
            if kd:
                kr = scalp._kret(kd, kc, idx, tr["entry_idx"], entry, hz)
                if kr is not None:
                    e["kospi"][hz] = float(kr)
            graded.append((e, hz))
        if len(e["out"]) == len(scalp.HS):
            e["done"] = True
    (CFG.state_dir / "scalp_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    live = scalp.live_stats(log)
    today = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d")
    res = {"day": today, "graded": [{"name": e["name"], "v": e["v"], "date": e["date"], "h": hz, "ret": e["out"][hz],
                                     "champ": e.get("champ")} for e, hz in graded],
           "live": {v: {"label": scalp.vlabel(v), **L} for v, L in live.items()}}
    (CFG.docs_data_dir / "scalp_eval.json").write_text(json.dumps(res, ensure_ascii=False, default=float), encoding="utf-8")
    if send and graded:
        L = [f"⚡ 단타 가이더 저녁 자체 평가 · {today}", f"오늘 채점 {len(graded)}건"]
        for v, s in sorted(live.items()):
            best = s.get("1") or {}
            if best:
                L.append(f"· {scalp.vlabel(v)}: 1일 보유 {best['days']}일 순수익 {best['net'] * 100:+.2f}% · 코스피 대비 {best['vs_kospi'] * 100:+.2f}%"
                         + (f" (t {best['t']:.2f})" if best.get("t") is not None else ""))
        L.append(f"강등 기준: 신호일 {scalp.LIVE_MIN_DAYS}일 이상 · 순수익 t ≤ −2 → 다음 아침 분석에서 {scalp.BAN_DAYS}일 제외")
        notify.send("\n".join(L))
    print(f"채점 {len(graded)}건 · 실전 기록 변형 {len(live)}개")
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hourly", action="store_true")
    ap.add_argument("--eval", action="store_true")
    a = ap.parse_args()
    if a.hourly:
        hourly()
    if a.eval:
        evaluate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
