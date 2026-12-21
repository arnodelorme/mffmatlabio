"""Port of mff_importsensorlayout.m: read MFF sensorLayout.xml into mff_getobj dict."""

from __future__ import annotations

import os
import re
from typing import Any

import numpy as np

from eeglab_mffio._xml import (
    child_element,
    child_elements,
    child_text,
    find_mff_file,
    local_name,
    parse_mff_xml,
)

_NUM_SPLIT_RE = re.compile(r"[,\s]+")


def _parse_number_list(text: str) -> list[float]:
    stripped = text.strip()
    if not stripped:
        return []
    return [float(int(tok)) for tok in _NUM_SPLIT_RE.split(stripped) if tok]


def mff_importsensorlayout(
    mff_file: str | os.PathLike[str],
) -> tuple[dict[str, Any] | np.ndarray, bool]:
    """Read ``sensorLayout.xml`` and return ``(layout, r_val)`` matching ``mff_getobj``."""
    empty = np.empty((0, 0), dtype=np.float64)
    xml_path = find_mff_file(mff_file, "sensorLayout.xml")
    if xml_path is None:
        return empty, True

    try:
        root = parse_mff_xml(xml_path)
    except Exception:
        return empty, True
    if root is None:
        return empty, True

    name = child_text(root, "name")
    original_layout = child_text(root, "originalLayout")

    sensors_list: list[dict[str, Any]] = []
    sensors_elem = child_element(root, "sensors")
    if sensors_elem is not None:
        for sensor_elem in child_elements(sensors_elem, "sensor"):
            s_name = child_text(sensor_elem, "name")
            num_txt = child_text(sensor_elem, "number").strip()
            x_txt = child_text(sensor_elem, "x").strip()
            y_txt = child_text(sensor_elem, "y").strip()
            z_txt = child_text(sensor_elem, "z").strip()
            t_txt = child_text(sensor_elem, "type").strip()
            id_txt = child_text(sensor_elem, "identifier").strip()
            sensors_list.append(
                {
                    "name": s_name,
                    "number": float(int(num_txt)) if num_txt else 0.0,
                    "x": float(np.float32(x_txt or "0")),
                    "y": float(np.float32(y_txt or "0")),
                    "z": float(np.float32(z_txt or "0")),
                    "type": float(int(t_txt)) if t_txt else 0.0,
                    "identifier": float(int(id_txt)) if id_txt else 0.0,
                }
            )

    threads_list: list[dict[str, float]] = []
    threads_elem = child_element(root, "threads")
    if threads_elem is not None:
        for th_elem in child_elements(threads_elem, "thread"):
            nums = _parse_number_list(th_elem.text or "")
            if len(nums) >= 2:
                threads_list.append({"first": nums[0], "second": nums[1]})

    tilings_list: list[dict[str, Any]] = []
    tilings_elem = child_element(root, "tilingSets")
    if tilings_elem is not None:
        for ts_elem in child_elements(tilings_elem, "tilingSet"):
            # Java rejects a comma-separated tilingSet and 5.1 returns
            # an empty layout (case 25). Threads do accept commas.
            if "," in (ts_elem.text or ""):
                return empty, True
            nums = _parse_number_list(ts_elem.text or "")
            val_arr = np.asarray(nums, dtype=np.float64) if nums else empty
            tilings_list.append({"value": val_arr})

    neighbors_list: list[dict[str, Any]] = []
    neighbors_elem = child_element(root, "neighbors")
    if neighbors_elem is not None:
        for ch_elem in neighbors_elem:
            tag = local_name(ch_elem.tag)
            ch_num: float | None = None
            if tag == "ch" and "n" in ch_elem.attrib and ch_elem.attrib["n"].strip():
                ch_num = float(int(ch_elem.attrib["n"].strip()))
            elif tag.lower().startswith("chan") and tag[4:].isdigit():
                ch_num = float(int(tag[4:]))
            if ch_num is not None:
                nums = _parse_number_list(ch_elem.text or "")
                nbr_arr = np.asarray(nums, dtype=np.float64) if nums else empty
                neighbors_list.append(
                    {
                        "channelnumber": ch_num,
                        "neighbors": nbr_arr,
                    }
                )

    layout: dict[str, Any] = {
        "name": name,
        "originallayout": original_layout,
        "sensors": sensors_list if sensors_list else empty,
        "threads": threads_list if threads_list else empty,
        "tilingsets": tilings_list if tilings_list else empty,
        "neighbors": neighbors_list if neighbors_list else empty,
    }
    return layout, True
