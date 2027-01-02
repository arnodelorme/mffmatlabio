"""Port of mff_import.m: import an EGI MFF folder into an EEGPrep dataset dictionary."""

from __future__ import annotations

from copy import deepcopy
import math
import os
from pathlib import Path
from typing import Any

from eegprep.functions.adminfunc.eeg_checkchanlocs import eeg_checkchanlocs
from eegprep.functions.adminfunc.eeg_checkset import eeg_checkset
from eegprep.functions.popfunc.eeg_emptyset import eeg_emptyset
from eegprep.functions.popfunc.pop_chanedit import pop_chanedit
import numpy as np

from eeglab_mffio.mff_encodetime import _matlab_round
from eeglab_mffio.mff_importcategories import _homogenize_struct_list, mff_importcategories
from eeglab_mffio.mff_importcoordinates import _cart2all, mff_importcoordinates
from eeglab_mffio.mff_importepochs import mff_importepochs
from eeglab_mffio.mff_importevents import mff_importevents
from eeglab_mffio.mff_importinfo import mff_importinfo
from eeglab_mffio.mff_importinfon import mff_importinfon
from eeglab_mffio.mff_importpnsset import mff_importpnsset
from eeglab_mffio.mff_importsensorlayout import mff_importsensorlayout
from eeglab_mffio.mff_importsignal import mff_importsignal
from eeglab_mffio.mff_importsubject import mff_importsubject


_MATLAB_EEG_KEY_ORDER = (
    "setname",
    "filename",
    "filepath",
    "subject",
    "group",
    "condition",
    "session",
    "comments",
    "nbchan",
    "trials",
    "pnts",
    "srate",
    "xmin",
    "xmax",
    "times",
    "data",
    "icaact",
    "icawinv",
    "icasphere",
    "icaweights",
    "icachansind",
    "chanlocs",
    "urchanlocs",
    "chaninfo",
    "ref",
    "event",
    "urevent",
    "eventdescription",
    "epoch",
    "epochdescription",
    "reject",
    "stats",
    "specdata",
    "specicaact",
    "splinefile",
    "icasplinefile",
    "dipfit",
    "history",
    "saved",
    "etc",
)


def _is_empty_field(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str):
        return val == ""
    if isinstance(val, np.ndarray):
        return val.size == 0
    return False


def _check_event_consistency(eeg: dict[str, Any]) -> dict[str, Any]:
    # private/eeg_checkset.m:366 replaces empty text event types with 'empty'.
    for ev in eeg["event"]:
        if _is_empty_field(ev.get("type")):
            ev["type"] = "empty"
        # Incomplete MFF category records can have [] in a text status field (case 32).
        if "status" in ev and _is_empty_field(ev["status"]):
            ev["status"] = ""
    return eeg_checkset(eeg, "eventconsistency")


def _homogenize_matlab_structs(items: list[dict[str, Any]], empty_arr: np.ndarray) -> list[dict[str, Any]]:
    """Fill missing struct fields with 0x0 float64 [], matching MATLAB struct(end+1).fld = val."""
    if not items:
        return items
    ordered_keys: list[str] = []
    seen: set[str] = set()
    for item in items:
        for key in item.keys():
            if key not in seen:
                seen.add(key)
                ordered_keys.append(key)
    return [{key: item.get(key, empty_arr) for key in ordered_keys} for item in items]


def _is_scalar_num(val: Any) -> bool:
    if val is None or isinstance(val, (bool, str)):
        return False
    if isinstance(val, np.ndarray):
        return val.size == 1 and val.dtype.kind in "iuf"
    return isinstance(val, (int, float, np.number))


def _rotate_nosedir_to_plus_x(eeg: dict[str, Any]) -> dict[str, Any]:
    """Rotate channel and fiducial coordinates to +X as private/eeg_checkset.m:1074 does.

    EEGPrep's eeg_checkset omits nose-direction rotation unless eeg_checkchanlocs is
    called, and EEGPrep's eeg_checkchanlocs skips rotation when PNS channels lack X/Y.
    """
    chaninfo = eeg.get("chaninfo")
    raw_locs = eeg.get("chanlocs")
    chanlocs = list(raw_locs) if raw_locs is not None else []
    if not isinstance(chaninfo, dict) or not chanlocs:
        return eeg
    direction = str(chaninfo.get("nosedir", "+X")).strip()
    rot_map = {"+y": 270.0, "-x": 180.0, "-y": 90.0}
    rotate = rot_map.get(direction.lower())
    if rotate is None:
        return eeg
    if not all(all(k in ch for k in ("X", "Y", "theta", "sph_theta")) for ch in chanlocs):
        return eeg

    _, info, chans = eeg_checkchanlocs(chanlocs, {**chaninfo, "nosedir": "+X"})
    rotategrad = rotate / 180.0 * math.pi
    cosine, sine = math.cos(-rotategrad), math.sin(-rotategrad)
    for ch in chans:
        if _is_scalar_num(ch.get("X")) and _is_scalar_num(ch.get("Y")):
            # MATLAB rounds each product before adding. Complex multiplication can fuse them.
            x, y = float(ch["X"]), float(ch["Y"])
            ch["Y"] = y * cosine - x * sine
            ch["X"] = y * sine + x * cosine
        if _is_scalar_num(ch.get("theta")):
            th = float(ch["theta"]) - rotate
            if th < -180.0:
                th += 360.0
            ch["theta"] = th
        if _is_scalar_num(ch.get("sph_theta")):
            sth = float(ch["sph_theta"]) + rotate
            if sth > 180.0:
                sth -= 360.0
            ch["sph_theta"] = sth

    info.pop("nodatchans", None)
    info["originalnosedir"] = direction
    info["nosedir"] = "+X"
    data_locs, new_info, _ = eeg_checkchanlocs(chans, info)
    eeg["chanlocs"] = data_locs
    eeg["chaninfo"] = new_info
    return eeg


def _resolve_mff_path(mff_file: str | os.PathLike[str]) -> Path:
    raw = Path(mff_file)
    if not raw.is_absolute():
        candidate = Path.cwd() / raw
        if candidate.exists():
            return candidate.resolve()
    return raw.resolve() if raw.exists() else raw


def mff_import(
    mff_file: str | os.PathLike[str],
    correct_events: bool | int = False,
    *,
    check_event_consistency: bool = True,
) -> dict[str, Any]:
    """Import an MFF recording folder into an EEGPrep dataset dictionary.

    Follows ``mff_import.m`` 5.1 line by line for calibration, PNS channels,
    epoch boundaries, event latencies, and time zero.
    """
    folder = _resolve_mff_path(mff_file)

    # 1. Import binary signal blocks
    float_data, all_data_size, srate_arr, nchans = mff_importsignal(folder)
    if not float_data:
        raise ValueError("signal1.bin holds no complete block")

    npns = int(nchans[1])
    n_channels = int(float_data[0].shape[0])
    block_samples = np.asarray([blk.shape[1] for blk in float_data], dtype=np.float64)
    if not np.array_equal(all_data_size / n_channels / 4.0, block_samples) and not np.array_equal(
        all_data_size / (n_channels + 1) / 4.0, block_samples
    ):
        raise ValueError("Block sample size problem")

    block_samples_cum = np.concatenate(([0], np.cumsum(block_samples.astype(np.int64))))
    total_samples = int(block_samples_cum[-1])
    base = float_data[0].base
    if isinstance(base, np.ndarray) and base.shape == (n_channels, total_samples):
        merged_data = base
    else:
        merged_data = np.hstack(float_data)

    eeg = eeg_emptyset()
    eeg["setname"] = Path(mff_file).stem
    eeg["nbchan"] = int(n_channels)
    eeg["data"] = merged_data
    eeg["trials"] = 1
    eeg["srate"] = float(srate_arr[0])
    eeg["pnts"] = int(merged_data.shape[1])
    eeg["xmin"] = 0.0
    eeg["xmax"] = 1.0
    eeg["saved"] = "no"
    eeg = eeg_checkset(eeg)
    if eeg["data"].dtype != np.float32:
        eeg["data"] = np.asarray(eeg["data"], dtype=np.float32)

    # 2. Scale signal with GCAL calibration values (issue #59: single * double -> single)
    empty_arr = np.empty((0, 0), dtype=np.float64)
    info1 = mff_importinfon(folder, 1)
    info2 = mff_importinfon(folder, 2)
    if "calibration" in info1:
        cal1 = info1["calibration"]
        for i_chan in range(len(cal1)):
            row = eeg["data"][i_chan]
            np.copyto(row, (row.astype(np.float64) * float(cal1[i_chan])).astype(np.float32))
    if "calibration" in info2:
        cal2 = info2["calibration"]
        start_idx = eeg["data"].shape[0] - len(cal2)
        for i_chan in range(len(cal2)):
            row = eeg["data"][start_idx + i_chan]
            np.copyto(row, (row.astype(np.float64) * float(cal2[i_chan])).astype(np.float32))

    info1["calibration"] = empty_arr
    info2["calibration"] = empty_arr
    eeg["etc"]["info1"] = info1
    if info2 and len(info2) > 1:
        eeg["etc"]["info2"] = info2

    # 3. Import info.xml, sensorLayout.xml, subject.xml
    info, begtime = mff_importinfo(folder)
    layout, _ = mff_importsensorlayout(folder)
    subject = mff_importsubject(folder)
    eeg["etc"]["timezone"] = info["timezone"]
    eeg["etc"]["recordingtime"] = info["recordtimematlab"]
    eeg["etc"]["mffversion"] = float(info["version"])
    eeg["etc"]["layout"] = layout
    eeg["etc"]["subject"] = subject
    if isinstance(subject, dict) and isinstance(subject.get("fields"), list):
        for fld in subject["fields"]:
            if fld.get("name") == "localIdentifier":
                eeg["subject"] = fld.get("data", "")
                break

    # 4. Import coordinates.xml and pnsSet.xml
    chanlocs, ref_list, _ = mff_importcoordinates(folder)
    eeg["chanlocs"] = chanlocs
    eeg["ref"] = " ".join(ref_list) or "common"
    eeg["urchanlocs"] = deepcopy(chanlocs) if chanlocs else empty_arr

    pnschans, _ = mff_importpnsset(folder)
    if len(pnschans) != npns and not (
        len(pnschans) == eeg["data"].shape[0] and len(eeg["chanlocs"]) == 0
    ):
        if len(pnschans) == npns + 1:
            pnschans = pnschans[:-1]
        else:
            raise ValueError(
                "Number of PNS raw data channels is not equal to number of PNS channels"
            )

    if len(eeg["chanlocs"]) > 0:
        eeg = eeg_checkchanlocs(eeg)
        n_channels = len(eeg["chanlocs"])

    chan_list = list(eeg["chanlocs"]) if len(eeg["chanlocs"]) > 0 else []
    if pnschans:
        if not chan_list and len(pnschans) == eeg["data"].shape[0]:
            chan_list = [dict(ch) for ch in pnschans]
        else:
            if not chan_list:
                chan_list = [
                    {"labels": f"E{i_chan}", "type": "EEG"}
                    for i_chan in range(1, n_channels + 1)
                ]
            for i_chan in range(npns):
                chan_list.append(
                    {
                        "labels": pnschans[i_chan]["labels"],
                        "type": pnschans[i_chan]["type"],
                    }
                )
        eeg["chanlocs"] = _homogenize_struct_list(chan_list)

    if len(eeg["chanlocs"]) == eeg["data"].shape[0]:
        if not chanlocs and pnschans:
            # The private channel check also fills empty location fields for PNS-only data.
            for ch in eeg["chanlocs"]:
                for field in ("theta", "radius", "X", "Y", "Z", "sph_theta", "sph_phi",
                              "sph_radius", "ref", "urchan"):
                    ch.setdefault(field, None)
        eeg = pop_chanedit(eeg, "nosedir", "+Y")
        eeg = _rotate_nosedir_to_plus_x(eeg)
    if not isinstance(eeg.get("chaninfo"), dict):
        eeg["chaninfo"] = {}
    eeg["chaninfo"]["filename"] = "egimff"

    # 5. Import events, epochs, and categories
    events, newtimezone = mff_importevents(folder, begtime, float(eeg["srate"]), correct_events)
    if newtimezone and eeg["etc"]["timezone"] != newtimezone:
        raise ValueError("Time zone issue")

    cont = mff_importepochs(folder, info["version"])
    cat = mff_importcategories(folder, info["version"])

    if cont:
        all_epoch_len = [ep["endtime"] - ep["begintime"] for ep in cont]
        if len(set(all_epoch_len)) > 1:
            cat = []

    srate = float(eeg["srate"])
    if cat:
        total_segments = sum(len(c["trials"]) for c in cat)
        if total_segments != len(cont):
            raise ValueError('The number of "segments" do not match the number of epochs')

        epoch_len = cont[0]["endtime"] - cont[0]["begintime"]
        eeg["xmin"] = -(cat[0]["trials"][0]["eventbegin"] - cat[0]["trials"][0]["begintime"]) / 1000000.0
        eeg["pnts"] = int(_matlab_round(epoch_len / 1000000.0 * srate))
        last_ori_event_index = len(events)

        # Reproduce mff_import.m lines 279-295 literally, including its catch-block
        # catCont(end+1).(field) loop when categories have dissimilar key fields.
        cat_cont_raw: list[dict[str, Any]] = []
        current_key_set: set[str] | None = None
        for c in cat:
            cat_tmp: list[dict[str, Any]] = []
            for tr in c["trials"]:
                tr_copy = deepcopy(tr)
                # Ensure 'name' is present (c['trials'] already starts with 'name').
                tr_copy["name"] = c["name"]
                cat_tmp.append(tr_copy)
            if not cat_tmp:
                continue
            tmp_keys = list(cat_tmp[0].keys())
            tmp_key_set = set(tmp_keys)
            if current_key_set is None or current_key_set == tmp_key_set:
                cat_cont_raw.extend(cat_tmp)
                current_key_set = tmp_key_set if current_key_set is None else current_key_set
            else:
                for tr_item in cat_tmp:
                    for fld in tmp_keys:
                        cat_cont_raw.append({fld: tr_item[fld]})
                current_key_set |= tmp_key_set

        cat_cont_full = _homogenize_matlab_structs(cat_cont_raw, empty_arr)
        beg_values = np.asarray(
            [float(t["begintime"]) for t in cat_cont_full if _is_scalar_num(t.get("begintime"))],
            dtype=np.float64,
        )
        cat_order = np.argsort(beg_values, kind="stable")
        cat_cont = [cat_cont_full[int(i)] for i in cat_order]

        excluded_trial_fields = {"name", "begintime", "endtime", "eventbegin", "eventend"}
        for i_bound in range(len(cont)):
            trial = cat_cont[i_bound]
            if _is_scalar_num(trial.get("eventend")) and _is_scalar_num(trial.get("eventbegin")):
                ev_dur: Any = (
                    (float(trial["eventend"]) - float(trial["eventbegin"])) / 1000000.0 * srate
                )
            else:
                ev_dur = empty_arr
            new_ev: dict[str, Any] = {
                "type": trial["name"],
                "latency": -float(eeg["xmin"]) * srate + 1.0 + float(eeg["pnts"]) * i_bound,
                "duration": ev_dur,
                "epoch": i_bound + 1,
            }
            # MATLAB setdiff(fields(trial), ...) returns remaining field names sorted in ASCII order.
            for fld in sorted(k for k in trial.keys() if k not in excluded_trial_fields):
                new_ev[fld] = trial[fld]
            events.append(new_ev)

            cont[i_bound]["samplebeg"] = cont[i_bound]["begintime"] / 1000000.0 * srate
            cont[i_bound]["sampleend"] = cont[i_bound]["endtime"] / 1000000.0 * srate
            cont[i_bound]["samplelen"] = cont[i_bound]["sampleend"] - cont[i_bound]["samplebeg"]

        # Adjust track event latencies for a late first segment or gaps between segments
        if cont[0]["begintime"] != 0 or any(
            cont[i]["begintime"] - cont[i - 1]["endtime"] != 0 for i in range(1, len(cont))
        ):
            sample_begs = [float(ep["samplebeg"]) for ep in cont]
            for i_ev in range(last_ori_event_index):
                lat = float(events[i_ev]["latency"])
                inds = [idx for idx, sb in enumerate(sample_begs) if lat > sb]
                if inds:
                    last_idx = inds[-1]
                    correction = float(cont[last_idx]["samplebeg"]) - sum(
                        float(cont[k]["samplelen"]) for k in range(last_idx)
                    )
                    if correction:
                        events[i_ev]["latency"] = lat - correction

        for ev in events:
            ev["epoch"] = int(math.floor((float(ev["latency"]) + 0.000001) / float(eeg["pnts"])) + 1)
    else:
        if cont and cont[0]["begintime"] != 0:
            raise ValueError("First discontinuity does not start at time 0")
        for i_bound in range(1, len(cont)):
            if cont[i_bound - 1]["endtime"] != cont[i_bound]["begintime"]:
                event_duration = cont[i_bound]["begintime"] - cont[i_bound - 1]["endtime"]
                events.append(
                    {
                        "type": "boundary",
                        "duration": event_duration / 1000000.0 * srate,
                        "latency": cont[i_bound]["begintime"] / 1000000.0 * srate,
                    }
                )

    events = _homogenize_struct_list(events)
    eeg["event"] = events

    saved_xmin = float(eeg["xmin"])

    if len(eeg["event"]) > 0:
        if any(ev.get("latency", "") == "" or ev.get("latency") is None for ev in eeg["event"]):
            raise ValueError("Some empty event latency")
        latencies = np.asarray([float(ev["latency"]) for ev in eeg["event"]], dtype=np.float64)
        order = np.argsort(latencies, kind="stable")
        sorted_events = [eeg["event"][int(i)] for i in order]

        sub_latency = 0.0
        for ev in sorted_events:
            if str(ev.get("type", "")).lower() == "boundary":
                sub_latency += float(ev["duration"])
            ev["latency"] = float(ev["latency"]) - sub_latency
        eeg["event"] = sorted_events

        if check_event_consistency:
            eeg = _check_event_consistency(eeg)

    try:
        eeg = eeg_checkset(eeg)
    except Exception:
        eeg["pnts"] = int(eeg["data"].shape[1])
        eeg["trials"] = int(eeg["data"].shape[2]) if eeg["data"].ndim == 3 else 1

    # Match private/eeg_checkset.m:1118 (wipe mismatched chanlocs) and single-trial xmin.
    raw_chans = eeg.get("chanlocs")
    if raw_chans is not None and len(raw_chans) > 0 and len(raw_chans) != int(eeg["nbchan"]):
        eeg["chanlocs"] = []
        eeg["chaninfo"] = {}

    if npns and chanlocs and len(eeg["chanlocs"]):
        # With incomplete PNS locations private/eeg_checkchanlocs.m runs
        # cart2all again after rotation, restoring BESA angles on the full cap.
        for ch in [*eeg["chanlocs"], *eeg["chaninfo"].get("nodatchans", [])]:
            if _is_scalar_num(ch.get("X")):
                _cart2all(ch)
            else:
                ch["sph_theta_besa"] = ch["sph_phi_besa"] = None

    # private/eeg_checkset.m keeps this copy even if there is no ICA.
    eeg["chaninfo"]["icachansind"] = eeg["icachansind"]

    if int(eeg.get("trials", 1)) == 1 and saved_xmin != 0.0:
        eeg["xmin"] = saved_xmin
        eeg["xmax"] = saved_xmin + (int(eeg["pnts"]) - 1.0) / float(eeg["srate"])

    ev_list = eeg.get("event")
    if ev_list is not None and len(ev_list) > 0:
        n_ev_fields = len(ev_list[0])
        eeg["eventdescription"] = np.asarray([""] * n_ev_fields, dtype=object)
    else:
        eeg["eventdescription"] = np.empty((0,), dtype=object)

    if eeg["data"].dtype != np.float32:
        eeg["data"] = np.asarray(eeg["data"], dtype=np.float32)

    ordered: dict[str, Any] = {}
    for key in _MATLAB_EEG_KEY_ORDER:
        if key in eeg:
            ordered[key] = eeg[key]
    for key, val in eeg.items():
        if key not in ordered:
            ordered[key] = val
    return ordered
