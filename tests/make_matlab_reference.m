function make_matlab_reference(publicEgiDir, outDir)
% Generate tests/data/public_reference/<name>.json from mff_import 5.1
% for the public EGI MFF folders of mne-testing-data.

  repoRoot = fileparts(fileparts(mfilename('fullpath')));
  if nargin < 1 || isempty(publicEgiDir)
    cacheRoot = getenv('MFF_PUBLIC_DATA');
    if isempty(cacheRoot)
      error('Provide publicEgiDir or set MFF_PUBLIC_DATA.');
    end
    if exist(fullfile(cacheRoot, 'EGI'), 'dir')
      publicEgiDir = fullfile(cacheRoot, 'EGI');
    else
      publicEgiDir = cacheRoot;
    end
  end
  if nargin < 2 || isempty(outDir)
    outDir = fullfile(repoRoot, 'tests', 'data', 'public_reference');
  end
  if ~exist(outDir, 'dir')
    mkdir(outDir);
  end

  manifestPath = fullfile(repoRoot, 'tests', 'data', 'public_mff_files.json');
  if exist(manifestPath, 'file')
    manifest = jsondecode(fileread(manifestPath));
    mffNames = fieldnames(manifest.folders);
    % jsondecode converts valid identifiers; read exact folder keys from list if present
    if isfield(manifest, 'folder_names')
      mffNames = cellstr(manifest.folder_names);
    end
  else
    listing = dir(fullfile(publicEgiDir, '*.mff'));
    mffNames = {listing([listing.isdir]).name};
  end

  matlabVer = version;
  pluginVer = eegplugin_mffmatlabio;

  for iFile = 1:length(mffNames)
    mffName = mffNames{iFile};
    [~, stem, ext] = fileparts(mffName);
    if ~strcmp(ext, '.mff')
      stem = mffName;
      mffName = [mffName '.mff'];
    end
    mffPath = fullfile(publicEgiDir, mffName);
    if ~exist(mffPath, 'dir')
      error('Missing public MFF folder: %s', mffPath);
    end

    tmpCopy = [tempname '.mff'];
    exported = [tempname '.mff'];
    copyfile(mffPath, tmpCopy);

    ref = struct();
    ref.mff_name = mffName;
    ref.matlab_version = matlabVer;
    ref.plugin_version = pluginVer;

    recTime17 = '';
    try
      EEG = mff_import(tmpCopy);
      ref.error = [];
      sz = size(EEG.data);
      ref.data_shape = sz;
      ref.nbchan = double(EEG.nbchan);
      ref.srate = double(EEG.srate);
      ref.pnts = double(EEG.pnts);
      ref.trials = double(EEG.trials);
      ref.xmin = double(EEG.xmin);
      ref.xmax = double(EEG.xmax);
      if ischar(EEG.ref)
        ref.ref = EEG.ref;
      else
        ref.ref = '';
      end
      ref.n_epochs = double(length(EEG.epoch));

      if isfield(EEG.etc, 'timezone') && ischar(EEG.etc.timezone)
        ref.etc_timezone = EEG.etc.timezone;
      else
        ref.etc_timezone = '';
      end
      ref.etc_mffversion = double(EEG.etc.mffversion);
      recTime17 = sprintf('%.17g', double(EEG.etc.recordingtime));
      ref.etc_recordingtime = '__REC_TIME_17__';

      if isempty(EEG.chanlocs)
        ref.chan_labels = {};
        ref.chan_types = {};
        ref.chan_X = {};
        ref.chan_Y = {};
        ref.chan_Z = {};
      else
        nLoc = length(EEG.chanlocs);
        ref.chan_labels = {EEG.chanlocs.labels};
        cTypes = cell(1, nLoc);
        cX = cell(1, nLoc);
        cY = cell(1, nLoc);
        cZ = cell(1, nLoc);
        for iLoc = 1:nLoc
          if isfield(EEG.chanlocs, 'type') && ischar(EEG.chanlocs(iLoc).type)
            cTypes{iLoc} = EEG.chanlocs(iLoc).type;
          else
            cTypes{iLoc} = '';
          end
          if isfield(EEG.chanlocs, 'X') && ~isempty(EEG.chanlocs(iLoc).X)
            cX{iLoc} = double(EEG.chanlocs(iLoc).X);
          else
            cX{iLoc} = [];
          end
          if isfield(EEG.chanlocs, 'Y') && ~isempty(EEG.chanlocs(iLoc).Y)
            cY{iLoc} = double(EEG.chanlocs(iLoc).Y);
          else
            cY{iLoc} = [];
          end
          if isfield(EEG.chanlocs, 'Z') && ~isempty(EEG.chanlocs(iLoc).Z)
            cZ{iLoc} = double(EEG.chanlocs(iLoc).Z);
          else
            cZ{iLoc} = [];
          end
        end
        ref.chan_types = cTypes;
        ref.chan_X = cX;
        ref.chan_Y = cY;
        ref.chan_Z = cZ;
      end

      evList = cell(1, length(EEG.event));
      for iEv = 1:length(EEG.event)
        evObj = struct();
        evObj.type = char_or_empty(EEG.event(iEv).type);
        evObj.latency = double(EEG.event(iEv).latency);
        if isfield(EEG.event, 'duration') && ~isempty(EEG.event(iEv).duration)
          evObj.duration = double(EEG.event(iEv).duration);
        else
          evObj.duration = [];
        end
        if isfield(EEG.event, 'begintime')
          evObj.begintime = char_or_empty(EEG.event(iEv).begintime);
        else
          evObj.begintime = '';
        end
        if isfield(EEG.event, 'code')
          evObj.code = char_or_empty(EEG.event(iEv).code);
        else
          evObj.code = '';
        end
        if isfield(EEG.event, 'mffkeys')
          evObj.mffkeys = char_or_empty(EEG.event(iEv).mffkeys);
        else
          evObj.mffkeys = '';
        end
        if isfield(EEG.event, 'epoch') && ~isempty(EEG.event(iEv).epoch)
          evObj.epoch = double(EEG.event(iEv).epoch);
        else
          evObj.epoch = [];
        end
        evList{iEv} = evObj;
      end
      ref.events = evList;

      nSamp = min(10, size(EEG.data, 2));
      % Cell arrays preserve the outer JSON array even with one channel.
      ref.first_10_samples = num2cell(round_sig9(double(EEG.data(:, 1:nSamp, 1))), 2);

      nCh = size(EEG.data, 1);
      chSum = zeros(1, nCh);
      chAbsSum = zeros(1, nCh);
      for iCh = 1:nCh
        vals = double(reshape(EEG.data(iCh, :, :), 1, []));
        chSum(iCh) = sum(vals);
        chAbsSum(iCh) = sum(abs(vals));
      end
      ref.channel_sum = num2cell(chSum);
      ref.channel_abs_sum = num2cell(chAbsSum);
      digest = java.security.MessageDigest.getInstance('SHA-256');
      bytes = typecast(single(EEG.data(:)), 'int8');
      ref.data_sha256 = lower(reshape(dec2hex(typecast(digest.digest(bytes), 'uint8'), 2).', 1, []));

      % 5.1 changes some event times on export. Capture the actual result.
      mff_export(EEG, exported);
      again = mff_import(exported);
      ref.roundtrip_latency = num2cell([again.event.latency]);
      if isfield(again.event, 'begintime')
        ref.roundtrip_begintime = {again.event.begintime};
      else
        % A boundary-only recording has no event track.
        ref.roundtrip_begintime = repmat({''}, 1, numel(again.event));
      end
    catch
      l = lasterror;
      if ~strcmp(stem, 'test_egi_pns_bug') || ~contains(l.message, 'reshape')
        rethrow(l);
      end
      ref.error = l.message;
    end
    if exist(exported, 'dir')
      rmdir(exported, 's');
    end
    if exist(tmpCopy, 'dir')
      rmdir(tmpCopy, 's');
    end

    txt = jsonencode(ref, 'PrettyPrint', true);
    if ~isempty(recTime17)
      txt = strrep(txt, '"__REC_TIME_17__"', recTime17);
    end
    outJson = fullfile(outDir, [stem '.json']);
    fid = fopen(outJson, 'w');
    if fid == -1
      error('Cannot write %s', outJson);
    end
    fwrite(fid, [txt newline], 'char');
    fclose(fid);
  end
end

function s = char_or_empty(val)
  if ischar(val)
    s = val;
  elseif isnumeric(val) && ~isempty(val)
    s = num2str(val);
  else
    s = '';
  end
end

function out = round_sig9(vals)
  if isempty(vals)
    out = vals;
    return;
  end
  strs = compose('%.9g', vals);
  out = reshape(str2double(strs), size(vals));
end
