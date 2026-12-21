"""Port of mff_importkeys.m: populate mffkeys, mffkey_<code>, and mffkeysbackup on an event/trial."""

from __future__ import annotations

import re
from typing import Any
from xml.etree.ElementTree import Element

from eeglab_mffio._xml import child_element, child_elements, child_text

_VALID_KEY_SUFFIX_RE = re.compile(r"^[A-Za-z0-9_]*$")


def extract_xml_keys(parent: Element) -> list[dict[str, str]] | None:
    """Extract MFF ``<keys><key>...`` list from an XML element, or ``[]`` when absent on Event."""
    keys_elem = child_element(parent, "keys")
    if keys_elem is None:
        return None
    out: list[dict[str, str]] = []
    for key_elem in child_elements(keys_elem, "key"):
        code = child_text(key_elem, "keyCode") or child_text(key_elem, "code")
        desc = child_text(key_elem, "description")
        data_elem = child_element(key_elem, "data")
        if data_elem is not None:
            data = data_elem.text or ""
            datatype = data_elem.attrib.get("dataType") or data_elem.attrib.get("datatype") or ""
        else:
            data = ""
            datatype = ""
        if not datatype:
            datatype = child_text(key_elem, "dataType") or child_text(key_elem, "datatype")
        out.append(
            {
                "code": code,
                "data": data,
                "datatype": datatype,
                "description": desc,
            }
        )
    return out


def _matlab_str2str(value: str) -> str:
    """Port of str2str / doublequotes in private/vararg2str.m."""
    if value == "":
        return "''"
    trimmed = value.rstrip(" \t\n\r\x0b\x0c\x00")
    if trimmed == "":
        return "' '"
    escaped = (
        trimmed.replace("\\", "\\\\")
        .replace("%", "%%")
        .replace("'", "''")
    )
    return f"'{escaped}'"


def format_mffkeysbackup(key_vals: list[dict[str, str]]) -> str:
    """Format key structs identically to ``vararg2str(keyVals)`` in MATLAB."""
    if not key_vals:
        return ""
    fields = ("code", "data", "datatype", "description")
    parts: list[str] = []
    for fld in fields:
        cells = ",".join(_matlab_str2str(item.get(fld, "")) for item in key_vals)
        parts.append(f"'{fld}',{{{cells}}}")
    return f"struct({','.join(parts)})"


def _consume_ws(text: str, pos: int) -> int:
    n = len(text)
    while pos < n and text[pos] in " \t\r\n":
        pos += 1
    return pos


def _parse_matlab_quoted_str(text: str, pos: int) -> tuple[str, int]:
    if pos >= len(text) or text[pos] != "'":
        raise ValueError(f"Expected MATLAB single-quoted string at index {pos} in {text!r}")
    pos += 1
    chars: list[str] = []
    n = len(text)
    while pos < n:
        ch = text[pos]
        if ch == "'":
            if pos + 1 < n and text[pos + 1] == "'":
                chars.append("'")
                pos += 2
                continue
            return "".join(chars), pos + 1
        chars.append(ch)
        pos += 1
    raise ValueError(f"Unterminated MATLAB string literal in {text!r}")


def _parse_matlab_cell_or_scalar(text: str, pos: int) -> tuple[list[str], int]:
    pos = _consume_ws(text, pos)
    if pos < len(text) and text[pos] == "{":
        pos = _consume_ws(text, pos + 1)
        items: list[str] = []
        if pos < len(text) and text[pos] == "}":
            return items, pos + 1
        while True:
            pos = _consume_ws(text, pos)
            if text.startswith("[]", pos):
                items.append("")
                pos += 2
            elif text.startswith("strvcat(", pos):
                # Multi-line string serialized by str2str
                pos += len("strvcat(")
                lines: list[str] = []
                while True:
                    pos = _consume_ws(text, pos)
                    line_val, pos = _parse_matlab_quoted_str(text, pos)
                    lines.append(line_val)
                    pos = _consume_ws(text, pos)
                    if pos < len(text) and text[pos] == ",":
                        pos += 1
                        continue
                    if pos < len(text) and text[pos] == ")":
                        pos += 1
                        break
                    raise ValueError(f"Expected ',' or ')' in strvcat at {pos}")
                items.append("\n".join(lines))
            else:
                val, pos = _parse_matlab_quoted_str(text, pos)
                items.append(val)
            pos = _consume_ws(text, pos)
            if pos < len(text) and text[pos] == ",":
                pos += 1
                continue
            if pos < len(text) and text[pos] == "}":
                return items, pos + 1
            raise ValueError(f"Expected ',' or '}}' at index {pos} in {text!r}")
    if text.startswith("[]", pos):
        return [""], pos + 2
    scalar, pos = _parse_matlab_quoted_str(text, pos)
    return [scalar], pos


def parse_mffkeysbackup(backup_text: Any) -> list[dict[str, str]]:
    """Safely parse a ``struct('code',{...},...)`` backup string without ``eval``."""
    if backup_text is None or not isinstance(backup_text, str):
        return []
    # mff_exportevents.m line 114 replaces LF (ASCII 10) with space before parsing.
    cleaned = backup_text.replace("\n", " ").strip()
    if not cleaned or cleaned == "struct([])":
        return []
    if not cleaned.startswith("struct(") or not cleaned.endswith(")"):
        raise ValueError(f"Unsupported mffkeysbackup format: {backup_text!r}")

    pos = len("struct(")
    end = len(cleaned) - 1
    columns: dict[str, list[str]] = {}
    while True:
        pos = _consume_ws(cleaned, pos)
        if pos >= end:
            break
        fld_name, pos = _parse_matlab_quoted_str(cleaned, pos)
        pos = _consume_ws(cleaned, pos)
        if pos >= end or cleaned[pos] != ",":
            raise ValueError(f"Expected ',' after field {fld_name!r} in {backup_text!r}")
        vals, pos = _parse_matlab_cell_or_scalar(cleaned, pos + 1)
        columns[fld_name] = vals
        pos = _consume_ws(cleaned, pos)
        if pos < end:
            if cleaned[pos] != ",":
                raise ValueError(f"Expected ',' at index {pos} in {backup_text!r}")
            pos += 1

    if not columns:
        return []
    n_keys = max(len(v) for v in columns.values())
    out: list[dict[str, str]] = []
    for idx in range(n_keys):
        row: dict[str, str] = {}
        for fld in ("code", "data", "datatype", "description"):
            col = columns.get(fld, [])
            if not col:
                row[fld] = ""
            elif len(col) == 1:
                row[fld] = col[0]
            else:
                row[fld] = col[idx]
        out.append(row)
    return out


def mff_importkeys(
    events: list[dict[str, Any]],
    event_count: int,
    keylist: list[dict[str, str]] | None,
    eeglab_export: bool = True,
) -> list[dict[str, Any]]:
    """Populate MFF key fields on ``events[event_count]`` (0-based index in Python)."""
    if keylist is None:
        return events

    target = events[event_count]
    target["mffkeys"] = "[" + ", ".join(f"{k['code']}: {k['data']}" for k in keylist) + "]"

    for item in keylist:
        code = item.get("code", "")
        cleancode = "".join(
            ch for ch in code if ord(ch) >= 48 and not (57 < ord(ch) < 64)
        )
        field_name = f"mffkey_{cleancode}"
        if _VALID_KEY_SUFFIX_RE.match(cleancode) and len(field_name) <= 63:
            target[field_name] = item.get("data", "")

    if eeglab_export:
        target["mffkeysbackup"] = format_mffkeysbackup(keylist)

    return events
