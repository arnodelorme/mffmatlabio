"""Port of mff_importsignal.m: read MFF binary signal1.bin and signal2.bin blocks."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import struct
import warnings

import numpy as np

from eeglab_mffio._xml import find_mff_file


@dataclass(frozen=True)
class _BlockMeta:
    version: int
    header_size: int
    data_size: int
    n_signals: int
    n_samples: int
    data_offset: int
    offsets: tuple[int, ...]
    depths: tuple[int, ...]
    frequencies: tuple[int, ...]


def _scan_signal_file(bin_path: Path) -> list[_BlockMeta]:
    file_size = bin_path.stat().st_size
    if file_size == 0:
        raise ValueError(f"Empty signal file: {bin_path}")

    blocks: list[_BlockMeta] = []
    pos = 0
    prev: _BlockMeta | None = None
    block_idx = 0

    with bin_path.open("rb") as fh:
        while pos < file_size:
            fh.seek(pos)
            ver_bytes = fh.read(4)
            if len(ver_bytes) < 4:
                raise ValueError(f"Truncated block version at byte {pos} in {bin_path}")
            (version,) = struct.unpack("<i", ver_bytes)

            if version == 0:
                if prev is None:
                    raise ValueError(f"Signal block 0 has version 0 with no prior header in {bin_path}")
                header_size = prev.header_size
                data_size = prev.data_size
                n_signals = prev.n_signals
                offsets = prev.offsets
                depths = prev.depths
                frequencies = prev.frequencies
                data_offset = pos + 4
            else:
                hdr_rest = fh.read(12)
                if len(hdr_rest) < 12:
                    raise ValueError(f"Truncated block header at byte {pos} in {bin_path}")
                header_size, data_size, n_signals = struct.unpack("<iii", hdr_rest)
                if n_signals <= 0:
                    raise ValueError(f"Error: Arrays are null for block no. {block_idx}")
                off_bytes = fh.read(4 * n_signals)
                word_bytes = fh.read(4 * n_signals)
                opt_len_bytes = fh.read(4)
                if len(off_bytes) < 4 * n_signals or len(word_bytes) < 4 * n_signals or len(opt_len_bytes) < 4:
                    raise ValueError(f"Truncated channel metadata at block {block_idx} in {bin_path}")
                offsets = struct.unpack(f"<{n_signals}i", off_bytes)
                words = struct.unpack(f"<{n_signals}I", word_bytes)
                depths = tuple(int(w & 0xFF) for w in words)
                frequencies = tuple(int(w >> 8) for w in words)
                data_offset = pos + header_size

            if not offsets or not depths or not frequencies:
                raise ValueError(f"Error: Arrays are null for block no. {block_idx}")

            type_size = depths[0] / 8.0
            if n_signals > 1:
                n_samples_f = offsets[1] / type_size
            elif n_signals == 1:
                n_samples_f = data_size / type_size
            else:
                n_samples_f = 0.0

            n_samples = int(n_samples_f)
            if n_samples != n_samples_f:
                raise ValueError(
                    f"Non-integer sample count {n_samples_f} in block {block_idx} of {bin_path.name} (issue #58)"
                )

            if data_size % 4 != 0:
                raise ValueError("Error: Data buffer size mismatch")
            n_floats = data_size // 4
            # Reproduce MATLAB reshape(floatData, nSamples, nChannels)' failure (issue #58).
            if n_floats != n_samples * n_signals:
                raise ValueError(
                    f"Error using reshape: block {block_idx} of {bin_path.name} has {n_floats} "
                    f"float32 values, expected {n_samples} * {n_signals} = {n_samples * n_signals} (issue #58)"
                )

            meta = _BlockMeta(
                version=version,
                header_size=header_size,
                data_size=data_size,
                n_signals=n_signals,
                n_samples=n_samples,
                data_offset=data_offset,
                offsets=offsets,
                depths=depths,
                frequencies=frequencies,
            )
            blocks.append(meta)
            prev = meta
            pos = data_offset + data_size
            block_idx += 1

    if not blocks:
        raise ValueError("Error: Empty block.")
    return blocks


def _read_block_into(fh: object, meta: _BlockMeta, dest: np.ndarray, row_count: int) -> int:
    """Copy the kept columns and return the number of complete float32 values read."""
    reader = fh  # BinaryIO
    reader.seek(meta.data_offset)  # type: ignore[attr-defined]
    raw = reader.read(meta.data_size)  # type: ignore[attr-defined]
    if len(raw) < meta.data_size:
        # Match Java InputStream.read(new byte[dataBlockSize]) zero-fill on truncated tail block.
        padded = bytearray(meta.data_size)
        padded[: len(raw)] = raw
        arr = np.frombuffer(padded, dtype="<f4")
    else:
        arr = np.frombuffer(raw, dtype="<f4")
    reshaped = arr.reshape((meta.n_signals, meta.n_samples))
    np.copyto(dest, reshaped[:row_count, :dest.shape[1]], casting="no")
    return len(raw) // 4


def mff_importsignal(
    mff_file: str | os.PathLike[str],
) -> tuple[list[np.ndarray], np.ndarray, np.ndarray, list[int]]:
    """Import MFF binary signal blocks into one preallocated float32 matrix with per-block views.

    Returns ``(float_data, all_data_size, frequencies, [n_eeg, n_pns])`` matching ``mff_importsignal.m``.
    """
    folder = Path(mff_file)
    sig1_path = find_mff_file(folder, "signal1.bin")
    if sig1_path is None:
        raise FileNotFoundError(f"Error: Can not open the signal resource: {folder / 'signal1.bin'}")
    sig2_path = find_mff_file(folder, "signal2.bin")

    blocks1 = _scan_signal_file(sig1_path)
    n_eeg = blocks1[0].n_signals
    frequencies = np.asarray(blocks1[-1].frequencies, dtype=np.int64)
    lengths = [b.n_samples for b in blocks1]
    all_data_size = np.asarray([b.data_size for b in blocks1], dtype=np.float64)

    blocks2: list[_BlockMeta] | None = None
    n_pns = 0
    if sig2_path is not None:
        blocks2 = _scan_signal_file(sig2_path)
        frequencies = np.asarray(blocks2[-1].frequencies, dtype=np.int64)
        raw_n_pns = blocks2[0].n_signals
        first_b2 = None
        for i, (b1, b2) in enumerate(zip(blocks1, blocks2), start=1):
            all_data_size[i - 1] += b2.data_size
            n1, n2 = b1.n_samples, b2.n_samples
            if n1 == n2:
                continue
            counts = f"EEG has {n1} samples and PNS has {n2} samples"
            if i != len(blocks1) or i != len(blocks2):
                raise ValueError(
                    f"Block {i}: {counts}. Only a zero-padded last block can be imported (issue #58)"
                )

            if b1.n_signals != n_eeg or b2.n_signals != raw_n_pns:
                raise ValueError(
                    f"Block {i}: expected {n_eeg} EEG and {raw_n_pns} PNS channels, "
                    f"got {b1.n_signals} EEG and {b2.n_signals} PNS channels"
                )

            # Check every channel, including the possibly empty last PNS channel.
            n = min(n1, n2)
            eeg = np.empty((n_eeg, n1), dtype=np.float32)
            pns = np.empty((raw_n_pns, n2), dtype=np.float32)
            with sig1_path.open("rb") as fh1, sig2_path.open("rb") as fh2:
                present1 = _read_block_into(fh1, b1, eeg, n_eeg)
                present2 = _read_block_into(fh2, b2, pns, raw_n_pns)
            extra = abs(n1 - n2)
            if np.any(eeg[:, n:]) or np.any(pns[:, n:]):
                raise ValueError(
                    f"Last block: {counts}, and the {extra} extra samples are not all zero, "
                    "so they are not padding (issue #58)"
                )
            msg = f"Last block: {counts}. Dropping the {extra} extra samples, which are all zero (padding)."
            if n and not np.any(eeg[:, :n]):
                msg += (f" The {n} EEG samples kept in this last block are all zero as well: "
                        "the EEG channels are flat at the end of the recording.")
            warnings.warn(msg, UserWarning, stacklevel=2)

            # Each channel has its own padding. Count only missing values in the kept columns.
            for number, (block, present) in enumerate(((b1, present1), (b2, present2)), start=1):
                available = present - np.arange(block.n_signals) * block.n_samples
                missing = n - np.clip(available, 0, n)
                channels = np.flatnonzero(missing) + 1
                if channels.size:
                    warnings.warn(
                        f"signal{number}.bin is cut short: it ends before the end of its last block. "
                        f"{missing.sum()} of the samples kept in this block, in channels {channels[0]} "
                        f"to {channels[-1]} of this file, are missing from the file and are imported as zeros. "
                        "They are missing data, not recorded zeros.",
                        UserWarning, stacklevel=2,
                    )
            lengths[-1] = n
            all_data_size[-1] = n * (n_eeg + raw_n_pns) * 4
            if i == 1:
                first_b2 = pns[:, :n]
            del eeg, pns

        if len(blocks2) != len(blocks1):
            raise ValueError(
                "Issue with concatenating the autonomous data and the EEG data: "
                f"EEG has {len(blocks1)} blocks and PNS has {len(blocks2)} blocks"
            )

        # MATLAB checks only the kept samples of the first PNS block.
        if first_b2 is None:
            first_b2 = np.empty((raw_n_pns, lengths[0]), dtype=np.float32)
            with sig2_path.open("rb") as fh2:
                _read_block_into(fh2, blocks2[0], first_b2, raw_n_pns)
        n_pns = raw_n_pns
        if lengths[0] and not np.any(first_b2[-1]):
            n_pns -= 1
        del first_b2

    total_samples = sum(lengths)
    total_chans = n_eeg + n_pns
    # Preallocate one contiguous float32 matrix so multi-GB recordings are never duplicated.
    full_data = np.empty((total_chans, total_samples), dtype=np.float32)

    views: list[np.ndarray] = []
    cursor = 0
    with sig1_path.open("rb") as fh1:
        for b1, length in zip(blocks1, lengths):
            end = cursor + length
            _read_block_into(fh1, b1, full_data[:n_eeg, cursor:end], n_eeg)
            views.append(full_data[:, cursor:end])
            cursor = end

    if sig2_path is not None and blocks2 is not None and n_pns > 0:
        cursor = 0
        with sig2_path.open("rb") as fh2:
            for b2, length in zip(blocks2, lengths):
                end = cursor + length
                _read_block_into(fh2, b2, full_data[n_eeg:, cursor:end], n_pns)
                cursor = end

    return views, all_data_size, frequencies, [n_eeg, n_pns]
