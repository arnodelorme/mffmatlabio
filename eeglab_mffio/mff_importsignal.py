"""Port of mff_importsignal.m: read MFF binary signal1.bin and signal2.bin blocks."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import struct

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


def _read_block_into(fh: object, meta: _BlockMeta, dest: np.ndarray, row_count: int) -> None:
    """Read one block of little-endian float32 channel-major data into ``dest[:row_count, :]``."""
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
    np.copyto(dest, reshaped[:row_count, :], casting="no")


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
    sizes1 = np.asarray([b.data_size for b in blocks1], dtype=np.float64)

    blocks2: list[_BlockMeta] | None = None
    n_pns = 0
    if sig2_path is not None:
        blocks2 = _scan_signal_file(sig2_path)
        frequencies = np.asarray(blocks2[-1].frequencies, dtype=np.int64)
        raw_n_pns = blocks2[0].n_signals
        # MATLAB checks only the first block of signal2.bin for an all-zero trailing channel.
        first_b2 = np.empty((raw_n_pns, blocks2[0].n_samples), dtype=np.float32)
        with sig2_path.open("rb") as fh2:
            _read_block_into(fh2, blocks2[0], first_b2, raw_n_pns)
        if raw_n_pns > 0 and first_b2.shape[1] > 0 and bool(np.all(first_b2[-1, :] == 0)):
            n_pns = raw_n_pns - 1
        else:
            n_pns = raw_n_pns

        if len(blocks2) != len(blocks1) or any(
            b1.n_samples != b2.n_samples for b1, b2 in zip(blocks1, blocks2)
        ):
            raise ValueError("Issue with concatenating the autonomous data and the EEG data")
        sizes2 = np.asarray([b.data_size for b in blocks2], dtype=np.float64)
        all_data_size = sizes1 + sizes2
    else:
        all_data_size = sizes1

    total_samples = sum(b.n_samples for b in blocks1)
    total_chans = n_eeg + n_pns
    # Preallocate one contiguous float32 matrix so multi-GB recordings are never duplicated.
    full_data = np.empty((total_chans, total_samples), dtype=np.float32)

    views: list[np.ndarray] = []
    cursor = 0
    with sig1_path.open("rb") as fh1:
        for b1 in blocks1:
            end = cursor + b1.n_samples
            _read_block_into(fh1, b1, full_data[:n_eeg, cursor:end], n_eeg)
            views.append(full_data[:, cursor:end])
            cursor = end

    if sig2_path is not None and blocks2 is not None and n_pns > 0:
        cursor = 0
        with sig2_path.open("rb") as fh2:
            for b2 in blocks2:
                end = cursor + b2.n_samples
                _read_block_into(fh2, b2, full_data[n_eeg:, cursor:end], n_pns)
                cursor = end

    return views, all_data_size, frequencies, [n_eeg, n_pns]
