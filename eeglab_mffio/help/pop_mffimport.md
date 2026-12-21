# pop_mffimport

Import one or more Magstim/EGI `.mff` recording folders into EEGPrep dataset dictionaries.

## Usage

```python
EEG = pop_mffimport(filename, typefield="code", savedata=0, correctevents=0)
EEG, com = pop_mffimport(filename, typefield="code", return_com=True)
```

## Parameters

- `filename`: Path (or list of paths) to an `.mff` folder.
- `typefield`: MFF event field name (or list of field names joined with `_`) used to populate `EEG["event"][i]["type"]`. Default is `"code"`.
- `savedata`: If non-zero, automatically save each imported dataset as a `.set` file alongside the `.mff` folder.
- `correctevents`: If non-zero, replace bytes above ASCII 128 in `Events_*.xml` with spaces in memory while parsing.
- `gui`: Show the event-field selection dialog when events are present.
- `return_com`: Return `(EEG, command)` with the EEGLAB history string.
