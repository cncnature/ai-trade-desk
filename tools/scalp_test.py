"""단타 기법 21변형 × 4매도 검증표 (desk/scalp.py 의 사전 등록 기준) → reports/scalp_rules.md"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from desk import scalp  # noqa: E402
from desk.data import NaverSource, flow_store, load_stock  # noqa: E402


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
    ev = scalp.evaluate(frames, src.ohlcv("KOSPI", 1500))
    out = {"period": ev["period"], "confirm_from": ev["confirm_from"],
           "gate": f"통과: 코스피 대비 초과 탐색 t ≥ {scalp.T_GATE} · 탐색/확인 초과 플러스 · 순수익 전체/확인 플러스",
           "rules": [{"label": scalp.vlabel(v), "stats": ev["stats"][v], "pass": {hz: scalp.passes(ev["stats"][v].get(hz)) for hz in scalp.HS}}
                     for v in scalp.all_variants()]}
    md = scalp.report(out)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "scalp_rules.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
