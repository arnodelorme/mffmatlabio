"""Port of mff_importevents.m: read all MFF Events_*.xml event tracks."""

from __future__ import annotations

import os
from typing import Any

from eeglab_mffio._xml import (
    child_elements,
    child_text,
    extract_mff_timezone,
    find_mff_event_files,
    parse_mff_xml,
)
from eeglab_mffio.mff_decodetime import mff_decodetime
from eeglab_mffio.mff_importcategories import _homogenize_struct_list
from eeglab_mffio.mff_importkeys import extract_xml_keys, mff_importkeys


def _pad_short_timezone(begin_time: str) -> str:
    """Reproduce lines 110-114 of mff_importevents.m digit for digit."""
    if len(begin_time) >= 2 and begin_time[-2] == "-":
        return f"{begin_time[:-1]}0{begin_time[-1]}:00"
    if len(begin_time) >= 3 and begin_time[-3] == "-":
        return f"{begin_time[:-2]}{begin_time[-1]}:00"
    return begin_time


def mff_importevents(
    mff_file: str | os.PathLike[str],
    beg_time: float,
    srate: float,
    correct_events: bool | int = False,
) -> tuple[list[dict[str, Any]], str]:
    """Read all ``Events_*.xml`` files and return ``(events, timezone)``."""
    event_files = find_mff_event_files(mff_file)
    if not event_files:
        return [], ""

    events: list[dict[str, Any]] = []
    multiplier = 24.0 * 60.0 * 60.0 * float(srate)

    for ev_path in event_files:
        if ev_path.stat().st_size == 0:
            continue
        try:
            root = parse_mff_xml(ev_path, repair_events=bool(correct_events))
        except Exception as exc:
            raise ValueError(
                "Error loading event file. Try calling the function pop_mffimport "
                "from the command line and set the option to correct events."
            ) from exc

        if root is None:
            continue

        track_name = child_text(root, "name")
        track_type = child_text(root, "trackType")
        ev_elems = child_elements(root, "event")
        if not ev_elems:
            continue

        # 5.1 preallocates events(nevents).description without a track offset.
        if len(ev_elems) <= len(events):
            events[len(ev_elems) - 1]["description"] = ""

        for ev_elem in ev_elems:
            begin_time = _pad_short_timezone(child_text(ev_elem, "beginTime").strip())
            class_id = child_text(ev_elem, "classID") or child_text(ev_elem, "classid") or "EVNT"
            code = child_text(ev_elem, "code")
            description = child_text(ev_elem, "description")
            dur_txt = child_text(ev_elem, "duration").strip()
            duration = float(int(dur_txt)) if dur_txt else 0.0
            label = child_text(ev_elem, "label")
            rel_txt = child_text(ev_elem, "relativeBeginTime").strip()
            rel_begin = float(int(rel_txt)) if rel_txt else 0.0
            source_device = child_text(ev_elem, "sourceDevice")

            if rel_begin > 0:
                latency = rel_begin / 1000000.0 * float(srate)
            else:
                latency = (mff_decodetime(begin_time) - float(beg_time)) * multiplier

            # Preserve exact field order of mff_importevents.m (line 99 preallocates description first).
            ev_dict: dict[str, Any] = {
                "description": description,
                "begintime": begin_time,
                "classid": class_id,
                "code": code,
                "duration": duration,
                "label": label,
                "relativebegintime": rel_begin,
                "sourcedevice": source_device,
                "name": track_name,
                "tracktype": track_type,
                "latency": float(latency),
                "type": code,
            }
            events.append(ev_dict)
            raw_keys = extract_xml_keys(ev_elem)
            mff_importkeys(events, len(events) - 1, [] if raw_keys is None else raw_keys, True)

    events = _homogenize_struct_list(events)
    time_zone = ""
    if events:
        time_zone = extract_mff_timezone(str(events[-1]["begintime"]))

    return events, time_zone
