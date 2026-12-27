# Reference Data for `eeglab_mffio` Tests

All reference outputs in this folder are produced by `mffmatlabio` **5.1** on
Apple Silicon macOS using:

- **MATLAB version:** `25.2.0.3055257 (R2025b) Update 2`
- **Java max heap (`java.lang.Runtime.getRuntime.maxMemory`):** `2622488576` bytes (~2.44 GiB; increase to ~4 GiB in MATLAB Preferences if large multi-gigabyte private files hit Java heap limits)

No `.mff` bundle, `.set` dataset, or exported recording is stored in this repository.

Use a disposable copy for `MFF_TEST_DATA`. MATLAB can rewrite `info1.xml` and event XML files in the private bundles during import.

## Files

- `public_mff_files.json`: manifest (file paths, byte sizes, SHA-256 digests) for the 7 public `.mff` folders under `EGI/` in `mne-tools/mne-testing-data` at tag `0.178`. Downloaded into a local cache at test time (`MFF_PUBLIC_DATA` or `~/.cache/eeglab_mffio/`).
- `testmff_files.json`: sizes and SHA-256 digests for the 10 files of `sample_data/test_data/testmff.mff` at the pinned sccn/eeglab commit. Issue 86 tests shift timing metadata only in temporary copies.
- `public_reference/<name>.json`: reference values produced by `tests/make_matlab_reference.m` from `mff_import` 5.1 for each of the 7 public MNE `.mff` folders (shape, `srate`, `pnts`, `trials`, `xmin`, `xmax`, `ref`, `n_epochs`, `etc.timezone`, `etc.mffversion`, 17-digit `etc.recordingtime`, channel labels/types/`X`/`Y`/`Z`, event types/latencies/durations/`begintime`/`code`/`mffkeys`/`epoch`, SHA-256 of the complete little-endian float32 data in MATLAB order, event times after a MATLAB round trip, first 10 samples per channel, double-precision channel sums and absolute sums, or the MATLAB error message when `mff_import` rejects the file).
- `time_reference.json`: 2000 synthetic MFF timestamp strings with exact 17-digit MATLAB R2025b `mff_decodetime` serial day numbers and `mff_encodetime` strings, produced by `tests/make_time_reference.m`.
- `matlab_baseline_diary.txt`: output diary of `test_mff_files.m` on the 63 files of `GDrive:EGI/MFF_Files` (`MFF_TEST_DATA`).
- `gcal_reference.json`: GCAL channel factors and first 20 raw and calibrated samples for `MFF_Files/Unprocessed Continuous/32 channels/NIA_333ms_HCGSN32_test01.mff` (issue #59), produced by `tests/make_gcal_reference.m`.

The diary contains 63 comparisons of 62 distinct recordings. Case 57 repeats
case 27 to keep the MATLAB numbering. Only trailing whitespace was removed.
The original notes are historical. For example, case 33 now shows a nonzero
latency difference. Cases 18 and 47 still need investigation.

The round trip tests compare every printed line, including repeated lines,
before checking the known export defects. A failure of the comparison itself
cannot be excused by a known export defect. See issues #65 through #68 and #71.
