# Energy Converter Equipment News Monitor

This tool fetches daily articles related to converter equipment in the energy sector (e.g., HVDC converters, inverters, converter transformers), summarizes new items, and writes a Markdown report.

## Setup

1. Python 3.10+ recommended (works on 3.13)
2. Create and activate a virtual environment (recommended):

```bash
python3 -m venv .venv
. .venv/bin/activate
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

## Run once

```bash
python main.py
```

Outputs a report under `reports/report-YYYY-MM-DD.md` and tracks seen articles in `data/state.json` to only show new items next time.

## Schedule daily

Option A: Built-in scheduler (simple, runs in foreground)

```bash
python main.py --schedule 09:00
```

Option B: Cron (recommended for servers)

Edit your crontab (`crontab -e`) and add a line like the following to run every day at 09:00:

```cron
0 9 * * * cd /workspace && /workspace/.venv/bin/python main.py >> /workspace/reports/cron.log 2>&1
```

## Configuration

- Queries are defined in `scraper.py` under `SEARCH_QUERIES`. Adjust for your focus.
- Limit per run via `--max-articles` (default 30).
- State file path via `--state-file` (default `data/state.json`).
- Reports directory via `--reports-dir` (default `reports/`).