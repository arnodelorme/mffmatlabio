function [eid, emsg, wid, wmsg, lengths, sizes, channels, messages, data] = mfftest_importsignal(f)
% Capture the signal reader's diagnostics, block layout and samples.
  eid = '';
  emsg = '';
  lengths = [];
  sizes = [];
  channels = [];
  messages = {};
  data = single([]);
  state = warning('off', 'backtrace');
  cleanup = onCleanup(@() warning(state));
  lastwarn('');
  try
    txt = evalc('[blocks, sizes, ~, channels] = mff_importsignal(f);');
    [wmsg, wid] = lastwarn;
    % With no complete EEG header MATLAB returns numeric [] instead of a cell.
    if ~isempty(blocks)
      lengths = cellfun(@(x) size(x, 2), blocks);
      data = single([blocks{:}]);
    end
  catch ME
    [wmsg, wid] = lastwarn;
    eid = ME.identifier;
    emsg = ME.message;
    return
  end
  % evalc wraps warnings and brackets each one with backspace markers.
  pattern = ['\[' char(8) 'Warning: (.*?)\]' char(8)];
  tokens = regexp(txt, pattern, 'tokens');
  messages = cellfun(@(t) regexprep(t{1}, '\s+', ' '), tokens, 'UniformOutput', false);
end
