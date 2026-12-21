"""Port of mff_importcategories.m: read MFF categories.xml segments and keys."""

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
from eeglab_mffio.mff_importkeys import extract_xml_keys, mff_importkeys


def _homogenize_struct_list(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ensure every dict in ``items`` has the same keys in first-seen order (MATLAB struct array)."""
    if not items:
        return items
    ordered_keys: list[str] = []
    seen: set[str] = set()
    for item in items:
        for key in item.keys():
            if key not in seen:
                seen.add(key)
                ordered_keys.append(key)
    return [{key: item.get(key, "") for key in ordered_keys} for item in items]


def mff_importcategories(
    mff_file: str | os.PathLike[str],
    version: int | float = 3,
) -> list[dict[str, Any]]:
    """Read ``categories.xml`` and return list of category dicts matching ``mff_importcategories.m``."""
    divider = 1000.0 if version == 0 else 1.0
    xml_path = find_mff_file(mff_file, "categories.xml")
    if xml_path is None:
        return []

    root = parse_mff_xml(xml_path)
    if root is None:
        return []

    categories: list[dict[str, Any]] = []
    for cat_elem in child_elements(root, "cat"):
        cat_name = child_text(cat_elem, "name")
        segs_elem = child_element(cat_elem, "segments")
        trials: list[dict[str, Any]] = []
        if segs_elem is not None:
            for seg_elem in child_elements(segs_elem, "seg"):
                beg_txt = child_text(seg_elem, "beginTime").strip()
                end_txt = child_text(seg_elem, "endTime").strip()
                ev_beg_txt = (
                    child_text(seg_elem, "evtBegin").strip()
                    or child_text(seg_elem, "eventBegin").strip()
                )
                ev_end_txt = (
                    child_text(seg_elem, "evtEnd").strip()
                    or child_text(seg_elem, "eventEnd").strip()
                )
                trial: dict[str, Any] = {
                    "name": child_text(seg_elem, "name"),
                    "status": seg_elem.attrib.get("status", ""),
                    "begintime": int(beg_txt or "0") / divider,
                    "endtime": int(end_txt or "0") / divider,
                    "eventbegin": int(ev_beg_txt or "0") / divider,
                    "eventend": int(ev_end_txt or "0") / divider,
                }
                trials.append(trial)
                raw_keys = extract_xml_keys(seg_elem)
                # Java Segment initializes keys_ to an empty ArrayList when <keys> is absent.
                mff_importkeys(trials, len(trials) - 1, [] if raw_keys is None else raw_keys, True)
                clock_elem = child_element(seg_elem, "clockStartTime")
                if clock_elem is not None:
                    trials[-1]["clockstarttime"] = clock_elem.text or ""

        categories.append(
            {
                "name": cat_name,
                "trials": _homogenize_struct_list(trials),
            }
        )
    return categories
