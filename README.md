# FAULTLINE

Local data and experiment handoff for Jim Lo, Ta-Chun Tai, and Siva Srinivas Venigalla.
This package implements data preparation, not B1/B2/B3 or measured LLM performance.

Requires Python 3.10+ on macOS/Linux/Windows. Run commands from this directory.

```bash
python3 -m venv .venv
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'
python -m pytest
```

The upstream RCAEval dataset revision is pinned in `configs/source.json`.
Raw data and generated outputs are excluded from Git. No API key is needed for data work.
