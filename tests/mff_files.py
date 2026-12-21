"""The 63 MFF test entries of test_mff_files.m in exact script order.

Each entry keeps:
- ``index``: 1-based file number in ``test_mff_files.m`` (1..63, duplicate kept)
- ``file``: path relative to ``MFF_TEST_DATA`` (all start with ``MFF_Files/``)
- ``info``: the ``inputFilenames(i).info`` string in ``test_mff_files.m``, or ``None``
- ``etc``: changed EEG.etc keys and their measured causes
- ``expected``: mapping ``{exact_eeg_compare_line: stated_reason}`` beyond ``ALWAYS_EXPECTED``
- ``expected_error``: ``(stage, message)`` when MATLAB fails on the file, or ``None``
"""

from __future__ import annotations

from dataclasses import dataclass, field


# Differences produced on every round trip because mff_import sets EEG.setname
# from the folder name of the imported .mff bundle.
ALWAYS_EXPECTED: dict[str, str] = {
    "Field setname differs": "mff_import sets EEG.setname to the .mff folder name, which changes on export",
}

# Entry 26 in test_mff_files.m has a bare string literal on the same line that
# MATLAB evaluates and discards instead of assigning to inputFilenames(end).info.
NS500_ORIGINAL_BARE_NOTE = (
    "Differences in begintime due to File version 0 vs version 3 (nanoseconds vs microseconds) - OK"
)


# Verified against the input and exported XML and the two imported structures.
BEGIN_NOTE = 'Differences in begintime have been verified and are OK (begintime diff less than 10 microsec)'
INVESTIGATE = 'unresolved: Differences need further investigation - has been transmitted to Philips for comments'
LONG_NOTE = 'Differences in begintime have been verified and are OK (less than 10 microseconds)'
KEY_NOTE = "MFF key differences noted in the MATLAB script for the grand average"
LATENCY_NOTE = 'Latency differences have been verified'
GAPS = 'unresolved: File with categories and also missing data portions - cannot be properly handled by EEGLAB'
REFERENCE_NOTE = 'Differences checked and OK - reference renamed for some reason'
SENSOR = "Export fills empty sensor names and rewrites coordinates and fiducials"
REFERENCE_TYPE = "Export changes the reference sensor type from 1 to 0 (#71)"
LAYOUT = {"layout": REFERENCE_TYPE}
VERSION_0 = {"mffversion": "Export converts MFF version 0 to 3"}
VERSION_1 = {"mffversion": "Export converts MFF version 1 to 3"}
RECORDING_TIME = {"recordingtime": "Export rounds the recording start time"}
TRACK = "Export reuses the first event track name (#65)"
TIME = "Event times are reconstructed from sample latencies and the recording start"
RELATIVE = "Export drops nonzero relativeBeginTime (#67)"
CLOCK = "Category clockStartTime is missing after export (#67)"
AVERAGE = "The sole category becomes a track event and its epoch offset is lost (#66)"
CATEGORY = "Category events are rebuilt from segments with new names and no channel status"
ORDER = "Concurrent events change order as tracks and timestamps are rewritten"
SENSOR32 = "Export replaces 128 blank coordinate names with labels starting at E0"
PNS_LOSS = "The exported PNS signal has three channels instead of four (#68)"
REF = "The exported sensor layout loses its reference designation"
PNS = "Autonomous channels change the auxiliary layout and channel metadata"
CHANNELS = {
    "Field chanlocs differs": SENSOR,
    "Field urchanlocs differs": SENSOR,
    "Field chaninfo differs": SENSOR,
}


@dataclass(frozen=True)
class MffTestCase:
    """One MFF dataset case from ``test_mff_files.m``."""

    index: int
    file: str
    info: str | None = None
    differences: dict[str, str] = field(default_factory=dict)
    etc: dict[str, str] = field(default_factory=dict)
    expected_error: tuple[str, str] | None = None
    unresolved: bool = False

    @property
    def expected(self) -> dict[str, str]:
        if not self.etc:
            return self.differences
        reason = ", ".join(f"{key}: {cause}" for key, cause in self.etc.items())
        return {**self.differences, "Field etc differs": reason}


MFF_FILES: tuple[MffTestCase, ...] = (
    MffTestCase(1, "MFF_Files/Bugs/RHYM_MFF_issue19/AA_1756.mff", etc=LAYOUT, differences=CHANNELS),
    MffTestCase(2, "MFF_Files/Bugs/RHYM_MFF_issue19/AA_1845.mff", etc=LAYOUT, differences=CHANNELS),
    MffTestCase(
        3,
        "MFF_Files/Unprocessed Continuous/32 channels/NIA_333ms_HCGSN32_test01.mff",
        etc=LAYOUT,
        differences=CHANNELS,
    ),
    MffTestCase(
        4,
        "MFF_Files/Unprocessed Continuous/128 channels/GNG2_002_1v_cln.nsf.mff",
        etc=LAYOUT,
    ),
    MffTestCase(5, "MFF_Files/Unprocessed Continuous/256 channels/VTD_993.1.ses.mff", etc=LAYOUT, differences=CHANNELS),
    MffTestCase(
        6,
        "MFF_Files/Unprocessed Continuous/64 channels/NIA_333msHCGSN64_test01.mff",
        etc=LAYOUT,
        differences=CHANNELS,
    ),
    MffTestCase(7, "MFF_Files/Continuous with Video/ZZ2_018 0416 2110.mff", etc=LAYOUT, differences=CHANNELS),
    MffTestCase(
        8,
        "MFF_Files/Grand Average Multiple Subjects/GNG_F_Day_1_GAve.mff",
        info="Differences in begintime have been verified and are OK (begintime diff less than 10 microsec)",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            'Field event differs': BEGIN_NOTE,
            'Field epoch differs': BEGIN_NOTE,
            'Event fields "begintime" are NOT OK (80.0 % of them)': BEGIN_NOTE,
            'Event fields "name" are NOT OK (40.0 % of them)': TRACK,
            'Event latency (80.0 %) are not OK (abs diff of these is 0.0010 samples)': BEGIN_NOTE,
            'Epoch fields "eventbegintime" are NOT OK (100.0 % of them)': BEGIN_NOTE,
            'Epoch fields "eventname" are NOT OK (100.0 % of them)': TRACK,
            'Epoch fields "eventlatency" are NOT OK (100.0 % of them)': BEGIN_NOTE,
        },
    ),
    MffTestCase(
        9,
        "MFF_Files/Individual Averaging multiple categories/LLL_01.1_T108_0691.ave.mff",
        etc=LAYOUT,
        differences={
            **CHANNELS,
            'Field event differs': TRACK,
            'Field epoch differs': TRACK,
            'Event fields "name" are NOT OK (25.0 % of them)': TRACK,
            'Epoch fields "eventname" are NOT OK (66.7 % of them)': TRACK,
        },
    ),
    MffTestCase(
        10,
        "MFF_Files/Individual Averaging multiple subjects/GNG_F_Day_1_Combined_blc_ref.mff",
        info="Differences in begintime have been verified and are OK (begintime diff less than 10 microsec)",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            'Field event differs': BEGIN_NOTE,
            'Field epoch differs': BEGIN_NOTE,
            'Event fields "begintime" are NOT OK (61.0 % of them)': BEGIN_NOTE,
            'Event fields "name" are NOT OK (23.7 % of them)': TRACK,
            'Event latency (76.3 %) are not OK (abs diff of these is 0.0008 samples)': BEGIN_NOTE,
            'Epoch fields "eventbegintime" are NOT OK (85.7 % of them)': BEGIN_NOTE,
            'Epoch fields "eventname" are NOT OK (100.0 % of them)': TRACK,
            'Epoch fields "eventlatency" are NOT OK (100.0 % of them)': BEGIN_NOTE,
        },
    ),
    MffTestCase(
        11,
        "MFF_Files/Segmented with multiple categories/NIA_P_013.ses.fil.seg.mff",
        etc=LAYOUT,
        differences=CHANNELS,
    ),
    MffTestCase(
        12,
        "MFF_Files/OtherFilesArnaud/9999_20160309_011903.mff",
        info="Differences in begintime have been verified and are OK (begintime diff less than 10 microsec)",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            **CHANNELS,
            'Field event differs': BEGIN_NOTE,
            'Event fields "begintime" are NOT OK (98.5 % of them)': BEGIN_NOTE,
            'Event latency (98.5 %) are not OK (abs diff of these is 0.0005 samples)': BEGIN_NOTE,
        },
    ),
    MffTestCase(13, "MFF_Files/OtherFilesArnaud/coma_LA_MOH1_20160411_060749.mff", etc=LAYOUT | RECORDING_TIME, differences=CHANNELS),
    MffTestCase(14, "MFF_Files/OtherFilesArnaud/data.mff", etc=LAYOUT, differences=CHANNELS),
    MffTestCase(
        15,
        "MFF_Files/OtherFilesArnaud/multiSubj_seg_LLL_06.cmbave.mff",
        etc=LAYOUT,
    ),
    MffTestCase(
        16,
        "MFF_Files/OtherFilesArnaud/Nicolas_CerCo_SI_STE_test1_20151009_034300.mff",
        etc=LAYOUT | RECORDING_TIME,
        differences=CHANNELS,
    ),
    MffTestCase(
        17,
        "MFF_Files/OtherFilesDavid/ATD256_1.mff",
        etc=LAYOUT,
        differences={
            **CHANNELS,
            'Field event differs': RELATIVE,
            'Event fields "begintime" are NOT OK (0.1 % of them)': RELATIVE,
            'Event fields "relativebegintime" are NOT OK (0.1 % of them)': RELATIVE,
            'Event fields "name" are NOT OK (0.1 % of them)': TRACK,
            'Event latency (0.1 %) are not OK (abs diff of these is 0.2258 samples)': RELATIVE,
        },
    ),
    MffTestCase(
        18,
        "MFF_Files/OtherFilesDavid/GNG2_014_1s_cln.seg.mff",
        info="Differences need further investigation - has been transmitted to Philips for comments",
        unresolved=True,
        etc=LAYOUT,
        differences={
            'Field event differs': INVESTIGATE,
            'Field epoch differs': INVESTIGATE,
            'Event fields "begintime" are NOT OK (74.0 % of them)': INVESTIGATE,
            'Event fields "relativebegintime" are NOT OK (0.1 % of them)': INVESTIGATE,
            'Event latency (74.0 %) are not OK (abs diff of these is 0.1131 samples)': INVESTIGATE,
            'Epoch fields "eventbegintime" are NOT OK (99.8 % of them)': INVESTIGATE,
            'Epoch fields "eventrelativebegintime" are NOT OK (0.2 % of them)': INVESTIGATE,
            'Epoch fields "eventlatency" are NOT OK (99.8 % of them)': INVESTIGATE,
        },
    ),
    MffTestCase(19, "MFF_Files/OtherFilesDavid/VTD_7Ss_bcr.gav.mff", differences=CHANNELS),
    MffTestCase(20, "MFF_Files/OtherFilesDavid/VTD_993.1.ses .mff", etc=LAYOUT, differences=CHANNELS),
    MffTestCase(21, "MFF_Files/OtherFilesDavid/4ms_5uV.nsr.mff", etc=VERSION_0),
    MffTestCase(
        22,
        "MFF_Files/OtherFilesDavid/01_024 0531 1145_seg_fil_bcr_ave_WITH_AUTONOMOUS.mff",
        etc=RECORDING_TIME,
        differences={
            'Field chaninfo differs': PNS,
            'Field event differs': TIME,
            'Event fields "begintime" are NOT OK (100.0 % of them)': TIME,
            'Event fields "name" are NOT OK (50.0 % of them)': TRACK,
        },
    ),
    MffTestCase(
        23,
        "MFF_Files/OtherFilesRobert/bug1427/Long64ChannelWithEvents.mff",
        info="Differences in begintime have been verified and are OK (less than 10 microseconds)",
        etc=VERSION_0,
        differences={
            'Field event differs': LONG_NOTE,
            'Event fields "begintime" are NOT OK (97.7 % of them)': LONG_NOTE,
        },
    ),
    MffTestCase(
        24,
        "MFF_Files/OtherFilesRobert/bug1427/NS500Sine6Hz.mff",
        info="Differences in begintime due to version 0 vs version 3 - OK",
        etc=VERSION_1,
    ),
    MffTestCase(
        25,
        "MFF_Files/OtherFilesRobert/bug629/pilot05_test 20110120 1433.mff",
        etc=VERSION_0,
        differences={
            'Field chaninfo differs': PNS,
            'Field event differs': TIME,
            'Event fields "begintime" are NOT OK (99.8 % of them)': TIME,
        },
    ),
    # In test_mff_files.m, NS500_ORIGINAL_BARE_NOTE sits after a semicolon without
    # `inputFilenames(end).info = ...`, so MATLAB never stored or printed it.
    MffTestCase(
        26,
        "MFF_Files/OtherFilesRobert/original/eeg/egi/NS500Sine6Hz.mff",
        etc=VERSION_1,
    ),
    MffTestCase(27, "MFF_Files/Bugs/SPBI023_20150414_1357.mff", etc=LAYOUT, differences=CHANNELS),
    MffTestCase(
        28,
        "MFF_Files/Treys_files/MMVTD_Continuous_EEG.mff",
        info="Name difference is one TCP/IP event, not sure it can be fixed because name is not exported like other fields in mff_exportevents",
        etc=LAYOUT,
        differences={
            **CHANNELS,
            'Field event differs': TIME,
            'Event fields "begintime" are NOT OK (0.1 % of them)': TIME,
            'Event fields "relativebegintime" are NOT OK (0.1 % of them)': RELATIVE,
            'Event fields "name" are NOT OK (0.1 % of them)': TRACK,
            'Event latency (0.1 %) are not OK (abs diff of these is 0.2259 samples)': TIME,
        },
    ),
    MffTestCase(
        29,
        "MFF_Files/Treys_files/MMI_HC1_20180314_093330_physio_only.mff",
        info="Issue with 'relativeBeginTime (event 364 differs) - field is not exported back and is not 0 in original file - field not used anyway",
        etc=RECORDING_TIME,
        differences={
            'Field event differs': TIME,
            'Event fields "begintime" are NOT OK (100.0 % of them)': TIME,
            'Event latency (100.0 %) are not OK (abs diff of these is 0.0010 samples)': TIME,
        },
    ),
    MffTestCase(30, "MFF_Files/OtherFilesJoe/SLI_30.ave.mff", etc=LAYOUT),
    MffTestCase(
        31,
        "MFF_Files/OtherFilesJoe/EEG-fMRI_seg_1.mff",
        etc=LAYOUT,
        differences={
            **CHANNELS,
            'Field event differs': CLOCK,
            'Field eventdescription differs': CLOCK,
            'Field epoch differs': CLOCK,
            'Not the same number of event fields': CLOCK,
            'Event fields "begintime" are NOT OK (77.4 % of them)': TIME,
            'Event fields "relativebegintime" are NOT OK (77.5 % of them)': RELATIVE,
            'Event fields "name" are NOT OK (9.9 % of them)': TRACK,
            'Event latency (77.5 %) are not OK (abs diff of these is 0.0555 samples)': TIME,
            'Event fields "mffkeys" are NOT OK (22.5 % of them)': CATEGORY,
        },
    ),
    MffTestCase(
        32,
        "MFF_Files/OtherFilesJoe/1001_fil_bcr_ref_seg.mff",
        etc=RECORDING_TIME,
        differences={
            'Field chanlocs differs': SENSOR32,
            'Field urchanlocs differs': SENSOR32,
            'Field event differs': TIME,
            'Field epoch differs': TIME,
            '128 channel label(s) differ': SENSOR32,
            'Event fields "begintime" are NOT OK (68.1 % of them)': TIME,
            'Event fields "relativebegintime" are NOT OK (68.1 % of them)': RELATIVE,
            'Event fields "name" are NOT OK (31.9 % of them)': TRACK,
            'Event latency (68.1 %) are not OK (abs diff of these is 0.0013 samples)': TIME,
            'Event fields "type" are NOT OK (5.7 % of them)': CATEGORY,
            'Event fields "mffkeys" are NOT OK (3.3 % of them)': CATEGORY,
            'Event fields "status" are NOT OK (3.4 % of them)': CATEGORY,
            'Epoch fields "eventbegintime" are NOT OK (100.0 % of them)': TIME,
            'Epoch fields "eventrelativebegintime" are NOT OK (100.0 % of them)': RELATIVE,
            'Epoch fields "eventname" are NOT OK (100.0 % of them)': TRACK,
            'Epoch fields "eventlatency" are NOT OK (100.0 % of them)': TIME,
            'Epoch fields "eventtype" are NOT OK (17.8 % of them)': CATEGORY,
            'Epoch fields "eventmffkeys" are NOT OK (10.5 % of them)': CATEGORY,
            'Epoch fields "eventstatus" are NOT OK (10.8 % of them)': CATEGORY,
        },
    ),
    MffTestCase(
        33,
        "MFF_Files/OtherFilesKyle/Grand_Average_Example.mff",
        info="Differences in MFF keys and begin latencies have been verified - latencies are identical by the way",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            'Field event differs': TIME,
            'Field epoch differs': TIME,
            'Event fields "begintime" are NOT OK (82.6 % of them)': TIME,
            'Event fields "relativebegintime" are NOT OK (82.6 % of them)': RELATIVE,
            'Event fields "name" are NOT OK (17.4 % of them)': TRACK,
            'Event latency (82.6 %) are not OK (abs diff of these is 0.0008 samples)': TIME,
            'Event fields "mffkeys" are NOT OK (4.3 % of them)': KEY_NOTE,
            'Event fields "mffkeysbackup" are NOT OK (4.3 % of them)': KEY_NOTE,
            'Event fields "mffkey_FStr" are NOT OK (4.3 % of them)': KEY_NOTE,
            'Epoch fields "eventbegintime" are NOT OK (100.0 % of them)': TIME,
            'Epoch fields "eventrelativebegintime" are NOT OK (100.0 % of them)': RELATIVE,
            'Epoch fields "eventname" are NOT OK (100.0 % of them)': TRACK,
            'Epoch fields "eventlatency" are NOT OK (100.0 % of them)': TIME,
            'Epoch fields "eventmffkeys" are NOT OK (25.0 % of them)': KEY_NOTE,
            'Epoch fields "eventmffkeysbackup" are NOT OK (25.0 % of them)': KEY_NOTE,
            'Epoch fields "eventmffkey_FStr" are NOT OK (25.0 % of them)': KEY_NOTE,
        },
    ),
    MffTestCase(
        34,
        "MFF_Files/OtherFilesKyle/Individual_Subject_Segmented_Example.mff",
        info="Latency differences have been verified",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            **CHANNELS,
            'Field event differs': LATENCY_NOTE,
            'Field epoch differs': LATENCY_NOTE,
            'Event fields "begintime" are NOT OK (79.4 % of them)': LATENCY_NOTE,
            'Event fields "relativebegintime" are NOT OK (79.4 % of them)': RELATIVE,
            'Event fields "name" are NOT OK (20.6 % of them)': TRACK,
            'Event latency (79.4 %) are not OK (abs diff of these is 0.0006 samples)': LATENCY_NOTE,
            'Event fields "mffkeys" are NOT OK (20.7 % of them)': ORDER,
            'Event fields "mffkeysbackup" are NOT OK (0.0 % of them)': ORDER,
            'Event fields "mffkey_FStr" are NOT OK (0.0 % of them)': ORDER,
            'Epoch fields "eventbegintime" are NOT OK (100.0 % of them)': LATENCY_NOTE,
            'Epoch fields "eventrelativebegintime" are NOT OK (100.0 % of them)': RELATIVE,
            'Epoch fields "eventname" are NOT OK (100.0 % of them)': TRACK,
            'Epoch fields "eventlatency" are NOT OK (100.0 % of them)': LATENCY_NOTE,
            'Epoch fields "eventmffkeys" are NOT OK (100.0 % of them)': ORDER,
            'Epoch fields "eventmffkeysbackup" are NOT OK (0.1 % of them)': ORDER,
            'Epoch fields "eventmffkey_FStr" are NOT OK (0.1 % of them)': ORDER,
        },
    ),
    MffTestCase(
        35,
        "MFF_Files/OtherFilesKyle/Multiple_Subject_Averages_Example.mff",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            'Field event differs': TIME,
            'Field epoch differs': TIME,
            'Event fields "begintime" are NOT OK (65.6 % of them)': TIME,
            'Event fields "code" are NOT OK (0.9 % of them)': ORDER,
            'Event fields "sourcedevice" are NOT OK (0.9 % of them)': ORDER,
            'Event fields "name" are NOT OK (37.6 % of them)': TRACK,
            'Event fields "tracktype" are NOT OK (0.9 % of them)': ORDER,
            'Event latency (55.0 %) are not OK (abs diff of these is 0.0009 samples)': TIME,
            'Event fields "type" are NOT OK (0.9 % of them)': ORDER,
            'Event fields "mffkeys" are NOT OK (0.9 % of them)': ORDER,
            'Event fields "mffkey_cel" are NOT OK (0.9 % of them)': ORDER,
            'Event fields "mffkey_pos" are NOT OK (0.9 % of them)': ORDER,
            'Event fields "mffkeysbackup" are NOT OK (0.9 % of them)': ORDER,
            'Event fields "mffkey_argu" are NOT OK (0.9 % of them)': ORDER,
            'Event fields "mffkey_rtim" are NOT OK (0.9 % of them)': ORDER,
            'Event fields "mffkey_SCod" are NOT OK (0.9 % of them)': ORDER,
            'Event fields "mffkey_EStr" are NOT OK (0.9 % of them)': ORDER,
            'Event fields "mffkey_LRND" are NOT OK (0.9 % of them)': ORDER,
            'Epoch fields "eventbegintime" are NOT OK (100.0 % of them)': TIME,
            'Epoch fields "eventcode" are NOT OK (2.5 % of them)': ORDER,
            'Epoch fields "eventsourcedevice" are NOT OK (2.5 % of them)': ORDER,
            'Epoch fields "eventname" are NOT OK (100.0 % of them)': TRACK,
            'Epoch fields "eventtracktype" are NOT OK (2.5 % of them)': ORDER,
            'Epoch fields "eventlatency" are NOT OK (87.5 % of them)': TIME,
            'Epoch fields "eventtype" are NOT OK (2.5 % of them)': ORDER,
            'Epoch fields "eventmffkeys" are NOT OK (2.5 % of them)': ORDER,
            'Epoch fields "eventmffkey_cel" are NOT OK (2.5 % of them)': ORDER,
            'Epoch fields "eventmffkey_pos" are NOT OK (2.5 % of them)': ORDER,
            'Epoch fields "eventmffkeysbackup" are NOT OK (2.5 % of them)': ORDER,
            'Epoch fields "eventmffkey_argu" are NOT OK (2.5 % of them)': ORDER,
            'Epoch fields "eventmffkey_rtim" are NOT OK (2.5 % of them)': ORDER,
            'Epoch fields "eventmffkey_SCod" are NOT OK (2.5 % of them)': ORDER,
            'Epoch fields "eventmffkey_EStr" are NOT OK (2.5 % of them)': ORDER,
            'Epoch fields "eventmffkey_LRND" are NOT OK (2.5 % of them)': ORDER,
        },
    ),
    MffTestCase(
        36,
        "MFF_Files/OtherFilesMark/MMVTD_fil_fil_seg_1_ave.mff",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            'Field xmin differs': AVERAGE,
            'Field xmax differs': AVERAGE,
            'Field event differs': AVERAGE,
            'Field eventdescription differs': AVERAGE,
            'Difference between xmin is -1.001585 sec': AVERAGE,
            'Difference between xmax is -1.001585 sec': AVERAGE,
            'Not the same number of event fields': AVERAGE,
            'Event fields "begintime" are NOT OK (100.0 % of them)': AVERAGE,
            'Event fields "classid" are NOT OK (20.0 % of them)': AVERAGE,
            'Event fields "relativebegintime" are NOT OK (100.0 % of them)': AVERAGE,
            'Event latency (100.0 %) are not OK (abs diff of these is 0.0004 samples)': AVERAGE,
            'Event fields "type" are NOT OK (20.0 % of them)': AVERAGE,
        },
    ),
    MffTestCase(
        37,
        "MFF_Files/OtherFilesMark/MMVTD_fil_fil_seg_1.mff",
        etc=LAYOUT,
        differences={
            **CHANNELS,
            'Field event differs': CLOCK,
            'Field eventdescription differs': CLOCK,
            'Field epoch differs': CLOCK,
            'Not the same number of event fields': CLOCK,
            'Event fields "begintime" are NOT OK (76.2 % of them)': TIME,
            'Event fields "relativebegintime" are NOT OK (76.5 % of them)': RELATIVE,
            'Event fields "name" are NOT OK (1.5 % of them)': TRACK,
            'Event latency (76.5 %) are not OK (abs diff of these is 0.1706 samples)': TIME,
            'Event fields "mffkeys" are NOT OK (23.5 % of them)': CATEGORY,
        },
    ),
    MffTestCase(
        38,
        "MFF_Files/OtherFilesMark/MMVTD_fil.mff",
        etc=LAYOUT,
        differences={
            **CHANNELS,
            'Field event differs': TIME,
            'Event fields "begintime" are NOT OK (0.3 % of them)': TIME,
            'Event fields "name" are NOT OK (99.0 % of them)': TRACK,
            'Event latency (0.3 %) are not OK (abs diff of these is 0.2253 samples)': TIME,
        },
    ),
    MffTestCase(
        39,
        "MFF_Files/Bugs/14_20191101_105925.mff",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            **CHANNELS,
            'Field event differs': TIME,
            'Event fields "begintime" are NOT OK (100.0 % of them)': TIME,
        },
    ),
    MffTestCase(
        40,
        "MFF_Files/Bugs/catherine/PS38_V1_S1_fMRI_Vis_block_20180516_104228.mff",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            **CHANNELS,
            'Field event differs': TIME,
            'Event fields "begintime" are NOT OK (100.0 % of them)': TIME,
            'Event fields "name" are NOT OK (83.8 % of them)': TRACK,
        },
    ),
    MffTestCase(
        41,
        "MFF_Files/Bugs/catherine/TestIO_PS38_V1_S1_fMRI_Vis_block_20180516_104228_mrr_fil_bcr_qrs_obs_seg.mff",
        differences=CHANNELS,
    ),
    MffTestCase(
        42,
        "MFF_Files/Bugs/catherine/TestIO_PS38_V1_S1_fMRI_Vis_block_20180516_104228.mff",
        differences=CHANNELS,
    ),
    MffTestCase(
        43,
        "MFF_Files/Bugs/forArnoFromJoe2/demo_20130911_1214NS5_seg.mff",
        etc=LAYOUT,
        differences={
            **CHANNELS,
            'Field event differs': TIME,
            'Field epoch differs': TIME,
            'Event fields "begintime" are NOT OK (77.3 % of them)': TIME,
            'Event fields "name" are NOT OK (9.9 % of them)': TRACK,
            'Event latency (77.3 %) are not OK (abs diff of these is 0.1092 samples)': TIME,
            'Epoch fields "eventbegintime" are NOT OK (99.8 % of them)': TIME,
            'Epoch fields "eventname" are NOT OK (44.0 % of them)': TRACK,
            'Epoch fields "eventlatency" are NOT OK (99.8 % of them)': TIME,
        },
    ),
    MffTestCase(
        44,
        "MFF_Files/Bugs/forArnoFromJoe2/GNG2_002_1v_cln.seg.mff",
        etc=VERSION_1,
        differences={
            'Field event differs': TIME,
            'Field epoch differs': TIME,
            'Event fields "begintime" are NOT OK (74.4 % of them)': TIME,
            'Event latency (74.4 %) are not OK (abs diff of these is 0.1176 samples)': TIME,
            'Epoch fields "eventbegintime" are NOT OK (99.8 % of them)': TIME,
            'Epoch fields "eventlatency" are NOT OK (99.8 % of them)': TIME,
        },
    ),
    MffTestCase(45, "MFF_Files/Bugs/forArnoFromJoe2/NIA_P_013.ses.fil.seg.mff", etc=LAYOUT, differences=CHANNELS),
    MffTestCase(
        46,
        "MFF_Files/Bugs/issue1/samp_file.mff",
        etc=LAYOUT | VERSION_0,
        differences={
            'Field chanlocs differs': REF,
            'Field urchanlocs differs': REF,
            'Field chaninfo differs': REF,
            'Field ref differs': REF,
            'Field event differs': TIME,
            '1 channel label(s) differ': REF,
            'Event fields "begintime" are NOT OK (99.9 % of them)': TIME,
        },
    ),
    MffTestCase(
        47,
        "MFF_Files/Bugs/issue4/0027_Sungjin_20170403_114721_Hfil_Lfil_seg_bcr_blc_ref.mff",
        info="File with categories and also missing data portions - cannot be properly handled by EEGLAB",
        unresolved=True,
        etc=RECORDING_TIME,
        differences={
            'Field xmin differs': GAPS,
            'Field xmax differs': GAPS,
            'Field times differs': GAPS,
            'Field chanlocs differs': GAPS,
            'Field urchanlocs differs': GAPS,
            'Field ref differs': GAPS,
            'Field event differs': GAPS,
            'Field epoch differs': GAPS,
            'Difference between xmin is -0.001000 sec': GAPS,
            'Difference between xmax is -0.001000 sec': GAPS,
            '257 channel label(s) differ': GAPS,
            'Event fields "description" are NOT OK (50.1 % of them)': GAPS,
            'Event fields "begintime" are NOT OK (100.0 % of them)': GAPS,
            'Event fields "classid" are NOT OK (100.0 % of them)': GAPS,
            'Event fields "code" are NOT OK (50.1 % of them)': GAPS,
            'Event fields "label" are NOT OK (50.1 % of them)': GAPS,
            'Event fields "relativebegintime" are NOT OK (100.0 % of them)': GAPS,
            'Event fields "name" are NOT OK (50.1 % of them)': GAPS,
            'Event fields "tracktype" are NOT OK (50.1 % of them)': GAPS,
            'Event latency (92.7 %) are not OK (abs diff of these is 0.0016 samples)': GAPS,
            'Event fields "type" are NOT OK (49.9 % of them)': GAPS,
            'Event fields "epoch" are NOT OK (14.8 % of them)': GAPS,
            'Event fields "status" are NOT OK (49.9 % of them)': GAPS,
            'Epoch fields "event" are NOT OK (59.1 % of them)': GAPS,
            'Epoch fields "eventdescription" are NOT OK (100.0 % of them)': GAPS,
            'Epoch fields "eventbegintime" are NOT OK (100.0 % of them)': GAPS,
            'Epoch fields "eventclassid" are NOT OK (100.0 % of them)': GAPS,
            'Epoch fields "eventcode" are NOT OK (100.0 % of them)': GAPS,
            'Epoch fields "eventduration" are NOT OK (59.1 % of them)': GAPS,
            'Epoch fields "eventlabel" are NOT OK (100.0 % of them)': GAPS,
            'Epoch fields "eventrelativebegintime" are NOT OK (100.0 % of them)': GAPS,
            'Epoch fields "eventsourcedevice" are NOT OK (59.1 % of them)': GAPS,
            'Epoch fields "eventname" are NOT OK (100.0 % of them)': GAPS,
            'Epoch fields "eventtracktype" are NOT OK (100.0 % of them)': GAPS,
            'Epoch fields "eventlatency" are NOT OK (100.0 % of them)': GAPS,
            'Epoch fields "eventtype" are NOT OK (99.8 % of them)': GAPS,
            'Epoch fields "eventmffkeys" are NOT OK (59.1 % of them)': GAPS,
            'Epoch fields "eventmffkey_gidx" are NOT OK (59.1 % of them)': GAPS,
            'Epoch fields "eventmffkey_cidx" are NOT OK (59.1 % of them)': GAPS,
            'Epoch fields "eventmffkeysbackup" are NOT OK (59.1 % of them)': GAPS,
            'Epoch fields "eventstatus" are NOT OK (99.8 % of them)': GAPS,
        },
    ),
    MffTestCase(48, "MFF_Files/Bugs/issue6/Baseline_PreNback.mff", differences=CHANNELS),
    MffTestCase(
        49,
        "MFF_Files/Bugs/issue16/s34_control_20190507_022838.mff",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            'Field nbchan differs': PNS_LOSS,
            'Field data differs': PNS_LOSS,
            'Field chanlocs differs': PNS_LOSS,
            'Field urchanlocs differs': PNS_LOSS,
            'Field chaninfo differs': PNS_LOSS,
            'Field event differs': TIME,
            'Different numbers of channels': PNS_LOSS,
            'Event fields "begintime" are NOT OK (100.0 % of them)': TIME,
        },
    ),
    MffTestCase(50, "MFF_Files/Bugs/issue17/AV1_AV.mff"),
    MffTestCase(
        51,
        "MFF_Files/Bugs/KHA_SEP_20180529_110628_epoched_300ms_ave.mff",
        differences={
            'Field xmin differs': AVERAGE,
            'Field xmax differs': AVERAGE,
            'Field event differs': AVERAGE,
            'Field eventdescription differs': AVERAGE,
            'Difference between xmin is -0.100000 sec': AVERAGE,
            'Difference between xmax is -0.100000 sec': AVERAGE,
            'Not the same number of event fields': AVERAGE,
            'Event latency (100.0 %) are not OK (abs diff of these is 0.0048 samples)': AVERAGE,
        },
    ),
    MffTestCase(52, "MFF_Files/Bugs/KHA_SEP_20180529_110628_epoched_300ms.mff", differences=CHANNELS),
    MffTestCase(
        53,
        "MFF_Files/Bugs/KHA_SEP_20180529_110628.mff",
        info="One channel difference OK (E1001 vs E129) because eeg_importcoordinates does not store chan number (1001 in original)",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            **CHANNELS,
            'Field event differs': TIME,
            'Event fields "begintime" are NOT OK (100.0 % of them)': TIME,
        },
    ),
    MffTestCase(
        54,
        "MFF_Files/Bugs/mattan/2002 20120824 dis copy.mff",
        info="Differences in begintime have been verified and are OK (begintime diff than 10 microseconds)",
        etc=LAYOUT | VERSION_0,
        differences={
            'Field chanlocs differs': REF,
            'Field urchanlocs differs': REF,
            'Field chaninfo differs': REF,
            'Field ref differs': REF,
            'Field event differs': TIME,
            '1 channel label(s) differ': REF,
            'Event fields "begintime" are NOT OK (99.6 % of them)': 'Differences in begintime have been verified and are OK (begintime diff than 10 microseconds)',
            'Event fields "name" are NOT OK (1.0 % of them)': TRACK,
        },
    ),
    MffTestCase(55, "MFF_Files/Bugs/Piezo_EqptTest1K_8_6_15.mff", etc=LAYOUT, differences=CHANNELS),
    MffTestCase(
        56,
        "MFF_Files/Bugs/Priefer_AV1_AV_import_export_issue_to_test_in_NETstation/AV1_AV.mff",
        etc=LAYOUT,
        differences=CHANNELS,
    ),
    MffTestCase(57, "MFF_Files/Bugs/SPBI023_20150414_1357.mff", etc=LAYOUT, differences=CHANNELS),
    MffTestCase(
        58,
        "MFF_Files/Bugs/trevor/SSDE_P004_RSEEG_EO_BS_20180922_042706.mff",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            **CHANNELS,
            'Field event differs': TIME,
            'Event fields "begintime" are NOT OK (100.0 % of them)': TIME,
        },
    ),
    MffTestCase(59, "MFF_Files/Bugs/zhaodi.mff", etc=LAYOUT | RECORDING_TIME, differences=CHANNELS),
    MffTestCase(
        60,
        "MFF_Files/Bugs/issue21/EEG_VisualMotor_Run01.mff",
        differences={
            **CHANNELS,
            'Field ref differs': "Reference label changes from the coordinate name during export",
            '1 channel label(s) differ': "Reference label changes from the coordinate name during export",
        },
    ),
    MffTestCase(
        61,
        "MFF_Files/Bugs/issue22/CNTL001_P50Sup_T1_20150608_1530.mff",
        info="Differences checked and OK - reference renamed for some reason",
        etc=LAYOUT | VERSION_0,
        differences={
            **CHANNELS,
            'Field ref differs': REFERENCE_NOTE,
            'Field event differs': TIME,
            '1 channel label(s) differ': REFERENCE_NOTE,
            'Event fields "begintime" are NOT OK (100.0 % of them)': TIME,
            'Event fields "name" are NOT OK (99.7 % of them)': TRACK,
        },
    ),
    MffTestCase(
        62,
        "MFF_Files/Bugs/issue25/2197LA_creativity1.mff",
        info="Differences checked and OK - reference renamed for some reason",
        etc=LAYOUT | RECORDING_TIME,
        differences={
            **CHANNELS,
            'Field event differs': TIME,
            'Event fields "begintime" are NOT OK (60.0 % of them)': TIME,
            'Event latency (100.0 %) are not OK (abs diff of these is 0.0026 samples)': TIME,
        },
    ),
    MffTestCase(
        63,
        "MFF_Files/Bugs/issue28/auditory_run01.mff",
        info="Differences checked and OK - reference renamed for some reason",
        etc=RECORDING_TIME,
        differences={
            **CHANNELS,
            'Field ref differs': REFERENCE_NOTE,
            'Field event differs': TIME,
            '1 channel label(s) differ': REFERENCE_NOTE,
            'Event fields "begintime" are NOT OK (100.0 % of them)': TIME,
        },
    ),
)

SINGLE_FILEIO_FILES: tuple[str, ...] = (
    "MFF_Files/Unprocessed Continuous/32 channels/NIA_333ms_HCGSN32_test01.mff",
    "MFF_Files/OtherFilesDavid/01_024 0531 1145_seg_fil_bcr_ave_WITH_AUTONOMOUS.mff",
)


# Direct imports only. Each cross read uses the same reader for both exports.
PARITY_EXPECTED = {
    index: {
        "Field history differs": ("private/eeg_checkset logs the EEGLAB version", "one line, 99 characters for dev"),
        "Field etc differs": ("private/eeg_checkset stamps EEG.etc", "one field, eeglabvers"),
    }
    for index in range(1, 64)
}

# R2025b measurements grouped by identical maxima and comparator messages.
# The boolean records whether the fiducials in chaninfo.nodatchans also differ.
for _cases, _fiducials, _degrees, _xyz, _radius in (
    ((1, 2, 28, 48, 56), True, 5.684341886080802e-14, 2.6645352591003757e-15, 5.551115123125783e-17),
    ((3, 39), True, 5.684341886080802e-14, 4.440892098500626e-15, 0.0),
    ((5, 7, 9, 11, 19, 20, 34, 45, 47, 52, 53), False,
     5.684341886080802e-14, 7.105427357601002e-15, 1.1102230246251565e-16),
    ((6, 27, 57), True, 5.684341886080802e-14, 3.552713678800501e-15, 5.551115123125783e-17),
    ((12, 37, 38, 46, 54, 59, 61), True, 5.684341886080802e-14, 4.440892098500626e-15, 5.551115123125783e-17),
    ((13, 16, 63), True, 5.684341886080802e-14, 4.440892098500626e-15, 1.1102230246251565e-16),
    ((14,), True, 3.197442310920451e-14, 6.439293542825908e-15, 1.1102230246251565e-16),
    ((17,), False, 5.684341886080802e-14, 4.440892098500626e-15, 1.1102230246251565e-16),
    ((31, 40, 41, 42, 43), True, 5.684341886080802e-14, 7.105427357601002e-15, 1.1102230246251565e-16),
    ((32,), False, 5.684341886080802e-14, 4.440892098500626e-15, 5.551115123125783e-17),
    ((49, 58, 62), True, 7.105427357601002e-14, 5.995204332975845e-15, 1.1102230246251565e-16),
    ((55,), True, 1.1368683772161603e-13, 6.217248937900877e-15, 1.6653345369377348e-16),
    ((60,), True, 5.684341886080802e-14, 4.884981308350689e-15, 1.1102230246251565e-16),
):
    _note = (
        "Float64 rounding in cart2sph and sph2cart across channels and fiducials",
        {"degrees": _degrees, "xyz": _xyz, "radius": _radius},
    )
    for _index in _cases:
        PARITY_EXPECTED[_index]["Field chanlocs differs"] = _note
        PARITY_EXPECTED[_index]["Field urchanlocs differs"] = _note
        if _fiducials:
            PARITY_EXPECTED[_index]["Field chaninfo differs"] = _note
