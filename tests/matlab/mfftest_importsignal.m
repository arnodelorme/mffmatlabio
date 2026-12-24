function [eid, emsg, wid, wmsg, lengths, sizes, channels] = mfftest_importsignal(f)
% Capture the signal reader's diagnostics and block layout without transferring data.
  eid = '';
  emsg = '';
  lengths = [];
  sizes = [];
  channels = [];
  lastwarn('');
  try
    [blocks, sizes, ~, channels] = mff_importsignal(f);
    [wmsg, wid] = lastwarn;
    lengths = cellfun(@(x) size(x, 2), blocks);
  catch ME
    [wmsg, wid] = lastwarn;
    eid = ME.identifier;
    emsg = ME.message;
  end
end
