"""Round-trip import -> export -> reimport tests across all 63 MFF files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.conftest import (
    RoundtripRecord,
    record_roundtrip_result,
    require_mff_file,
)
from tests.eeg_compare import (
    eeg_compare,
    eeg_compare_lines,
    parse_matlab_compare_output,
)
from tests.mff_files import ALWAYS_EXPECTED, MFF_FILES, MffTestCase


@pytest.mark.parametrize(
    "case",
    MFF_FILES,
    ids=[f"{c.index:02d}_{Path(c.file).name}" for c in MFF_FILES],
)
def test_mff_roundtrip(
    case: MffTestCase,
    backend: Any,
    data_root: Path | None,
    tmp_path: Path,
    request: pytest.FixtureRequest,
) -> None:
    in_path = require_mff_file(data_root, case.file)
    out_path = tmp_path / f"testexport_{case.index}.mff"

    matlab_txt = ""
    if backend.name == "matlab":
        stage, msg, matlab_txt, eeg1, eeg2 = backend.roundtrip_with_matlab_compare(
            in_path,
            out_path,
            tmp_path,
        )
    else:
        stage = "import"
        msg = ""
        eeg1 = None
        eeg2 = None
        try:
            eeg1 = backend.mff_import(in_path)
            stage = "export"
            backend.mff_export(eeg1, out_path)
            stage = "reimport"
            eeg2 = backend.mff_import(out_path)
            stage = "done"
        except Exception as exc:
            msg = str(exc)

    if stage != "done":
        imported_col = "ERROR" if stage == "import" else "yes"
        exported_col = "no" if stage == "import" else ("ERROR" if stage == "export" else "yes")
        reimported_col = "ERROR" if stage == "reimport" else "no"
        expected_ok = (
            case.expected_error is not None
            and case.expected_error[0] == stage
            and case.expected_error[1] in msg
        )
        status_label = (
            f"expected error ({stage})"
            if expected_ok
            else f"UNEXPECTED ERROR ({stage})"
        )
        if case.unresolved:
            status_label += " [unresolved]"
        record_roundtrip_result(
            request.config,
            backend.name,
            RoundtripRecord(
                index=case.index,
                file=case.file,
                imported=imported_col,
                exported=exported_col,
                reimported=reimported_col,
                differences=[f"{stage} error: {msg.splitlines()[0] if msg else 'unknown'}"],
                expected_status=status_label,
            ),
        )
        assert case.expected_error is not None, (
            f"File #{case.index} ({case.file}) failed unexpectedly at {stage}: {msg}"
        )
        exp_stage, exp_msg = case.expected_error
        assert stage == exp_stage, (
            f"File #{case.index} ({case.file}) failed at stage {stage!r}, expected {exp_stage!r}: {msg}"
        )
        assert exp_msg in msg, (
            f"File #{case.index} ({case.file}) error {msg!r} did not contain {exp_msg!r}"
        )
        return

    assert eeg1 is not None and eeg2 is not None
    diffs = eeg_compare(eeg1, eeg2)
    diff_messages = [d.message for d in diffs]
    expected_map = {**ALWAYS_EXPECTED, **case.expected}

    unexpected = [m for m in diff_messages if m not in expected_map]
    missing_expected = [m for m in expected_map if m not in diff_messages]

    if not unexpected and not missing_expected and case.expected_error is None:
        reasons = sorted(set(case.expected.values()))
        if not reasons:
            expected_col = "yes (setname only)"
        elif case.unresolved:
            expected_col = "unresolved: " + "; ".join(reasons)
        else:
            expected_col = "yes: " + "; ".join(reasons)
    else:
        expected_col = "NO (verdict mismatch)"

    record_roundtrip_result(
        request.config,
        backend.name,
        RoundtripRecord(
            index=case.index,
            file=case.file,
            imported="yes",
            exported="yes",
            reimported="yes",
            differences=diff_messages,
            expected_status=expected_col,
        ),
    )

    assert case.expected_error is None, (
        f"File #{case.index} ({case.file}) succeeded, expected error {case.expected_error!r}"
    )

    # 1. On the MATLAB backend, Python eeg_compare lines (OK lines included) must equal private/eeg_compare.m.
    if backend.name == "matlab":
        matlab_lines = parse_matlab_compare_output(
            matlab_txt,
            include_ok=True,
            info_note=case.info,
        )
        python_lines = eeg_compare_lines(eeg1, eeg2, include_ok=True)
        assert python_lines == matlab_lines, (
            f"eeg_compare parity mismatch on file #{case.index} ({case.file}):\n"
            f"  Python: {python_lines}\n"
            f"  MATLAB: {matlab_lines}"
        )

    # 2. Differences must match ALWAYS_EXPECTED + case.expected exactly.
    assert not unexpected and not missing_expected, (
        f"Verdict mismatch on file #{case.index} ({case.file}):\n"
        f"  unexpected differences: {unexpected}\n"
        f"  missing expected diffs: {missing_expected}\n"
        f"  details: {[(d.message, d.detail) for d in diffs]}"
    )
