"""Daily and periodic note helpers (read-only Obsidian config, Moment.js formatting, section append).

Config sources (read-only — this module never writes under ``.obsidian/``):
1. Periodic Notes community plugin: ``.obsidian/plugins/periodic-notes/data.json``
   (keys ``daily``, ``weekly``, ``monthly`` → ``{enabled, folder, format, template}``)
2. Core Daily Notes plugin: ``.obsidian/daily-notes.json``
   (keys ``folder``, ``format``, ``template`` — applies to ``daily`` only)

Dates are ISO ``YYYY-MM-DD`` strings interpreted in the **server-local timezone**.
No natural-language date parsing is performed.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from obsidian_mcp.errors import VaultOperationError

logger = logging.getLogger("obsidian_mcp.vault.periodic")

PeriodKind = Literal["daily", "weekly", "monthly"]

VALID_PERIODS: tuple[PeriodKind, ...] = ("daily", "weekly", "monthly")

_DEFAULT_FORMATS: dict[PeriodKind, str] = {
    "daily": "YYYY-MM-DD",
    "weekly": "GGGG-[W]WW",
    "monthly": "YYYY-MM",
}

_TEMPLATE_PLACEHOLDER_RE = re.compile(r"\{\{\s*(date|time|title)(?::([^{}]+))?\s*\}\}")
_TEMPLATER_TAG_RE = re.compile(r"<%.*?%>", re.DOTALL)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


@dataclass(frozen=True)
class PeriodicNoteConfig:
    """Resolved periodic note configuration for one period in a vault."""

    period: PeriodKind
    folder: str = ""
    format: str = "YYYY-MM-DD"
    template: str | None = None
    source: str = "default"
    enabled: bool = True


def _clean_folder(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip().replace("\\", "/").strip("/")


def _clean_template(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip().replace("\\", "/").lstrip("/")
    return cleaned or None


def _clean_format(value: object, default: str) -> str:
    if not isinstance(value, str):
        return default
    cleaned = value.strip()
    return cleaned or default


def _read_json_dict(path: Path) -> dict[str, object] | None:
    if not path.exists() or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        logger.warning("Ignoring unreadable/invalid Obsidian config %s: %s", path, exc)
        return None
    if not isinstance(data, dict):
        logger.warning("Ignoring non-object Obsidian config %s", path)
        return None
    return data


def normalize_period(period: str) -> PeriodKind:
    """Validate and normalize a period name (``daily`` | ``weekly`` | ``monthly``)."""
    lowered = period.strip().lower()
    if lowered == "daily":
        return "daily"
    if lowered == "weekly":
        return "weekly"
    if lowered == "monthly":
        return "monthly"
    raise VaultOperationError(
        f"Unsupported period {period!r}. Expected one of: daily, weekly, monthly."
    )


def load_periodic_config(vault_path: Path, period: PeriodKind = "daily") -> PeriodicNoteConfig:
    """Load the effective periodic note config for *vault_path* without modifying ``.obsidian/``.

    Precedence:
    1. ``.obsidian/plugins/periodic-notes/data.json`` (if present and defines *period*)
    2. ``.obsidian/daily-notes.json`` (for ``daily`` only)
    3. Built-in defaults (vault root, ``YYYY-MM-DD`` / ``GGGG-[W]WW`` / ``YYYY-MM``)
    """
    default_fmt = _DEFAULT_FORMATS[period]
    pn_path = vault_path / ".obsidian" / "plugins" / "periodic-notes" / "data.json"
    pn_data = _read_json_dict(pn_path)
    if pn_data is not None:
        section = pn_data.get(period)
        if isinstance(section, dict):
            enabled_raw = section.get("enabled")
            enabled = bool(enabled_raw) if isinstance(enabled_raw, bool) else True
            # If Periodic Notes has this period explicitly enabled, prefer it; for daily,
            # fall back to core daily-notes.json when Periodic Notes explicitly disables it.
            if enabled or period != "daily":
                return PeriodicNoteConfig(
                    period=period,
                    folder=_clean_folder(section.get("folder")),
                    format=_clean_format(section.get("format"), default_fmt),
                    template=_clean_template(section.get("template")),
                    source="periodic-notes",
                    enabled=enabled,
                )

    if period == "daily":
        dn_path = vault_path / ".obsidian" / "daily-notes.json"
        dn_data = _read_json_dict(dn_path)
        if dn_data is not None:
            return PeriodicNoteConfig(
                period="daily",
                folder=_clean_folder(dn_data.get("folder")),
                format=_clean_format(dn_data.get("format"), default_fmt),
                template=_clean_template(dn_data.get("template")),
                source="daily-notes",
                enabled=True,
            )

    return PeriodicNoteConfig(
        period=period,
        folder="",
        format=default_fmt,
        template=None,
        source="default",
        enabled=True,
    )


def parse_iso_date(date_str: str | None) -> date:
    """Parse an ISO ``YYYY-MM-DD`` string, defaulting to today in server-local time."""
    if date_str is None or not date_str.strip():
        return datetime.now().date()
    raw = date_str.strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        raise VaultOperationError(
            f"Invalid date {date_str!r}. Expected ISO format YYYY-MM-DD (no natural-language dates)."
        )
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise VaultOperationError(f"Invalid calendar date {date_str!r}: {exc}") from exc


# Longest-first ordering ensures multi-char tokens match before single-char prefixes.
_MOMENT_TOKENS: tuple[str, ...] = (
    "YYYY",
    "GGGG",
    "gggg",
    "MMMM",
    "dddd",
    "MMM",
    "ddd",
    "YY",
    "MM",
    "DD",
    "WW",
    "ww",
    "M",
    "D",
    "W",
    "w",
)

_TOKEN_TO_STRFTIME: dict[str, str] = {
    "YYYY": "%Y",
    "YY": "%y",
    "GGGG": "%G",
    "gggg": "%G",
    "MMMM": "%B",
    "MMM": "%b",
    "MM": "%m",
    "DD": "%d",
    "dddd": "%A",
    "ddd": "%a",
    "WW": "%V",
    "ww": "%V",
}


def _tokenize_moment(fmt: str) -> list[tuple[bool, str]]:
    """Tokenize a Moment.js date format into ``(is_token, value)`` pairs.

    Raises ``VaultOperationError`` on unclosed ``[...]`` literals or unsupported
    ASCII letter tokens so we never silently produce a wrong filename.
    """
    if not fmt:
        raise VaultOperationError("Date format string must not be empty.")
    tokens: list[tuple[bool, str]] = []
    i = 0
    n = len(fmt)
    while i < n:
        ch = fmt[i]
        if ch == "[":
            end = fmt.find("]", i + 1)
            if end == -1:
                raise VaultOperationError(f"Unclosed literal bracket in date format {fmt!r}.")
            tokens.append((False, fmt[i + 1 : end]))
            i = end + 1
            continue
        if ch == "]":
            raise VaultOperationError(f"Unmatched ']' in date format {fmt!r}.")
        if ch.isalpha():
            matched = next((tok for tok in _MOMENT_TOKENS if fmt.startswith(tok, i)), None)
            if matched is None:
                # Consume full alpha run for a clearer error message.
                j = i
                while j < n and fmt[j].isalpha():
                    j += 1
                raise VaultOperationError(
                    f"Unsupported Moment.js format token {fmt[i:j]!r} in format {fmt!r}."
                )
            # Reject unsupported suffixes glued directly to a valid prefix like "Do" or "DDx".
            after = i + len(matched)
            if after < n and fmt[after].isalpha():
                j = i
                while j < n and fmt[j].isalpha():
                    j += 1
                bad = fmt[i:j]
                # Only treat as invalid if it's not composed strictly of valid tokens back-to-back
                # (e.g. "YYYYMMDD" is valid, whereas "Do" or "YYYYx" is not).
                if not _can_split_known_tokens(bad):
                    raise VaultOperationError(
                        f"Unsupported Moment.js format token {bad!r} in format {fmt!r}."
                    )
            tokens.append((True, matched))
            i = after
            continue
        tokens.append((False, ch))
        i += 1
    return tokens


def _can_split_known_tokens(run: str) -> bool:
    """Return True if an alpha run decomposes cleanly into known Moment.js tokens."""
    if not run:
        return True
    for tok in _MOMENT_TOKENS:
        if run.startswith(tok) and _can_split_known_tokens(run[len(tok) :]):
            return True
    return False


def moment_to_strftime(fmt: str) -> str:
    """Convert common Moment.js tokens to a Python ``strftime`` format string.

    Supports ``YYYY``, ``YY``, ``GGGG``, ``gggg``, ``MMMM``, ``MMM``, ``MM``,
    ``DD``, ``dddd``, ``ddd``, ``WW``, ``ww``, and ``[literal]`` segments.
    Tokens without a cross-platform ``strftime`` directive (``M``, ``D``, ``W``,
    ``w``) raise ``VaultOperationError``; use :func:`format_periodic_date` for
    direct cross-platform formatting.
    """
    parts: list[str] = []
    for is_tok, value in _tokenize_moment(fmt):
        if not is_tok:
            parts.append(value.replace("%", "%%"))
        elif value in _TOKEN_TO_STRFTIME:
            parts.append(_TOKEN_TO_STRFTIME[value])
        else:
            raise VaultOperationError(
                f"Moment.js token {value!r} has no portable strftime directive; "
                "use format_periodic_date()."
            )
    return "".join(parts)


def format_periodic_date(target_date: date, fmt: str) -> str:
    """Format *target_date* using a supported subset of Moment.js tokens (cross-platform)."""
    out: list[str] = []
    for is_tok, value in _tokenize_moment(fmt):
        if not is_tok:
            out.append(value)
        elif value == "M":
            out.append(str(target_date.month))
        elif value == "D":
            out.append(str(target_date.day))
        elif value in ("W", "w"):
            out.append(str(target_date.isocalendar().week))
        else:
            out.append(target_date.strftime(_TOKEN_TO_STRFTIME[value]))
    return "".join(out)


def periodic_note_relpath(config: PeriodicNoteConfig, target_date: date) -> str:
    """Return the vault-relative POSIX path (with ``.md``) for a periodic note."""
    formatted = format_periodic_date(target_date, config.format).replace("\\", "/").strip("/")
    if not formatted:
        raise VaultOperationError(f"Format {config.format!r} produced an empty note filename.")
    rel = f"{config.folder}/{formatted}" if config.folder else formatted
    return rel if rel.lower().endswith(".md") else f"{rel}.md"


def has_templater_syntax(content: str) -> bool:
    """Return True if *content* contains Templater ``<% ... %>`` tags."""
    return bool(_TEMPLATER_TAG_RE.search(content))


def expand_core_placeholders(
    content: str,
    *,
    target_date: date,
    title: str,
    now: datetime | None = None,
) -> str:
    """Expand Obsidian core template placeholders (``{{date}}``, ``{{time}}``, ``{{title}}``)."""
    current = now if now is not None else datetime.now()

    def _replace(match: re.Match[str]) -> str:
        kind = match.group(1)
        fmt = match.group(2)
        if kind == "title":
            return title
        if kind == "date":
            if fmt:
                return format_periodic_date(target_date, fmt.strip())
            return target_date.strftime("%Y-%m-%d")
        if kind == "time":
            if fmt:
                # Only allow safe strftime-free clock tokens if specified? Keep simple & explicit.
                raise VaultOperationError(
                    f"Unsupported custom time format {{{{time:{fmt}}}}}; use {{{{time}}}} for HH:MM."
                )
            return current.strftime("%H:%M")
        return match.group(0)

    return _TEMPLATE_PLACEHOLDER_RE.sub(_replace, content)


def append_to_section(content: str, addition: str, section: str | None = None) -> str:
    """Append *addition* to *content*, optionally at the end of a named heading's section.

    When *section* is given:
    - Matches the first Markdown heading (outside fenced code blocks) whose text
      matches *section* case-insensitively (optional leading ``#`` markers allowed).
    - Inserts *addition* at the end of that section (before the next heading of
      equal or higher level, or EOF).
    - Creates a new ``## <section>`` (or preserves the supplied heading level) at
      the end of the note if no matching heading exists.
    """
    if section is None or not section.strip():
        if not content:
            return addition if addition.endswith("\n") else addition + "\n"
        sep = "" if content.endswith("\n") else "\n"
        body = addition if addition.endswith("\n") else addition + "\n"
        return content + sep + body

    raw_sec = section.strip()
    lead_hashes = re.match(r"^(#{1,6})\s+(.*)$", raw_sec)
    if lead_hashes:
        create_level = lead_hashes.group(1)
        target_heading = lead_hashes.group(2).strip()
    else:
        create_level = "##"
        target_heading = raw_sec
    target_lower = target_heading.lower()

    lines = content.splitlines(keepends=True)
    in_fence = False
    fence_char = ""
    fence_len = 0
    matched_idx: int | None = None
    matched_level = 0
    insert_idx: int | None = None

    for idx, line in enumerate(lines):
        bare = line.rstrip("\r\n")
        fence_m = _FENCE_OPEN_RE.match(bare)
        if not in_fence and fence_m:
            in_fence = True
            fence_char = fence_m.group(1)[0]
            fence_len = len(fence_m.group(1))
            continue
        if in_fence:
            if bare.lstrip().startswith(fence_char * fence_len):
                rest = bare.lstrip().lstrip(fence_char)
                if not rest.strip():
                    in_fence = False
            continue

        h_m = _HEADING_RE.match(bare)
        if h_m:
            level = len(h_m.group(1))
            heading_text = h_m.group(2).strip()
            if matched_idx is None:
                if heading_text.lower() == target_lower:
                    matched_idx = idx
                    matched_level = level
            elif level <= matched_level:
                insert_idx = idx
                break

    addition_line = addition if addition.endswith("\n") else addition + "\n"

    if matched_idx is None:
        prefix = ""
        if content and not content.endswith("\n"):
            prefix = "\n\n"
        elif content and not content.endswith("\n\n"):
            prefix = "\n"
        return f"{content}{prefix}{create_level} {target_heading}\n\n{addition_line}"

    if insert_idx is None:
        # Append at EOF of the note
        sep = "" if content.endswith("\n") else "\n"
        return f"{content}{sep}{addition_line}"

    # Insert right before the next heading, keeping a blank line before it.
    before = "".join(lines[:insert_idx])
    after = "".join(lines[insert_idx:])
    if before and not before.endswith("\n"):
        before += "\n"
    trailing_gap = "" if addition_line.endswith("\n\n") else "\n"
    return f"{before}{addition_line}{trailing_gap}{after}"
