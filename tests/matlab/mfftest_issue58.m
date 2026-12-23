function txt = mfftest_issue58(srcMff, workDir)
% Test mff_importsignal and mff_import on a zero-padded last EEG block (issue #58).
%
% srcMff is the public recording test_egi_pns.mff of mne-testing-data: one block
% of 3488 samples, 257 EEG channels in signal1.bin and 8 PNS channels in
% signal2.bin. The test files are built from its real data in workDir. The
% function stops with an error at the first check that fails, and returns one
% line per check otherwise.

  txt = '';
  if ~exist(workDir, 'dir'), mkdir(workDir); end
  ref = fullfile(workDir, 'reference.mff'); % a copy: the import may rewrite XML files
  newcopy(srcMff, ref);
  eeg = readblock(fullfile(ref, 'signal1.bin'));
  pns = readblock(fullfile(ref, 'signal2.bin'));
  nRef = size(eeg.data, 1);
  nPad = 4096 - nRef;
  nNew = 1000;
  check(size(pns.data, 1) == nRef && nPad > 0, 'unexpected source file');

  % 1. the unchanged recording imports without the new warning
  lastwarn('');
  mff_importsignal(ref);
  [~, wid] = lastwarn;
  check(~strcmp(wid, 'mff_importsignal:lastblockpadded'), 'warning on the unchanged recording');
  EEGref = mff_import(ref);
  txt = addline(txt, 'unchanged recording: %d channels x %d samples, no warning', EEGref.nbchan, EEGref.pnts);

  % 2. real last block padded with zeros: same data as the unchanged recording
  f = fullfile(workDir, 'padded_real.mff');
  newcopy(srcMff, f);
  writeblocks(fullfile(f, 'signal1.bin'), eeg, {[eeg.data; zeros(nPad, 257, 'single')]}, nRef);
  lastwarn('');
  mff_importsignal(f);
  [wmsg, wid] = lastwarn;
  check(strcmp(wid, 'mff_importsignal:lastblockpadded'), 'no warning on the padded block');
  check(~isempty(strfind(wmsg, sprintf('Dropping the %d extra samples', nPad))), 'number of dropped samples not in the warning');
  check(isempty(strfind(wmsg, 'kept in this last block are all zero')), 'real EEG reported as zero');
  EEG = mff_import(f);
  check(isequal(EEG.data, EEGref.data), 'data differ from the unchanged recording');
  check(isequal(EEG.event, EEGref.event) && isequal(EEG.chanlocs, EEGref.chanlocs), 'events or channels differ');
  txt = addline(txt, 'padded real block: data, events and channels equal to the unchanged recording, warning: %s', wmsg);

  % 3. as in issue #58: a last EEG block of 4096 zeros beside 1000 real PNS samples
  f = fullfile(workDir, 'padded_zero.mff');
  newcopy(srcMff, f);
  writeblocks(fullfile(f, 'signal1.bin'), eeg, {eeg.data, zeros(4096, 257, 'single')}, nRef+nNew);
  writeblocks(fullfile(f, 'signal2.bin'), pns, {pns.data, pns.data(1:nNew,:)}, nRef+nNew);
  setepoch(f, nRef, nRef+nNew);
  lastwarn('');
  [blocks, sizes, ~, nChans] = mff_importsignal(f);
  [wmsg, wid] = lastwarn;
  check(strcmp(wid, 'mff_importsignal:lastblockpadded'), 'no warning on the zero block');
  check(~isempty(strfind(wmsg, sprintf('Dropping the %d extra samples', 4096-nNew))), 'number of dropped samples not in the warning');
  check(~isempty(strfind(wmsg, sprintf('The %d EEG samples kept in this last block are all zero', nNew))), 'zero EEG not reported');
  check(isequal(cellfun(@(x)size(x,2), blocks), [nRef nNew]), 'block lengths');
  check(isequal(sizes, [nRef nNew]*(257+8)*4), 'block data sizes');
  check(isequal(blocks{2}(258:end,:), pns.data(1:nNew,1:nChans(2))'), 'PNS samples of the last block');
  EEG = mff_import(f);
  check(EEG.pnts == nRef+nNew && EEG.nbchan == EEGref.nbchan, 'size of the imported data');
  check(isequal(EEG.data(:,1:nRef), EEGref.data), 'first block differs from the unchanged recording');
  check(~any(any(EEG.data(1:257,nRef+1:end))), 'EEG of the last block is not zero');
  check(isequal(EEG.data(258:end,nRef+1:end), EEGref.data(258:end,1:nNew)), 'PNS of the last block differs');
  check(~any(strcmpi({EEG.event.type}, 'boundary')), 'a boundary event was added');
  txt = addline(txt, 'zero last EEG block: %d samples kept, no boundary event, warning: %s', EEG.pnts, wmsg);

  % 4. a mismatch in a block that is not the last one stays an error
  f = fullfile(workDir, 'padded_middle.mff');
  newcopy(srcMff, f);
  writeblocks(fullfile(f, 'signal1.bin'), eeg, {[eeg.data; zeros(nPad, 257, 'single')], eeg.data(1:nNew,:)}, nRef+nNew);
  writeblocks(fullfile(f, 'signal2.bin'), pns, {pns.data, pns.data(1:nNew,:)}, nRef+nNew);
  setepoch(f, nRef, nRef+nNew);
  [eid, emsg] = geterror(f);
  check(strcmp(eid, 'mff_importsignal:blockmismatch') && ~isempty(strfind(emsg, 'Block 1')), [ 'middle block: ' emsg ]);
  txt = addline(txt, 'mismatch in a middle block: error: %s', emsg);

  % 5. dropped samples that are not zero stay an error
  f = fullfile(workDir, 'short_pns.mff');
  newcopy(srcMff, f);
  writeblocks(fullfile(f, 'signal2.bin'), pns, {pns.data(1:nRef-488,:)}, nRef-488);
  [eid, emsg] = geterror(f);
  check(strcmp(eid, 'mff_importsignal:blockmismatch') && ~isempty(strfind(emsg, 'not all zero')), [ 'nonzero samples: ' emsg ]);
  txt = addline(txt, 'dropped samples not zero: error: %s', emsg);
end

function check(cond, msg)
  if ~cond, error('mfftest_issue58:failed', 'Check failed: %s', msg); end
end

function txt = addline(txt, varargin)
  txt = sprintf('%s%s\n', txt, sprintf(varargin{:}));
end

function newcopy(src, dst)
  if exist(dst, 'dir'), rmdir(dst, 's'); end
  copyfile(src, dst);
end

function [eid, emsg] = geterror(f)
  eid = ''; emsg = 'no error';
  try
    mff_importsignal(f);
  catch ME
    eid = ME.identifier; emsg = ME.message;
  end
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
