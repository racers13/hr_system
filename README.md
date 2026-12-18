# HR System — Vacancy Collector

Python project for collecting vacancy listings from HTML pages, normalizing vacancy records, applying mandatory filters, scoring fit, deduplicating results, and producing CSV/JSON reports.

## Architecture

HTML-first; no vacancy API dependency. Collectors load configured search URLs, parse HTML, paginate within configured limits, collect vacancy links, and fetch full vacancy pages. The collector does not attempt to bypass CAPTCHAs, authentication, rate limits, or access controls. If a source returns a challenge or blocking response, that source is marked incomplete with a diagnostic.

## Features

- Configurable search URLs and pagination.
- HTML parsing with JSON-LD and DOM fallbacks.
- Full vacancy-page retrieval and extraction.
- Mandatory filters: salary (200,000 RUB floor when stated), experience, remote/hybrid format, geography, active status.
- Weighted fit score: hard skills 30%, domain 15%, role 20%, management 15%, salary 10%, format 10%.
- Deduplication by vacancy ID, then URL, then normalized title + company.
- CSV and JSON output plus run coverage statistics.
- GitHub Actions scheduled workflow and manual dispatch.

## Quick start

Python 3.11+

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m src.main --config config/settings.yml
```

Set source search URLs in `config/sources.yml`. The HH.ru seed URL supplied by the user is preserved there. Add other search segments as separate URLs. HireHi URLs are configurable in the same file.

## Reports

Each run creates a timestamped directory under `data/runs/`:
- `vacancies.json`
- `vacancies.csv`
- `run_stats.json`

Runtime data is ignored by Git. GitHub Actions uploads reports as artifacts; ephemeral runner files are not treated as permanent storage.

## Coverage and reliability

A run records requested/parsed pages, cards found, details fetched, exclusions, duplicates, and coverage warnings. Incomplete pagination or source blocking must be reported as incomplete, never as a complete catalogue scan. Requests use a conservative delay and bounded retries.

## Structure

```text
config/                 source URLs and candidate criteria
src/collectors/         HTML fetchers and pagination
src/parsers/            listing and detail parsers
src/filters/            mandatory eligibility checks
src/scoring/            weighted candidate fit scoring
src/storage/            deduplication and run output
src/reports/            CSV/JSON reports
tests/                  parser and scoring tests
.github/workflows/      scheduled and test workflows
```
