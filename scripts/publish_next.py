#!/usr/bin/env python3
"""queue/에 미리 만들어 둔 문제 중 가장 앞의 하루치를 problems/로 옮깁니다.

- 워크플로는 한국시간 9~22시에 매시간 돌고, 이 스크립트가 날짜마다 랜덤으로 정해진
  시각이 됐을 때 하루에 한 번만 올립니다. 그 시각이 이번 시간 안이면 그 분까지 기다립니다.
- 문서 제목과 커밋 메시지는 '연습문제 날짜' 하나로 고정입니다.

queue 파일 형식
  0001.json     {"course": "C언어", "problems": [{"title", "difficulty", "topic", "type",
                 "question", "code", "lang", "answer", "answer_code", "answer_lang", "explanation"}, ...]}
  0001_과목.md  (예전 형식, 그대로 옮김)

  python scripts/publish_next.py            # 시각이 됐을 때만 올림
  python scripts/publish_next.py --now      # 시각과 상관없이 바로 올림 (수동 실행용)
  python scripts/publish_next.py --dry-run  # 오늘 올릴 시각과 파일만 출력
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
QUEUE = ROOT / "queue"
PROBLEMS = ROOT / "problems"
MARKER = PROBLEMS / ".last_published"
TZ = ZoneInfo("Asia/Seoul")
EARLIEST_HOUR, LATEST_HOUR = 9, 22

COMMIT_MESSAGE = "연습문제 {date}"


def day_rng(day: dt.date) -> random.Random:
    return random.Random(f"daily-study-problems-{day.isoformat()}")


def target_time(day: dt.date) -> dt.datetime:
    r = day_rng(day)
    return dt.datetime(day.year, day.month, day.day,
                       r.randint(EARLIEST_HOUR, LATEST_HOUR), r.randint(0, 59), tzinfo=TZ)


def queued() -> list[Path]:
    return sorted(f for f in QUEUE.iterdir()
                  if f.suffix in (".json", ".md") and not f.name.startswith((".", "_")))


# ------------------------------------------------------------------ 렌더링

def code_block(p: dict) -> str:
    if not p.get("code"):
        return ""
    return f"\n```{p.get('lang', 'c')}\n{p['code'].rstrip()}\n```\n"


def answer_text(p: dict) -> str:
    out = f"**정답:** {p['answer']}"
    if p.get("answer_code"):
        out += f"\n\n```{p.get('answer_lang', p.get('lang', 'c'))}\n{p['answer_code'].rstrip()}\n```"
    if p.get("explanation"):
        out += f"\n\n**해설:** {p['explanation']}"
    return out


def render(day: dt.date, items: list[dict]) -> str:
    blocks = [f"# 연습문제 {day.isoformat()}\n"]
    for i, p in enumerate(items, 1):
        blocks.append(f"## {i}. {p.get('title') or p.get('topic') or '문제'}\n\n{p['question']}\n{code_block(p)}")
    answers = [f"### {i}\n\n{answer_text(p)}\n" for i, p in enumerate(items, 1)]
    return ("\n".join(blocks) + "\n---\n\n## 정답\n\n" + "\n".join(answers)).rstrip() + "\n"


# ------------------------------------------------------------------ 저장

def target_path(course: str, day: dt.date) -> Path:
    base = PROBLEMS / course / f"{day:%Y-%m}" / f"{day.isoformat()}.md"
    p, i = base, 2
    while p.exists():
        p = base.with_name(f"{day.isoformat()}-{i}.md")
        i += 1
    return p


def write_index(remaining: int) -> None:
    lines = [""]
    for d in sorted(p for p in PROBLEMS.iterdir() if p.is_dir()):
        files = sorted(d.rglob("*.md"), key=lambda f: f.name, reverse=True)
        if files:
            lines += [f"## {d.name} ({len(files)}회)", ""]
            lines += [f"- [{f.stem}]({f.relative_to(PROBLEMS).as_posix()})" for f in files]
            lines.append("")
    (PROBLEMS / "README.md").write_text("\n".join(lines), encoding="utf-8")


def set_output(key: str, value: str) -> None:
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"{key}={value}\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", action="store_true", help="시각과 상관없이 바로 올림")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--today", help="테스트용 날짜 YYYY-MM-DD")
    args = ap.parse_args()

    now = dt.datetime.now(TZ)
    today = dt.date.fromisoformat(args.today) if args.today else now.date()
    when = target_time(today)
    last = MARKER.read_text().strip() if MARKER.exists() else ""
    items = queued()
    print(f"오늘 예정 시각: {when:%H:%M}  지금: {now:%H:%M}  마지막 업로드: {last or '-'}  남은 큐: {len(items)}")

    if last == today.isoformat():
        print("오늘은 이미 올렸어요.")
        return 0
    if not items:
        print("queue/가 비었어요.")
        return 0
    if not args.now:
        if now < when.replace(minute=0):
            print("아직 시각이 안 됐어요.")
            return 0
        wait = (when - dt.datetime.now(TZ)).total_seconds()
        if wait > 0:
            print(f"{wait / 60:.0f}분 기다렸다가 올려요.")
            if args.dry_run:
                return 0
            time.sleep(wait)
    if args.dry_run:
        print(f"올릴 파일: {items[0].name}")
        return 0

    src = items[0]
    if src.suffix == ".json":
        data = json.loads(src.read_text(encoding="utf-8"))
        course = data["course"]
        text = render(today, data["problems"])
    else:
        course = src.stem.split("_", 1)[1] if "_" in src.stem else "기타"
        body = src.read_text(encoding="utf-8").strip()
        if body.startswith("# "):
            body = body.split("\n", 1)[1].strip() if "\n" in body else ""
        text = f"# 연습문제 {today.isoformat()}\n\n{body}\n"

    dst = target_path(course, today)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8")
    src.unlink()
    MARKER.write_text(today.isoformat() + "\n")
    write_index(len(items) - 1)
    msg = COMMIT_MESSAGE.format(date=today.isoformat())
    set_output("message", msg)
    print(f"{src.name} -> {dst.relative_to(ROOT)}  커밋 메시지: {msg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
