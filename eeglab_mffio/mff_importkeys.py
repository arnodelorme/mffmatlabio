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
