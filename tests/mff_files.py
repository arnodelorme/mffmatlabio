"""The 63 MFF test entries of test_mff_files.m in exact script order.

Each entry keeps:
- ``index``: 1-based file number in ``test_mff_files.m`` (1..63, duplicate kept)
- ``file``: path relative to ``MFF_TEST_DATA`` (all start with ``MFF_Files/``)
- ``info``: the ``inputFilenames(i).info`` string in ``test_mff_files.m``, or ``None``
- ``expected``: mapping ``{exact_eeg_compare_line: stated_reason}`` beyond ``ALWAYS_EXPECTED``
- ``expected_error``: ``(stage, message_substring)`` when MATLAB fails on the file, or ``None``
"""

from __future__ import annotations

from dataclasses import dataclass, field


# Differences produced on every round trip because mff_import sets EEG.setname
# from the folder name of the imported .mff bundle.
ALWAYS_EXPECTED: dict[str, str] = {
    "Field setname differs": "mff_import sets EEG.setname to the .mff folder name, which changes on export",
}

# Entry 25 in test_mff_files.m has a bare string literal on the same line that
# MATLAB evaluates and discards instead of assigning to inputFilenames(end).info.
NS500_ORIGINAL_BARE_NOTE = (
    "Differences in begintime due to File version 0 vs version 3 (nanoseconds vs microseconds) - OK"
)


@dataclass(frozen=True)
class MffTestCase:
    """One MFF dataset case from ``test_mff_files.m``."""

    index: int
    file: str
    info: str | None = None
    expected: dict[str, str] = field(default_factory=dict)
    expected_error: tuple[str, str] | None = None
    unresolved: bool = False


MFF_FILES: tuple[MffTestCase, ...] = (
    MffTestCase(1, "MFF_Files/Bugs/RHYM_MFF_issue19/AA_1756.mff"),
    MffTestCase(2, "MFF_Files/Bugs/RHYM_MFF_issue19/AA_1845.mff"),
    MffTestCase(3, "MFF_Files/Unprocessed Continuous/32 channels/NIA_333ms_HCGSN32_test01.mff"),
    MffTestCase(4, "MFF_Files/Unprocessed Continuous/128 channels/GNG2_002_1v_cln.nsf.mff"),
    MffTestCase(5, "MFF_Files/Unprocessed Continuous/256 channels/VTD_993.1.ses.mff"),
    MffTestCase(6, "MFF_Files/Unprocessed Continuous/64 channels/NIA_333msHCGSN64_test01.mff"),
    MffTestCase(7, "MFF_Files/Continuous with Video/ZZ2_018 0416 2110.mff"),
    MffTestCase(
        8,
        "MFF_Files/Grand Average Multiple Subjects/GNG_F_Day_1_GAve.mff",
        info="Differences in begintime have been verified and are OK (begintime diff less than 10 microsec)",
    ),
    MffTestCase(9, "MFF_Files/Individual Averaging multiple categories/LLL_01.1_T108_0691.ave.mff"),
    MffTestCase(
        10,
        "MFF_Files/Individual Averaging multiple subjects/GNG_F_Day_1_Combined_blc_ref.mff",
        info="Differences in begintime have been verified and are OK (begintime diff less than 10 microsec)",
    ),
    MffTestCase(11, "MFF_Files/Segmented with multiple categories/NIA_P_013.ses.fil.seg.mff"),
    MffTestCase(
        12,
        "MFF_Files/OtherFilesArnaud/9999_20160309_011903.mff",
        info="Differences in begintime have been verified and are OK (begintime diff less than 10 microsec)",
    ),
    MffTestCase(13, "MFF_Files/OtherFilesArnaud/coma_LA_MOH1_20160411_060749.mff"),
    MffTestCase(14, "MFF_Files/OtherFilesArnaud/data.mff"),
    MffTestCase(15, "MFF_Files/OtherFilesArnaud/multiSubj_seg_LLL_06.cmbave.mff"),
    MffTestCase(16, "MFF_Files/OtherFilesArnaud/Nicolas_CerCo_SI_STE_test1_20151009_034300.mff"),
    MffTestCase(17, "MFF_Files/OtherFilesDavid/ATD256_1.mff"),
    MffTestCase(
        18,
        "MFF_Files/OtherFilesDavid/GNG2_014_1s_cln.seg.mff",
        info="Differences need further investigation - has been transmitted to Philips for comments",
        unresolved=True,
    ),
    MffTestCase(19, "MFF_Files/OtherFilesDavid/VTD_7Ss_bcr.gav.mff"),
    MffTestCase(20, "MFF_Files/OtherFilesDavid/VTD_993.1.ses .mff"),
    MffTestCase(21, "MFF_Files/OtherFilesDavid/4ms_5uV.nsr.mff"),
    MffTestCase(22, "MFF_Files/OtherFilesDavid/01_024 0531 1145_seg_fil_bcr_ave_WITH_AUTONOMOUS.mff"),
    MffTestCase(
        23,
        "MFF_Files/OtherFilesRobert/bug1427/Long64ChannelWithEvents.mff",
        info="Differences in begintime have been verified and are OK (less than 10 microseconds)",
    ),
    MffTestCase(
        24,
        "MFF_Files/OtherFilesRobert/bug1427/NS500Sine6Hz.mff",
        info="Differences in begintime due to version 0 vs version 3 - OK",
    ),
    MffTestCase(25, "MFF_Files/OtherFilesRobert/bug629/pilot05_test 20110120 1433.mff"),
    # In test_mff_files.m line 85, NS500_ORIGINAL_BARE_NOTE sits after a semicolon without
    # `inputFilenames(end).info = ...`, so MATLAB never stored or printed it.
    MffTestCase(26, "MFF_Files/OtherFilesRobert/original/eeg/egi/NS500Sine6Hz.mff", info=None),
    MffTestCase(27, "MFF_Files/Bugs/SPBI023_20150414_1357.mff"),
    MffTestCase(
        28,
        "MFF_Files/Treys_files/MMVTD_Continuous_EEG.mff",
        info="Name difference is one TCP/IP event, not sure it can be fixed because name is not exported like other fields in mff_exportevents",
    ),
    MffTestCase(
        29,
        "MFF_Files/Treys_files/MMI_HC1_20180314_093330_physio_only.mff",
        info="Issue with 'relativeBeginTime (event 364 differs) - field is not exported back and is not 0 in original file - field not used anyway",
    ),
    MffTestCase(30, "MFF_Files/OtherFilesJoe/SLI_30.ave.mff"),
    MffTestCase(31, "MFF_Files/OtherFilesJoe/EEG-fMRI_seg_1.mff"),
    MffTestCase(32, "MFF_Files/OtherFilesJoe/1001_fil_bcr_ref_seg.mff"),
    MffTestCase(
        33,
        "MFF_Files/OtherFilesKyle/Grand_Average_Example.mff",
        info="Differences in MFF keys and begin latencies have been verified - latencies are identical by the way",
    ),
    MffTestCase(
        34,
        "MFF_Files/OtherFilesKyle/Individual_Subject_Segmented_Example.mff",
        info="Latency differences have been verified",
    ),
    MffTestCase(35, "MFF_Files/OtherFilesKyle/Multiple_Subject_Averages_Example.mff"),
    MffTestCase(36, "MFF_Files/OtherFilesMark/MMVTD_fil_fil_seg_1_ave.mff"),
    MffTestCase(37, "MFF_Files/OtherFilesMark/MMVTD_fil_fil_seg_1.mff"),
    MffTestCase(38, "MFF_Files/OtherFilesMark/MMVTD_fil.mff"),
    MffTestCase(39, "MFF_Files/Bugs/14_20191101_105925.mff"),
    MffTestCase(40, "MFF_Files/Bugs/catherine/PS38_V1_S1_fMRI_Vis_block_20180516_104228.mff"),
    MffTestCase(
        41,
        "MFF_Files/Bugs/catherine/TestIO_PS38_V1_S1_fMRI_Vis_block_20180516_104228_mrr_fil_bcr_qrs_obs_seg.mff",
    ),
    MffTestCase(42, "MFF_Files/Bugs/catherine/TestIO_PS38_V1_S1_fMRI_Vis_block_20180516_104228.mff"),
    MffTestCase(43, "MFF_Files/Bugs/forArnoFromJoe2/demo_20130911_1214NS5_seg.mff"),
    MffTestCase(44, "MFF_Files/Bugs/forArnoFromJoe2/GNG2_002_1v_cln.seg.mff"),
    MffTestCase(45, "MFF_Files/Bugs/forArnoFromJoe2/NIA_P_013.ses.fil.seg.mff"),
    MffTestCase(46, "MFF_Files/Bugs/issue1/samp_file.mff"),
    MffTestCase(
        47,
        "MFF_Files/Bugs/issue4/0027_Sungjin_20170403_114721_Hfil_Lfil_seg_bcr_blc_ref.mff",
        info="File with categories and also missing data portions - cannot be properly handled by EEGLAB",
        unresolved=True,
    ),
    MffTestCase(48, "MFF_Files/Bugs/issue6/Baseline_PreNback.mff"),
    MffTestCase(49, "MFF_Files/Bugs/issue16/s34_control_20190507_022838.mff"),
    MffTestCase(50, "MFF_Files/Bugs/issue17/AV1_AV.mff"),
    MffTestCase(51, "MFF_Files/Bugs/KHA_SEP_20180529_110628_epoched_300ms_ave.mff"),
    MffTestCase(52, "MFF_Files/Bugs/KHA_SEP_20180529_110628_epoched_300ms.mff"),
    MffTestCase(
        53,
        "MFF_Files/Bugs/KHA_SEP_20180529_110628.mff",
        info="One channel difference OK (E1001 vs E129) because eeg_importcoordinates does not store chan number (1001 in original)",
    ),
    MffTestCase(
        54,
        "MFF_Files/Bugs/mattan/2002 20120824 dis copy.mff",
        info="Differences in begintime have been verified and are OK (begintime diff than 10 microseconds)",
    ),
    MffTestCase(55, "MFF_Files/Bugs/Piezo_EqptTest1K_8_6_15.mff"),
    MffTestCase(56, "MFF_Files/Bugs/Priefer_AV1_AV_import_export_issue_to_test_in_NETstation/AV1_AV.mff"),
    MffTestCase(57, "MFF_Files/Bugs/SPBI023_20150414_1357.mff"),
    MffTestCase(58, "MFF_Files/Bugs/trevor/SSDE_P004_RSEEG_EO_BS_20180922_042706.mff"),
    MffTestCase(59, "MFF_Files/Bugs/zhaodi.mff"),
    MffTestCase(60, "MFF_Files/Bugs/issue21/EEG_VisualMotor_Run01.mff"),
    MffTestCase(
        61,
        "MFF_Files/Bugs/issue22/CNTL001_P50Sup_T1_20150608_1530.mff",
        info="Differences checked and OK - reference renamed for some reason",
    ),
    MffTestCase(
        62,
        "MFF_Files/Bugs/issue25/2197LA_creativity1.mff",
        info="Differences checked and OK - reference renamed for some reason",
    ),
    MffTestCase(
        63,
        "MFF_Files/Bugs/issue28/auditory_run01.mff",
        info="Differences checked and OK - reference renamed for some reason",
    ),
)

SINGLE_FILEIO_FILES: tuple[str, ...] = (
    "MFF_Files/Unprocessed Continuous/32 channels/NIA_333ms_HCGSN32_test01.mff",
    "MFF_Files/OtherFilesDavid/01_024 0531 1145_seg_fil_bcr_ave_WITH_AUTONOMOUS.mff",
)
