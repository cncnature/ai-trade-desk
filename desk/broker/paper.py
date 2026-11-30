"""모의매매 장부 (state/paper_ledger.json).

체결 규칙은 검증(validate.py)과 똑같이 맞췄다 — 검증 성적과 모의 성적이 같은 규칙으로 비교되어야 하므로.
- 신호일 t 장 마감 후 주문 생성 → t+1 시가 체결
- 손절: 저가 ≤ 손절가 → min(시가, 손절가) 체결 (갭하락 반영)
- 목표: 고가 ≥ 목표가 → max(시가, 목표가) 체결. 같은 날 둘 다 닿으면 손절로 본다(보수적)
- 시간청산: 보유 hold_days 거래일 째 종가 — 단, 그날 후보(keep)에 아직 있으면 팔지 않고 hold_days 를 새로 시작(연장)
- 손절·목표 값이 0 이면 '없음' (exit_mode=time 기본: 검증 규칙대로 10일 보유만)
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ..config import CFG


class PaperBroker:
    name = "paper"

    def __init__(self, path: Path | None = None, equity: float | None = None):
        self.path = path or (CFG.state_dir / "paper_ledger.json")
        if self.path.exists():
            self.s = json.loads(self.path.read_text())
        else:
            eq = equity or CFG.equity
            self.s = {"cash": eq, "start_equity": eq, "positions": {}, "pending": [], "closed": [], "curve": []}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.s, ensure_ascii=False, indent=1))

    # ── 하루 처리 (bars: code → {date, open, high, low, close}) ──
    def process_day(self, day: str, bars: dict[str, dict], cost: float, keep: set[str] | None = None) -> list[dict]:
        events = []
        half = cost / 2
        # 1) 어제 만든 주문을 오늘 시가로 체결
        for o in self.s["pending"]:
            # 09:00 이후에 등록된 주문은 그날 시가에 살 수 없었으므로 체결하지 않는다 (다음 장 시가로 다시 등록됨)
            if o.get("queued_at") and len(day) == 10 and o["queued_at"] >= day + " 09:00":
                continue
            b = bars.get(o["code"])
            if not b or o["code"] in self.s["positions"]:
                continue
            px = b["open"]
            # 시가가 기준가보다 높게 열려도 종목당 금액 상한을 넘지 않게
            qty = min(o["qty"], int(CFG.position_cap(self.equity()) // px), int(self.s["cash"] // (px * (1 + half))))
            if qty <= 0:
                continue
            self.s["cash"] -= qty * px * (1 + half)
            pos = {
                "name": o["name"], "qty": qty, "entry": px, "entry_date": day, "days": 0,
                "stop": px * o["stop"] / o["entry_ref"], "target": px * o["target"] / o["entry_ref"],
                "hold_days": o["hold_days"],
            }
            self._apply_rules(pos)
            self.s["positions"][o["code"]] = pos
            events.append({"type": "BUY", "code": o["code"], "name": o["name"], "qty": qty, "price": round(px)})
        self.s["pending"] = []

        # 2) 보유 종목 청산 판정
        for code, p in list(self.s["positions"].items()):
            b = bars.get(code)
            if not b:
                continue
            p["days"] += 1
            exit_px, why = None, None
            if p["stop"] and b["low"] <= p["stop"]:
                exit_px, why = min(b["open"], p["stop"]), "손절"
            elif p["target"] and b["high"] >= p["target"]:
                exit_px, why = max(b["open"], p["target"]), "목표"
            elif p["days"] >= p["hold_days"]:
                if keep and code in keep and CFG.extend_if_candidate:
                    p["days"] = 0
                    p["extended"] = p.get("extended", 0) + 1
                    p["last"] = b["close"]
                    events.append({"type": "EXTEND", "code": code, "name": p["name"], "times": p["extended"],
                                   "ret_pct": round((b["close"] / p["entry"] - 1) * 100, 2)})
                    continue
                exit_px, why = b["close"], "시간청산"
            if exit_px is not None:
                self.s["cash"] += p["qty"] * exit_px * (1 - half)
                pnl = exit_px * (1 - half) / (p["entry"] * (1 + half)) - 1
                rec = {"code": code, "name": p["name"], "entry_date": p["entry_date"], "exit_date": day,
                       "entry": round(p["entry"]), "exit": round(exit_px), "qty": p["qty"],
                       "ret_pct": round(pnl * 100, 2), "reason": why}
                self.s["closed"].append(rec)
                events.append({"type": "SELL", **rec})
                del self.s["positions"][code]
            else:
                p["last"] = b["close"]

        self.s["curve"].append({"date": day, "equity": round(self.equity(bars))})
        return events

    # ── 사용자 규칙 (대시보드 버튼 → 이슈 명령 → run_manual.py) ──
    def rules(self) -> dict:
        return self.s.setdefault("rules", {"target_pct": None, "stop_pct": None})

    def _apply_rules(self, pos: dict) -> None:
        r = self.rules()
        pos.setdefault("atr_target", pos["target"])
        pos.setdefault("atr_stop", pos["stop"])
        if r.get("target_pct") is not None and "target_pct" not in pos:
            pos["target"], pos["target_src"] = pos["entry"] * (1 + r["target_pct"] / 100), f"전체 {r['target_pct']:+g}%"
        if r.get("stop_pct") is not None and "stop_pct" not in pos:
            pos["stop"], pos["stop_src"] = pos["entry"] * (1 - abs(r["stop_pct"]) / 100), f"전체 -{abs(r['stop_pct']):g}%"

    def adopt_exit_mode(self) -> bool:
        """exit_mode=time 으로 바뀐 첫 실행에서 한 번: 전체 목표·손절 규칙과 보유 종목의 목표·손절을 '없음'으로.
        (개별 종목에 수동으로 거는 목표·손절·즉시 청산은 계속 쓸 수 있다)"""
        if CFG.exit_mode != "time" or self.s.get("exit_mode") == "time":
            return False
        self.rules().update({"target_pct": None, "stop_pct": None})
        for p in self.s["positions"].values():
            for k in ("target", "stop"):
                p[k] = 0
                p["atr_" + k] = 0
                p.pop(k + "_src", None)
                p.pop(k + "_pct", None)
        for o in self.s["pending"]:
            o["stop"] = o["target"] = 0
        self.s["exit_mode"] = "time"
        self.s["exit_mode_since"] = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d %H:%M")
        return True

    def set_level(self, code: str, kind: str, pct: float | None) -> None:
        """kind: target|stop, pct=None 이면 ATR 기본값으로 되돌림(기록된 원래 값)."""
        p = self.s["positions"][code]
        p.setdefault("atr_" + kind, p[kind])
        if pct is None:
            p[kind] = p["atr_" + kind]
            p.pop(kind + "_src", None)
        elif kind == "target":
            p["target"], p["target_src"] = p["entry"] * (1 + pct / 100), f"수동 {pct:+g}%"
        else:
            p["stop"], p["stop_src"] = p["entry"] * (1 - abs(pct) / 100), f"수동 -{abs(pct):g}%"

    def close_now(self, code: str, price: float, when: str, cost: float, reason: str | None = None) -> dict:
        half = cost / 2
        p = self.s["positions"].pop(code)
        self.s["cash"] += p["qty"] * price * (1 - half)
        pnl = price * (1 - half) / (p["entry"] * (1 + half)) - 1
        rec = {"code": code, "name": p["name"], "entry_date": p["entry_date"], "exit_date": when,
               "entry": round(p["entry"]), "exit": round(price), "qty": p["qty"], "ret_pct": round(pnl * 100, 2),
               "reason": reason or ("수동 익절" if pnl > 0 else "수동 손절")}
        self.s["closed"].append(rec)
        return rec

    def equity(self, bars: dict | None = None) -> float:
        val = self.s["cash"]
        for code, p in self.s["positions"].items():
            px = (bars or {}).get(code, {}).get("close") or p.get("last") or p["entry"]
            val += p["qty"] * px
        return val

    def day_return(self) -> float:
        c = self.s["curve"]
        return c[-1]["equity"] / c[-2]["equity"] - 1 if len(c) >= 2 else 0.0

    def queue(self, picks: list[dict]) -> int:
        """내일 시가 주문 등록. 이미 보유 중이거나 자리가 없으면 건너뜀."""
        if self.day_return() <= -CFG.daily_loss_limit:
            return 0
        slots = CFG.max_positions - len(self.s["positions"])
        n = 0
        for p in picks:
            if n >= slots:
                break
            if p["code"] in self.s["positions"] or p["qty"] <= 0:
                continue
            o = {k: p[k] for k in ("code", "name", "qty", "entry_ref", "stop", "target", "hold_days")}
            o["queued_at"] = pd.Timestamp.now(tz="Asia/Seoul").strftime("%Y-%m-%d %H:%M")
            self.s["pending"].append(o)
            n += 1
        return n

    def summary(self) -> dict:
        closed = self.s["closed"]
        wins = [c for c in closed if c["ret_pct"] > 0]
        eq = self.s["curve"][-1]["equity"] if self.s["curve"] else self.s["start_equity"]
        return {
            "equity": round(eq), "start_equity": self.s["start_equity"],
            "total_ret_pct": round((eq / self.s["start_equity"] - 1) * 100, 2),
            "trades": len(closed), "win_rate": round(len(wins) / len(closed) * 100, 1) if closed else None,
            "avg_ret_pct": round(sum(c["ret_pct"] for c in closed) / len(closed), 2) if closed else None,
            "positions": self.s["positions"], "pending": self.s["pending"], "rules": self.rules(),
            "exit_mode": self.s.get("exit_mode", "atr"), "exit_mode_since": self.s.get("exit_mode_since"),
            "recent": closed[-15:][::-1], "curve": self.s["curve"][-250:],
            "bench": self.bench(),
        }

    def mark_index(self, kospi: dict, kosdaq: dict) -> None:
        """곡선의 각 날짜에 코스피·코스닥 종가를 남긴다 (지수 기준선용). kospi/kosdaq: 'YYYY-MM-DD' → 종가"""
        for c in self.s["curve"]:
            if c.get("kospi") is None and c["date"] in kospi:
                c["kospi"] = kospi[c["date"]]
            if c.get("kosdaq") is None and c["date"] in kosdaq:
                c["kosdaq"] = kosdaq[c["date"]]

    def bench(self) -> dict | None:
        """같은 시작 자산으로 시작일 종가에 지수를 샀다면 (코스피만 = KODEX 200 근사, 코스피·코스닥 반반).
        지수는 첫날부터 전액 투자·비용 없음 가정 — 이 시스템에 불리한 쪽으로 엄격한 비교."""
        cv = [c for c in self.s["curve"] if c.get("kospi") and c.get("kosdaq")]
        if not cv:
            return None
        k0, q0, e0 = cv[0]["kospi"], cv[0]["kosdaq"], self.s["start_equity"]
        pts = [{"date": c["date"], "equity": c["equity"], "kospi": round(e0 * c["kospi"] / k0),
                "mix": round(e0 * (0.5 * c["kospi"] / k0 + 0.5 * c["kosdaq"] / q0))} for c in cv]
        last = pts[-1]
        return {"from": cv[0]["date"], "points": pts[-250:],
                "kospi_ret_pct": round((last["kospi"] / e0 - 1) * 100, 2),
                "mix_ret_pct": round((last["mix"] / e0 - 1) * 100, 2),
                "vs_kospi_pct": round((last["equity"] - last["kospi"]) / e0 * 100, 2),
                "vs_mix_pct": round((last["equity"] - last["mix"]) / e0 * 100, 2)}
