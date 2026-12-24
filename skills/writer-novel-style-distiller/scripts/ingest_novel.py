#!/usr/bin/env python3
"""Read, clean and segment user-provided novels for style distillation.

Standard-library only. Supports txt/md/html/docx/epub. The output work directory
is private analysis material and must not be packaged into a generated style skill.
"""
from __future__ import annotations

import argparse
import codecs
import hashlib
import html
import json
import re
import sys
import zipfile
from bisect import bisect_right
from collections import Counter, defaultdict
from statistics import median
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
import xml.etree.ElementTree as ET

HAN_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
CHAPTER_RE = re.compile(
    r"^\s*(?:"
    r"第[〇零一二两三四五六七八九十百千万\d]+(?:卷|章|节|回)(?:[：:、.．\-—\s].{0,45})?"
    r"|卷[〇零一二两三四五六七八九十百千万\d]+(?:[：:、.．\-—\s].{0,45})?"
    r"|Chapter\s+\d+(?:\s*[:.\-—]\s*.{0,45})?"
    r"|(?:题辞|题记|自序|序言|前言|序章|楔子|尾声|终章|大结局|结局|后日谈|作者后记|后记)(?:[：:、.．\-—\s].{0,45})?"
    r"|(?:番外|外传)(?:[〇零一二两三四五六七八九十百千万\d]+)?(?:[：:、.．\-—\s].{0,45})?"
    r"|\d{1,4}[.、．]\s*[^。！？!?]{1,35}"
    r")\s*$",
    re.IGNORECASE,
)
GLOBAL_NOISE = re.compile(
    r"(?:本书来自|txt小说下载|手机用户请访问|最新网址|请记住本站|加入书签|"
    r"求收藏|求推荐票|版权归原作者|仅供学习交流|www\.|https?://)", re.IGNORECASE
)
EDGE_META = re.compile(
    r"^(?:书名|作者|内容简介|作品简介|作者简介|责任编辑|出版|ISBN|版权|"
    r"目录|推荐语|媒体推荐|免责声明|下载说明|制作信息)\s*[：:]?", re.IGNORECASE
)


class TextExtractor(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "section", "article", "blockquote"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in {"script", "style", "nav"}:
            self.skip_depth += 1
        elif not self.skip_depth and tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"script", "style", "nav"} and self.skip_depth:
            self.skip_depth -= 1
        elif not self.skip_depth and tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self.parts.append(data)

    def text(self) -> str:
        return "".join(self.parts)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def effective_chars(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


def decode_bytes(data: bytes) -> tuple[str, str]:
    errors: list[str] = []
    if data.startswith(codecs.BOM_UTF8):
        encodings = ("utf-8-sig",)
    elif data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encodings = ("utf-16",)
    else:
        encodings = ("utf-8", "gb18030", "utf-16")
    for enc in encodings:
        try:
            text = data.decode(enc)
            if text.count("�") > max(2, len(text) // 5000):
                errors.append(f"{enc}: too many replacement characters")
                continue
            return text, enc
        except UnicodeError as exc:
            errors.append(f"{enc}: {exc.__class__.__name__}")
    raise UnicodeError("decode failed; " + "; ".join(errors))


def html_to_text(raw: str) -> str:
    parser = TextExtractor()
    parser.feed(raw)
    return html.unescape(parser.text())


def read_docx(path: Path) -> str:
    with zipfile.ZipFile(path) as zf:
        raw = zf.read("word/document.xml")
    root = ET.fromstring(raw)
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragraphs: list[str] = []
    for p in root.iter(ns + "p"):
        chunks: list[str] = []
        for node in p.iter():
            if node.tag == ns + "t" and node.text:
                chunks.append(node.text)
            elif node.tag in {ns + "tab", ns + "br"}:
                chunks.append("\t" if node.tag == ns + "tab" else "\n")
        paragraphs.append("".join(chunks))
    return "\n".join(paragraphs)


def epub_spine_files(zf: zipfile.ZipFile) -> list[str]:
    try:
        container = ET.fromstring(zf.read("META-INF/container.xml"))
        rootfile = next(node for node in container.iter() if node.tag.endswith("rootfile"))
        opf_path = rootfile.attrib["full-path"]
        opf = ET.fromstring(zf.read(opf_path))
        base = Path(opf_path).parent
        manifest: dict[str, str] = {}
        for node in opf.iter():
            if node.tag.endswith("item") and node.attrib.get("id") and node.attrib.get("href"):
                manifest[node.attrib["id"]] = str((base / node.attrib["href"]).as_posix())
        ordered: list[str] = []
        for node in opf.iter():
            if node.tag.endswith("itemref") and node.attrib.get("idref") in manifest:
                ordered.append(manifest[node.attrib["idref"]])
        return ordered
    except Exception:
        return sorted(name for name in zf.namelist() if name.lower().endswith((".xhtml", ".html", ".htm")))


def read_epub(path: Path) -> str:
    pages: list[str] = []
    with zipfile.ZipFile(path) as zf:
        for name in epub_spine_files(zf):
            try:
                raw = zf.read(name)
            except KeyError:
                continue
            text, _ = decode_bytes(raw)
            pages.append(html_to_text(text))
    return "\n\n".join(pages)


def read_source(path: Path) -> tuple[str, str, bytes]:
    data = path.read_bytes()
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return read_docx(path), "docx-xml", data
    if suffix == ".epub":
        return read_epub(path), "epub-spine", data
    text, encoding = decode_bytes(data)
    if suffix in {".html", ".htm", ".xhtml"}:
        text = html_to_text(text)
    return text, encoding, data


def normalize_lines(text: str) -> tuple[str, list[str]]:
    warnings: list[str] = []
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]

    counts = Counter(line for line in lines if 2 <= len(line) <= 60)
    repeated_noise = {line for line, count in counts.items() if count >= 4 and GLOBAL_NOISE.search(line)}
    if repeated_noise:
        warnings.append(f"removed {len(repeated_noise)} repeated watermark/ad lines")

    out: list[str] = []
    total = len(lines)
    for i, line in enumerate(lines):
        if line in repeated_noise:
            continue
        if GLOBAL_NOISE.search(line) and len(line) <= 100:
            continue
        edge = i < min(160, total // 5 + 20) or i >= max(0, total - 100)
        if edge and EDGE_META.search(line) and len(line) <= 100 and not CHAPTER_RE.match(line):
            continue
        if line.startswith("```") or line == "---":
            continue
        line = re.sub(r"^#{1,6}\s*", "", line)
        out.append(line)

    cleaned = "\n".join(out)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned, warnings


def chapter_title(line: str) -> str | None:
    candidate = line.strip().strip("*＿_")
    if 1 <= len(candidate) <= 60 and CHAPTER_RE.match(candidate):
        return candidate
    return None


NUMBERED = re.compile(r"^第([〇零一二两三四五六七八九十百千万\d]+)(章|节|回)(.*)$")
SHORT_TITLE = re.compile(r"[\w·《》【】（）() ]{1,30}")


def chapter_number(title: str) -> tuple[str, int] | None:
    """Normalize header numbers only, never the prose."""
    m = NUMBERED.match(title)
    if not m:
        return None
    value = m[1].translate(str.maketrans("〇零一二两三四五六七八九", "001223456789"))
    total = part = 0
    digits = ""
    for char in value:
        if char.isdecimal():
            digits += char
        elif char == "万":
            total += (part + int(digits or 0) or 1) * 10000
            part, digits = 0, ""
        else:
            part += int(digits or 1) * {"十": 10, "百": 100, "千": 1000}[char]
            digits = ""
    return m[2], total + part + int(digits or 0)


def structural_role(title: str) -> str:
    # Classification is a reading hint, never confirmation of a book's status.
    numbered = NUMBERED.match(title)
    label = numbered[3].lstrip("：:、.．-— ") if numbered else title
    compact = re.sub(r"\s+", "", label)
    if re.match(r"^(?:题辞|题记|自序|序言|前言)", compact):
        return "paratext_candidate"
    if re.match(r"^(?:序章|楔子)", compact):
        return "prologue"
    if compact == "终" or re.match(r"^(?:终章|大结局|结局)", compact):
        return "finale"
    if re.match(r"^尾声", compact):
        return "epilogue"
    if re.match(r"^(?:番外|外传|后日谈)", compact) or compact.endswith(("番外", "外传")):
        return "extra"
    if re.match(r"^(?:作者后记|后记)", compact):
        return "author_afterword"
    return "chapter"


def chapter_markers(lines: list[str], warnings: list[str]) -> list[tuple[int, int, str]]:
    """(header line, body start, title). Coalesce equivalent stacked headers only."""
    markers: list[tuple[int, int, str]] = []
    for i, line in enumerate(lines):
        title = chapter_title(line)
        if not title:
            continue
        if markers:
            start, body, prior = markers[-1]
            gap = [s for s in lines[body:i] if s.strip()] if i - body <= 4 else None
            number = chapter_number(prior)
            if number and gap is not None:
                if number == chapter_number(title) and (not gap or
                        (len(gap) == 1 and SHORT_TITLE.fullmatch(gap[0]))):
                    # Retain title text, even when the duplicate has its own subtitle.
                    extra = NUMBERED.match(title)[3].strip()
                    markers[-1] = (start, i + 1, " ".join(filter(None, [prior, *gap, extra])))
                    warnings.append(f"merged repeated chapter header: {prior} / {title}")
                    continue
                if not gap and not NUMBERED.match(prior)[3] and structural_role(title) in {
                    "extra", "finale", "epilogue", "author_afterword"
                }:
                    markers[-1] = (start, i + 1, prior + " " + title)
                    continue
        markers.append((i, i + 1, title))
    return markers


def split_units(text: str, window: int = 6000, overlap: int = 300) -> tuple[list[dict], str, list[str]]:
    if not 0 <= overlap < window:
        raise ValueError("require 0 <= overlap < window")
    lines = text.splitlines()
    warnings: list[str] = []
    units: list[dict] = []
    markers = chapter_markers(lines, warnings)
    if len(markers) >= 2:
        prefix = "\n".join(lines[:markers[0][0]]).strip()
        if prefix:
            units.append({"title": "前置文本", "text": prefix, "kind": "preface_or_prologue"})
            warnings.append("preserved pre-chapter text; authorship and literary function require review")
        for n, (_, first, title) in enumerate(markers):
            end = markers[n + 1][0] if n + 1 < len(markers) else len(lines)
            subtitle_candidate = None
            numbered = NUMBERED.match(title)
            if numbered and not numbered[3]:
                # Preserve ambiguous standalone lines as prose. Only promote explicit role labels.
                candidate = next((i for i in range(first, end) if lines[i].strip()), None)
                if candidate is not None and SHORT_TITLE.fullmatch(lines[candidate]):
                    subtitle = lines[candidate]
                    if structural_role(subtitle) in {"extra", "finale", "epilogue", "author_afterword"}:
                        title += " " + subtitle
                        first = candidate + 1
                    elif candidate + 1 < end:
                        subtitle_candidate = subtitle
            body = "\n".join(lines[first:end]).strip()
            if effective_chars(body) < 80:
                warnings.append(f"very short chapter candidate: {title}")
            unit = {"title": title, "text": body, "kind": structural_role(title)}
            if subtitle_candidate:
                unit["subtitle_candidate"] = subtitle_candidate
            units.append(unit)
        return units, "chapter", warnings

    compact = text.strip()
    if not compact:
        return [], "window", ["empty corpus after cleaning"]
    warnings.append("fewer than two reliable chapter markers; switched to analysis windows")
    end = 0
    while end < len(compact):
        start = end
        context_start = max(0, start - overlap)
        end = min(len(compact), context_start + window)
        units.append({"title": f"分析窗口 {len(units) + 1}", "kind": "window",
                      "context": compact[context_start:start], "text": compact[start:end]})
    return units, "window", warnings


def review_repetitions(text: str, identity: str, remove: set[str], keep: set[str]) -> tuple[str, list[dict]]:
    """Find consecutive exact blocks. Apply only explicitly selected, source-bound IDs."""
    lines = text.splitlines(keepends=True)
    indices = [i for i, line in enumerate(lines) if line.strip()]
    paras = [lines[i].strip() for i in indices]
    positions: dict[str, list[int]] = defaultdict(list)
    for i, para in enumerate(paras):
        positions[para].append(i)
    reports = []
    i = 0
    while i < len(paras):
        starts = positions[paras[i]]
        # Two full copies must fit in the remaining paragraph range.
        last = bisect_right(starts, (len(paras) + i) // 2)
        for k in range(bisect_right(starts, i), last):
            j = starts[k]
            width = j - i
            if (width > 1 and paras[i + 1] != paras[j + 1]) or paras[i:j] != paras[j:j + width]:
                continue
            block = paras[i:j]
            stop = j + width
            while paras[stop:stop + width] == block:
                stop += width
            copies = (stop - i) // width
            content = "\n".join(block)
            excess = effective_chars(content) * (copies - 1)
            # Suppress incidental repeated dialogue and scene separators.
            if excess < 120 and width < 3 and copies < 3:
                continue
            digest = sha256_bytes(content.encode("utf-8"))
            key = sha256_bytes(f"{identity}:{i}:{copies}:{digest}".encode())[:16]
            decision = "removed" if key in remove else "kept" if key in keep else "pending"
            reports.append({"id": key, "first_paragraph": i + 1, "block_paragraphs": width,
                            "copies": copies, "redundant_characters": excess, "block_sha256": digest,
                            "decision": decision})
            if decision == "removed":
                for line in range(indices[j], indices[stop - 1] + 1):
                    lines[line] = ""
            i = stop
            break
        else:
            i += 1
    return "".join(lines), reports


def terminal_candidates(units: list[dict], complete: bool) -> dict[str, list[int]]:
    """Zero-based positions. Never promote the last supplied chapter to a confirmed ending."""
    def positions(kind: str) -> list[int]:
        return [i for i, u in enumerate(units) if u.get("kind") == kind]

    finales = positions("finale")
    narrative = [i for i, u in enumerate(units) if u.get("kind", "chapter") in
                 {"chapter", "prologue", "window", "finale"}]
    following = [i for i in narrative if finales and i > finales[-1]]
    main = [i for i in narrative if not finales or i <= finales[-1]]
    return {"main_ending": finales or (main[-1:] if complete else []),
            "terminal_arc": main[-2:] if complete else [],
            "epilogue": positions("epilogue"), "extra": positions("extra"),
            "author_afterword": positions("author_afterword"), "after_finale": following}


def build_sample_plan(
    units: list[dict], limit: int = 16, completion_status: str = "unknown"
) -> list[dict]:
    complete = completion_status == "complete"
    special = terminal_candidates(units, complete)
    choices: dict[int, set[str]] = {}
    required: set[int] = set()

    def add(index: int, reason: str) -> None:
        choices.setdefault(index, set()).add(reason)

    # Named candidate units receive attention even if the ending is still unconfirmed.
    for role, indices in special.items():
        for i in indices:
            if complete or role != "after_finale" or i == indices[-1]:
                add(i, f"review candidate: {role}")
            if complete:
                required.add(i)

    if len(units) <= limit:
        for i in range(len(units)):
            add(i, "short corpus: close-read all units")
    else:
        following = set(special["after_finale"])
        pool = [i for i, u in enumerate(units)
                if u.get("kind", "chapter") in {"chapter", "prologue", "finale", "window"}
                and i not in following and not u.get("pending_repeats")
                and effective_chars(u["text"])]
        if pool:
            add(pool[0], "opening")
            add(pool[-1], "ending")
            if len(pool) > 1:
                add(pool[1], "opening")
                add(pool[-2], "ending")
            for fraction, reason in [
                (0.5, "midpoint"), (0.25, "first quarter"), (0.75, "third quarter"),
            ]:
                add(pool[round((len(pool) - 1) * fraction)], reason)
            lengths = {i: effective_chars(units[i]["text"]) for i in pool}
            eligible = [i for i in pool if lengths[i] >= 500] or pool
            add(max(pool, key=lengths.get), "longest unit")
            add(min(eligible, key=lengths.get), "short unit")
            punctuation = {}
            dialogue = {}
            for i in eligible:
                body = units[i]["text"]
                punctuation[i] = sum(body.count(p) for p in ("！", "？", "……")) / lengths[i]
                spans = re.findall(r"[“「『](.*?)[”」』]", body, re.S)
                dialogue[i] = sum(effective_chars(t) for t in spans) / lengths[i]
            add(max(eligible, key=punctuation.get), "punctuation-density outlier")
            add(max(eligible, key=dialogue.get), "dialogue-heavy unit")
            add(min(eligible, key=dialogue.get), "low dialogue ratio")
            mid = median(dialogue.values())
            ordinary = [i for i in eligible if i not in choices] or eligible
            add(min(ordinary, key=lambda i: abs(dialogue[i] - mid)),
                "near median dialogue ratio: look for ordinary passages")
            for fraction, reason in [(0.2, "early section"), (0.8, "late section"),
                                     (0.4, "pre-midpoint"), (0.6, "post-midpoint")]:
                add(pool[round((len(pool) - 1) * fraction)], reason)

    # Reserve the ordinary budget for regular samples, including the middle and end.
    optional = [i for i in choices if i not in required]
    return [{"unit_index": i + 1, "reason": "; ".join(sorted(choices[i]))}
            for i in sorted(required.union(optional[:limit]))]


def paragraph_index(text: str, source_id: str, unit_index: int) -> list[dict]:
    rows: list[dict] = []
    paras = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    for i, para in enumerate(paras, 1):
        rows.append({
            "source_id": source_id,
            "unit_index": unit_index,
            "paragraph_index": i,
            "paragraph_hash": hashlib.sha256(para.encode("utf-8")).hexdigest()[:12],
            "characters": effective_chars(para),
        })
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description="Prepare novel corpus for style distillation")
    ap.add_argument("inputs", nargs="+", type=Path)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--window", type=int, default=6000)
    ap.add_argument("--overlap", type=int, default=300)
    ap.add_argument("--sample-limit", type=int, default=16)
    ap.add_argument(
        "--completion-status", choices=("unknown", "ongoing", "complete"), default="unknown",
        help="Set complete only from an explicit user statement or reliable source metadata.",
    )
    ap.add_argument(
        "--completion-basis", default=None,
        help="Examples: user_explicit, publisher_metadata, table_of_contents.",
    )
    ap.add_argument("--remove-repeat", action="append", default=[], metavar="ID",
                    help="Remove redundant copies of a reviewed block in the analysis copy only.")
    ap.add_argument("--keep-repeat", action="append", default=[], metavar="ID",
                    help="Confirm a flagged block as intentional.")
    args = ap.parse_args()
    if not 0 <= args.overlap < args.window or args.sample_limit < 1:
        ap.error("require 0 <= overlap < window and sample-limit >= 1")
    remove, keep = set(args.remove_repeat), set(args.keep_repeat)
    if remove & keep:
        ap.error("a repeat cannot be both removed and kept")
    repetition_log: list[dict] = []
    if args.completion_status == "complete" and not args.completion_basis:
        print("ERROR: --completion-status complete requires --completion-basis", file=sys.stderr)
        return 2

    out = args.output.resolve()
    unit_dir = out / "units"
    if (out / "source-manifest.json").exists() or unit_dir.exists():
        ap.error("existing analysis found: choose a new output directory to preserve prior results")

    manifest_files: list[dict] = []
    all_units: list[dict] = []
    all_warnings: list[str] = []
    paragraph_rows: list[dict] = []

    for source_no, path in enumerate(args.inputs, 1):
        path = path.expanduser().resolve()
        if not path.exists() or not path.is_file():
            print(f"ERROR: source not found: {path}", file=sys.stderr)
            return 2
        try:
            raw_text, encoding, raw_bytes = read_source(path)
        except Exception as exc:
            print(f"ERROR: failed to read {path}: {exc}", file=sys.stderr)
            return 2
        cleaned, clean_warnings = normalize_lines(raw_text)
        units, unit_type, split_warnings = split_units(cleaned, args.window, args.overlap)
        source_id = f"S{source_no:02d}"
        fingerprint = sha256_bytes(raw_bytes)
        review_units = units if unit_type == "chapter" else [{"title": "未分章正文", "text": cleaned}]
        for number, unit in enumerate(review_units, 1):
            identity = f"{source_id}:{fingerprint}:{number}"
            unit["text"], reports = review_repetitions(unit["text"], identity, remove, keep)
            for report in reports:
                report.update(source_id=source_id, title=unit["title"])
                repetition_log.append(report)
                if report["decision"] == "pending":
                    unit["pending_repeats"] = True
                    clean_warnings.append(
                        f"review repeat {report['id']} in {unit['title']}: "
                        f"{report['copies']} copies of {report['block_paragraphs']} paragraphs, "
                        f"{report['redundant_characters']} redundant characters (retained)"
                    )
        if unit_type == "window":
            units, _, split_warnings = split_units(review_units[0]["text"], args.window, args.overlap)
            if review_units[0].get("pending_repeats"):
                for unit in units:
                    unit["pending_repeats"] = True
        if raw_text.count("�"):
            clean_warnings.append(f"review {raw_text.count('�')} Unicode replacement characters")
        manifest_files.append({
            "source_id": source_id,
            "file_name": path.name,
            "path": str(path),
            "format": path.suffix.lower().lstrip(".") or "text",
            "encoding": encoding,
            "sha256": fingerprint,
            "raw_characters": effective_chars(raw_text),
            "clean_characters": effective_chars(cleaned),
            "retained_body_characters": sum(effective_chars(u["text"]) for u in units),
            "unit_type": unit_type,
            "unit_count": len(units),
            "warnings": clean_warnings + split_warnings,
        })
        all_warnings.extend(f"{source_id}: {w}" for w in clean_warnings + split_warnings)
        for number, unit in enumerate(units, 1):
            global_index = len(all_units) + 1
            unit_text = unit["text"]
            row = {
                "unit_index": global_index,
                "source_id": source_id,
                "source_unit_index": number,
                "pending_repeats": unit.get("pending_repeats", False),
                "context": unit.get("context", ""),
                "context_prefix_length": len(unit.get("context", "")),
                "title": unit["title"],
                "kind": unit["kind"],
                "characters": effective_chars(unit_text),
                "sha256": hashlib.sha256(unit_text.encode("utf-8")).hexdigest(),
                "file": f"units/unit-{global_index:04d}.txt",
                "text": unit_text,
            }
            if "subtitle_candidate" in unit:
                row["subtitle_candidate"] = unit["subtitle_candidate"]
            all_units.append(row)
            paragraph_rows.extend(paragraph_index(unit_text, source_id, global_index))

    unmatched = (remove | keep) - {r["id"] for r in repetition_log}
    if unmatched:
        ap.error(f"unrecognized repeat IDs for these sources: {sorted(unmatched)}")
    if not any(u["characters"] for u in all_units):
        print("ERROR: no valid text units after cleaning", file=sys.stderr)
        return 3

    unit_dir.mkdir(parents=True, exist_ok=True)
    corpus_parts: list[str] = []
    chapter_lines: list[str] = []
    for unit in all_units:
        header = f"===== UNIT {unit['unit_index']:04d} | {unit['source_id']} | {unit['title']} ====="
        corpus_parts.extend([header, unit["text"], ""])
        (out / unit["file"]).write_text(header + "\n" + unit["context"] + unit["text"] + "\n", encoding="utf-8")
        public_row = {k: v for k, v in unit.items() if k not in {"text", "context"}}
        chapter_lines.append(json.dumps(public_row, ensure_ascii=False))

    (out / "corpus.normalized.txt").write_text("\n".join(corpus_parts), encoding="utf-8")
    (out / "chapters.jsonl").write_text("\n".join(chapter_lines) + "\n", encoding="utf-8")
    (out / "paragraph-index.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in paragraph_rows) + "\n", encoding="utf-8"
    )

    sample_plan = build_sample_plan(all_units, args.sample_limit, args.completion_status)
    (out / "sample-plan.json").write_text(json.dumps(sample_plan, ensure_ascii=False, indent=2), encoding="utf-8")

    unit_kinds = Counter(u["kind"] for u in all_units)

    def unit_locators(kinds: set[str]) -> list[dict]:
        return [
            {"unit_index": u["unit_index"], "title": u["title"], "kind": u["kind"]}
            for u in all_units if u.get("kind") in kinds
        ]

    roles = terminal_candidates(all_units, args.completion_status == "complete")
    candidates = {
        role: [{k: all_units[i][k] for k in ("unit_index", "title", "kind", "subtitle_candidate")
                if k in all_units[i]} for i in indices]
        for role, indices in roles.items()
    }

    manifest = {
        "schema_version": "1.3",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_files": manifest_files,
        "corpus": {
            "provided_file_read_to_eof": True,
            "retained_body_fully_measured": False,
            "full_text_covered": False,
            "pending_repeat_review": any(r["decision"] == "pending" for r in repetition_log),
            "effective_characters": sum(u["characters"] for u in all_units),
            "unit_count": len(all_units),
            "unit_kinds": dict(unit_kinds),
            "chapter_detection_confident": unit_kinds.get("chapter", 0) >= 2,
            "early_mid_late_compared": False,
        },
        "sampling": {
            "planned_units": sample_plan,
            "close_read_units": [],
            "selection_reasons": sorted({r["reason"] for r in sample_plan}),
        },
        "completion": {
            "status": args.completion_status,
            "basis": args.completion_basis,
            "user_explicitly_declared": args.completion_basis == "user_explicit",
            "candidates": candidates,
            "main_ending_present": None,
            "epilogue_present": None,
            "extras_present": None,
            "author_afterword_present": None,
            "terminal_arc_units": [],
            "main_ending_units": [],
            "epilogue_units": [],
            "extra_units": [],
            "author_afterword_units": [],
            "coverage": {
                "main_ending_analyzed": False,
                "epilogue_analyzed": False,
                "extras_checked": False,
                "extras_analyzed": False,
            },
        },
        "paratext_candidates": unit_locators({"paratext_candidate", "preface_or_prologue", "author_afterword"}),
        "literary_paratext_units": [],
        "author_context_units": [],
        "repeat_reviews": repetition_log,
        "excluded_materials": [],
        "corpus_populations": {},
        "classification_status": "pending_review",
        "limitations": all_warnings,
        "raw_text_packaged": False,
        "independent_blind_review": False,
    }
    (out / "source-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "status": "ok",
        "output": str(out),
        "sources": len(manifest_files),
        "units": len(all_units),
        "effective_characters": manifest["corpus"]["effective_characters"],
        "completion_status": args.completion_status,
        "completion_basis": args.completion_basis,
        "candidate_units_only": True,
        "main_ending_candidates": [i + 1 for i in roles["main_ending"]],
        "after_finale_candidates": [i + 1 for i in roles["after_finale"]],
        "terminal_arc_units": [i + 1 for i in roles["terminal_arc"]],
        "epilogue_units": [i + 1 for i in roles["epilogue"]],
        "extra_units": [i + 1 for i in roles["extra"]],
        "author_afterword_units": [i + 1 for i in roles["author_afterword"]],
        "sample_units": [r["unit_index"] for r in sample_plan],
        "warnings": all_warnings,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
