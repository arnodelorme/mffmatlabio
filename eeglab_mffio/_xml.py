"""Internal XML helpers for MFF resource lookup, defusedxml parsing, and serialization."""

from __future__ import annotations

import os
from pathlib import Path
import re
from typing import Any
from xml.etree.ElementTree import Element

import defusedxml.ElementTree as DET

_XML_ENCODING_RE = re.compile(rb'<\?xml[^>]*encoding=["\']([^"\']+)["\']', re.IGNORECASE)


def find_mff_file(
    mff_folder: str | os.PathLike[str],
    *candidates: str,
) -> Path | None:
    """Find a file inside ``mff_folder`` matching any candidate name case-insensitively."""
    folder = Path(mff_folder)
    if not folder.is_dir():
        return None
    by_lower: dict[str, Path] = {}
    for entry in sorted(folder.iterdir(), key=lambda p: p.name):
        if entry.is_file():
            by_lower.setdefault(entry.name.lower(), entry)
    for name in candidates:
        found = by_lower.get(name.lower())
        if found is not None:
            return found
    return None


def find_mff_event_files(mff_folder: str | os.PathLike[str]) -> list[Path]:
    """Return ``Events_*.xml`` files in deterministic ASCII filename order (MATLAB ``dir``)."""
    folder = Path(mff_folder)
    if not folder.is_dir():
        return []
    matches = [
        entry
        for entry in folder.iterdir()
        if entry.is_file()
        and entry.name.lower().startswith("events_")
        and entry.name.lower().endswith(".xml")
    ]
    return sorted(matches, key=lambda p: p.name)


def local_name(tag: str) -> str:
    """Strip ``{namespace}`` prefix from an ElementTree tag."""
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def child_element(parent: Element, name: str) -> Element | None:
    """Return the first direct child element with local tag ``name``."""
    for child in parent:
        if local_name(child.tag) == name:
            return child
    return None


def child_elements(parent: Element, name: str) -> list[Element]:
    """Return all direct child elements with local tag ``name``."""
    return [child for child in parent if local_name(child.tag) == name]


def child_text(parent: Element, name: str, default: str = "") -> str:
    """Return raw text of the first direct child element ``name`` (empty string if None)."""
    elem = child_element(parent, name)
    if elem is None or elem.text is None:
        return default
    return elem.text


def strip_namespaces(root: Element) -> Element:
    """Strip XML namespace URIs from ``root`` and all descendants in place."""
    for elem in root.iter():
        elem.tag = local_name(elem.tag)
        if elem.attrib:
            cleaned: dict[str, str] = {}
            for key, val in elem.attrib.items():
                lkey = local_name(key)
                if lkey == "schemaLocation":
                    continue
                cleaned[lkey] = val
            elem.attrib = cleaned
    return root


def _repair_infon_bytes(raw: bytes) -> bytes:
    """Apply mff_importinfon.m ``check_rewrite_file`` repairs in memory without touching disk."""
    m = _XML_ENCODING_RE.search(raw[:200])
    enc = m.group(1).decode("ascii", errors="ignore") if m else "utf-8"
    try:
        text = raw.decode(enc)
    except (LookupError, UnicodeDecodeError):
        text = raw.decode("latin1")
        enc = "latin1"

    out_lines: list[str] = []
    modified = False
    for line in text.splitlines():
        if '<ch n="">' in line:
            modified = True
            continue
        pos = line.find('d">true')
        if pos != -1:
            modified = True
            # MATLAB: txt{end}(posStr) = [] (removes the 'd' at every match index).
            chars = list(line)
            starts: list[int] = []
            start = 0
            while True:
                idx = line.find('d">true', start)
                if idx == -1:
                    break
                starts.append(idx)
                start = idx + 1
            for idx in reversed(starts):
                del chars[idx]
            line = "".join(chars)
        out_lines.append(line)

    if not modified:
        return raw
    return ("\n".join(out_lines) + "\n").encode(enc)


def _repair_bytes_above_128(raw: bytes) -> bytes:
    """Apply mff_importevents.m ``fixcharabove128`` in memory (bytes > 128 -> space)."""
    return bytes(0x20 if b > 128 else b for b in raw)


def parse_mff_xml(
    xml_path: Path,
    *,
    repair_infon: bool = False,
    repair_events: bool = False,
) -> Element | None:
    """Parse an MFF XML file with defusedxml and strip namespaces; return None if empty."""
    if not xml_path.is_file():
        return None
    raw = xml_path.read_bytes()
    if not raw or not raw.strip():
        return None
    if repair_infon:
        raw = _repair_infon_bytes(raw)
    if repair_events:
        raw = _repair_bytes_above_128(raw)
    root = DET.fromstring(raw)
    return strip_namespaces(root)


def extract_mff_timezone(time_val: str) -> str:
    """Extract timezone suffix as in mff_importinfo.m / mff_importevents.m."""
    if not time_val:
        return ""
    plus_pos = time_val.rfind("+")
    if plus_pos != -1:
        sign_pos = plus_pos
    else:
        minus_pos = time_val.rfind("-")
        if minus_pos == -1:
            return ""
        sign_pos = minus_pos
    tz = time_val[sign_pos:]
    if len(tz) > 6:
        return ""
    return tz


def escape_xml_text(value: str) -> str:
    """Escape XML element text matching Java's XMLStreamWriter."""
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def escape_xml_attr(value: str) -> str:
    """Escape XML attribute value matching Java's XMLStreamWriter."""
    return (
        escape_xml_text(value)
        .replace('"', "&quot;")
    )


def serialize_java_xml(
    root_tag: str,
    namespace: str,
    children: list[Any],
) -> bytes:
    """Write an MFF XML resource in the exact 3-space layout of MFF-1.2.2 Java library.

    Each item in ``children`` is ``(tag, attrs_dict_or_None, content)`` where ``content``
    is ``None``/``""`` (self-closing ``<tag/>``), a ``str`` (``<tag>text</tag>``), or a
    ``list`` of nested child tuples.
    """
    lines: list[str] = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
    ]
    root_open = (
        f'<{root_tag} xmlns="{namespace}" '
        f'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
    )
    if not children:
        lines.append(
            f'<{root_tag} xmlns="{namespace}" '
            f'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"/>'
        )
    else:
        lines.append(root_open)
        for item in children:
            _append_xml_node(lines, item, depth=1)
        lines.append(f"</{root_tag}>")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _append_xml_node(lines: list[str], node: tuple[str, dict[str, str] | None, Any], depth: int) -> None:
    tag, attrs, content = node
    indent = "   " * depth
    attr_str = ""
    if attrs:
        attr_str = "".join(f' {k}="{escape_xml_attr(str(v))}"' for k, v in attrs.items())

    if isinstance(content, list):
        if not content:
            lines.append(f"{indent}<{tag}{attr_str}/>")
            return
        lines.append(f"{indent}<{tag}{attr_str}>")
        for child in content:
            _append_xml_node(lines, child, depth + 1)
        lines.append(f"{indent}</{tag}>")
    elif content is None or content == "":
        lines.append(f"{indent}<{tag}{attr_str}/>")
    else:
        lines.append(f"{indent}<{tag}{attr_str}>{escape_xml_text(str(content))}</{tag}>")
