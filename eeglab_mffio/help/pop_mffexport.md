# pop_mffexport

Export an EEGPrep dataset dictionary to a Magstim/EGI `.mff` recording folder.

## Usage

```python
com = pop_mffexport(EEG, filename)
EEG, com = pop_mffexport(EEG, filename, return_com=True)
```

## Parameters

- `EEG`: EEGPrep dataset dictionary (continuous or epoched, with optional PNS channels).
- `filename`: Destination `.mff` folder path (`.mff` suffix is added if absent; an existing folder at that path is overwritten).
- `return_com`: Return `(EEG, command)` instead of the command string alone.
