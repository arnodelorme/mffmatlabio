"""Port of mff_exportevents.m: write MFF Events_exported_from_EEGLAB*.xml tracks."""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
from typing import Any

import numpy as np

from eeglab_mffio._xml import serialize_java_xml
from eeglab_mffio.mff_decodetime import mff_decodetime
from eeglab_mffio.mff_encodetime import mff_encodetime
from eeglab_mffio.mff_exportcategories import _build_key_nodes
from eeglab_mffio.mff_exportepochs import _num_or_zero
from eeglab_mffio.mff_exportsubject import _as_str, _as_struct_list
from eeglab_mffio.mff_importkeys import parse_mffkeysbackup


def _now_mff_daynum() -> float:
    now = datetime.now()
    iso = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond:06d}+00:00"
    return mff_decodetime(iso)


def _matlab_num2str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, str):
        return val
    if isinstance(val, np.ndarray):
        if val.size == 0:
            return ""
        if val.size == 1:
            return _matlab_num2str(val.reshape(-1)[0])
    if isinstance(val, (float, np.floating)) and float(val).is_integer():
        return str(int(val))
    return str(val)


def mff_exportevents(eeg: dict[str, Any], mff_file: str | os.PathLike[str]) -> None:
    """Write ``Events_exported_from_EEGLAB*.xml`` matching ``mff_exportevents.m``."""
    folder = Path(mff_file)
    etc = eeg.get("etc") if isinstance(eeg.get("etc"), dict) else {}
    if "recordingtime" in etc:
        beg_time = float(np.asarray(etc["recordingtime"]).reshape(-1)[0])
    else:
        beg_time = _now_mff_daynum()
    time_zone = _as_str(etc["timezone"]) if "timezone" in etc else "00:00"
    srate = float(eeg["srate"])
    multiplier = 24.0 * 60.0 * 60.0 * srate

    events = _as_struct_list(eeg.get("event"))
    has_name = bool(events) and "name" in events[0]
    has_tracktype = bool(events) and "tracktype" in events[0]
    has_backup = bool(events) and "mffkeysbackup" in events[0]

    if has_name:
        all_names = [_matlab_num2str(ev.get("name", "")) for ev in events]
        unique_names = sorted(set(all_names))
    else:
        all_names = []
        unique_names = [""]

    base_name = "Events_exported_from_EEGLAB.xml"
    for i_file, uname in enumerate(unique_names, start=1):
        if len(unique_names) > 1:
            out_path = folder / f"{base_name[:-4]}_{i_file}.xml"
            ind_events = [idx for idx, nm in enumerate(all_names) if nm == uname]
            track_type = _as_str(events[ind_events[0]].get("tracktype", "")) if (has_tracktype and ind_events) else ""
        else:
            out_path = folder / base_name
            ind_events = list(range(len(events)))
            track_type = _as_str(events[0].get("tracktype", "")) if (has_tracktype and events) else ""

        if not events or not ind_events:
            continue
        if all(_as_str(events[idx].get("type", "")) == "boundary" for idx in ind_events):
            continue

        # Issue #65: mff_exportevents.m writes events(1).name as the track name for every file.
        track_name = _as_str(events[0].get("name", "")) if (has_name and uname != "") else ""

        add_latency = 0.0
        ev_nodes: list[Any] = []
        for idx, ev in enumerate(events):
            ev_type = _as_str(ev.get("type", ""))
            if ev_type.lower() == "boundary":
                add_latency += _num_or_zero(ev.get("duration"))
                continue

            if not has_name or all_names[idx].lower() == uname.lower():
                code = _as_str(ev["code"]) if "code" in ev else _matlab_num2str(ev.get("type", ""))
                desc = _as_str(ev.get("description", "")) if "description" in ev else ""
                # MATLAB passes duration directly to Java setDuration(long).
                duration = _num_or_zero(ev.get("duration"))
                dur_int = 0 if np.isnan(duration) else int(duration)
                label = _as_str(ev.get("label", "")) if "label" in ev else ""
                src = _as_str(ev.get("sourcedevice", "")) if "sourcedevice" in ev else ""

                key_children: list[Any] = []
                if has_backup:
                    bstr = _as_str(ev.get("mffkeysbackup", ""))
                    if bstr:
                        key_children = _build_key_nodes(parse_mffkeysbackup(bstr))

                real_lat = (float(ev["latency"]) + add_latency) / multiplier + beg_time
                beg_str = mff_encodetime(real_lat, time_zone)

                # Issue #67: relativebegintime is not set on export; Java writes 0.
                ev_nodes.append(
                    (
                        "event",
                        None,
                        [
                            ("beginTime", None, beg_str),
                            ("relativeBeginTime", None, "0"),
                            ("duration", None, str(dur_int)),
                            ("code", None, code),
                            *[node for field, node in (
                                ("label", ("label", None, label)),
                                ("description", ("description", None, desc)),
                                ("sourcedevice", ("sourceDevice", None, src)),
                            ) if field in ev],
                            ("segmentationEvent", None, "false"),
                            ("keys", None, key_children),
                        ],
                    )
                )

        root_children: list[Any] = []
        if has_name and uname:
            root_children.append(("name", None, track_name))
        if track_type:
            root_children.append(("trackType", None, track_type))
        root_children.extend(ev_nodes)
        xml_bytes = serialize_java_xml("eventTrack", "http://www.egi.com/event_mff", root_children)
        out_path.write_bytes(xml_bytes)
