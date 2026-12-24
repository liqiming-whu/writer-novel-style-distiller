#!/usr/bin/env python3
"""Find reading leads and expand a scene across adjacent units in the same source."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from measure_style import read_unit


def paragraphs(workdir: Path) -> list[dict]:
    rows = []
    for line in (workdir / "chapters.jsonl").read_text(encoding="utf-8").splitlines():
        meta = json.loads(line)
        text = read_unit(workdir, meta)
        for n, para in enumerate(filter(None, map(str.strip, text.splitlines())), 1):
            rows.append({"source_id": meta["source_id"], "unit": meta["unit_index"],
                         "title": meta["title"], "paragraph": n, "text": para,
                         "hash": hashlib.sha256(para.encode("utf-8")).hexdigest()[:12]})
    return rows


def trace(rows: list[dict], terms: list[str], at: set[tuple[int, int]],
          before: int, after: int, show_text: bool) -> list[dict]:
    positions = {(row["unit"], row["paragraph"]) for row in rows}
    if at - positions:
        raise ValueError(f"unknown UNIT:PARAGRAPH: {sorted(at - positions)}")
    anchors = set()
    selected = set()
    for i, row in enumerate(rows):
        if (row["unit"], row["paragraph"]) in at or any(t in row["text"] for t in terms):
            anchors.add(i)
            for j in range(max(0, i - before), min(len(rows), i + after + 1)):
                if rows[j]["source_id"] == row["source_id"]:
                    selected.add(j)
    return [dict({k: v for k, v in rows[i].items() if show_text or k != "text"},
                 match=i in anchors) for i in sorted(selected)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workdir", type=Path, required=True)
    ap.add_argument("--find", action="append", default=[], help="literal text, repeat for alternatives")
    ap.add_argument("--at", action="append", default=[], metavar="UNIT:PARAGRAPH")
    ap.add_argument("--before", type=int, default=0)
    ap.add_argument("--after", type=int, default=0)
    ap.add_argument("--show-text", action="store_true", help="print private reading excerpts locally")
    args = ap.parse_args()
    if not (args.find or args.at) or not all(t.strip() for t in args.find):
        ap.error("supply --find TEXT or --at UNIT:PARAGRAPH")
    if min(args.before, args.after) < 0:
        ap.error("context must be nonnegative")
    try:
        positions = {tuple(map(int, s.split(":"))) for s in args.at}
        hits = trace(paragraphs(args.workdir), args.find, positions,
                     args.before, args.after, args.show_text)
    except (OSError, ValueError, KeyError) as exc:
        ap.error(str(exc))
    for row in hits:
        print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
