"""Check writing/audit separation without judging literary quality or uniformity."""
from __future__ import annotations
import json
import re
from pathlib import Path

PROSE_DIMENSIONS = ["语言控制", "对白塑造", "画面氛围", "情绪感染", "信息组织", "关系亲密感", "收笔与留白", "综合文笔"]
HUMOR_DIMENSIONS = ["机制多样性", "人物绑定度", "节奏与时机", "声音区分度", "严肃场景兼容", "克制与反漫画化", "情绪转化能力", "综合幽默完成度"]
HUMOR_SECTIONS = ["审计结论", "主要幽默机制", "节奏与场景分布", "角色分工与声音差异", "与情绪和关系的协同", "读者位置与伦理边界", "量化评分", "可迁移方法与失效风险"]
AUDIT_HEADINGS = ["## 文笔审计与量化评分", "## 幽默感审计"]
SCORE_TABLE_RE = re.compile(r"\|[^\n]*\b\d+(?:\.\d+)?\s*/\s*10\s*\|")


PRIVATE_PATH_RE = re.compile(
    r"(?<![a-z0-9])[a-z]:[\\/]|\\\\[^\\/\s]+\\[^\\/\s]+|file:///"
    r"|/(?:storage/emulated|sdcard|data/user|home|Users|root)/|BaiduNetdisk"
    r"|\.git-credentials|ghp_[A-Za-z0-9_]+", re.I,
)


def check_public_sources(manifest: dict, label: str, errors: list[str]) -> None:
    if not isinstance(manifest.get("source_files", []), list):
        errors.append(f"{label}: source_files must be an array")
        return
    for source in manifest.get("source_files", []):
        if not isinstance(source, dict):
            errors.append(f"{label}: invalid source file entry")
        elif source.get("path") not in (None, ""):
            errors.append(f"{label}: public source manifest must not expose local path")
    # Also check JSON-decoded strings, including escaped path separators.
    if PRIVATE_PATH_RE.search(str(manifest)):
        errors.append(f"{label}: private path or credential-like text")


def check_examples(style: str, errors: list[str]) -> None:
    """Only require a demonstration in a writing section, never judge its style."""
    clean = re.sub(r"<!--.*?-->", "", style, flags=re.S)
    clean = re.sub(r"^(\x60{3,}|~{3,})[^\n]*\n.*?^\1\s*$", "", clean, flags=re.M | re.S)
    for chapter in re.split(r"(?m)^## +", clean)[1:]:
        name = chapter.partition("\n")[0].strip()
        if name in {"一句话核心文风", "使用方式", "适配边界", "参考资料", "写后读一遍"}:
            continue
        parts = re.split(r"(?m)^### +", chapter)
        for feature in parts[1:] or parts:
            heading = feature.partition("\n")[0].strip()
            if not re.search(r"(?m)^ {0,3}>[ \t]*[^\s>]", feature):
                errors.append(f"style-profile.md: missing example in {heading!r}")


def section(text: str, heading: str) -> str:
    return text.split(heading, 1)[1].split("\n## ", 1)[0]


def has_audit_heading(text: str) -> bool:
    return any(heading in text.splitlines() for heading in AUDIT_HEADINGS)


def check_scores(body: str, dimensions: list[str], label: str, errors: list[str]) -> None:
    normalized = body.replace("**", "")
    for dimension in dimensions:
        match = re.search(rf"^\|\s*{re.escape(dimension)}\s*\|\s*(\d+(?:\.\d+)?)\s*/\s*10\s*\|", normalized, re.M)
        if not match or not 0 <= float(match.group(1)) <= 10:
            errors.append(f"{label}: invalid or missing audit score for '{dimension}'")


def validate_style_and_audit(root: Path, errors: list[str], warnings: list[str]) -> None:
    style_path = root / "style-profile.md"
    audit_path = root / "audit-report.md"
    if not style_path.is_file():
        errors.append("style-profile.md: missing writing document")
        return
    style = style_path.read_text(encoding="utf-8")
    presentation = {}
    try:
        manifest = json.loads((root / "source-manifest.json").read_text(encoding="utf-8"))
        if isinstance(manifest, dict):
            presentation = manifest.get("presentation", {})
    except (ValueError, OSError):
        pass  # The caller reports malformed/missing manifests separately.
    if not isinstance(presentation, dict):
        errors.append("source-manifest.json: presentation must be an object")
        presentation = {}
    if "audit_requested" in presentation and not isinstance(presentation["audit_requested"], bool):
        errors.append("source-manifest.json: presentation.audit_requested must be boolean")
    declared_split = presentation.get("layout") == "writing-audit-separated"
    inline = has_audit_heading(style)
    for heading in ["## 一句话核心文风", "## 稳定文风核心"]:
        if heading not in style.splitlines():
            errors.append(f"{style_path.name}: missing {heading}")
    if declared_split or not inline:
        check_examples(style, errors)
        for heading in ["## 场景可变层", "## 叙事视角与距离", "## 叙述者人格"]:
            if heading not in style.splitlines():
                errors.append(f"{style_path.name}: missing {heading}")
        if not any(h in style.splitlines() for h in ["## 对白系统", "## 对白与角色声音"]):
            errors.append(f"{style_path.name}: missing dialogue section")
    if declared_split or audit_path.is_file() or not inline:
        for path in [style_path, root / "application-card.md"]:
            if not path.is_file():
                continue  # Required files are checked by the caller.
            text = path.read_text(encoding="utf-8")
            if has_audit_heading(text) or SCORE_TABLE_RE.search(text.replace("**", "")):
                errors.append(f"{path.name}: writing and scoring must be separated")
    if presentation.get("audit_requested") is True and not audit_path.is_file():
        errors.append("audit-report.md: requested audit file is missing")
    if audit_path.is_file():
        audit = audit_path.read_text(encoding="utf-8")
        label = audit_path.name
        # A qualitative source audit need not invent numerical scores.
        if not audit.strip():
            errors.append(f"{label}: empty audit document")
    elif inline and not declared_split:
        # Historical embedded profiles remain readable, without forced rewriting.
        audit, label = style, "style-profile.md (legacy embedded audit)"
    else:
        return  # A writing-only profile is complete without a score.
    if "## 文笔审计与量化评分" in audit.splitlines():
        check_scores(section(audit, "## 文笔审计与量化评分"), PROSE_DIMENSIONS, label, errors)
    if "## 幽默感审计" in audit.splitlines():
        humor = section(audit, "## 幽默感审计")
        for heading in HUMOR_SECTIONS:
            if heading not in humor:
                errors.append(f"{label}: humor audit missing '{heading}'")
        check_scores(humor, HUMOR_DIMENSIONS, label, errors)
