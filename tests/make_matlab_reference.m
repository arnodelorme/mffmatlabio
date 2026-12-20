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

    tmpCopy = fullfile(tempdir, ['mff_pub_ref_' stem '.mff']);
    if exist(tmpCopy, 'dir')
      rmdir(tmpCopy, 's');
    end
    copyfile(mffPath, tmpCopy);

    ref = struct();
    ref.mff_name = mffName;
    ref.matlab_version = matlabVer;
    ref.plugin_version = pluginVer;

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

      if isempty(EEG.chanlocs)
        ref.chan_labels = {};
      else
        ref.chan_labels = {EEG.chanlocs.labels};
      end

      evList = cell(1, length(EEG.event));
      for iEv = 1:length(EEG.event)
        evObj = struct();
        evObj.type = EEG.event(iEv).type;
        evObj.latency = double(EEG.event(iEv).latency);
        if isfield(EEG.event, 'duration') && ~isempty(EEG.event(iEv).duration)
          evObj.duration = double(EEG.event(iEv).duration);
        else
          evObj.duration = [];
        end
        evList{iEv} = evObj;
      end
      ref.events = evList;

      nSamp = min(10, size(EEG.data, 2));
      ref.first_10_samples = round_sig9(double(EEG.data(:, 1:nSamp, 1)));

      nCh = size(EEG.data, 1);
      chSum = zeros(1, nCh);
      chAbsSum = zeros(1, nCh);
      for iCh = 1:nCh
        vals = double(reshape(EEG.data(iCh, :, :), 1, []));
        chSum(iCh) = sum(vals);
        chAbsSum(iCh) = sum(abs(vals));
      end
      ref.channel_sum = chSum;
      ref.channel_abs_sum = chAbsSum;
    catch
      l = lasterror;
      ref.error = l.message;
    end
    if exist(tmpCopy, 'dir')
      rmdir(tmpCopy, 's');
    end

    txt = encode_ref_json(ref);
    outJson = fullfile(outDir, [stem '.json']);
    fid = fopen(outJson, 'w');
    if fid == -1
      error('Cannot write %s', outJson);
    end
    fwrite(fid, [txt newline], 'char');
    fclose(fid);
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

function txt = encode_ref_json(ref)
  % Ensure length-1 cell/vector fields stay JSON arrays rather than scalars.
  if isfield(ref, 'chan_labels') && iscell(ref.chan_labels) && isscalar(ref.chan_labels)
    singleLabel = true;
  else
    singleLabel = false;
  end
  if isfield(ref, 'events') && iscell(ref.events) && isscalar(ref.events)
    singleEvent = true;
  else
    singleEvent = false;
  end
  if isfield(ref, 'channel_sum') && isnumeric(ref.channel_sum) && isscalar(ref.channel_sum)
    singleChan = true;
  else
    singleChan = false;
  end

  txt = jsonencode(ref, 'PrettyPrint', true);
  if singleLabel || singleEvent || singleChan
    % Post-process via Python or string sentinel if ever scalar; handled cleanly in Python loader too.
    if singleLabel
      lblJson = jsonencode(ref.chan_labels{1});
      txt = strrep(txt, ['"chan_labels": ' lblJson], ['"chan_labels": [' lblJson ']']);
    end
  end
end
