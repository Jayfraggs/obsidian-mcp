"""Surgical YAML frontmatter property editing and Obsidian tag management.

Write strategy: surgical text edits inside the raw ``--- ... ---`` frontmatter
block rather than ``frontmatter.dumps()`` / PyYAML round-tripping. PyYAML strips
comments, re-sorts keys alphabetically, drops quotes, and rewrites literal block
scalars (``|``). Surgical edits keep untouched lines byte-for-byte identical,
falling back to a full YAML rewrite only when ``merge=False`` (reported via
``"reformatted": True``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import yaml

from obsidian_mcp.errors import VaultOperationError
from obsidian_mcp.vault.links import _split_protected_segments

_FM_OPEN_RE = re.compile(r"\A---[ \t]*\r?\n")
_FM_CLOSE_RE = re.compile(r"^---[ \t]*(?:\r?\n|\Z)", re.MULTILINE)
_TOP_KEY_RE = re.compile(r"^([A-Za-z0-9_.\-]+)[ \t]*:")
_TAG_CHARS_RE = re.compile(r"^[A-Za-z0-9_/\-]+$")
_INLINE_TAG_RE = re.compile(r"(?<![\w&#/])#([A-Za-z0-9_/\-]+)")
_VALID_TAG_NON_DIGIT_RE = re.compile(r"[^0-9/\-]")


@dataclass(frozen=True)
class FrontmatterParts:
    """Split representation of a note into raw frontmatter block and body."""

    has_frontmatter: bool
    fm_body: str
    body: str
    eol: str


def normalize_tag(tag: str) -> str:
    """Strip whitespace and a single leading ``#`` from *tag*."""
    return tag.strip().lstrip("#").strip()


def is_valid_tag(tag: str) -> bool:
    """Return True if *tag* conforms to Obsidian tag rules.

    Purely numeric tags (e.g. ``123``, ``2026``) are invalid.
    """
    cleaned = normalize_tag(tag)
    if not cleaned or cleaned.startswith("/") or cleaned.endswith("/") or "//" in cleaned:
        return False
    if not _TAG_CHARS_RE.match(cleaned):
        return False
    return bool(_VALID_TAG_NON_DIGIT_RE.search(cleaned))


def validate_tag(tag: str) -> str:
    """Validate and return normalized *tag*, or raise ``VaultOperationError``."""
    cleaned = normalize_tag(tag)
    if not is_valid_tag(cleaned):
        raise VaultOperationError(
            f"Invalid Obsidian tag {tag!r}. Tags must contain letters/underscore "
            "(purely numeric tags are invalid) and only use letters, digits, '_', '-', '/'."
        )
    return cleaned


def split_frontmatter(content: str) -> FrontmatterParts:
    """Split *content* into raw frontmatter text (without fences) and body."""
    open_match = _FM_OPEN_RE.match(content)
    if not open_match:
        eol = "\r\n" if "\r\n" in content else "\n"
        return FrontmatterParts(has_frontmatter=False, fm_body="", body=content, eol=eol)

    eol = "\r\n" if open_match.group(0).endswith("\r\n") else "\n"
    rest = content[open_match.end() :]
    close_match = _FM_CLOSE_RE.search(rest)
    if not close_match:
        return FrontmatterParts(has_frontmatter=False, fm_body="", body=content, eol=eol)

    fm_body = rest[: close_match.start()]
    body = rest[close_match.end() :]
    return FrontmatterParts(has_frontmatter=True, fm_body=fm_body, body=body, eol=eol)


def parse_frontmatter_dict(content: str) -> tuple[FrontmatterParts, dict[str, Any]]:
    """Parse frontmatter YAML into a dict, raising ``VaultOperationError`` on invalid YAML."""
    parts = split_frontmatter(content)
    if not parts.has_frontmatter or not parts.fm_body.strip():
        return parts, {}
    try:
        loaded = yaml.safe_load(parts.fm_body)
    except yaml.YAMLError as exc:
        raise VaultOperationError(
            "Note has invalid YAML frontmatter; file was left untouched.",
            internal_detail=str(exc),
        ) from exc
    if loaded is None:
        return parts, {}
    if not isinstance(loaded, dict):
        raise VaultOperationError(
            "Note frontmatter must be a YAML mapping; file was left untouched."
        )
    return parts, loaded


def _format_yaml_entry(key: str, value: Any, eol: str) -> str:
    """Render a single top-level ``key: value`` YAML entry."""
    dumped = yaml.safe_dump(
        {key: value},
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )
    if eol != "\n":
        dumped = dumped.replace("\n", eol)
    return dumped


def _find_key_blocks(fm_lines: list[str]) -> list[tuple[str | None, int, int]]:
    """Partition *fm_lines* into ``(key_or_None, start_idx, end_idx)`` slices.

    Comments and blank lines between keys are kept as ``key=None`` blocks so
    untouched comments survive edits verbatim.
    """
    blocks: list[tuple[str | None, int, int]] = []
    i = 0
    n = len(fm_lines)
    while i < n:
        line = fm_lines[i]
        m = _TOP_KEY_RE.match(line)
        if m:
            key = m.group(1)
            j = i + 1
            while j < n:
                nxt = fm_lines[j]
                if not nxt.strip():
                    # Include blank line only if followed by indented continuation
                    if j + 1 < n and fm_lines[j + 1][:1] in (" ", "\t"):
                        j += 1
                        continue
                    break
                if nxt[0] in (" ", "\t"):
                    j += 1
                    continue
                if nxt.startswith("-") and line.rstrip().endswith(":"):
                    j += 1
                    continue
                break
            blocks.append((key, i, j))
            i = j
        else:
            blocks.append((None, i, i + 1))
            i += 1
    return blocks


def _join_frontmatter(fm_body: str, body: str, eol: str) -> str:
    if fm_body and not fm_body.endswith(("\n", "\r\n")):
        fm_body += eol
    return f"---{eol}{fm_body}---{eol}{body}"


def set_properties_in_text(
    content: str,
    properties: dict[str, Any],
    *,
    merge: bool = True,
) -> tuple[str, dict[str, Any], bool]:
    """Set frontmatter properties surgically.

    Returns ``(new_content, resulting_properties, reformatted)``.
    """
    parts, current = parse_frontmatter_dict(content)
    eol = parts.eol

    if not merge:
        new_fm = (
            yaml.safe_dump(properties, allow_unicode=True, sort_keys=False, default_flow_style=False)
            if properties
            else ""
        )
        if eol != "\n":
            new_fm = new_fm.replace("\n", eol)
        reformatted = parts.has_frontmatter and ("#" in parts.fm_body)
        if not properties:
            return parts.body, {}, reformatted
        return _join_frontmatter(new_fm, parts.body, eol), dict(properties), reformatted

    updated = dict(current)
    updated.update(properties)

    if not parts.has_frontmatter:
        new_fm = "".join(_format_yaml_entry(k, v, eol) for k, v in properties.items())
        sep = eol if parts.body and not parts.body.startswith(("\n", "\r\n")) else ""
        return _join_frontmatter(new_fm, sep + parts.body, eol), updated, False

    fm_lines = parts.fm_body.splitlines(keepends=True)
    if fm_lines and not fm_lines[-1].endswith(("\n", "\r\n")):
        fm_lines[-1] += eol

    blocks = _find_key_blocks(fm_lines)
    replaced_keys: set[str] = set()
    out_lines: list[str] = []
    for key, start, end in blocks:
        if key is not None and key in properties:
            out_lines.append(_format_yaml_entry(key, properties[key], eol))
            replaced_keys.add(key)
        else:
            out_lines.extend(fm_lines[start:end])

    for key, value in properties.items():
        if key not in replaced_keys:
            out_lines.append(_format_yaml_entry(key, value, eol))

    return _join_frontmatter("".join(out_lines), parts.body, eol), updated, False


def delete_properties_in_text(
    content: str,
    keys: list[str],
) -> tuple[str, list[str], dict[str, Any]]:
    """Delete top-level frontmatter keys surgically.

    Returns ``(new_content, removed_keys, remaining_properties)``.
    """
    parts, current = parse_frontmatter_dict(content)
    if not parts.has_frontmatter:
        return content, [], {}

    target_set = set(keys)
    removed = [k for k in keys if k in current]
    if not removed:
        return content, [], dict(current)

    fm_lines = parts.fm_body.splitlines(keepends=True)
    blocks = _find_key_blocks(fm_lines)
    out_lines: list[str] = []
    for key, start, end in blocks:
        if key is not None and key in target_set:
            continue
        out_lines.extend(fm_lines[start:end])

    remaining = {k: v for k, v in current.items() if k not in target_set}
    new_fm = "".join(out_lines)
    return _join_frontmatter(new_fm, parts.body, parts.eol), removed, remaining


def coerce_tags_list(value: Any) -> list[str]:
    """Coerce frontmatter ``tags`` (list or comma/space-separated string) into normalized tags."""
    if value is None:
        return []
    raw_items: list[str]
    if isinstance(value, str):
        raw_items = [p for p in re.split(r"[,\s]+", value.strip()) if p]
    elif isinstance(value, list):
        raw_items = [str(item) for item in value]
    else:
        raw_items = [str(value)]
    return [normalize_tag(t) for t in raw_items if normalize_tag(t)]


def extract_inline_tags(body: str) -> list[str]:
    """Extract valid Obsidian inline ``#tag`` tokens outside code and comments."""
    tags: list[str] = []
    for is_protected, segment in _split_protected_segments(body):
        if is_protected:
            continue
        for match in _INLINE_TAG_RE.finditer(segment):
            tag = match.group(1).rstrip("/")
            if is_valid_tag(tag):
                tags.append(tag)
    return tags


def extract_all_tags(content: str) -> tuple[list[str], list[str]]:
    """Return ``(frontmatter_tags, inline_tags)`` from note *content*."""
    parts, meta = parse_frontmatter_dict(content)
    fm_tags = coerce_tags_list(meta.get("tags"))
    inline_tags = extract_inline_tags(parts.body)
    return fm_tags, inline_tags


def tag_matches(candidate: str, target: str, *, include_nested: bool = True) -> bool:
    """Case-insensitive tag match supporting optional nested children (``a/b``)."""
    cand_l = normalize_tag(candidate).lower()
    tgt_l = normalize_tag(target).lower()
    if cand_l == tgt_l:
        return True
    return include_nested and cand_l.startswith(f"{tgt_l}/")


def _rename_one_tag(tag: str, old_lower: str, new_tag: str) -> tuple[str, bool]:
    cleaned = normalize_tag(tag)
    cleaned_l = cleaned.lower()
    if cleaned_l == old_lower:
        return new_tag, cleaned != new_tag
    if cleaned_l.startswith(f"{old_lower}/"):
        suffix = cleaned[len(old_lower) :]
        return f"{new_tag}{suffix}", True
    return tag, False


def rename_tag_in_text(
    content: str,
    old_tag: str,
    new_tag: str,
) -> tuple[str, int, int]:
    """Rename *old_tag* (and nested children) to *new_tag* in frontmatter and inline text.

    Returns ``(new_content, frontmatter_replacements, inline_replacements)``.
    """
    old_norm = validate_tag(old_tag)
    new_norm = validate_tag(new_tag)
    old_lower = old_norm.lower()

    parts, meta = parse_frontmatter_dict(content)
    fm_count = 0
    inline_count = 0

    new_content = content
    if parts.has_frontmatter and "tags" in meta:
        existing_tags = coerce_tags_list(meta.get("tags"))
        renamed_tags: list[str] = []
        for t in existing_tags:
            nxt, changed = _rename_one_tag(t, old_lower, new_norm)
            if changed:
                fm_count += 1
            renamed_tags.append(nxt)
        if fm_count > 0:
            new_content, _, _ = set_properties_in_text(
                new_content,
                {"tags": renamed_tags},
                merge=True,
            )
            parts = split_frontmatter(new_content)

    # Rewrite inline tags outside code blocks / inline code / comments
    def _sub_inline(match: re.Match[str]) -> str:
        nonlocal inline_count
        raw_tag = match.group(1)
        if not is_valid_tag(raw_tag):
            return match.group(0)
        nxt, changed = _rename_one_tag(raw_tag, old_lower, new_norm)
        if changed:
            inline_count += 1
            return f"#{nxt}"
        return match.group(0)

    body_parts: list[str] = []
    for is_protected, segment in _split_protected_segments(parts.body):
        if is_protected:
            body_parts.append(segment)
        else:
            body_parts.append(_INLINE_TAG_RE.sub(_sub_inline, segment))
    new_body = "".join(body_parts)

    if inline_count > 0:
        if parts.has_frontmatter:
            new_content = _join_frontmatter(parts.fm_body, new_body, parts.eol)
        else:
            new_content = new_body

    return new_content, fm_count, inline_count
