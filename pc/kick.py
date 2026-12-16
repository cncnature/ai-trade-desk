"""서버 PC → GitHub 실행 신호. GitHub 예약 실행은 몇 시간씩 밀릴 수 있어, 정해진 시각에 이 파일을 바꿔 푸시하면
해당 워크플로가 바로 시작된다 (예약은 예비로 남겨 둠).

    python pc\\kick.py close        # 종가 수집 (16:05)
    python pc\\kick.py eval         # 저녁 평가 (20:15)
    python pc\\kick.py dividends    # 배당 공시 수집 (06:30)
    python pc\\kick.py scalp        # 단타 가이더 시간별 갱신 (07:00~20:00 매시)
"""
from __future__ import annotations

import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
NAMES = {"close", "eval", "dividends", "scalp"}
TRIES = 5          # 같은 시각에 다른 작업(v9·수급 내보내기 등)과 겹치면 푸시가 거절되거나 index.lock에 걸릴 수 있음
WAIT = (3, 6, 10, 15)  # 재시도 전 대기(초)


def run(*a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True, encoding="utf-8")


def git(*a: str) -> None:
    """실패하면 잠시 쉬고 다시 시도, 끝내 실패하면 종료."""
    for i in range(TRIES):
        r = run(*a)
        if r.returncode == 0:
            return
        err = r.stderr.strip()
        if a[:1] == ("pull",):
            run("rebase", "--abort")  # 중간에 멈춘 리베이스가 남지 않게
        if i < TRIES - 1:
            w = WAIT[min(i, len(WAIT) - 1)]
            print(f"[git {' '.join(a)}] 실패 ({i + 1}/{TRIES}) — {w}초 뒤 재시도: {err.splitlines()[-1] if err else ''}")
            time.sleep(w)
    sys.exit(f"[git {' '.join(a)}] {TRIES}회 실패:\n{err}")


def push() -> None:
    """푸시가 거절되면(다른 작업이 먼저 올림) 최신을 받아 다시 쌓고 재푸시."""
    for i in range(TRIES):
        r = run("push", "-q", "origin", "main")
        if r.returncode == 0:
            return
        err = r.stderr.strip()
        if i < TRIES - 1:
            w = WAIT[min(i, len(WAIT) - 1)]
            print(f"[git push] 실패 ({i + 1}/{TRIES}) — {w}초 뒤 최신 받아 재시도: {err.splitlines()[-1] if err else ''}")
            time.sleep(w)
            git("pull", "--rebase", "-q", "origin", "main")
    sys.exit(f"[git push] {TRIES}회 실패 (커밋은 로컬에 남아 다음 실행 때 함께 올라감):\n{err}")


def main() -> int:
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    if name not in NAMES:
        sys.exit(f"사용법: python pc\\kick.py {{{'|'.join(sorted(NAMES))}}}")
    now = datetime.now()
    if now.weekday() >= 5:
        print("주말 — 신호 보내지 않음")
        return 0
    git("pull", "--rebase", "-q", "origin", "main")
    p = REPO / "kick" / name
    p.parent.mkdir(exist_ok=True)
    p.write_text(now.strftime("%Y-%m-%d %H:%M:%S") + "\n", encoding="utf-8")
    git("add", str(p.relative_to(REPO)))
    git("commit", "-q", "-m", f"kick: {name} {now:%Y-%m-%d %H:%M}")
    push()
    print(f"신호 보냄: {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
