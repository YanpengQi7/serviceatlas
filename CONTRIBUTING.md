# Contributing

```bash
git clone https://github.com/YanpengQi7/serviceatlas
cd serviceatlas
python -m venv .venv && source .venv/bin/activate   # Python 3.11 or newer
pip install -e ".[dev]"
ruff check .
pytest
```

The tests need no API key and no network.

## Where things are

- What counts as a setting: [`serviceatlas/update/settings.py`](serviceatlas/update/settings.py)
- Which files are configuration files: [`serviceatlas/scan/configfiles.py`](serviceatlas/scan/configfiles.py)
- Which files are left out: [`serviceatlas/scan/paths.py`](serviceatlas/scan/paths.py)
- The report: [`serviceatlas/update/impact.py`](serviceatlas/update/impact.py)
- The GitHub Action: [`action.yml`](action.yml) and [`scripts/`](scripts)

## Changing a rule

Add a line to `test_finds_setting` or `test_ignores` in
[`tests/test_settings.py`](tests/test_settings.py), then run
`python evidence/run.py` and look at the difference in `evidence/results.md`.
Once a rule was changed because of a pull request in a set, that set no longer
tells how the tool does on unseen code. Say so in `evidence/README.md`.

If the sample output changes on purpose:
`UPDATE_SAMPLES=1 pytest tests/test_sample_output.py`.
