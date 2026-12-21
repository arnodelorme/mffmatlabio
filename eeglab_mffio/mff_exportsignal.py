"""Port of mff_exportsignal.m: write MFF binary signal1.bin and signal2.bin."""

from __future__ import annotations

import os
from pathlib import Path
import struct
from typing import Any

import numpy as np

from eeglab_mffio.mff_encodetime import _matlab_round
from eeglab_mffio.mff_exportsubject import _as_str, _as_struct_list


def mff_exportsignal(eeg: dict[str, Any], mff_file: str | os.PathLike[str]) -> None:
    """Write ``signal1.bin`` (and ``signal2.bin`` for PNS channels) in version-1 blocks."""
    folder = Path(mff_file)
    nbchan = int(eeg["nbchan"])
    pnts = int(eeg["pnts"])
    trials = int(eeg.get("trials", 1))
    srate_int = int(_matlab_round(float(eeg["srate"])))

    chanlocs = _as_struct_list(eeg.get("chanlocs"))
    pns_chans: list[int] = []
    if chanlocs and "type" in chanlocs[0]:
        for idx, ch in enumerate(chanlocs):
            if _as_str(ch.get("type", "")).lower() == "pns":
                pns_chans.append(idx)

    all_indices = list(range(nbchan))
    if not pns_chans:
        targets: list[tuple[Path, list[int]]] = [(folder / "signal1.bin", all_indices)]
    else:
        pns_set = set(pns_chans)
        eeg_chans = [i for i in all_indices if i not in pns_set]
        if not eeg_chans:
            targets = [(folder / "signal1.bin", pns_chans)]
        else:
            targets = [
                (folder / "signal1.bin", eeg_chans),
                (folder / "signal2.bin", pns_chans),
            ]

    data = np.asarray(eeg["data"])
    if data.ndim == 3:
        # Reshape (nbchan, pnts, trials) -> (nbchan, pnts * trials) in trial order.
        data_2d = np.transpose(data, (0, 2, 1)).reshape(data.shape[0], -1)
    elif data.ndim == 2:
        data_2d = data
    else:
        data_2d = data.reshape(nbchan, -1)

    events = _as_struct_list(eeg.get("event"))
    if trials == 1:
        bound_lats: list[float] = []
        if events and "type" in events[0] and isinstance(events[0]["type"], str):
            for ev in events:
                if ev.get("type") == "boundary":
                    bound_lats.append(float(ev["latency"]))
        samples = [int(_matlab_round(x)) for x in [0.0, *bound_lats, float(pnts)]]
    else:
        samples = [pnts * k for k in range(trials + 1)]

    # Subdivide blocks larger than 65536 samples, matching MATLAB 0:65536:len.
    new_samples: list[int] = []
    for idx in range(len(samples) - 1):
        seg_len = samples[idx + 1] - samples[idx]
        if seg_len >= 0:
            tmp_samples = list(range(0, seg_len + 1, 65536))
        else:
            tmp_samples = []
        new_samples.extend(samples[idx] + t for t in tmp_samples)
    new_samples.append(samples[-1])
    samples = new_samples

    for bin_path, chan_indices in targets:
        n_chans = len(chan_indices)
        header_size = 20 + n_chans * 8
        freq_word = (srate_int << 8) | 32
        words_bytes = struct.pack(f"<{n_chans}I", *([freq_word] * n_chans))
        opt_zero = struct.pack("<i", 0)

        with bin_path.open("wb") as fh:
            for idx in range(1, len(samples)):
                s0 = samples[idx - 1]
                s1 = samples[idx]
                block_len = s1 - s0
                data_block_size = block_len * n_chans * 4
                offsets = [c * block_len * 4 for c in range(n_chans)]

                fh.write(struct.pack("<iiii", 1, header_size, data_block_size, n_chans))
                fh.write(struct.pack(f"<{n_chans}i", *offsets))
                fh.write(words_bytes)
                fh.write(opt_zero)
                if block_len > 0 and n_chans > 0:
                    chunk = np.asarray(data_2d[chan_indices, s0:s1], dtype="<f4", order="C")
                    fh.write(chunk.tobytes(order="C"))
