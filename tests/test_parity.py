"""Compare MFF imports, independent exports and both cross reads on recorded data."""

import hashlib
from pathlib import Path
import shutil

import defusedxml.ElementTree as ET
import numpy as np
import pytest

from tests.conftest import PythonBackend, parity_dataset, require_mff_file
from tests.eeg_compare import eeg_compare, matlab_isequal
from tests.mff_files import MFF_FILES, PARITY_EXPECTED


def xml_difference(a, b, path=""):
    path += "/" + a.tag.split("}")[-1]
    if a.tag != b.tag:
        return path + " tag or namespace"
    if a.attrib != b.attrib:
        return path + " attributes"
    if a.text != b.text:
        return path + " text"
    if len(a) != len(b):
        return path + " child count"
    for i, (left, right) in enumerate(zip(a, b)):
        difference = xml_difference(left, right, f"{path}[{i}]")
        if difference:
            return difference
        if left.tail != right.tail:
            return f"{path}[{i}] tail"


def folder_differences(left, right):
    resources = {f.name for root in (left, right) for f in root.iterdir()}
    for name in sorted(resources):
        a, b = left / name, right / name
        if not a.exists() or not b.exists() or a.is_dir() != b.is_dir():
            yield f"{name}: missing or different resource type"
        elif name.endswith(".xml"):
            diff = xml_difference(ET.parse(a).getroot(), ET.parse(b).getroot())
            if diff:
                yield f"{name}: {diff}"
        elif a.is_file():
            with a.open("rb") as fa, b.open("rb") as fb:
                if hashlib.file_digest(fa, "sha256").digest() != hashlib.file_digest(fb, "sha256").digest():
                    yield f"{name}: SHA-256 differs"


def coordinate_errors(a, b):
    # Check every non-coordinate field exactly, even if the eeg_compare
    # line already reports that the containing structure differs.
    maxima = {"degrees": 0.0, "xyz": 0.0, "radius": 0.0}
    for field in ("chanlocs", "urchanlocs", "nodatchans"):
        def channels(eeg):
            return eeg["chaninfo"].get(field, []) if field == "nodatchans" else eeg[field]

        for left, right in zip(channels(a), channels(b), strict=True):
            assert left.keys() == right.keys(), (field, left.keys() ^ right.keys())
            for key in left:
                x, y = left[key], right[key]
                if matlab_isequal(x, y):
                    continue
                if key in ("X", "Y", "Z", "sph_radius"):
                    unit = "xyz"
                elif key == "radius":
                    unit = "radius"
                else:
                    assert key in ("theta", "sph_theta", "sph_phi", "sph_theta_besa", "sph_phi_besa"), key
                    unit = "degrees"
                maxima[unit] = max(maxima[unit], abs(float(x) - float(y)))
    return maxima


def compare_import(a, b, record):
    a, b = parity_dataset(a), parity_dataset(b)
    assert a.keys() == b.keys(), a.keys() ^ b.keys()
    assert a["data"].shape == b["data"].shape
    assert b["data"].dtype == np.float32
    record["uv"] = max(float(np.max(np.abs(x - y))) for x, y in zip(a["data"], b["data"]))
    record["lines"] = [d.message for d in eeg_compare(a, b)]
    record["coordinates"] = coordinate_errors(a, b)
    version = a["etc"]["eeglabvers"]
    assert a["history"] == (
        f"\nEEG.etc.eeglabvers = '{version}'; % this tracks which version of EEGLAB is being used, you may ignore it"
    )
    assert b["history"] == "" and "eeglabvers" not in b["etc"]
    assert matlab_isequal(a["etc"], dict(b["etc"], eeglabvers=version)), "additional etc differences"
    assert a["chaninfo"].keys() == b["chaninfo"].keys()
    for key in a["chaninfo"]:
        if key != "nodatchans":
            assert matlab_isequal(a["chaninfo"][key], b["chaninfo"][key]), key


def test_parity_expected_files():
    assert set(PARITY_EXPECTED) == {case.index for case in MFF_FILES}


@pytest.mark.parametrize("case", MFF_FILES, ids=[f"{c.index:02d}_{Path(c.file).name}" for c in MFF_FILES])
def test_parity(case, data_root, request, tmp_path):
    if set(request.config._mff_backends) != {"matlab", "python"}:
        pytest.skip("Cross reads require both backends")
    source = require_mff_file(data_root, case.file)
    matlab = request.getfixturevalue("matlab_backend")
    python = PythonBackend()
    # The same basename avoids a gratuitous EEG.setname difference.
    left, right = (tmp_path / name / "export.mff" for name in ("matlab", "python"))
    record = request.config._mff_parity[case.index] = {"status": "FAIL"}
    copied = shutil.copytree(source, tmp_path / source.name)
    a = matlab.mff_import(copied)
    b = python.mff_import(source)
    matlab.mff_export(a, left)
    python.mff_export(b, right)
    record["folders"] = list(folder_differences(left, right))
    compare_import(a, b, record)
    matlab.clear_workspace_datasets()
    del a, b

    # Read with Python before MATLAB's in-place XML repairs.
    for reader in (python, matlab):
        x, y = reader.mff_import(left), reader.mff_import(right)
        assert x.keys() == y.keys()
        record[reader.name] = [d.message for d in eeg_compare(x, y)]
        del x, y
        reader.clear_workspace_datasets()

    check_parity_record(case.index, record)
    record["status"] = "matched" if not record["lines"] else "explained"


def check_parity_record(index, record):
    assert record["uv"] == 0
    assert not record["folders"], record["folders"]
    assert not record["matlab"] and not record["python"], record
    # Match in both directions so a stale expectation also fails the test.
    expected = PARITY_EXPECTED[index]
    assert sorted(record["lines"]) == sorted(expected), record["lines"]
    # Guard against a change under an already reported top-level field.
    if "Field chanlocs differs" in expected:
        _, maxima = expected["Field chanlocs differs"]
        assert record["coordinates"] == maxima
