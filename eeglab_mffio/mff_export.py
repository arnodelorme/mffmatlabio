"""Port of mff_export.m: export an EEGPrep dataset dictionary to an EGI MFF folder."""

from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
import shutil
from typing import Any

import numpy as np

from eeglab_mffio.mff_createmff import mff_createmff
from eeglab_mffio.mff_exportcategories import mff_exportcategories
from eeglab_mffio.mff_exportcoordinates import mff_exportcoordinates
from eeglab_mffio.mff_exportepochs import mff_exportepochs
from eeglab_mffio.mff_exportevents import _now_mff_daynum, mff_exportevents
from eeglab_mffio.mff_exportinfo import mff_exportinfo
from eeglab_mffio.mff_exportinfon import mff_exportinfon
from eeglab_mffio.mff_exportpnsset import mff_exportpnsset
from eeglab_mffio.mff_exportsensorlayout import mff_exportsensorlayout
from eeglab_mffio.mff_exportsignal import mff_exportsignal
from eeglab_mffio.mff_exportsubject import _as_str, _as_struct_list, _is_empty_val, mff_exportsubject


def _ensure_mff_suffix(output_file: str | os.PathLike[str]) -> Path:
    raw = str(output_file).rstrip("/\\")
    p = Path(raw)
    return p.parent / f"{p.stem}.mff"


def mff_export(eeg: dict[str, Any], output_file: str | os.PathLike[str]) -> None:
    """Export an EEGPrep dataset dictionary to an EGI ``.mff`` bundle folder."""
    out_path = _ensure_mff_suffix(output_file)
    work = deepcopy(eeg)
    if not isinstance(work.get("etc"), dict):
        work["etc"] = {}
    etc = work["etc"]

    # Reinsert removed channels as zeros with ChannelStatus metadata when layout & info2 exist.
    chaninfo = work.get("chaninfo") if isinstance(work.get("chaninfo"), dict) else {}
    removed = _as_struct_list(chaninfo.get("removedchans"))
    if "layout" in etc and not _is_empty_val(etc.get("layout")) and removed and "info2" in etc:
        chanlocs = _as_struct_list(work.get("chanlocs"))
        data = np.asarray(work["data"])
        bad1: list[int] = []
        bad2: list[int] = []
        for rm_ch in removed:
            lbl = _as_str(rm_ch.get("labels", ""))
            try:
                pos_insert = int(float(lbl[1:])) - 1  # 0-based
            except ValueError:
                pos_insert = data.shape[0]
            pos_insert = max(0, min(pos_insert, data.shape[0]))

            zero_row = np.zeros((1, *data.shape[1:]), dtype=data.dtype)
            data = np.concatenate((data[:pos_insert], zero_row, data[pos_insert:]), axis=0)
            chanlocs.insert(pos_insert, deepcopy(rm_ch))

            if _as_str(rm_ch.get("type", "")).lower() == "pns":
                pns_before = sum(
                    1 for c in chanlocs[:pos_insert] if _as_str(c.get("type", "")).lower() == "pns"
                )
                bad2.append(pns_before + 1)
            else:
                bad1.append(pos_insert + 1)

        work["data"] = data
        work["chanlocs"] = chanlocs
        work["nbchan"] = int(data.shape[0])
        if "info1" in etc and isinstance(etc["info1"], dict) and bad1:
            etc["info1"]["ChannelStatus"] = {"exclusion": "badChannels", "channels": bad1}
        if bad2:
            if "info2" in etc and isinstance(etc["info2"], dict):
                etc["info2"]["ChannelStatus"] = {"exclusion": "badChannels", "channels": bad2}
            elif "info1" in etc and isinstance(etc["info1"], dict):
                etc["info1"]["ChannelStatus"] = {"exclusion": "badChannels", "channels": bad2}

    if out_path.exists():
        shutil.rmtree(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    mff_createmff(out_path)
    if "recordingtime" not in etc or _is_empty_val(etc.get("recordingtime")):
        etc["recordingtime"] = _now_mff_daynum()
        etc["timezone"] = "00:00"

    mff_exportinfo(work, out_path)
    mff_exportsubject(work, out_path)
    mff_exportinfon(work, out_path, 1)
    if "info2" in etc and not _is_empty_val(etc.get("info2")):
        mff_exportinfon(work, out_path, 2)
    mff_exportsignal(work, out_path)

    indtle = set(mff_exportcategories(work, out_path))
    if indtle:
        work["event"] = [ev for idx, ev in enumerate(_as_struct_list(work.get("event"))) if idx not in indtle]

    mff_exportevents(work, out_path)
    mff_exportcoordinates(work, out_path)
    mff_exportsensorlayout(work, out_path)
    mff_exportpnsset(work, out_path)
    mff_exportepochs(work, out_path)
