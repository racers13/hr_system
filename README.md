# HR System — Vacancy Collector

HTML-first vacancy discovery and analysis for HH.ru. The collector does not attempt to bypass CAPTCHAs, authentication, rate limits, or access controls.

## Daily catalogue workflow

The dedicated GitHub Actions workflow **Daily HH catalogue and title-first discovery**:

1. Downloads and archives the HTML of all configured HH search-result pages (Remote and Hybrid).
2. Extracts vacancy IDs and compares them locally with the permanent ID registry at data/catalog/registry.json.
3. On the first run, establishes a baseline: all visible IDs are saved and marked as already catalogued; no detail pages are downloaded.
4. On subsequent runs, only previously unseen IDs are checked against config/title_filters.yml.
5. Only matching new titles have their vacancy detail page downloaded and parsed.
6. Successfully rejected titles are remembered and skipped on future runs. Temporary detail-download failures are marked detail_pending and retried.
7. Registry metadata is committed to Git. Raw listing HTML and run outputs are uploaded as expiring GitHub Actions artifacts.

Title groups include Russian and English analytics, data, pricing, project, product, AI and automation roles. CEO/CPO/Head/Director/Lead titles require relevant stack context; a bare CEO or CPO title is not enough.

The scan is capped at 30 pages per search link (up to 3,000 cards per link at 100 cards per page). It stops earlier when a page is empty or has fewer than 100 parsed cards. Coverage remains unverified until real HH pagination totals are validated.

The first run is a baseline. Run it once before expecting a new-vacancy pool on the next day. Scheduled time is 06:00 Moscow (GitHub may delay scheduled workflows).

## Run locally

    pip install -r requirements.txt
    python -m src.catalog_pipeline --config config/settings.yml

## Daily output

- raw_search/*.html — downloaded search pages.
- new_title_matches.json and new_title_matches.csv — full detail data for new titles matching the configured role groups.
- run_stats.json — page coverage and processing counts.
- data/catalog/registry.json — permanent vacancy ID registry.

The original full collector remains available via python -m src.main --config config/settings.yml.


## Automatic application documents

A separate downstream GitHub Actions workflow, **Prepare application documents**, listens for a successful completion of **Daily HH catalogue and title-first discovery**. It only processes the upstream `hh-finalized-vacancies` artifact and only records with an explicit score strictly above 75/100. It creates one tailored Markdown resume and one Markdown cover letter per vacancy, emails them as attachments, and stores an artifact with a manifest.

Setup and required GitHub Actions secrets are documented in [docs/application-pack.md](docs/application-pack.md). The base resume and credentials are supplied as repository secrets and are not committed to Git.
