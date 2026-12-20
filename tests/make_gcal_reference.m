function make_gcal_reference(mffFile, outJson)
% Write tests/data/gcal_reference.json for issue #59 GCAL regression test.

  repoRoot = fileparts(fileparts(mfilename('fullpath')));
  if nargin < 1 || isempty(mffFile)
    baseFolder = getenv('MFF_TEST_DATA');
    if isempty(baseFolder)
      error('MFF_TEST_DATA is not set and no mffFile was provided.');
    end
    mffFile = fullfile(baseFolder, 'MFF_Files', 'Unprocessed Continuous', ...
      '32 channels', 'NIA_333ms_HCGSN32_test01.mff');
  end
  if nargin < 2 || isempty(outJson)
    outJson = fullfile(repoRoot, 'tests', 'data', 'gcal_reference.json');
  end

  if ~exist(mffFile, 'dir')
    error('MFF folder not found: %s', mffFile);
  end

  tmpCopy = fullfile(tempdir, ['mff_gcal_ref_' char(java.util.UUID.randomUUID) '.mff']);
  copyfile(mffFile, tmpCopy);
  cleanupObj = onCleanup(@() rmdir(tmpCopy, 's'));
  mffFile = tmpCopy;

  info1 = mff_importinfon(mffFile, 1);
  if ~isfield(info1, 'calibration') || isempty(info1.calibration)
    error('No GCAL calibration found in Info1.xml of %s', mffFile);
  end
  gcal = round_sig9(double(info1.calibration(:)'));

  [rawBlocks, ~, ~, ~] = mff_importsignal(mffFile);
  rawData = [rawBlocks{:}];
  nSamples = min(20, size(rawData, 2));
  rawFirst20 = round_sig9(double(rawData(:, 1:nSamples)));

  EEG = mff_import(mffFile);
  calFirst20 = round_sig9(double(EEG.data(:, 1:nSamples, 1)));

  ref = struct();
  ref.file = 'MFF_Files/Unprocessed Continuous/32 channels/NIA_333ms_HCGSN32_test01.mff';
  ref.matlab_version = version;
  ref.plugin_version = eegplugin_mffmatlabio;
  ref.data_size = size(EEG.data);
  ref.srate = round_sig9(double(EEG.srate));
  ref.n_samples_stored = nSamples;
  ref.gcal = gcal;
  ref.raw_first_20 = rawFirst20;
  ref.calibrated_first_20 = calFirst20;

  outDir = fileparts(outJson);
  if ~exist(outDir, 'dir')
    mkdir(outDir);
  end
  txt = jsonencode(ref, 'PrettyPrint', true);
  fid = fopen(outJson, 'w');
  if fid == -1
    error('Cannot write %s', outJson);
  end
  fwrite(fid, [txt newline], 'char');
  fclose(fid);
end

function out = round_sig9(vals)
  strs = compose('%.9g', vals);
  out = reshape(str2double(strs), size(vals));
end
