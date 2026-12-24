#!/usr/bin/env python3
"""Validate built-in reusable style profiles before packaging or publishing."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from profile_sections import PRIVATE_PATH_RE, check_public_sources, validate_style_and_audit

REQUIRED = {
    "README.md",
    "style-profile.md",
    "application-card.md",
    "protagonist-charm.md",
    "ending-design.md",
    "evidence-ledger.md",
    "source-manifest.json",
}
FORBIDDEN_NAMES = {
    "corpus.normalized.txt",
    "chapters.jsonl",
    "paragraph-index.jsonl",
    "metrics.json",
    "sample-plan.json",
}
PLACEHOLDER_RE = re.compile(r"\{\{[^{}]+\}\}|\b(?:TODO|TBD|待填写|待补充)\b", re.I)
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    profiles = root / "profiles"
    errors: list[str] = []
    warnings: list[str] = []

    catalog = profiles / "CATALOG.md"
    if not catalog.is_file():
        errors.append("missing profiles/CATALOG.md")
        dirs: list[Path] = []
    else:
        dirs = sorted(p for p in profiles.iterdir() if p.is_dir())
        text = catalog.read_text(encoding="utf-8")
        rows = re.findall(r"(?m)^\| *(\d{3}) *\|[^\n]*?\]\((\d{3}-[a-z0-9-]+)/README\.md\)", text)
        if len({num for num, _ in rows}) != len(rows) or any(not name.startswith(num + "-") for num, name in rows):
            errors.append("profiles/CATALOG.md: duplicate or mismatched profile number")
        registered = {name for _, name in rows}
        actual = {p.name for p in dirs}
        for name in sorted(registered ^ actual):
            errors.append(f"profiles/{name}: catalog and profile directories disagree")
        for path in profiles.iterdir():
            if path.is_symlink() or (path.is_file() and path != catalog):
                errors.append(f"unexpected profile entry: {path.name}")
        for link in LINK_RE.findall(text):
            if not (profiles / link.split("#", 1)[0]).is_file():
                errors.append(f"profiles/CATALOG.md: broken link {link}")

    if not dirs:
        errors.append("no numbered built-in profile found")

    for profile in dirs:
        rel_profile = profile.relative_to(root)
        missing = sorted(REQUIRED - {p.name for p in profile.iterdir() if p.is_file()})
        if missing:
            errors.append(f"{rel_profile}: missing {missing}")
            continue

        for path in sorted(profile.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root)
            if path.name in FORBIDDEN_NAMES or any(part in {"work", "units", "sources"} for part in rel.parts):
                errors.append(f"{rel}: private/raw artifact is forbidden")
            if path.suffix.lower() not in {".md", ".json"}:
                errors.append(f"{rel}: unexpected file type")
                continue
            text = path.read_text(encoding="utf-8")
            if PLACEHOLDER_RE.search(text):
                errors.append(f"{rel}: unfilled placeholder")
            if PRIVATE_PATH_RE.search(text):
                errors.append(f"{rel}: private path or credential-like text")
            if path.suffix.lower() == ".md":
                for target in LINK_RE.findall(text):
                    if "://" in target or target.startswith("#"):
                        continue
                    linked = (path.parent / target.split("#", 1)[0]).resolve()
                    if not linked.exists():
                        errors.append(f"{rel}: broken link {target}")

        validate_style_and_audit(profile, errors, warnings)

        manifest_path = profile / "source-manifest.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{manifest_path.relative_to(root)}: invalid JSON: {exc}")
            continue
        if manifest.get("profile_slug", profile.name) != profile.name:
            errors.append(f"{rel_profile}: profile_slug must match the directory")
        if manifest.get("raw_text_packaged") is not False:
            errors.append(f"{rel_profile}: raw_text_packaged must be false")
        check_public_sources(manifest, str(rel_profile), errors)
        completion = manifest.get("completion", {})
        if completion.get("status") == "complete":
            coverage = completion.get("coverage", {})
            if not coverage.get("main_ending_analyzed"):
                errors.append(f"{rel_profile}: complete profile lacks main ending analysis")
            if completion.get("extras_present") and not coverage.get("extras_analyzed"):
                errors.append(f"{rel_profile}: supplied extras were not analyzed")

    payload = {
        "status": "pass" if not errors else "fail",
        "profiles": [p.name for p in dirs],
        "errors": errors,
        "warnings": warnings,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
