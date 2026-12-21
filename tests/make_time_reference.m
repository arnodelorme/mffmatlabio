function make_time_reference(outPath)
% Generate tests/data/time_reference.json with 2000 synthetic MFF timestamps,
% exact 17-digit float64 day numbers from mff_decodetime, and mff_encodetime outputs.

  repoRoot = fileparts(fileparts(mfilename('fullpath')));
  if nargin < 1 || isempty(outPath)
    outPath = fullfile(repoRoot, 'tests', 'data', 'time_reference.json');
  end

  rng(63, 'twister');

  % Hand-crafted boundary and real format cases (synthetic dates, public shapes).
  fixedInputs = { ...
    '2009-04-16T21:52:47.893250-08:00', '-08:00', 0; ...
    '2009-04-16T21:52:47.893750-08:00', '-08:00', 0; ...
    '2016-04-16T21:52:47.893250-08:00', '-08:00', 0; ...
    '2013-09-11T12:20:20.078500-05:00', '-05:00', 0; ...
    '2012-03-28T10:08:55.256000-8',     '-08:00', 0; ...
    '2012-03-28T10:08:55.256000-5',     '-05:00', 0; ...
    '2012-03-28T10:08:55.256000-05',    '-5:00',  0; ...
    '2013-09-11T12:20:46.2671010-05:00','-05:00', 0; ...
    '2017-09-20T09:55:44.072000000+01:00', '+01:00', 0; ...
    '2012-08-24T09:56:04.100000000+02:00', '+02:00', 0; ...
    '2000-01-01T00:00:00.000000-08:00', '-08:00', 0; ...
    '2000-02-29T23:59:59.999999+00:00', '+00:00', 0; ...
    '2000-03-01T00:00:00.000001+00:00', '+00:00', 0; ...
    '2001-01-01T00:00:00.000000-08:00', '-08:00', 0; ...
    '2016-02-29T12:34:56.500000+01:00', '+01:00', 0; ...
    '2020-12-31T23:59:59.999500-07:00', '-07:00', 0; ...
    '2020-12-31T23:59:59.999990-07:00', '-07:00', 0; ...
    '2020-12-31T23:59:59.499999-07:00', '-07:00', 0; ...
    '2020-12-31T23:59:59.500001-07:00', '-07:00', 0; ...
    '2024-02-29T00:00:00.995000+02:00', '+02:00', 0; ...
    '2024-02-29T00:00:00.996000+02:00', '+02:00', 0; ...
    '2018-07-30T10:46:09.621673-04:00', '-04:00', 0; ...
    '2019-10-14T10:54:27.395210-07:00', '-07:00', 0; ...
    '2020-09-14T12:45:24.157179-07:00', '-07:00', 0; ...
    '2017-02-23T11:35:13.220824+01:00', '+01:00', 0; ...
    '2016-04-16T21:52:47.893250-08:00', '-08:00', 1; ...
    '2000-02-29T12:00:00.123456-05:00', '-05:00', 1; ...
    '2025-11-03T08:15:30.750000+09:00', '+09:00', 1 ...
  };

  nTotal = 2000;
  nFixed = size(fixedInputs, 1);
  inputs = cell(nTotal, 1);
  tzOut = cell(nTotal, 1);
  flags = zeros(nTotal, 1);

  for i = 1:nFixed
    inputs{i} = fixedInputs{i, 1};
    tzOut{i} = fixedInputs{i, 2};
    flags(i) = fixedInputs{i, 3};
  end

  tzForms = { ...
    '-08:00', '-07:00', '-06:00', '-05:00', '-04:00', ...
    '+00:00', '+01:00', '+02:00', '+09:00', '+05:30', ...
    '-5', '-8', '-05', '-08' ...
  };
  daysInMonthCommon = [31 28 31 30 31 30 31 31 30 31 30 31];

  for i = (nFixed + 1):nTotal
    yr = randi([2000, 2026]);
    mo = randi([1, 12]);
    maxDay = daysInMonthCommon(mo);
    if mo == 2 && (mod(yr, 400) == 0 || (mod(yr, 4) == 0 && mod(yr, 100) ~= 0))
      maxDay = 29;
    end
    dy = randi([1, maxDay]);
    hr = randi([0, 23]);
    mi = randi([0, 59]);
    sc = randi([0, 59]);
    ms = randi([0, 999]);

    % Oversample tricky microsecond regions (around 0, 500, 750, 995..999).
    bucket = randi([1, 5]);
    if bucket == 1
      us = randi([495, 505]);
    elseif bucket == 2
      us = randi([745, 755]);
    elseif bucket == 3
      us = randi([990, 999]);
    elseif bucket == 4
      us = randi([0, 10]);
    else
      us = randi([0, 999]);
    end

    tzRaw = tzForms{randi(numel(tzForms))};
    fracMode = randi([1, 10]);
    if fracMode == 1
      % 9-digit nanoseconds (version 0 MFF)
      fracStr = sprintf('%03d%03d000', ms, us);
    elseif fracMode == 2
      % 7-digit tenths of microsecond
      fracStr = sprintf('%03d%03d%d', ms, us, randi([0, 9]));
    else
      fracStr = sprintf('%03d%03d', ms, us);
    end

    rawStr = sprintf('%04d-%02d-%02dT%02d:%02d:%02d.%s%s', yr, mo, dy, hr, mi, sc, fracStr, tzRaw);

    % Apply mff_importevents.m short timezone padding when tzRaw is -d or -0d
    paddedStr = rawStr;
    if paddedStr(end-1) == '-'
      paddedStr = [paddedStr(1:end-1) '0' paddedStr(end) ':00'];
    elseif paddedStr(end-2) == '-'
      paddedStr = [paddedStr(1:end-2) paddedStr(end) ':00'];
    end

    % Extract timezone as mff_importinfo.m / mff_importevents.m do
    plusIdx = find(paddedStr == '+');
    if isempty(plusIdx)
      minusIdx = find(paddedStr == '-');
      tzExtracted = paddedStr(minusIdx(end):end);
    else
      tzExtracted = paddedStr(plusIdx(end):end);
    end
    if length(tzExtracted) > 6
      tzExtracted = '00:00';
    end

    inputs{i} = rawStr;
    tzOut{i} = tzExtracted;
    if i > nTotal - 40
      flags(i) = 1;
    else
      flags(i) = 0;
    end
  end

  fid = fopen(outPath, 'w');
  if fid == -1
    error('Cannot open %s for writing', outPath);
  end
  cleanupObj = onCleanup(@() fclose(fid));

  fprintf(fid, '{\n');
  fprintf(fid, '  "matlab_version": %s,\n', jsonencode(version));
  fprintf(fid, '  "plugin_version": %s,\n', jsonencode(eegplugin_mffmatlabio));
  fprintf(fid, '  "cases": [\n');

  for i = 1:nTotal
    inStr = inputs{i};
    tz = tzOut{i};
    fl = flags(i);
    if fl == 0
      dayNum = mff_decodetime(inStr);
    else
      dayNum = mff_decodetime(inStr, fl);
    end
    numStr = sprintf('%.17g', dayNum);
    if str2double(numStr) ~= dayNum
      error('17-digit float roundtrip failed at index %d: %s', i, numStr);
    end
    encStr = mff_encodetime(dayNum, tz);
    comma = ',';
    if i == nTotal
      comma = '';
    end
    fprintf(fid, '    {"input": %s, "full_res": %d, "timezone": %s, "day_num": %s, "encoded": %s}%s\n', ...
      jsonencode(inStr), fl, jsonencode(tz), numStr, jsonencode(encStr), comma);
  end

  fprintf(fid, '  ]\n');
  fprintf(fid, '}\n');
end
