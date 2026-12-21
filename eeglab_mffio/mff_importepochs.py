"""Port of mff_importepochs.m: read MFF epochs.xml (or epoch.xml) continuous segments."""

from __future__ import annotations

import os
from typing import Any

from eeglab_mffio._xml import child_elements, child_text, find_mff_file, parse_mff_xml


def mff_importepochs(
    mff_file: str | os.PathLike[str],
    version: int | float = 3,
) -> list[dict[str, Any]]:
    """Read ``epochs.xml`` (or ``epoch.xml``) and return list of epoch dicts."""
    divider = 1000.0 if version == 0 else 1.0
    xml_path = find_mff_file(mff_file, "epochs.xml", "epoch.xml")
    if xml_path is None:
        return []

    root = parse_mff_xml(xml_path)
    if root is None:
        return []

    continuous: list[dict[str, Any]] = []
    for ep_elem in child_elements(root, "epoch"):
        beg_txt = child_text(ep_elem, "beginTime").strip()
        end_txt = child_text(ep_elem, "endTime").strip()
        fb_txt = child_text(ep_elem, "firstBlock").strip()
        lb_txt = child_text(ep_elem, "lastBlock").strip()
        continuous.append(
            {
                "begintime": int(beg_txt or "0") / divider,
                "endtime": int(end_txt or "0") / divider,
                "firstblock": int(fb_txt or "0"),
                "lastblock": int(lb_txt or "0"),
            }
        )
    return continuous
