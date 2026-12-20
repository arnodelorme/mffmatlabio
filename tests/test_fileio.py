"""FieldTrip File-IO tests (test_single_fileio_file.m and test_mff_files.m fileio targets)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.conftest import (
    FileioRecord,
    MatlabBackend,
    record_fileio_result,
    require_mff_file,
)
from tests.eeg_compare import parse_matlab_compare_output
from tests.mff_files import MFF_FILES, SINGLE_FILEIO_FILES, MffTestCase

pytestmark = pytest.mark.fileio


@pytest.mark.parametrize(
    "rel_file",
    SINGLE_FILEIO_FILES,
    ids=[Path(p).name for p in SINGLE_FILEIO_FILES],
)
def test_single_fileio_file(
    rel_file: str,
    fieldtrip_matlab_backend: MatlabBackend,
    data_root: Path | None,
    tmp_path: Path,
) -> None:
    in_path = require_mff_file(data_root, rel_file)
    out_path = tmp_path / "single_fileio_out.mff"
    ok, msg, _txt = fieldtrip_matlab_backend.run_fileio("single", in_path, out_path)
    assert ok, f"FieldTrip single file roundtrip failed on {rel_file}: {msg}"


@pytest.mark.parametrize("target", ("fileio", "fileioeeglab"))
@pytest.mark.parametrize(
    "case",
    MFF_FILES,
    ids=[f"{c.index:02d}_{Path(c.file).name}" for c in MFF_FILES],
)
def test_mff_files_fileio_targets(
    target: str,
    case: MffTestCase,
    fieldtrip_matlab_backend: MatlabBackend,
    data_root: Path | None,
    tmp_path: Path,
    request: pytest.FixtureRequest,
) -> None:
    in_path = require_mff_file(data_root, case.file)
    out_path = tmp_path / f"{target}_{case.index}.mff"
    ok, msg, txt = fieldtrip_matlab_backend.run_fileio(target, in_path, out_path)
    compare_lines = (
        parse_matlab_compare_output(txt, include_ok=False, info_note=case.info)
        if ok
        else []
    )
    record_fileio_result(
        request.config,
        target,
        FileioRecord(
            index=case.index,
            file=case.file,
            ok=ok,
            error=msg,
            compare_lines=compare_lines,
        ),
    )
    assert ok, f"FieldTrip target {target!r} failed on file #{case.index} ({case.file}): {msg}"
