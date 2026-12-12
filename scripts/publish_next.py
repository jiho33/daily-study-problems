#!/usr/bin/env python3
"""queue/에 미리 만들어 둔 문제 중 가장 앞의 하루치를 problems/로 옮깁니다.

queue/ 파일 이름은 0001_이산수학.md 처럼 '순번_과목.md' 형식이에요.
순번이 가장 작은 파일 하나를 problems/<과목>/<YYYY-MM>/<오늘날짜>.md 로 옮기고
problems/README.md 목록을 다시 만듭니다. 큐가 비었으면 아무것도 하지 않아요.

  python scripts/publish_next.py            # 실제 실행
  python scripts/publish_next.py --dry-run  # 무엇을 옮길지만 출력
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "queue"
PROBLEMS = ROOT / "problems"
TZ = ZoneInfo("Asia/Seoul")


def queued() -> list[Path]:
    return sorted(f for f in QUEUE.glob("*.md") if not f.name.startswith((".", "_")))


def course_of(f: Path) -> str:
    stem = f.stem
    return stem.split("_", 1)[1] if "_" in stem else "기타"


def target(course: str, today: dt.date) -> Path:
    base = PROBLEMS / course / f"{today:%Y-%m}" / f"{today.isoformat()}.md"
    i = 2
    p = base
    while p.exists():
        p = base.with_name(f"{today.isoformat()}-{i}.md")
        i += 1
    return p


def write_index(remaining: int) -> None:
    lines = ["# 연습문제 모음", "",
             "수업자료로 만든 연습문제가 매일 하나씩 올라와요. AI가 만든 문제라 정답이 틀릴 수 있어요.", "",
             f"남은 예약 문제: {remaining}일치", ""]
    for d in sorted(p for p in PROBLEMS.iterdir() if p.is_dir()):
        files = sorted(d.rglob("*.md"), key=lambda f: f.name, reverse=True)
        if files:
            lines += [f"## {d.name} ({len(files)}회)", ""]
            lines += [f"- [{f.stem}]({f.relative_to(PROBLEMS).as_posix()})" for f in files]
            lines.append("")
    (PROBLEMS / "README.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    items = queued()
    if not items:
        print("queue/가 비었어요. 새 문제를 채워 넣을 때까지 커밋하지 않아요.")
        return 0

    today = dt.datetime.now(TZ).date()
    src = items[0]
    course = course_of(src)
    dst = target(course, today)
    print(f"{src.relative_to(ROOT)} → {dst.relative_to(ROOT)}  (남은 {len(items) - 1}일치)")
    if args.dry_run:
        return 0

    body = src.read_text(encoding="utf-8").strip()
    header = f"# {course} 연습문제 · {today.isoformat()}\n\n"
    if body.startswith("# "):  # 큐 파일에 제목이 있으면 날짜 제목으로 바꿈
        body = body.split("\n", 1)[1].lstrip() if "\n" in body else ""
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(header + body + "\n", encoding="utf-8")
    src.unlink()
    write_index(len(items) - 1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
