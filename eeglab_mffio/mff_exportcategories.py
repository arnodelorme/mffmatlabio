"""Port of mff_exportcategories.m: write MFF categories.xml for epoched datasets."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np

from eeglab_mffio._xml import serialize_java_xml
from eeglab_mffio.mff_encodetime import _matlab_round
from eeglab_mffio.mff_exportepochs import _num_or_zero
from eeglab_mffio.mff_exportsubject import _as_str, _as_struct_list, _is_empty_val
from eeglab_mffio.mff_importkeys import parse_mffkeysbackup


def _eeg_point2lat(
    lat_array: list[float],
    epoch_array: list[float],
    srate: float,
    xmin: float,
    xmax: float,
) -> list[float]:
    """Port of private/eeg_point2lat.m with 1e-9 rounding."""
    pnts = (xmax - xmin) * srate + 1.0
    out: list[float] = []
    for lat, ep in zip(lat_array, epoch_array):
        val = (lat - (ep - 1.0) * pnts - 1.0) / srate + xmin
        out.append(_matlab_round(val * 1e9) * 1e-9)
    return out


def _build_key_nodes(keys: list[dict[str, str]]) -> list[Any]:
    nodes: list[Any] = []
    for k in keys:
        dtype = k.get("datatype", "")
        attrs = {"dataType": dtype} if dtype != "" else {"dataType": "string"}
        nodes.append(
            (
                "key",
                None,
                [
                    ("keyCode", None, k.get("code", "")),
                    ("description", None, k.get("description", "")),
                    ("data", attrs, k.get("data", "")),
                ],
            )
        )
    return nodes


def mff_exportcategories(
    eeg: dict[str, Any],
    mff_file: str | os.PathLike[str],
) -> list[int]:
    """Write ``categories.xml`` and return 0-based indices of time-locking events."""
    trials = int(eeg.get("trials", 1))
    # Issue #66: a single-epoch dataset has trials == 1, so categories.xml is not exported.
    if trials == 1:
        return []

    events = _as_struct_list(eeg.get("event"))
    if not events:
        return []

    srate = float(eeg["srate"])
    xmin = float(np.asarray(eeg["xmin"]).reshape(-1)[0])
    xmax = float(np.asarray(eeg["xmax"]).reshape(-1)[0])
    pnts = float(eeg["pnts"])

    lats = [float(ev["latency"]) for ev in events]
    epochs = [float(ev.get("epoch", 1)) for ev in events]
    event_lat = [abs(v) for v in _eeg_point2lat(lats, epochs, srate, xmin, xmax)]

    indtle = [i for i, val in enumerate(event_lat) if val == 0.0]
    if len(indtle) < trials:
        indtle = [i for i, val in enumerate(event_lat) if val < 0.02]
        if len(indtle) != trials and "begintime" in events[0]:
            indtle = [i for i, ev in enumerate(events) if _is_empty_val(ev.get("begintime"))]

    tle_events = [events[i] for i in indtle]
    has_backup = bool(tle_events) and "mffkeysbackup" in tle_events[0]
    srate_round = _matlab_round(srate)

    unique_types = sorted({_as_str(ev.get("type", "")) for ev in tle_events})
    cat_nodes: list[Any] = []
    epoch_len_ref: int | None = None

    for utype in unique_types:
        matching = [ev for ev in tle_events if _as_str(ev.get("type", "")) == utype]
        if not matching:
            continue
        seg_nodes: list[Any] = []
        for ev in matching:
            ep_idx = float(ev.get("epoch", 1))
            lat = float(ev["latency"])
            dur = _num_or_zero(ev.get("duration"))

            beg_us = int(_matlab_round((ep_idx - 1.0) * pnts / srate_round * 1000000.0))
            end_us = int(_matlab_round(ep_idx * pnts / srate_round * 1000000.0))
            evt_beg_us = int(_matlab_round((lat - 1.0) / srate_round * 1000000.0))
            # MATLAB rounds the end time before Java converts NaN to zero.
            evt_end_us = 0 if np.isnan(dur) else int(_matlab_round((lat - 1.0 + dur) / srate_round * 1000000.0))

            seg_name = "Average" if has_backup else _as_str(ev.get("type", ""))
            # Java distinguishes an empty char row (status="") from numeric [] (no attribute).
            status = ev.get("status")
            attrs = None
            if not _is_empty_val(status) or np.asarray(status).dtype.kind in "US":
                attrs = {"status": _as_str(status)}

            # Issue #67: clockstarttime on category segments is not written on export.
            seg_children: list[Any] = [
                ("name", None, seg_name),
                ("beginTime", None, str(beg_us)),
                ("endTime", None, str(end_us)),
                ("evtBegin", None, str(evt_beg_us)),
                ("evtEnd", None, str(evt_end_us)),
            ]
            if has_backup:
                backup_str = _as_str(ev.get("mffkeysbackup", ""))
                if backup_str:
                    parsed_keys = parse_mffkeysbackup(backup_str)
                    if parsed_keys:
                        seg_children.append(("keys", None, _build_key_nodes(parsed_keys)))

            ep_len_tmp = end_us - beg_us
            if epoch_len_ref is None:
                epoch_len_ref = ep_len_tmp
            elif epoch_len_ref != ep_len_tmp:
                raise ValueError("Epoch length export error")

            seg_nodes.append(("seg", attrs, seg_children))

        cat_nodes.append(
            (
                "cat",
                None,
                [
                    ("name", None, _as_str(matching[0].get("type", ""))),
                    ("segments", None, seg_nodes),
                ],
            )
        )

    xml_bytes = serialize_java_xml("categories", "http://www.egi.com/categories_mff", cat_nodes)
    (Path(mff_file) / "categories.xml").write_bytes(xml_bytes)
    return indtle
