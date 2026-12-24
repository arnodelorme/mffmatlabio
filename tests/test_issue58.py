"""Exercise the last block rules of issue #58 on copies of a recorded EEG/PNS pair."""

import re
import shutil
import struct
import warnings

import numpy as np
import pytest

from tests.conftest import PythonBackend, ensure_public_mff_folder, parity_dataset
from tests.eeg_compare import eeg_compare_lines, matlab_isequal


@pytest.fixture
def source(public_manifest, public_cache_dir):
    return ensure_public_mff_folder("test_egi_pns.mff", public_manifest, public_cache_dir)


def readblock(path):
    raw = path.read_bytes()
    _, header, size, channels = struct.unpack_from("<4i", raw)
    words = raw[16 + 4 * channels:16 + 8 * channels]
    opt = bytearray(raw[20 + 8 * channels:header])
    data = np.frombuffer(raw, "<f4", count=size // 4, offset=header).reshape(channels, -1)
    assert data.shape == (channels, 3488)
    return data, words, opt


def writeblocks(path, words, opt, blocks, total):
    struct.pack_into("<qq", opt, 4, len(blocks), total)
    with path.open("wb") as f:
        for block in blocks:
            channels, samples = block.shape
            f.write(struct.pack("<4i", 1, 20 + 8 * channels + len(opt), block.nbytes, channels))
            f.write((np.arange(channels, dtype="<i4") * samples * 4).tobytes())
            # The source recording uses the same depth and frequency for every channel.
            f.write(words[:4] * channels)
            f.write(struct.pack("<i", len(opt)))
            f.write(opt)
            f.write(block.astype("<f4", copy=False).tobytes())
            opt = b""


def recording(source, root, case):
    folder = shutil.copytree(source, root / f"{case}.mff")
    if case == "reference":
        return folder
    two = case in ("padded_zero", "padded_middle", "more_eeg_blocks")
    for i in (1, 2):
        path = folder / f"signal{i}.bin"
        data, words, opt = readblock(path)
        blocks = [data]
        total = 3488
        if two and (i == 1 or case != "more_eeg_blocks"):
            blocks.append(data[:, :1000])
            total += 1000
        if i == 1 and case == "padded_zero":
            blocks[1] = np.zeros((257, 4096), dtype="<f4")
        elif i == 2 and case == "short_pns":
            blocks[0] = data[:, :3000]
            total = 3000
        elif (i == 1 and case in ("padded_real", "padded_middle", "cut_padding", "cut_real")) or (
            i == 2 and case in ("padded_pns", "cut_pns", "nan_pns")
        ):
            blocks[0] = np.pad(data, ((0, 0), (0, 608)))
            if case == "nan_pns":
                blocks[0][-1, -1] = np.nan
        elif len(blocks) == 1:
            continue
        writeblocks(path, words, opt, blocks, total)
        cut = {"cut_padding": 32, "cut_real": 32768, "cut_pns": (4096 + 608 + 100) * 4}.get(case)
        if cut:
            with path.open("r+b") as f:
                f.truncate(path.stat().st_size - cut)
    if two:
        path = folder / "epochs.xml"
        xml = path.read_text("latin1")
        end = int(re.search(r"<endTime>(\d+)</endTime>", xml)[1])
        xml = xml.replace(f"<endTime>{end}</endTime>", f"<endTime>{round(end / 3488 * 4488)}</endTime>")
        path.write_text(xml.replace("<lastBlock>1</lastBlock>", "<lastBlock>2</lastBlock>"), "latin1")
    return folder


ERRORS = {
    "padded_middle": "Block 1: EEG has 4096 samples and PNS has 3488 samples. "
                     "Only a zero-padded last block can be imported (issue #58)",
    "short_pns": "Last block: EEG has 3488 samples and PNS has 3000 samples, and the 488 extra samples "
                 "are not all zero, so they are not padding (issue #58)",
    "nan_pns": "Last block: EEG has 3488 samples and PNS has 4096 samples, and the 608 extra samples "
               "are not all zero, so they are not padding (issue #58)",
}
PADDED = ("padded_real", "padded_zero", "padded_pns")
VALID = ("reference", *PADDED, "cut_padding", "cut_real", "cut_pns")


def expected_warnings(case):
    if case == "reference":
        return []
    eeg, pns = (3488, 4096) if case in ("padded_pns", "cut_pns") else (4096, 3488)
    if case == "padded_zero":
        pns = 1000
    msg = (f"Last block: EEG has {eeg} samples and PNS has {pns} samples. "
           f"Dropping the {abs(eeg - pns)} extra samples, which are all zero (padding).")
    if case == "padded_zero":
        msg += (" The 1000 EEG samples kept in this last block are all zero as well: "
                "the EEG channels are flat at the end of the recording.")
    if case not in ("cut_real", "cut_pns"):
        return [msg]
    file, missing, channels = (1, 6976, "256 to 257") if case == "cut_real" else (2, 3588, "7 to 8")
    return [msg, (
        f"signal{file}.bin is cut short: it ends before the end of its last block. "
        f"{missing} of the samples kept in this block, in channels {channels} of this file, "
        "are missing from the file and are imported as zeros. They are missing data, not recorded zeros."
    )]


@pytest.mark.parametrize("case", VALID)
def test_import(backend, source, tmp_path, case):
    path = recording(source, tmp_path, case)
    report = backend.signal_report(path)
    assert not report.error
    expected = expected_warnings(case)
    assert report.warning == (expected[-1] if expected else "")
    if expected:
        kind = "truncatedfile" if len(expected) == 2 else "lastblockpadded"
        assert report.warning_id == (f"mff_importsignal:{kind}" if backend.name == "matlab" else "UserWarning")
    lengths = [3488, 1000] if case == "padded_zero" else [3488]
    assert report.lengths == lengths
    assert report.sizes == [n * 265 * 4 for n in lengths]
    assert report.channels == [257, 7]

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", UserWarning)
        eeg = backend.mff_import(path)
    if backend.name == "python":
        assert [str(w.message) for w in caught if w.category is UserWarning] == expected
    assert (eeg["nbchan"], eeg["pnts"]) == (264, sum(lengths))
    if case == "reference":
        return
    ref = backend.mff_import(recording(source, tmp_path, "reference"))
    data = ref["data"]
    if case == "padded_zero":
        assert np.array_equal(eeg["data"][:, :3488], data)
        assert not eeg["data"][:257, 3488:].any()
        assert np.array_equal(eeg["data"][257:, 3488:], data[257:, :1000])
        assert all(str(event["type"]).lower() != "boundary" for event in eeg["event"])
    else:
        if case == "cut_real":
            data[255:257] = 0
        elif case == "cut_pns":
            data[-1, -100:] = 0
        assert np.array_equal(eeg["data"], data)
        for field in ("event", "chanlocs"):
            assert matlab_isequal(eeg[field], ref[field]), field


@pytest.mark.parametrize("case", ERRORS)
def test_mismatch(backend, source, tmp_path, case):
    report = backend.signal_report(recording(source, tmp_path, case))
    assert not report.warning
    if backend.name == "python":
        assert report.error_id == "ValueError"
    assert report.error == ERRORS[case]
    if backend.name == "matlab":
        assert report.error_id == "mff_importsignal:blockmismatch"


def test_more_eeg_blocks(backend, source, tmp_path):
    report = backend.signal_report(recording(source, tmp_path, "more_eeg_blocks"))
    assert not report.error
    assert report.lengths == [3488]
    assert report.sizes == [3697280]
    assert report.warnings == [
        "Block counts: signal1.bin = 2, signal2.bin = 1. Blocks left out of signal1.bin: 1 (1000 samples)."
    ]


@pytest.mark.parametrize("n_eeg,n_pns", [(258, 8), (1, 8), (257, 9)])
def test_padded_channel_change(backend, source, tmp_path, n_eeg, n_pns):
    folder = recording(source, tmp_path, "padded_zero")
    i = 2 if n_pns != 8 else 1
    path = folder / f"signal{i}.bin"
    data, words, opt = readblock(source / path.name)
    if i == 2:
        last = np.vstack((data[:, :1000], data[:1, :1000]))
    elif n_eeg == 1:
        last = np.pad(data[:1, :1000], ((0, 0), (0, 3096)))
    else:
        last = np.zeros((258, 4096), dtype="<f4")
        last[-1, 1000] = data[0, 0]  # Nonzero value beyond both the old rows and the kept columns.
    writeblocks(path, words, opt, [data, last], 4488)

    if backend.name == "matlab":
        from matlab.engine import MatlabExecutionError

        reason = "extra samples are not all zero" if n_eeg == 258 else "Block sample size problem"
        with pytest.raises(MatlabExecutionError, match=reason):
            backend.mff_import(folder)
    else:
        reason = f"Block 2: expected 257 EEG and 8 PNS channels, got {n_eeg} EEG and {n_pns} PNS channels"
        with pytest.raises(ValueError, match=reason):
            backend.mff_import(folder)


def test_signal_parity(request, tmp_path, source):
    if set(request.config._mff_backends) != {"matlab", "python"}:
        pytest.skip("Cross reads require both backends")
    matlab = request.getfixturevalue("matlab_backend")
    python = PythonBackend()
    for case in (*VALID, *ERRORS):
        left = recording(source, tmp_path / "matlab", case)
        right = recording(source, tmp_path / "python", case)
        a, b = matlab.signal_report(left), python.signal_report(right)
        assert a.error == b.error, case
        assert (a.warning, a.lengths, a.sizes, a.channels) == (b.warning, b.lengths, b.sizes, b.channels), case
        if case in VALID:
            x = matlab.mff_import(left)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                y = python.mff_import(right)
            assert np.array_equal(x["data"], y["data"]), case
            lines = eeg_compare_lines(parity_dataset(x), parity_dataset(y))
            if case == "reference":
                reference = lines
            else:
                assert lines == reference, case
            matlab.clear_workspace_datasets()


def test_matlab_issue58(matlab_backend, source, tmp_path):
    matlab_backend.eng.mfftest_issue58(str(source), str(tmp_path), nargout=1)
