"""Compare MFF imports, independent exports and both cross reads on recorded data."""

import hashlib
import os
from pathlib import Path
import shutil

import defusedxml.ElementTree as ET
import numpy as np
import pytest
from eegprep import pop_epoch, pop_loadset
from eegprep.functions.adminfunc.eeg_checkset import eeg_checkset

from eeglab_mffio import mff_exportcategories, pop_mffimport
from tests.conftest import PythonBackend, _matlab_quote, ensure_public_mff_folder, parity_dataset, require_mff_file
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


def export_removed_channels(source, output, removed, empty_layout=False):
    backend = PythonBackend()
    eeg = backend.mff_import(source)
    eeg["chaninfo"]["removedchans"] = [eeg["chanlocs"][i] for i in removed]
    eeg["chanlocs"] = np.delete(eeg["chanlocs"], removed)
    eeg["data"] = np.delete(eeg["data"], removed, axis=0)
    eeg["nbchan"] = len(eeg["chanlocs"])
    if empty_layout:
        eeg["etc"]["layout"] = []
    backend.mff_export(eeg_checkset(eeg), output)


# R2025b exports of test_egi_pns.mff. E5 is index 4, the first PNS channel
# is index 257 and becomes the seventh PNS channel when reinserted.
_EMPTY = '<channels exclusion="badChannels"/>'
_FIFTH = '<channels exclusion="badChannels">5 </channels>'
_SEVENTH = '<channels exclusion="badChannels">7 </channels>'


@pytest.mark.parametrize(
    "removed,empty_layout,eeg_xml,pns_xml",
    [
        ([4, 257], False, _FIFTH, _SEVENTH),
        ([4], False, _FIFTH, _EMPTY),
        ([257], False, _EMPTY, _SEVENTH),
        ([4, 6], True, '<channels exclusion="badChannels">5 7 </channels>', _EMPTY),
    ],
    ids=["eeg_and_pns", "eeg", "pns", "empty_layout"],
)
def test_removed_channel_xml(
    public_manifest, public_cache_dir, tmp_path, removed, empty_layout, eeg_xml, pns_xml
):
    source = ensure_public_mff_folder("test_egi_pns.mff", public_manifest, public_cache_dir)
    output = tmp_path / "removed.mff"
    export_removed_channels(source, output, removed, empty_layout)
    for i, xml in enumerate((eeg_xml, pns_xml), 1):
        info = (output / f"info{i}.xml").read_text("utf-8")
        assert info.endswith(f"</generalInformation>\n   {xml}\n</dataInfo>")


def test_removed_channel_parity(public_manifest, public_cache_dir, tmp_path, matlab_backend):
    source = ensure_public_mff_folder("test_egi_pns.mff", public_manifest, public_cache_dir)
    copied = shutil.copytree(source, tmp_path / source.name)
    left, right = tmp_path / "matlab.mff", tmp_path / "python.mff"
    # Normalize before splitting. Otherwise eeg_checkset drops the two BESA
    # angles only from retained channels and MATLAB cannot reinsert the others.
    matlab_backend.eng.eval(
        f"mff_eeg_removed = eeg_checkset(mff_import({_matlab_quote(str(copied))}));"
        "mff_eeg_removed.chaninfo.removedchans = mff_eeg_removed.chanlocs([5 258]);"
        "mff_eeg_removed.chanlocs([5 258]) = [];"
        "mff_eeg_removed.data([5 258],:) = [];"
        "mff_eeg_removed.nbchan = size(mff_eeg_removed.data,1);"
        "mff_eeg_removed = eeg_checkset(mff_eeg_removed);"
        f"mff_export(mff_eeg_removed, {_matlab_quote(str(left))});",
        nargout=0,
    )
    export_removed_channels(source, right, [4, 257])
    assert not list(folder_differences(left, right))


@pytest.mark.parametrize("edit", [
    "epoch", "reject", "duration", "epoch_duration", "eeglab_data_epochs_ica", "eeglab_data",
])
def test_export_from_set(edit, matlab_backend, public_manifest, public_cache_dir, tmp_path):
    """Export the same edited or native EEGLAB dataset in both runtimes."""
    if edit in ("epoch", "reject", "duration", "epoch_duration"):
        source = ensure_public_mff_folder("test_egi.mff", public_manifest, public_cache_dir)
        copied = shutil.copytree(source, tmp_path / source.name)
        prepare = f"mff_eeg_set = pop_mffimport({{{_matlab_quote(str(copied))}}}, {{'code'}}, 0, 0);"
        if edit in ("epoch", "epoch_duration"):
            prepare += "mff_eeg_set = pop_epoch(mff_eeg_set, {'DIN1'}, [-0.1 0.2], 'epochinfo', 'yes');"
        elif edit == "reject":
            prepare += "mff_eeg_set = eeg_eegrej(mff_eeg_set, [2000 2500]);"
        if edit in ("duration", "epoch_duration"):
            prepare += "mff_eeg_set.event(1).duration = 1.5; mff_eeg_set.event(2).duration = NaN;"
    else:
        sample = Path(os.environ["EEGLAB_PATH"]) / "sample_data" / f"{edit}.set"
        if not sample.is_file():
            pytest.skip(f"EEGLAB sample missing: {sample.name}")
        # Freeze the recording time so the two exports do not use different clocks.
        prepare = (
            f"mff_eeg_set = pop_loadset({_matlab_quote(str(sample))});"
            "mff_eeg_set.etc.recordingtime = mff_decodetime('2017-02-23T11:35:13.220824+01:00');"
            "mff_eeg_set.etc.timezone = '+01:00';"
        )
    dataset = tmp_path / "edited.set"
    left, right = tmp_path / "matlab.mff", tmp_path / "python.mff"
    matlab_backend.eng.eval(
        prepare
        + "mff_eeg_set = eeg_checkset(mff_eeg_set);"
        + f"save({_matlab_quote(str(dataset))}, '-struct', 'mff_eeg_set', '-v7');"
        + f"mff_export(load({_matlab_quote(str(dataset))}, '-mat'), {_matlab_quote(str(left))});",
        nargout=0,
    )
    PythonBackend().mff_export(pop_loadset(str(dataset)), right)
    assert not list(folder_differences(left, right))


@pytest.mark.parametrize("status,segment", [
    (None, "<seg>"),
    ("", '<seg status="">'),
    (np.empty((0, 0)), "<seg>"),
], ids=["missing", "empty_text", "empty_numeric"])
def test_edited_epoch_xml(public_manifest, public_cache_dir, tmp_path, status, segment):
    """Check 5.1 XML for two recorded epochs and a sensor without a position."""
    source = ensure_public_mff_folder("test_egi.mff", public_manifest, public_cache_dir)
    eeg, _ = pop_epoch(pop_mffimport(source), ["DIN1"], [-0.1, 0.2])
    for event in eeg["event"]:
        assert "status" not in event
        if status is not None:
            event["status"] = status
    for field in ("X", "Y", "Z", "sph_radius"):
        eeg["chanlocs"][1][field] = None
    output = tmp_path / "edited.mff"
    PythonBackend().mff_export(eeg_checkset(eeg), output)
    categories = (output / "categories.xml").read_text("utf-8")
    assert categories.count(segment) == 2
    coords = ET.parse(output / "coordinates.xml").findall(".//{*}sensor")
    assert coords[1].findtext("{*}name") == "E2"
    assert [coords[1].findtext("{*}" + axis) for axis in "xyz"] == ["0.0"] * 3


@pytest.mark.parametrize("durations,expected", [
    ([0.4, 0.5, 1.5, 2.5, -0.5, -1.5, 2.49999, 1000000.5], [0, 0, 1, 2, 0, -1, 2, 1000000]),
    ([1000, np.nan, 1000, 1000, np.nan, 1000, 1000, 1000], [1000, 0, 1000, 1000, 0, 1000, 1000, 1000]),
], ids=["fractional", "missing"])
def test_event_duration_xml(public_manifest, public_cache_dir, tmp_path, durations, expected):
    """Compare the complete duration sequence with the MATLAB 5.1 export."""
    source = ensure_public_mff_folder("test_egi.mff", public_manifest, public_cache_dir)
    eeg = pop_mffimport(source)
    for event, duration in zip(eeg["event"], durations, strict=True):
        event["duration"] = duration
    output = tmp_path / "edited.mff"
    PythonBackend().mff_export(eeg_checkset(eeg), output)
    track = ET.parse(output / "Events_exported_from_EEGLAB.xml")
    assert [node.text for node in track.findall(".//{*}duration")] == list(map(str, expected))


def test_epoch_duration_xml(public_manifest, public_cache_dir, tmp_path):
    """MATLAB keeps fractional samples when computing category end times."""
    source = ensure_public_mff_folder("test_egi.mff", public_manifest, public_cache_dir)
    eeg, _ = pop_epoch(pop_mffimport(source), ["DIN1"], [-0.1, 0.2])
    eeg["event"][0]["duration"] = 1.5
    eeg["event"][1]["duration"] = np.nan
    output = tmp_path / "edited.mff"
    PythonBackend().mff_export(eeg_checkset(eeg), output)
    segments = ET.parse(output / "categories.xml").findall(".//{*}seg")
    assert [(seg.findtext("{*}evtBegin"), seg.findtext("{*}evtEnd")) for seg in segments] == [
        ("100000", "101500"), ("400000", "0"),
    ]


def test_mixed_category_status(data_root, tmp_path):
    # Case 32 has incomplete category records alongside text statuses.
    source = require_mff_file(data_root, MFF_FILES[31].file)
    mff_exportcategories(pop_mffimport(source), tmp_path)
    categories = ET.parse(tmp_path / "categories.xml")
    empty = [c for c in categories.getroot() if c.findtext("{*}name") == "empty"]
    assert len(empty) == 1
    assert len(empty[0].findall(".//{*}seg")) == 236
    # Empty types and empty statuses overlap only in part.
    statuses = [seg.get("status") for seg in categories.findall(".//{*}seg")]
    assert len(statuses) == 315 and None not in statuses
    assert statuses.count("") == 236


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
