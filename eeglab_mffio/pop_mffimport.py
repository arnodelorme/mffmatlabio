"""Port of pop_mffimport.m: interactive and command-line EGI MFF importer for EEGPrep."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from eegprep.functions.adminfunc.eeg_checkset import eeg_checkset
from eegprep.functions.guifunc.inputgui import inputgui
from eegprep.functions.guifunc.spec import ControlSpec, DialogSpec
from eegprep.functions.popfunc.pop_saveset import pop_saveset
import numpy as np

from eeglab_mffio.mff_exportsubject import _as_str, _as_struct_list
from eeglab_mffio.mff_import import _check_event_consistency, mff_import
from eeglab_mffio.mff_importkeys import _matlab_str2str

_EXCLUDED_EVENT_FIELDS = frozenset({"type", "latency", "duration", "urevent", "epoch", "begintime"})


def pop_mffimport_dialog_spec(fields: list[str]) -> DialogSpec:
    """Select one or more fields to form the imported MFF event types."""
    lower_fields = [f.lower() for f in fields]
    default_index = lower_fields.index("code") + 1 if "code" in lower_fields else 1
    return DialogSpec(
        title="Choose event type field -- pop_mffimport()",
        function_name="pop_mffimport",
        help_text="pop_mffimport",
        eeglab_source="plugins/mffmatlabio/pop_mffimport.m",
        layout="supergui",
        geometry=((1,), (1,)),
        geomvert=(1, 3),
        controls=(
            ControlSpec("text", "Event type field:\n(you may select multiple)"),
            ControlSpec("listbox", "|".join(fields), tag="typefield", value=[default_index]),
        ),
    )


def _format_cell_of_strs(items: list[str]) -> str:
    return "{" + ",".join(_matlab_str2str(s) for s in items) + "}"


def pop_mffimport(
    filename: str | os.PathLike[str] | list[str | os.PathLike[str]] | tuple[str | os.PathLike[str], ...],
    typefield: str | list[str] | tuple[str, ...] = "code",
    savedata: int | bool = 0,
    correctevents: int | bool = 0,
    *,
    gui: bool = False,
    renderer: Any = None,
    return_com: bool = False,
) -> Any:
    """Import one or more EGI ``.mff`` folders into EEGPrep dataset dictionary(ies)."""
    is_multi = isinstance(filename, (list, tuple))
    file_list = [str(f) for f in filename] if is_multi else [str(filename)]
    if not file_list:
        return ([], "") if return_com else []

    chosen_fields: list[str] | None = None
    datasets: list[dict[str, Any]] = []

    for i_file, fp in enumerate(file_list):
        path = Path(fp)
        if not path.exists():
            raise ValueError(f"pop_mffimport: {path} does not exist.")

        eeg = mff_import(path, correctevents, check_event_consistency=False)
        events = _as_struct_list(eeg.get("event"))

        if i_file == 0:
            available = sorted({key for ev in events for key in ev.keys()} - _EXCLUDED_EVENT_FIELDS)
            if available and (gui or renderer is not None):
                result = inputgui(pop_mffimport_dialog_spec(available), renderer=renderer)
                if result is None:
                    empty_out: Any = [] if is_multi else {}
                    return (empty_out, "") if return_com else empty_out
                selected = np.atleast_1d(result["typefield"])
                chosen_fields = [available[int(idx) - 1] for idx in selected]
            else:
                if typefield == "" or typefield is None:
                    chosen_fields = []
                elif isinstance(typefield, str):
                    chosen_fields = [typefield]
                else:
                    chosen_fields = [str(f) for f in typefield]

        if chosen_fields and events:
            for ev in events:
                if _as_str(ev.get("type", "")).lower() != "boundary":
                    vals = [_as_str(ev.get(fld, "")) for fld in chosen_fields]
                    if any(v != "" for v in vals):
                        ev["type"] = "_".join(vals)
            eeg["event"] = events

        saved_xmin = float(eeg["xmin"])
        eeg = _check_event_consistency(eeg)
        eeg = eeg_checkset(eeg, "makeur")
        if len(eeg["event"]) > 0 and np.size(eeg.get("urevent", [])) == 0:
            for idx, ev in enumerate(eeg["event"]):
                ev["urevent"] = idx
            eeg["urevent"] = np.asarray(
                [
                    {k: v for k, v in ev.items() if k not in {"urevent", "epoch"}}
                    for ev in eeg["event"]
                ],
                dtype=object,
            )
        if int(eeg.get("trials", 1)) == 1 and saved_xmin != 0.0:
            eeg["xmin"] = saved_xmin
            eeg["xmax"] = saved_xmin + (int(eeg["pnts"]) - 1.0) / float(eeg["srate"])
            eeg["times"] = (
                np.arange(int(eeg["pnts"]), dtype=np.float64) / float(eeg["srate"]) + saved_xmin
            ) * 1000.0

        # EEGPrep uses None for missing coordinates. SET files require MATLAB
        # empty arrays, including the optional zero-based urchan index.
        for ch in [*eeg["chanlocs"], *eeg["chaninfo"].get("nodatchans", [])]:
            for key, value in ch.items():
                if value is None:
                    ch[key] = np.empty((0, 0))

        if savedata:
            set_out = f"{fp[:-4]}.set" if fp.lower().endswith(".mff") else f"{fp}.set"
            eeg = pop_saveset(eeg, set_out)

        eeg["saved"] = "justloaded"
        datasets.append(eeg)

    files_arg = _format_cell_of_strs(file_list)
    tf_arg = _format_cell_of_strs(chosen_fields) if chosen_fields else "''"
    sd_arg = int(bool(savedata))
    ce_arg = int(bool(correctevents))
    com = f"EEG = pop_mffimport({files_arg},{tf_arg},{sd_arg},{ce_arg});"

    for ds in datasets:
        hist = str(ds.get("history") or "").strip()
        ds["history"] = f"{hist}\n{com}".lstrip()

    out_eeg: Any = datasets if is_multi else datasets[0]
    return (out_eeg, com) if return_com else out_eeg
