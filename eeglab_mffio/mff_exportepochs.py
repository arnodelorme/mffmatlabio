"""Port of mff_exportepochs.m: write MFF epochs.xml."""

from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Any

import numpy as np

from eeglab_mffio._xml import serialize_java_xml
from eeglab_mffio.mff_encodetime import _matlab_round
from eeglab_mffio.mff_exportsubject import _as_struct_list


def _num_or_zero(val: Any) -> float:
    if val is None or isinstance(val, (bool, str)):
        return 0.0
    if isinstance(val, np.ndarray):
        if val.size == 0:
            return 0.0
        return float(val.reshape(-1)[0])
    return float(val)


def mff_exportepochs(eeg: dict[str, Any], mff_file: str | os.PathLike[str]) -> None:
    """Write ``epochs.xml`` matching ``mff_exportepochs.m``."""
    trials = int(eeg.get("trials", 1))
    pnts = int(eeg["pnts"])
    srate_round = _matlab_round(float(eeg["srate"]))
    events = _as_struct_list(eeg.get("event"))

    if trials == 1:
        bound_indices: list[int] = []
        if events and "type" in events[0] and isinstance(events[0]["type"], str):
            bound_indices = [i for i, ev in enumerate(events) if ev.get("type") == "boundary"]
        bound_samples = [float(events[i]["latency"]) for i in bound_indices]
        samples = [0.0, *bound_samples, float(pnts)]
        if events and "duration" in events[0] and bound_indices:
            raw_durs = [_num_or_zero(events[i].get("duration")) for i in bound_indices]
            cum = list(np.cumsum(np.asarray(raw_durs, dtype=np.float64)))
            durations = [0.0, *cum, cum[-1]]
        else:
            durations = [0.0] * len(samples)
    else:
        samples = [float(pnts * k) for k in range(trials + 1)]
        durations = [0.0] * len(samples)

    block = 1
    epoch_nodes: list[Any] = []
    for idx in range(1, len(samples)):
        beg_us = int(
            _matlab_round((samples[idx - 1] + durations[idx - 1]) / srate_round * 1000000.0)
        )
        end_us = int(
            _matlab_round((samples[idx] + durations[idx - 1]) / srate_round * 1000000.0)
        )
        block_inc = int(math.ceil((samples[idx] - samples[idx - 1]) / 65536.0))
        first_block = block
        last_block = block + block_inc - 1
        block += block_inc
        epoch_nodes.append(
            (
                "epoch",
                None,
                [
                    ("beginTime", None, str(beg_us)),
                    ("endTime", None, str(end_us)),
                    ("firstBlock", None, str(first_block)),
                    ("lastBlock", None, str(last_block)),
                ],
            )
        )

    xml_bytes = serialize_java_xml("epochs", "http://www.egi.com/epochs_mff", epoch_nodes)
    (Path(mff_file) / "epochs.xml").write_bytes(xml_bytes)
