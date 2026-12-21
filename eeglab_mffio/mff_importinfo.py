"""Port of mff_importinfo.m: read MFF info.xml version, recordTime, and timezone."""

from __future__ import annotations

import os
from typing import Any

from eeglab_mffio._xml import (
    child_element,
    child_text,
    extract_mff_timezone,
    find_mff_file,
    parse_mff_xml,
)
from eeglab_mffio.mff_decodetime import mff_decodetime


def mff_importinfo(mff_file: str | os.PathLike[str]) -> tuple[dict[str, Any], float]:
    """Read ``info.xml`` and return ``(info_dict, begin_time)`` matching ``mff_importinfo.m``."""
    xml_path = find_mff_file(mff_file, "info.xml")
    if xml_path is None:
        raise FileNotFoundError(f"Error: Could not open the Info resource; check path: {mff_file}")

    info_matlab: dict[str, Any] = {
        "version": 0,
        "timezone": "",
        "recordtimematlab": 0.0,
    }
    begin_time = 0.0

    root = parse_mff_xml(xml_path)
    if root is not None:
        ver_elem = child_element(root, "mffVersion")
        if ver_elem is not None and ver_elem.text and ver_elem.text.strip():
            info_matlab["version"] = int(ver_elem.text.strip())

        time_val = child_text(root, "recordTime").strip()
        info_matlab["recordtime"] = time_val
        info_matlab["timezone"] = extract_mff_timezone(time_val)
        begin_time = mff_decodetime(time_val)
        info_matlab["recordtimematlab"] = mff_decodetime(time_val)

    return info_matlab, begin_time
