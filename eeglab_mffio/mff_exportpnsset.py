"""Port of mff_exportpnsset.m: write MFF pnsSet.xml."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from eeglab_mffio._xml import serialize_java_xml
from eeglab_mffio.mff_exportsubject import _as_str, _as_struct_list


def mff_exportpnsset(eeg: dict[str, Any], mff_file: str | os.PathLike[str]) -> None:
    """Write ``pnsSet.xml`` for PNS channels in ``EEG['chanlocs']``."""
    chanlocs = _as_struct_list(eeg.get("chanlocs"))
    if not chanlocs or "type" not in chanlocs[0]:
        return

    # Issue #68: only PNS channels retained in EEG.chanlocs are written back to pnsSet.xml.
    pns_chans = [ch for ch in chanlocs if _as_str(ch.get("type", "")).lower() == "pns"]
    if not pns_chans:
        return

    sensor_nodes: list[Any] = []
    for i_chan, ch in enumerate(pns_chans, start=1):
        sensor_nodes.append(
            (
                "sensor",
                None,
                [
                    ("name", None, _as_str(ch.get("labels", ""))),
                    ("number", None, str(i_chan)),
                    ("psgType", None, "0"),
                    ("mapping", None, "0"),
                    ("samplingRate", None, "0"),
                ],
            )
        )

    xml_bytes = serialize_java_xml(
        "PNSSet",
        "http://www.egi.com/pnsSet_mff",
        [("sensors", None, sensor_nodes)],
    )
    (Path(mff_file) / "pnsSet.xml").write_bytes(xml_bytes)
