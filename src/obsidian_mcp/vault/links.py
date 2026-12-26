"""Pure Obsidian link-rewriting engine for link-aware rename and move.

Supports:
- Wikilinks: ``[[Note]]``, ``[[Note|alias]]``, ``[[Note\\|alias]]``,
  ``[[Note#Heading]]``, ``[[Note#^block]]``, ``[[Note#Heading|alias]]``,
  ``[[folder/Note]]``, ``[[folder/Note.md]]``, and ``![[Note]]`` embeds.
- Markdown links: ``[text](Note.md)``, ``[text](folder/Note.md)``,
  ``[text](folder/My%20Note.md#Heading)``, ``[text](<folder/My Note.md>)``,
  relative ``../`` paths, and ``![alt](Note.md)`` embeds.
- Wikilinks inside YAML frontmatter strings (e.g. ``related: "[[Note]]"``).

Skips:
- Fenced code blocks (`` ``` `` / ``~~~``).
- Inline code spans (`` `...` ``).
- Obsidian comments (``%%...%%``).

Matching is case-insensitive, matching Obsidian's link-resolution behaviour.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from urllib.parse import quote, unquote

_WIKILINK_RE = re.compile(r"\[\[([^\]\r\n]+)\]\]")
_MDLINK_RE = re.compile(r"\[([^\[\]\r\n]*)\]\((<[^>\r\n]+>|[^)\r\n]+)\)")
_FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:")
_MD_EXT_RE = re.compile(r"\.md$", re.IGNORECASE)


@dataclass(frozen=True)
class LinkRewriteResult:
    """Result of rewriting incoming links in a single note's content."""

    content: str
    count: int
    ambiguous_count: int


def _strip_md(path: str) -> str:
    return _MD_EXT_RE.sub("", path)


def _norm_vault_path(path: str) -> str:
    normalized = posixpath.normpath(path.replace("\\", "/")).lstrip("/")
    return "" if normalized == "." else normalized


def _extract_markdown_link_stems(content: str) -> set[str]:
    """Return lowercased stems of internal ``.md`` Markdown link targets in *content*."""
    stems: set[str] = set()
    for is_code, segment in _split_protected_segments(content):
        if is_code:
            continue
        for match in _MDLINK_RE.finditer(segment):
            raw_dest = match.group(2)
            dest = raw_dest[1:-1] if raw_dest.startswith("<") and raw_dest.endswith(">") else raw_dest
            dest = dest.strip()
            # Drop optional Markdown title after whitespace (when not angle-bracketed).
            if not raw_dest.startswith("<"):
                ws = re.search(r"\s+[\"'(]", dest)
                if ws:
                    dest = dest[: ws.start()]
            if not dest or dest.startswith("#") or _SCHEME_RE.match(dest):
                continue
            path_part = unquote(dest.split("#", 1)[0].split("?", 1)[0]).replace("\\", "/")
            if not path_part.lower().endswith(".md"):
                continue
            stem = posixpath.basename(_strip_md(path_part)).strip().lower()
            if stem:
                stems.add(stem)
    return stems


def _split_protected_segments(text: str) -> list[tuple[bool, str]]:
    """Split *text* into ``(is_protected, segment)`` chunks.

    Protected chunks are fenced code blocks, inline code spans, and
    ``%%...%%`` Obsidian comments. Line endings are preserved verbatim.
    """
    segments: list[tuple[bool, str]] = []
    pos = 0
    n = len(text)

    while pos < n:
        # 1. Check fenced code block at start of line
        at_line_start = pos == 0 or text[pos - 1] == "\n"
        if at_line_start:
            fence_m = _FENCE_OPEN_RE.match(text[pos:])
            if fence_m:
                fence = fence_m.group(1)
                fence_char = fence[0]
                fence_len = len(fence)
                # Advance past opening line
                nl = text.find("\n", pos)
                scan = n if nl == -1 else nl + 1
                end = n
                close_re = re.compile(rf"^ {{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*\r?$", re.MULTILINE)
                while scan < n:
                    next_nl = text.find("\n", scan)
                    line_end = n if next_nl == -1 else next_nl + 1
                    line = text[scan : (n if next_nl == -1 else next_nl)]
                    if close_re.match(line):
                        end = line_end
                        break
                    scan = line_end
                segments.append((True, text[pos:end]))
                pos = end
                continue

        # 2. Check Obsidian comment %%...%%
        if text.startswith("%%", pos):
            close = text.find("%%", pos + 2)
            end = n if close == -1 else close + 2
            segments.append((True, text[pos:end]))
            pos = end
            continue

        # 3. Check inline code span (`...`)
        if text[pos] == "`":
            tick_end = pos
            while tick_end < n and text[tick_end] == "`":
                tick_end += 1
            ticks = text[pos:tick_end]
            # Limit inline code search to current paragraph (no blank line crossing)
            para_end = text.find("\n\n", tick_end)
            limit = n if para_end == -1 else para_end
            close_idx = -1
            search_from = tick_end
            while search_from < limit:
                cand = text.find(ticks, search_from, limit)
                if cand == -1:
                    break
                after = cand + len(ticks)
                if after < n and text[after] == "`":
                    # Part of a longer backtick run; skip it
                    while search_from < limit and search_from < n and text[search_from] == "`":
                        search_from += 1
                    search_from = after + 1
                    continue
                close_idx = cand
                break
            if close_idx != -1:
                end = close_idx + len(ticks)
                segments.append((True, text[pos:end]))
                pos = end
                continue
            # Unmatched backtick run — emit as unprotected text
            segments.append((False, ticks))
            pos = tick_end
            continue

        # 4. Consume unprotected text until next potential delimiter
        start = pos
        while pos < n:
            ch = text[pos]
            if ch == "`" or (ch == "%" and text.startswith("%%", pos)):
                break
            if ch == "\n" and pos + 1 < n and text[pos + 1] in ("`", "~", " "):
                if _FENCE_OPEN_RE.match(text[pos + 1 :]):
                    pos += 1
                    break
            pos += 1
        if pos == start:
            pos += 1
        segments.append((False, text[start:pos]))

    return segments


def _split_wikilink_inner(inner: str) -> tuple[str, str, str, str]:
    """Split wikilink body into ``(target, subpath, alias_sep, alias)``.

    Preserves escaped table pipes (``\\|``) versus plain pipes (``|``).
    """
    alias_sep = ""
    alias = ""
    target_and_sub = inner
    idx = inner.find("|")
    if idx != -1:
        if idx > 0 and inner[idx - 1] == "\\":
            alias_sep = "\\|"
            target_and_sub = inner[: idx - 1]
            alias = inner[idx + 1 :]
        else:
            alias_sep = "|"
            target_and_sub = inner[:idx]
            alias = inner[idx + 1 :]

    hash_idx = target_and_sub.find("#")
    if hash_idx != -1:
        target = target_and_sub[:hash_idx]
        subpath = target_and_sub[hash_idx:]
    else:
        target = target_and_sub
        subpath = ""
    return target, subpath, alias_sep, alias


def rewrite_links_in_text(
    content: str,
    *,
    old_path: str,
    new_path: str,
    source_path: str = "",
    stem_ambiguous: bool = False,
) -> LinkRewriteResult:
    """Rewrite incoming Obsidian links pointing from *old_path* to *new_path*.

    - Rename (stem changed): rewrites both stem-only and path-qualified links,
      unless *stem_ambiguous* is True (in which case stem-only links are left
      untouched and counted in ``ambiguous_count``).
    - Move (stem unchanged): rewrites only path-qualified links matching
      *old_path*; stem-only links are left untouched.
    """
    old_rel = _norm_vault_path(old_path)
    new_rel = _norm_vault_path(new_path)
    old_rel_no_ext = _strip_md(old_rel)
    new_rel_no_ext = _strip_md(new_rel)
    old_stem = posixpath.basename(old_rel_no_ext)
    new_stem = posixpath.basename(new_rel_no_ext)
    old_stem_lower = old_stem.lower()
    old_rel_no_ext_lower = old_rel_no_ext.lower()
    stem_changed = old_stem_lower != new_stem.lower()
    source_dir = posixpath.dirname(_norm_vault_path(source_path)) if source_path else ""

    updated_count = 0
    ambiguous_count = 0

    def _replace_wikilink(match: re.Match[str]) -> str:
        nonlocal updated_count, ambiguous_count
        target, subpath, alias_sep, alias = _split_wikilink_inner(match.group(1))
        stripped = target.strip()
        if not stripped:
            return match.group(0)

        lead_ws = target[: len(target) - len(target.lstrip())]
        trail_ws = target[len(target.rstrip()) :]
        has_dot_md = bool(_MD_EXT_RE.search(stripped))
        has_dot_slash = stripped.startswith("./")
        norm_target = _norm_vault_path(stripped)
        norm_no_ext = _strip_md(norm_target)
        is_path_qualified = "/" in norm_no_ext

        new_target: str | None = None
        if is_path_qualified:
            if norm_no_ext.lower() == old_rel_no_ext_lower:
                new_target = new_rel if has_dot_md else new_rel_no_ext
                if has_dot_slash:
                    new_target = f"./{new_target}"
        else:
            if norm_no_ext.lower() == old_stem_lower:
                if not stem_changed:
                    # Move with same stem: leave stem-only wikilinks alone.
                    return match.group(0)
                if stem_ambiguous:
                    ambiguous_count += 1
                    return match.group(0)
                new_target = f"{new_stem}.md" if has_dot_md else new_stem
                if has_dot_slash:
                    new_target = f"./{new_target}"

        if new_target is None:
            return match.group(0)

        rebuilt = f"[[{lead_ws}{new_target}{trail_ws}{subpath}{alias_sep}{alias}]]"
        if rebuilt != match.group(0):
            updated_count += 1
        return rebuilt

    def _replace_mdlink(match: re.Match[str]) -> str:
        nonlocal updated_count, ambiguous_count
        label = match.group(1)
        raw_dest = match.group(2)
        angle_wrapped = raw_dest.startswith("<") and raw_dest.endswith(">")
        inner = raw_dest[1:-1] if angle_wrapped else raw_dest

        # Split optional Markdown title (e.g. (path.md "title"))
        title_suffix = ""
        dest = inner
        if not angle_wrapped:
            ws = re.search(r"(\s+[\"'()].*)$", inner)
            if ws:
                dest = inner[: ws.start()]
                title_suffix = ws.group(1)

        if not dest or dest.startswith("#") or _SCHEME_RE.match(dest):
            return match.group(0)

        # Preserve fragment (#heading) and query (?...)
        frag_idx = dest.find("#")
        if frag_idx != -1:
            path_part = dest[:frag_idx]
            frag_suffix = dest[frag_idx:]
        else:
            path_part = dest
            frag_suffix = ""

        decoded = unquote(path_part).replace("\\", "/")
        has_dot_md = bool(_MD_EXT_RE.search(decoded))
        has_dot_slash = decoded.startswith("./")
        is_relative_parent = decoded.startswith("../")
        has_slash = "/" in decoded.lstrip("./")
        was_pct_encoded = "%" in path_part

        # Resolve relative paths against source_dir if present
        if (is_relative_parent or has_dot_slash) and source_dir:
            resolved = _norm_vault_path(posixpath.join(source_dir, decoded))
        else:
            resolved = _norm_vault_path(decoded)
        resolved_no_ext = _strip_md(resolved)
        decoded_no_ext = _strip_md(_norm_vault_path(decoded))

        # Only rewrite internal .md links (or exact path match without extension)
        if not has_dot_md:
            return match.group(0)

        new_path_str: str | None = None
        if has_slash or is_relative_parent:
            if resolved_no_ext.lower() == old_rel_no_ext_lower:
                if is_relative_parent and source_dir:
                    new_path_str = posixpath.relpath(new_rel, source_dir)
                else:
                    new_path_str = new_rel
                    if has_dot_slash:
                        new_path_str = f"./{new_path_str}"
        else:
            if decoded_no_ext.lower() == old_stem_lower:
                if not stem_changed:
                    return match.group(0)
                if stem_ambiguous:
                    ambiguous_count += 1
                    return match.group(0)
                new_path_str = f"{new_stem}.md"
                if has_dot_slash:
                    new_path_str = f"./{new_path_str}"

        if new_path_str is None:
            return match.group(0)

        if not angle_wrapped and (was_pct_encoded or " " in new_path_str):
            encoded_dest = quote(new_path_str, safe="/.-_~")
        else:
            encoded_dest = new_path_str

        final_dest = f"<{encoded_dest}{frag_suffix}>" if angle_wrapped else f"{encoded_dest}{frag_suffix}{title_suffix}"
        rebuilt = f"[{label}]({final_dest})"
        if rebuilt != match.group(0):
            updated_count += 1
        return rebuilt

    out_parts: list[str] = []
    for is_protected, segment in _split_protected_segments(content):
        if is_protected:
            out_parts.append(segment)
        else:
            rewritten = _WIKILINK_RE.sub(_replace_wikilink, segment)
            rewritten = _MDLINK_RE.sub(_replace_mdlink, rewritten)
            out_parts.append(rewritten)

    return LinkRewriteResult(
        content="".join(out_parts),
        count=updated_count,
        ambiguous_count=ambiguous_count,
    )
