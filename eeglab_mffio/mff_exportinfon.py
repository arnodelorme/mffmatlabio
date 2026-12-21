"""Port of mff_exportinfon.m: write MFF info1.xml and info2.xml."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from eeglab_mffio._xml import serialize_java_xml
from eeglab_mffio.mff_exportsubject import _as_str


def mff_exportinfon(
    eeg: dict[str, Any],
    mff_file: str | os.PathLike[str],
    index: int,
) -> None:
    """Write ``info<index>.xml`` matching ``mff_exportinfon.m``."""
    infon_key = f"info{index}"
    etc = eeg.get("etc") if isinstance(eeg.get("etc"), dict) else {}
    infon_struct = etc.get(infon_key) if isinstance(etc.get(infon_key), dict) else None
    tmp_info = (
        infon_struct.get("infoNFileTypeInformation")
        if isinstance(infon_struct, dict)
        and isinstance(infon_struct.get("infoNFileTypeInformation"), dict)
        else None
    )

    is_eeg_type = index == 1 and not (tmp_info is not None and "pnsSetName" in tmp_info)

    montage_name: str | None = None
    sensor_layout_name: str | None = None
    reference_scheme: str | None = None
    pns_set_name: str | None = None

    if infon_struct is not None:
        if tmp_info is not None:
            if "montageName" in tmp_info:
                montage_name = _as_str(tmp_info["montageName"])
            if "sensorLayoutName" in tmp_info:
                sensor_layout_name = _as_str(tmp_info["sensorLayoutName"])
            if "referenceScheme" in tmp_info:
                reference_scheme = _as_str(tmp_info["referenceScheme"])
            if "pnsSetName" in tmp_info:
                pns_set_name = _as_str(tmp_info["pnsSetName"])
        else:
            if index == 1:
                montage_name = "EEGLAB exported montage"
            else:
                pns_set_name = "EEGLAB exported PNS channels"
    else:
        if is_eeg_type:
            montage_name = "EEGLAB exported montage"

    if is_eeg_type:
        inner: list[Any] = [("EEGFile", None, None)]
        if sensor_layout_name:
            inner.append(("sensorLayoutName", None, sensor_layout_name))
        if montage_name:
            inner.append(("montageName", None, montage_name))
        if reference_scheme:
            inner.append(("referenceScheme", None, reference_scheme))
        fdt_child = ("EEG", None, inner)
    else:
        inner_pns: list[Any] = [("PNSDataFile", None, None)]
        if pns_set_name is not None:
            inner_pns.append(("pnsSetName", None, pns_set_name))
        fdt_child = ("PNSData", None, inner_pns)

    gen_nodes: list[Any] = [("fileDataType", None, [fdt_child])]
    if infon_struct is not None and "ChannelStatus" in infon_struct:
        cs = infon_struct["ChannelStatus"]
        if isinstance(cs, dict) and cs.get("channels"):
            ch_text = " ".join(str(int(c)) for c in cs["channels"])
            exclusion = str(cs.get("exclusion", "badChannels"))
            gen_nodes.append(
                ("channelStatus", None, [("channels", {"exclusion": exclusion}, ch_text)])
            )

    xml_bytes = serialize_java_xml(
        "dataInfo",
        "http://www.egi.com/info_n_mff",
        [("generalInformation", None, gen_nodes)],
    )
    (Path(mff_file) / f"{infon_key}.xml").write_bytes(xml_bytes)
