function [origFilename, origFilepath, origSaved, emptyBackup] = mfftest_save_set(EEG, setPath)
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

  info = whos('EEG');
  if info.bytes >= 2 * 1024^3
    save(setPath, '-struct', 'EEG', '-v7.3');
  else
    save(setPath, '-struct', 'EEG', '-v7');
  end
end
