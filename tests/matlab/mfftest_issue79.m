function txt = mfftest_issue79(srcMff, workDir)
% Test cuts in signal data and block headers on copies of test_egi_pns.mff
% from mne-testing-data. Stop at the first failed check (issue #79).

  txt = '';
  if ~exist(workDir, 'dir'), mkdir(workDir); end
  ref = fullfile(workDir, 'reference.mff');
  two = fullfile(workDir, 'two.mff');
  f = fullfile(workDir, 'cut.mff');
  newcopy(srcMff, ref);
  newcopy(srcMff, two);
  eeg = readblock(fullfile(ref, 'signal1.bin'));
  pns = readblock(fullfile(ref, 'signal2.bin'));
  writeblocks(fullfile(two, 'signal1.bin'), eeg, {eeg.data, eeg.data(1:1000,:)}, 4488);
  writeblocks(fullfile(two, 'signal2.bin'), pns, {pns.data, pns.data(1:1000,:)}, 4488);
  setepoch(two, 3488, 4488);

  lastwarn('');
  evalc('oneBlock = mff_importsignal(ref);');
  check(isempty(lastwarn) && numel(oneBlock) == 1, 'unchanged recording');
  evalc('twoBlocks = mff_importsignal(two);');
  check(isempty(lastwarn) && numel(twoBlocks) == 2, 'two complete blocks');
  check(isequaln(twoBlocks{1}, oneBlock{1}) && size(twoBlocks{2}, 2) == 1000, 'reference data');
  txt = addline(txt, 'complete recordings: 3488 and 3488 + 1000 samples, no warning');

  % A cut inside the EEG data, with and without the PNS file.
  newcopy(ref, f);
  cutfile(fullfile(f, 'signal1.bin'), 32768);
  [msg, blocks] = readcut(f);
  checkdata(msg, 1, 8192, 255, 257);
  expected = oneBlock{1};
  expected(255,2273:end) = 0;
  expected(256:257,:) = 0;
  check(isequaln(blocks, {expected}), 'wrong EEG samples after the cut');
  evalc('EEG = mff_import(f);');
  check(EEG.nbchan == 264 && EEG.pnts == 3488, 'full import after the EEG cut');
  txt = addline(txt, 'signal1.bin: 8192 missing in channels 255 to 257, mff_import: %d x %d', EEG.nbchan, EEG.pnts);
  delete(fullfile(f, 'signal2.bin'));
  [msg, blocks] = readcut(f);
  checkdata(msg, 1, 8192, 255, 257);
  check(isequaln(blocks, {expected(1:257,:)}), 'EEG alone after the cut');
  txt = addline(txt, 'EEG alone: same warning and same EEG samples');

  % The count includes the null PNS channel, before its removal.
  newcopy(ref, f);
  cutfile(fullfile(f, 'signal2.bin'), 14352);
  [msg, blocks] = readcut(f);
  checkdata(msg, 2, 3588, 7, 8);
  expected = oneBlock{1};
  expected(264,end-99:end) = 0;
  check(isequaln(blocks, {expected}), 'wrong PNS samples after the cut');
  txt = addline(txt, 'signal2.bin: 3588 missing in channels 7 to 8');

  % Cut at the block boundary, inside the header and one byte before its end.
  headers = [2076 84];
  bytes = headers + 1000*4*[257 8];
  for iFile = 1:2
    for kept = [0 14 headers(iFile)-1]
      newcopy(two, f);
      cutfile(fullfile(f, sprintf('signal%d.bin', iFile)), bytes(iFile)-kept);
      [msg, blocks, sizes] = readcut(f);
      check(isequaln(blocks, twoBlocks(1)) && isequal(sizes, 3697280), 'shared block or data size');
      checkheader(msg, iFile, kept, 2);
      check(~isempty(strfind(msg, sprintf('signal1.bin = %d, signal2.bin = %d', iFile, 3-iFile))), 'block counts');
      check(~isempty(strfind(msg, sprintf('Blocks left out of signal%d.bin: 1 (1000 samples)', 3-iFile))), 'omitted block');
      evalc('EEG = mff_import(f);');
      check(EEG.nbchan == 264 && EEG.pnts == 3488, 'full import of the shared block');
      txt = addline(txt, 'signal%d.bin: %d bytes of block 2, header warnings: %d, 1000 samples omitted from signal%d.bin, mff_import: %d x %d', ...
          iFile, kept, numel(strfind(msg, 'bytes into the header')), 3-iFile, EEG.nbchan, EEG.pnts);
    end

    % Only the first channel of the omitted block is present in the other file.
    other = 3-iFile;
    for kept = [0 14]
      newcopy(two, f);
      cutfile(fullfile(f, sprintf('signal%d.bin', iFile)), bytes(iFile)-kept);
      cutfile(fullfile(f, sprintf('signal%d.bin', other)), bytes(other)-headers(other)-1000*4);
      [msg, blocks, sizes] = readcut(f);
      check(isequaln(blocks, twoBlocks(1)) && isequal(sizes, 3697280), 'shared block after both cuts');
      check(isempty(strfind(msg, 'are imported as zeros')), 'zero fill reported for an omitted block');
      checkheader(msg, iFile, kept, 2);
      check(~isempty(strfind(msg, sprintf('Blocks left out of signal%d.bin: 1 (1000 samples)', other))), 'missing omission warning');
      txt = addline(txt, 'signal%d.bin: %d bytes of block 2, partial block in signal%d.bin omitted without a zero fill warning', iFile, kept, other);
    end
  end

  % With a complete header the reader returns block 2, filling the tail with zeros.
  for kept = [2076 6076]
    newcopy(two, f);
    cutfile(fullfile(f, 'signal1.bin'), bytes(1)-kept);
    [msg, blocks] = readcut(f);
    first = 1 + (kept-headers(1))/4000;
    missing = (258-first)*1000;
    checkdata(msg, 1, missing, first, 257);
    expected = twoBlocks;
    expected{2}(first:257,:) = 0;
    check(isequaln(blocks, expected), 'second block after the cut');
    txt = addline(txt, 'signal1.bin: %d bytes of block 2, %d missing in channels %d to 257', kept, missing, first);
  end

  % Without PNS a file ending exactly between blocks is whole by its own headers.
  for kept = [0 14 6076]
    newcopy(two, f);
    delete(fullfile(f, 'signal2.bin'));
    cutfile(fullfile(f, 'signal1.bin'), bytes(1)-kept);
    lastwarn('');
    [msg, blocks] = readcut(f);
    if kept == 0
      check(isempty(lastwarn), 'warning at a complete block boundary');
    elseif kept == 14
      checkheader(msg, 1, kept, 2);
    else
      checkdata(msg, 1, 256000, 2, 257);
    end
    check(numel(blocks) == 1+(kept == 6076) && isequaln(blocks{1}, oneBlock{1}(1:257,:)), 'EEG alone');
    txt = addline(txt, 'EEG alone: %d bytes of block 2, blocks returned: %d, warnings: %d', kept, numel(blocks), numel(strfind(msg, 'is cut short')));
  end

  newcopy(ref, f);
  file = fullfile(f, 'signal1.bin');
  info = dir(file);
  cutfile(file, info.bytes-10);
  [msg, blocks] = readcut(f);
  checkheader(msg, 1, 10, 1);
  check(isempty(blocks) && isempty(strfind(msg, 'Blocks left out')), 'incomplete first header');
  txt = addline(txt, 'signal1.bin: 10 bytes of block 1, header warning, no blocks');
end

function [msg, blocks, sizes] = readcut(f)
  % MATLAB wraps warnings at the command window width. Keep all warnings.
  msg = evalc('[blocks, sizes] = mff_importsignal(f);');
  msg = regexprep(msg, '\s+', ' ');
end

function checkdata(msg, file, missing, first, last)
  text = sprintf('signal%d.bin is cut short: it ends before the end of its last block. %d of the samples kept in this block, in channels %d to %d ', file, missing, first, last);
  check(~isempty(strfind(msg, text)), text);
end

function checkheader(msg, file, kept, block)
  if kept == 0
    check(isempty(strfind(msg, 'is cut short')), 'cut reported at block boundary');
  else
    text = sprintf('signal%d.bin is cut short: it ends %d bytes into the header of block %d', file, kept, block);
    check(~isempty(strfind(msg, text)), text);
  end
end

function check(cond, msg)
  if ~cond, error('mfftest_issue79:failed', 'Check failed: %s', msg); end
end

function txt = addline(txt, varargin)
  txt = sprintf('%s%s\n', txt, sprintf(varargin{:}));
end

function newcopy(src, dst)
  if exist(dst, 'dir'), rmdir(dst, 's'); end
  copyfile(src, dst);
end

function cutfile(file, nBytes)
  % Remove the last bytes of a file and leave its headers as they are.
  fid = fopen(file, 'r'); b = fread(fid, inf, 'uint8=>uint8'); fclose(fid);
  fid = fopen(file, 'w'); fwrite(fid, b(1:end-nBytes)); fclose(fid);
end

function s = readblock(file)
  % Read the single block of a signal file: data is samples x channels.
  fid = fopen(file, 'r', 'ieee-le');
  h = fread(fid, 4, 'int32')'; % version, header size, data size, number of signals
  fseek(fid, 4*h(4), 'cof'); % offsets
  s.depthfreq = fread(fid, h(4), 'uint32=>uint32');
  s.opt = fread(fid, fread(fid, 1, 'int32'), 'uint8=>uint8');
  fseek(fid, h(2), 'bof');
  s.data = fread(fid, [h(3)/4/h(4) h(4)], 'single=>single');
  fclose(fid);
end

function writeblocks(file, s, blocks, totalSamples)
  % Write blocks (samples x channels each), every one with a full version 1
  % header, and the optional header (number of blocks and of samples) in the first.
  opt = s.opt;
  opt(5:12)  = typecast(int64(numel(blocks)), 'uint8');
  opt(13:20) = typecast(int64(totalSamples), 'uint8');
  fid = fopen(file, 'w', 'ieee-le');
  for iBlock = 1:numel(blocks)
    [ns, nc] = size(blocks{iBlock});
    if iBlock > 1, opt = zeros(0, 1, 'uint8'); end
    fwrite(fid, [1 16+8*nc+4+numel(opt) ns*nc*4 nc], 'int32');
    fwrite(fid, (0:nc-1)*ns*4, 'int32');
    fwrite(fid, s.depthfreq, 'uint32');
    fwrite(fid, numel(opt), 'int32');
    fwrite(fid, opt, 'uint8');
    fwrite(fid, blocks{iBlock}, 'single');
  end
  fclose(fid);
end

function setepoch(f, nOld, nNew)
  % One epoch over two blocks, its end time scaled to the new number of samples.
  file = fullfile(f, 'epochs.xml');
  xml = fileread(file);
  tok = regexp(xml, '<endTime>(\d+)</endTime>', 'tokens', 'once');
  endTime = round(str2double(tok{1})/nOld*nNew);
  xml = regexprep(xml, '<endTime>\d+</endTime>', sprintf('<endTime>%d</endTime>', endTime));
  xml = strrep(xml, '<lastBlock>1</lastBlock>', '<lastBlock>2</lastBlock>');
  fid = fopen(file, 'w'); fwrite(fid, xml); fclose(fid);
end
