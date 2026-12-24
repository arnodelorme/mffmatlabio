"""Pytest configuration, MATLAB R2025b engine backend, and data fixtures."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import tempfile
import tomllib
from typing import Any
import urllib.error
import urllib.parse
import urllib.request
import warnings

import numpy as np
import pytest

import eeglab_mffio

REPO_ROOT = Path(__file__).resolve().parent.parent
PUBLIC_MANIFEST_PATH = REPO_ROOT / "tests" / "data" / "public_mff_files.json"


@dataclass
class SignalReport:
    error_id: str
    error: str
    warning_id: str
    warning: str
    lengths: list[int]
    sizes: list[int]
    channels: list[int]
    warnings: list[str]
    data: np.ndarray


@dataclass
class RoundtripRecord:
    """One row for tests/results/roundtrip_<backend>.md."""

    index: int
    file: str
    imported: str
    exported: str
    reimported: str
    differences: list[str]
    expected_status: str


@dataclass
class FileioRecord:
    """One row for tests/results/fileio_<target>.md."""

    index: int
    file: str
    ok: bool
    error: str
    compare_lines: list[str]


def _eeglab_dir() -> Path | None:
    env_val = os.environ.get("EEGLAB_PATH")
    if not env_val:
        return None
    candidate = Path(env_val).expanduser().resolve()
    if (candidate / "eeglab.m").is_file():
        return candidate
    return None


def _matlab_available() -> bool:
    if _eeglab_dir() is None:
        return False
    try:
        import matlab.engine
    except (ImportError, OSError):
        return False
    return True


def _python_backend_available() -> bool:
    return callable(getattr(eeglab_mffio, "mff_import", None))


def _resolve_requested_backends(option: str | None) -> list[str]:
    has_matlab = _matlab_available()
    has_python = _python_backend_available()

    if option is None:
        backends: list[str] = []
        if has_matlab:
            backends.append("matlab")
        if has_python:
            backends.append("python")
        return backends

    wanted = ["matlab", "python"] if option == "both" else [option]
    missing: list[str] = []
    if "matlab" in wanted and not has_matlab:
        missing.append(
            "matlab (matlab.engine or EEGLAB_PATH with eeglab.m is not available)"
        )
    if "python" in wanted and not has_python:
        missing.append(
            "python (eeglab_mffio.mff_import is unavailable)"
        )
    if missing:
        raise pytest.UsageError(
            "Requested --backend unavailable: " + "; ".join(missing)
        )
    return wanted


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--backend",
        action="store",
        default=None,
        choices=("matlab", "python", "both"),
        help="MFF implementation backend to test: matlab, python, or both (default: available).",
    )


def pytest_configure(config: pytest.Config) -> None:
    option = config.getoption("--backend")
    config._mff_backends = _resolve_requested_backends(option)  # type: ignore[attr-defined]
    config._mff_parity = {}
    config._mff_roundtrip_records = {}  # type: ignore[attr-defined]
    config._mff_fileio_records = {}  # type: ignore[attr-defined]


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if "backend" in metafunc.fixturenames:
        backends: list[str] = metafunc.config._mff_backends  # type: ignore[attr-defined]
        params = backends if backends else ["none"]
        metafunc.parametrize("backend", params, indirect=True)


def _matlab_quote(value: str) -> str:
    escaped = value.replace("'", "''")
    return f"'{escaped}'"


def _load_set_preserving_meta(
    set_path: Path,
    orig_filename: str,
    orig_filepath: str,
    orig_saved: str,
    empty_backup: Any,
    time_bounds: Any,
    epoch_backup: str,
) -> dict[str, Any]:
    import eegprep
    import numpy as np

    eeg = eegprep.pop_loadset(str(set_path))
    eeg["filename"] = orig_filename
    eeg["filepath"] = orig_filepath
    eeg["saved"] = orig_saved
    # Both EEGLAB and EEGPrep treat one trial as continuous and reset xmin.
    eeg["xmin"], eeg["xmax"] = np.asarray(time_bounds, dtype=float).ravel()
    for index in np.asarray(empty_backup, dtype=int).ravel():
        event = eeg["event"][index - 1]
        assert np.size(event["mffkeysbackup"]) == 0
        event["mffkeysbackup"] = np.empty((0, 0))
    if epoch_backup:
        rows = json.loads(epoch_backup)
        for epoch, row in zip(eeg["epoch"], rows, strict=True):
            epoch["eventmffkeysbackup"] = row
    return eeg


class MatlabBackend:
    """Calls the MATLAB mffmatlabio functions via one shared R2025b engine session."""

    name = "matlab"

    def __init__(self, engine: Any) -> None:
        self.eng = engine
        self._counter = 0
        self._dataset_vars: dict[int, tuple[dict[str, Any], str]] = {}

    def signal_report(self, path: Path) -> SignalReport:
        eid, error, wid, warning, *layout, messages, data = self.eng.mfftest_importsignal(str(path), nargout=9)
        return SignalReport(
            eid, error, wid, warning, *(np.asarray(v).ravel().tolist() for v in layout),
            list(messages), np.asarray(data),
        )

    def mff_import(self, path: str | os.PathLike[str]) -> dict[str, Any]:
        self._counter += 1
        var_name = f"mff_eeg_{self._counter}"
        mff_path = str(Path(path).resolve())
        self.eng.eval(
            f"{var_name} = mff_import({_matlab_quote(mff_path)});",
            nargout=0,
        )
        with tempfile.TemporaryDirectory(prefix="mff_xfer_") as tmp_dir:
            set_path = Path(tmp_dir) / "xfer.set"
            orig_fn, orig_fp, orig_saved, empty_backup, bounds, epoch_backup = self.eng.eval(
                f"mfftest_save_set({var_name}, {_matlab_quote(str(set_path))})",
                nargout=6,
            )
            eeg = _load_set_preserving_meta(
                set_path,
                str(orig_fn),
                str(orig_fp),
                str(orig_saved),
                empty_backup,
                bounds,
                epoch_backup,
            )
        self._dataset_vars[id(eeg)] = (eeg, var_name)
        return eeg

    def mff_export(self, eeg: dict[str, Any], path: str | os.PathLike[str]) -> None:
        dataset = self._dataset_vars.get(id(eeg))
        if dataset is None:
            raise NotImplementedError(
                "MatlabBackend.mff_export requires a dataset returned by MatlabBackend.mff_import."
            )
        _, var_name = dataset
        out_path = Path(path).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        self.eng.eval(
            f"mff_export({var_name}, {_matlab_quote(str(out_path))});",
            nargout=0,
        )

    def roundtrip_with_matlab_compare(
        self,
        in_path: Path,
        out_path: Path,
        tmp_dir: Path,
    ) -> tuple[str, str, str, dict[str, Any] | None, dict[str, Any] | None]:
        """Run mff_import -> mff_export -> mff_import + private/eeg_compare.m in MATLAB."""
        set_a = tmp_dir / "eeg1.set"
        set_b = tmp_dir / "eeg2.set"
        stage, msg, txt, meta_a, meta_b = self.eng.mfftest_roundtrip(
            str(in_path.resolve()),
            str(out_path.resolve()),
            str(set_a),
            str(set_b),
            nargout=5,
        )
        eeg1 = None
        eeg2 = None
        if stage == "done":
            try:
                eeg1 = _load_set_preserving_meta(
                    set_a,
                    str(meta_a[0]),
                    str(meta_a[1]),
                    str(meta_a[2]),
                    meta_a[3],
                    meta_a[4],
                    meta_a[5],
                )
                eeg2 = _load_set_preserving_meta(
                    set_b,
                    str(meta_b[0]),
                    str(meta_b[1]),
                    str(meta_b[2]),
                    meta_b[3],
                    meta_b[4],
                    meta_b[5],
                )
            finally:
                set_a.unlink(missing_ok=True)
                set_b.unlink(missing_ok=True)
        return str(stage), str(msg), str(txt), eeg1, eeg2

    def run_fileio(self, target: str, in_path: Path, out_path: Path) -> tuple[bool, str, str]:
        ok, msg, txt = self.eng.mfftest_fileio(
            target,
            str(in_path.resolve()),
            str(out_path.resolve()),
            nargout=3,
        )
        return bool(ok), str(msg), str(txt)

    def has_fieldtrip(self) -> bool:
        found = str(self.eng.which("ft_read_header", nargout=1) or "")
        return bool(found.strip())

    def clear_workspace_datasets(self) -> None:
        self.eng.eval("clear mff_eeg_*;", nargout=0)
        self._dataset_vars.clear()


class PythonBackend:
    """Pure Python mff_import / mff_export."""

    name = "python"

    def signal_report(self, path: Path) -> SignalReport:
        eid = error = ""
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                blocks, sizes, _, channels = eeglab_mffio.mff_importsignal(path)
            except ValueError as exc:
                eid, error = type(exc).__name__, str(exc)
                blocks, sizes, channels = [], np.array([]), []
        last = caught[-1] if caught else None
        return SignalReport(
            eid, error, last.category.__name__ if last else "", str(last.message) if last else "",
            [b.shape[1] for b in blocks], sizes.tolist(), channels, [str(w.message) for w in caught],
            np.concatenate(blocks, axis=1) if blocks else np.empty((0, 0), np.float32),
        )

    def mff_import(self, path: str | os.PathLike[str]) -> dict[str, Any]:
        return eeglab_mffio.mff_import(path)

    def mff_export(self, eeg: dict[str, Any], path: str | os.PathLike[str]) -> None:
        eeglab_mffio.mff_export(eeg, path)

    def clear_workspace_datasets(self) -> None:
        pass


@pytest.fixture(scope="session")
def matlab_engine() -> Any:
    if not _matlab_available():
        pytest.skip("MATLAB engine or EEGLAB_PATH is not available.")

    import matlab.engine

    eeglab_dir = _eeglab_dir()
    assert eeglab_dir is not None

    eng = matlab.engine.start_matlab("-nodisplay")
    try:
        eng.addpath(str(eeglab_dir), nargout=0)
        eng.eval("eeglab('nogui');", nargout=0)
        eng.eval("set(0, 'DefaultFigureVisible', 'off');", nargout=0)
        # Put this repository ahead of EEGLAB's own plugins/mffmatlabio folder.
        eng.addpath(str(REPO_ROOT), "-begin", nargout=0)
        eng.addpath(str(REPO_ROOT / "tests" / "matlab"), "-begin", nargout=0)

        mff_import_which = Path(str(eng.which("mff_import", nargout=1))).resolve()
        if mff_import_which.parent != REPO_ROOT.resolve():
            raise RuntimeError(
                f"which('mff_import') resolved to {mff_import_which}, expected inside {REPO_ROOT}"
            )

        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text("utf-8"))
        expected_version = pyproject["project"]["version"]
        matlab_plugin_version = str(eng.eegplugin_mffmatlabio(nargout=1))
        if matlab_plugin_version != expected_version:
            raise RuntimeError(
                f"eegplugin_mffmatlabio version {matlab_plugin_version!r} != pyproject.toml {expected_version!r}"
            )

        yield eng
    finally:
        eng.quit()


@pytest.fixture(scope="session")
def _matlab_backend_singleton(matlab_engine: Any) -> MatlabBackend:
    return MatlabBackend(matlab_engine)


@pytest.fixture
def backend(request: pytest.FixtureRequest) -> MatlabBackend | PythonBackend:
    name = request.param
    if name == "none":
        pytest.skip(
            "No MFF backend available (MATLAB engine / EEGLAB not found, and Python mff_import is unavailable)."
        )
    if name == "matlab":
        inst: MatlabBackend = request.getfixturevalue("_matlab_backend_singleton")
        yield inst
        inst.clear_workspace_datasets()
        return
    if name == "python":
        inst_py = PythonBackend()
        yield inst_py
        return
    raise ValueError(f"Unknown backend {name!r}")


@pytest.fixture
def matlab_backend(request: pytest.FixtureRequest) -> MatlabBackend:
    opt = request.config.getoption("--backend")
    if opt == "python":
        pytest.skip("This test requires the MATLAB backend.")
    if not _matlab_available():
        pytest.skip("MATLAB engine or EEGLAB_PATH is not available.")
    inst: MatlabBackend = request.getfixturevalue("_matlab_backend_singleton")
    yield inst
    inst.clear_workspace_datasets()


@pytest.fixture
def fieldtrip_matlab_backend(matlab_backend: MatlabBackend) -> MatlabBackend:
    if not matlab_backend.has_fieldtrip():
        pytest.skip("FieldTrip (ft_read_header) is not on the MATLAB path")
    return matlab_backend


@pytest.fixture(scope="session")
def data_root() -> Path | None:
    raw = os.environ.get("MFF_TEST_DATA")
    if not raw:
        return None
    return Path(raw).expanduser().resolve()


def require_mff_file(data_root: Path | None, rel_path: str) -> Path:
    """Return the path to ``rel_path`` under ``data_root`` or skip cleanly."""
    if data_root is None:
        pytest.skip(f"MFF_TEST_DATA is not set (skipping {rel_path})")
    full = data_root / rel_path
    if not full.exists():
        pytest.skip(f"Test dataset not present under MFF_TEST_DATA: {rel_path}")
    return full


@pytest.fixture(scope="session")
def public_manifest() -> dict[str, Any]:
    if not PUBLIC_MANIFEST_PATH.is_file():
        pytest.skip(f"Public MFF manifest missing: {PUBLIC_MANIFEST_PATH}")
    return json.loads(PUBLIC_MANIFEST_PATH.read_text("utf-8"))


@pytest.fixture(scope="session")
def public_cache_dir(public_manifest: dict[str, Any]) -> Path:
    env_dir = os.environ.get("MFF_PUBLIC_DATA")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    tag = public_manifest["tag"]
    return Path.home() / ".cache" / "eeglab_mffio" / f"mne-testing-data-{tag}" / "EGI"


def ensure_public_mff_folder(
    mff_name: str,
    manifest: dict[str, Any],
    cache_dir: Path,
) -> Path:
    """Ensure every file of ``mff_name`` is cached and SHA-256 verified, or skip if offline."""
    repo = manifest["repository"]
    tag = manifest["tag"]
    base_prefix = manifest["folder_prefix"].strip("/")
    files_info = manifest["folders"][mff_name]

    target_dir = cache_dir / mff_name
    for entry in files_info:
        rel_file = entry["path"]
        expected_size = int(entry["size"])
        expected_sha256 = entry["sha256"]
        dest = target_dir / rel_file

        if dest.is_file() and dest.stat().st_size == expected_size:
            digest = hashlib.sha256(dest.read_bytes()).hexdigest()
            if digest == expected_sha256:
                continue

        quoted_mff = urllib.parse.quote(mff_name)
        quoted_rel = "/".join(urllib.parse.quote(part) for part in rel_file.split("/"))
        url = f"https://raw.githubusercontent.com/{repo}/{tag}/{base_prefix}/{quoted_mff}/{quoted_rel}"
        try:
            with urllib.request.urlopen(url, timeout=30) as resp:
                payload = resp.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            pytest.skip(f"Network unavailable to fetch public MFF file {mff_name}/{rel_file}: {exc}")

        if len(payload) != expected_size:
            raise AssertionError(
                f"Downloaded size mismatch for {mff_name}/{rel_file}: {len(payload)} != {expected_size}"
            )
        digest = hashlib.sha256(payload).hexdigest()
        if digest != expected_sha256:
            raise AssertionError(
                f"SHA-256 mismatch for {mff_name}/{rel_file}: {digest} != {expected_sha256}"
            )

        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp_dest = dest.with_suffix(dest.suffix + ".part")
        tmp_dest.write_bytes(payload)
        tmp_dest.replace(dest)

    return target_dir


def record_roundtrip_result(
    config: pytest.Config,
    backend_name: str,
    record: RoundtripRecord,
) -> None:
    store: dict[str, list[RoundtripRecord]] = config._mff_roundtrip_records  # type: ignore[attr-defined]
    store.setdefault(backend_name, []).append(record)


def record_fileio_result(
    config: pytest.Config,
    target: str,
    record: FileioRecord,
) -> None:
    store: dict[str, list[FileioRecord]] = config._mff_fileio_records  # type: ignore[attr-defined]
    store.setdefault(target, []).append(record)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    results_dir = REPO_ROOT / "tests" / "results"

    rt_store: dict[str, list[RoundtripRecord]] = getattr(
        session.config, "_mff_roundtrip_records", {}
    )
    for backend_name, records in rt_store.items():
        if not records:
            continue
        results_dir.mkdir(parents=True, exist_ok=True)
        ordered = sorted(records, key=lambda r: r.index)
        lines = [
            f"# Round-trip results (`{backend_name}` backend)",
            "",
            "| # | File | Imported | Exported | Imported again | Differences found | Expected |",
            "|---:|---|---|---|---|---|---|",
        ]
        for rec in ordered:
            diffs_str = "<br>".join(rec.differences) if rec.differences else "none"
            lines.append(
                f"| {rec.index} | `{rec.file}` | {rec.imported} | {rec.exported} | "
                f"{rec.reimported} | {diffs_str} | {rec.expected_status} |"
            )
        (results_dir / f"roundtrip_{backend_name}.md").write_text(
            "\n".join(lines) + "\n",
            encoding="utf-8",
        )

    if session.config._mff_parity or rt_store:
        write_verdicts(results_dir)

    fio_store: dict[str, list[FileioRecord]] = getattr(
        session.config, "_mff_fileio_records", {}
    )
    for target, records in fio_store.items():
        if not records:
            continue
        results_dir.mkdir(parents=True, exist_ok=True)
        ordered_fio = sorted(records, key=lambda r: r.index)
        lines = [
            f"# FieldTrip File-IO results (`{target}` target)",
            "",
            "| # | File | Status | eeg_compare / Error |",
            "|---:|---|---|---|",
        ]
        for rec in ordered_fio:
            status = "OK" if rec.ok else "ERROR"
            detail = (
                "<br>".join(rec.compare_lines)
                if rec.ok
                else rec.error.replace("\n", " ")
            )
            lines.append(f"| {rec.index} | `{rec.file}` | {status} | {detail} |")
        (results_dir / f"fileio_{target}.md").write_text(
            "\n".join(lines) + "\n",
            encoding="utf-8",
        )


def parity_transfer(value: Any) -> Any:
    """Unify MAT reader and EEGPrep containers only for cross-runtime comparisons."""
    # pop_loadset squeezes scalar structures, and returns empty strings/cells
    # as 0x0 or 1x0 arrays. EEGPrep also uses None for unset channel fields.
    if value is None or (isinstance(value, np.ndarray) and not value.size):
        return ""
    if isinstance(value, dict):
        return {k: parity_transfer(v) for k, v in value.items()} if value else ""
    if isinstance(value, (list, tuple)) or (isinstance(value, np.ndarray) and value.dtype == object):
        return [parity_transfer(v) for v in value] if len(value) else ""
    return value


def parity_dataset(eeg):
    result = parity_transfer(eeg)
    subject = result["etc"]["subject"]
    if isinstance(subject, dict) and isinstance(subject["fields"], dict):
        subject["fields"] = [subject["fields"]]
    # With one event in each epoch, MATLAB stores the backup as a char
    # row (case 30). EEGPrep always uses a list of strings, even for one.
    for epoch in result["epoch"]:
        backup = epoch.get("eventmffkeysbackup")
        if isinstance(backup, str):
            epoch["eventmffkeysbackup"] = [backup]
    return result


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Keep actual pytest verdicts (including strict XFAIL) across separate runs."""
    report = (yield).get_result()
    if report.when != "call" or item.originalname not in ("test_mff_roundtrip", "test_parity"):
        return
    if report.skipped and not hasattr(report, "wasxfail"):
        return  # Offline public tests have no new result for private recordings.
    params = item.callspec.params
    case = params["case"]
    target = params.get("backend", "parity")
    if target == "parity":
        if case.index not in item.config._mff_parity:
            return
        result = item.config._mff_parity[case.index]
    else:
        result = {"status": "xfail" if hasattr(report, "wasxfail") else report.outcome}
    folder = REPO_ROOT / "tests" / "results" / target
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{case.index}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result), encoding="utf-8")
    tmp.replace(path)


def write_verdicts(folder):
    from collections import Counter
    import math
    from tests.mff_files import MFF_FILES

    rows = ["| Case | MATLAB round trip | Python round trip | Parity | Max abs Δ (µV) |",
            "|---:|---|---|---|---:|"]
    histogram = Counter()
    for case in MFF_FILES:
        def load_result(target):
            path = folder / target / f"{case.index}.json"
            return json.loads(path.read_text("utf-8")) if path.exists() else {"status": "unrun"}

        matlab, python, parity = map(load_result, ("matlab", "python", "parity"))
        uv = parity.get("uv")
        if uv is not None:
            histogram["zero" if uv == 0 else math.floor(math.log10(uv))] += 1
        rows.append(f"| {case.index} | {matlab['status']} | {python['status']} | "
                    f"{parity['status']} | {uv if uv is not None else 'unmeasured'} |")
    rows.extend(["", "Maximum absolute sample difference per import (µV)", "",
                 f"* Exactly 0 µV in {histogram.pop('zero', 0)} cases"])
    for power, count in sorted(histogram.items()):
        rows.append(f"* [10^{power}, 10^{power + 1}) µV in {count} cases")
    (folder / "verdicts.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
