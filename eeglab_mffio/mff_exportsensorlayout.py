"""Port of mff_exportsensorlayout.m: write MFF sensorLayout.xml."""

from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
from typing import Any

import numpy as np

from eeglab_mffio._xml import serialize_java_xml
from eeglab_mffio.mff_encodetime import _matlab_round
from eeglab_mffio.mff_exportcoordinates import _format_java_float
from eeglab_mffio.mff_exportsubject import _as_str, _as_struct_list, _is_empty_val


def _int_str(val: Any) -> str:
    return str(int(_matlab_round(float(np.asarray(val).reshape(-1)[0]))))


def _num_array_vals(val: Any) -> list[int]:
    if _is_empty_val(val):
        return []
    arr = np.asarray(val, dtype=np.float64).reshape(-1)
    return [int(_matlab_round(float(x))) for x in arr]


def mff_exportsensorlayout(eeg: dict[str, Any], mff_file: str | os.PathLike[str]) -> None:
    """Write ``sensorLayout.xml`` matching ``mff_exportsensorlayout.m``."""
    etc = eeg.get("etc") if isinstance(eeg.get("etc"), dict) else {}
    layout_in = etc.get("layout")
    if _is_empty_val(layout_in) or not isinstance(layout_in, dict):
        return

    mat_struct = deepcopy(layout_in)
    sensors = _as_struct_list(mat_struct.get("sensors"))
    chanlocs = _as_struct_list(eeg.get("chanlocs"))
    n_data_rows = int(np.asarray(eeg["data"]).shape[0])

    if len(sensors) != len(chanlocs):
        if not chanlocs or "type" not in chanlocs[0] or _as_str(chanlocs[0].get("type", "")) == "":
            current_chans = set(range(1, n_data_rows + 1))
        else:
            eeg_labels = [
                _as_str(ch.get("labels", ""))
                for ch in chanlocs
                if _as_str(ch.get("type", "")).lower() == "eeg"
            ]
            try:
                parsed: list[int] = []
                for lbl in eeg_labels:
                    tail = lbl[1:].strip()
                    if not tail:
                        raise ValueError("Empty channel index")
                    parsed.append(int(float(tail)))
                current_chans = set(parsed)
            except ValueError:
                current_chans = set(range(1, n_data_rows + 1))

        for sens in sensors:
            s_num = int(_matlab_round(float(sens["number"])))
            s_type = int(_matlab_round(float(sens["type"])))
            if s_num in current_chans:
                # Issue #71: overwrites retained reference sensor type (1) with 0.
                sens["type"] = 0.0
            elif s_type == 0:
                sens["type"] = 2.0

    sensor_nodes: list[Any] = []
    for sens in sensors:
        sensor_nodes.append(
            (
                "sensor",
                None,
                [
                    ("name", None, _as_str(sens.get("name", ""))),
                    ("number", None, _int_str(sens.get("number", 0))),
                    ("type", None, _int_str(sens.get("type", 0))),
                    ("x", None, _format_java_float(float(sens.get("x", 0.0)))),
                    ("y", None, _format_java_float(float(sens.get("y", 0.0)))),
                    ("z", None, _format_java_float(float(sens.get("z", 0.0)))),
                    ("identifier", None, _int_str(sens.get("identifier", 0))),
                ],
            )
        )

    root_children: list[Any] = [
        ("name", None, _as_str(mat_struct.get("name", ""))),
        ("sensors", None, sensor_nodes),
    ]

    threads = _as_struct_list(mat_struct.get("threads"))
    if threads:
        thread_nodes = [
            ("thread", None, f"{_int_str(th['first'])},{_int_str(th['second'])}")
            for th in threads
        ]
        root_children.append(("threads", None, thread_nodes))

    tilings = _as_struct_list(mat_struct.get("tilingsets"))
    if tilings:
        ts_nodes = [
            ("tilingSet", None, " ".join(str(v) for v in _num_array_vals(ts.get("value"))))
            for ts in tilings
        ]
        root_children.append(("tilingSets", None, ts_nodes))

    neighbors = _as_struct_list(mat_struct.get("neighbors"))
    if neighbors:
        nbr_nodes = [
            (
                "ch",
                {"n": _int_str(nb["channelnumber"])},
                " ".join(str(v) for v in _num_array_vals(nb.get("neighbors"))),
            )
            for nb in neighbors
        ]
        root_children.append(("neighbors", None, nbr_nodes))

    root_children.append(("originalLayout", None, _as_str(mat_struct.get("originallayout", ""))))

    xml_bytes = serialize_java_xml(
        "sensorLayout",
        "http://www.egi.com/sensorLayout_mff",
        root_children,
    )
    (Path(mff_file) / "sensorLayout.xml").write_bytes(xml_bytes)
