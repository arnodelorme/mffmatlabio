"""Port of mff_importpnsset.m: read MFF pnsSet.xml autonomous channel definitions."""

from __future__ import annotations

import os
from typing import Any

from eeglab_mffio._xml import (
    child_element,
    child_elements,
    child_text,
    find_mff_file,
    parse_mff_xml,
)


def mff_importpnsset(
    mff_file: str | os.PathLike[str],
) -> tuple[list[dict[str, str]], bool]:
    """Read ``pnsSet.xml`` and return ``(pns_chanlocs, r_val)``."""
    xml_path = find_mff_file(mff_file, "pnsSet.xml")
    if xml_path is None:
        return [], False

    root = parse_mff_xml(xml_path)
    if root is None:
        return [], False

    sensors_elem = child_element(root, "sensors")
    chaninfo: list[dict[str, str]] = []
    if sensors_elem is not None:
        for sensor_elem in child_elements(sensors_elem, "sensor"):
            chaninfo.append(
                {
                    "labels": child_text(sensor_elem, "name"),
                    "type": "PNS",
                }
            )
    return chaninfo, True
