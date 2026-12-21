function [stage, msg, txt, metaA, metaB] = mfftest_roundtrip(inFile, outFile, setA, setB)
% Run one MFF import -> export -> reimport round trip and private/eeg_compare.m.
% Saves both EEG structures directly as MAT files without pop_saveset.

  stage = 'import';
  msg = '';
  txt = '';
  metaA = {'', '', ''};
  metaB = {'', '', ''};

  outDir = fileparts(outFile);
  if ~isempty(outDir) && ~exist(outDir, 'dir')
    mkdir(outDir);
  end
  if exist(outFile, 'dir')
    rmdir(outFile, 's');
  end

  try
    EEG = mff_import(inFile);
  catch
    l = lasterror;
    msg = l.message;
    return;
  end

  stage = 'export';
  try
    mff_export(EEG, outFile);
  catch
    l = lasterror;
    msg = l.message;
    return;
  end

  stage = 'reimport';
  try
    EEG2 = mff_import(outFile);
  catch
    l = lasterror;
    msg = l.message;
    return;
  end

  stage = 'done';
  repoRoot = fileparts(which('mff_import'));
  oldDir = pwd;
  cleanupObj = onCleanup(@() cd(oldDir));
  cd(fullfile(repoRoot, 'private'));
  txt = evalc('eeg_compare(EEG, EEG2);');
  close all;
  clear cleanupObj;

  if nargin >= 3 && ~isempty(setA)
    [fnA, fpA, svA, emptyA, boundsA, epochA] = mfftest_save_set(EEG, setA);
    metaA = {fnA, fpA, svA, emptyA, boundsA, epochA};
  end
  if nargin >= 4 && ~isempty(setB)
    [fnB, fpB, svB, emptyB, boundsB, epochB] = mfftest_save_set(EEG2, setB);
    metaB = {fnB, fpB, svB, emptyB, boundsB, epochB};
  end
end
