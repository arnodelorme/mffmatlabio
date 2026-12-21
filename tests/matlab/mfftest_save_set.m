function [origFilename, origFilepath, origSaved, emptyBackup, timeBounds, epochBackup] = mfftest_save_set(EEG, setPath)
% Save an EEGLAB dataset structure directly to a MAT file without pop_saveset.
% Uses MAT v7 below 2 GiB and MAT v7.3 at or above 2 GiB.

  if isfield(EEG, 'filename') && ischar(EEG.filename)
    origFilename = EEG.filename;
  else
    origFilename = '';
  end
  if isfield(EEG, 'filepath') && ischar(EEG.filepath)
    origFilepath = EEG.filepath;
  else
    origFilepath = '';
  end
  if isfield(EEG, 'saved') && ischar(EEG.saved)
    origSaved = EEG.saved;
  else
    origSaved = '';
  end

  % EEGPrep can turn an empty 0x0 double into 1x0 in mixed event fields.
  % Record only entries that MATLAB itself found equal to [].
  emptyBackup = [];
  if isfield(EEG.event, 'mffkeysbackup')
    values = {EEG.event.mffkeysbackup};
    emptyBackup = find(cellfun(@(v) isequal(v, []), values));
  end

  % EEGPrep also rebuilds nested epoch cells. Preserve the original row
  % of backup strings per epoch, before the loader converts those cells.
  epochBackup = '';
  if isfield(EEG.epoch, 'eventmffkeysbackup')
    rows = {EEG.epoch.eventmffkeysbackup};
    for i = 1:numel(rows)
      if iscell(rows{i})
        rows{i}(cellfun(@(v) isequal(v, []), rows{i})) = {''};
      end
    end
    epochBackup = jsonencode(rows);
  end

  timeBounds = [EEG.xmin EEG.xmax];
  info = whos('EEG');
  if info.bytes >= 2 * 1024^3
    save(setPath, '-struct', 'EEG', '-v7.3');
  else
    save(setPath, '-struct', 'EEG', '-v7');
  end
end
