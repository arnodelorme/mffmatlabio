function [ok, msg, txt] = mfftest_fileio(target, inFile, outFile)
% Run FieldTrip File-IO MFF tests matching test_single_fileio_file.m and test_mff_files.m.
% target: 'single' | 'fileio' | 'fileioeeglab'

  ok = false;
  msg = '';
  txt = '';

  outDir = fileparts(outFile);
  if ~isempty(outDir) && ~exist(outDir, 'dir')
    mkdir(outDir);
  end
  if exist(outFile, 'dir')
    rmdir(outFile, 's');
  end

  if strcmpi(target, 'single')
    try
      ft_defaults;
      hdr = ft_read_header(inFile, 'headerformat', 'egi_mff_v3');
      evt = ft_read_event(inFile, 'eventformat', 'egi_mff_v3', 'header', hdr);
      dat = ft_read_data(inFile, 'dataformat', 'egi_mff_v3', 'header', hdr);
      ft_write_data(outFile, dat, 'header', hdr, 'event', evt, 'dataformat', 'mff');
      ok = true;
    catch
      l = lasterror;
      msg = l.message;
    end
    return;
  end

  repoRoot = fileparts(which('mff_import'));
  oldDir = pwd;
  cleanupObj = onCleanup(@() cd(oldDir));
  cd(fullfile(repoRoot, 'private'));

  try
    ft_defaults;
    hdr = ft_read_header(inFile, 'headerformat', 'egi_mff_v3');
    event = ft_read_event(inFile, 'eventformat', 'egi_mff_v3', 'header', hdr);
    dat = ft_read_data(inFile, 'dataformat', 'egi_mff_v3', 'header', hdr);
    EEG = pop_fileio2(hdr, dat, event);
  catch
    l = lasterror;
    msg = l.message;
    return;
  end

  if strcmpi(target, 'fileioeeglab')
    try
      EEG2 = mff_import(inFile);
    catch
      l = lasterror;
      msg = l.message;
      return;
    end
  elseif strcmpi(target, 'fileio')
    try
      ft_write_data(outFile, dat, 'header', hdr, 'event', event, 'dataformat', 'mff');
      hdr2 = ft_read_header(outFile, 'headerformat', 'egi_mff_v3');
      % The MATLAB script passes the original header to both readers.
      event2 = ft_read_event(outFile, 'eventformat', 'egi_mff_v3', 'header', hdr);
      dat2 = ft_read_data(outFile, 'dataformat', 'egi_mff_v3', 'header', hdr);
      EEG2 = pop_fileio2(hdr2, dat2, event2);
    catch
      l = lasterror;
      msg = l.message;
      return;
    end
  else
    error('Unknown fileio target: %s', target);
  end

  try
    txt = evalc('eeg_compare(EEG, EEG2);');
    ok = true;
  catch err
    msg = err.message;
    if ~isempty(err.stack)
      msg = sprintf('%s (line %d): %s', err.stack(1).name, err.stack(1).line, msg);
    end
  end
  close all;
end
