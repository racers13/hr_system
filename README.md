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

The daily catalogue is scheduled for **00:30 Moscow (UTC+3)**. GitHub may delay scheduled workflows. The finalize-and-score workflow runs after successful catalogue completion and publishes the `hh-finalized-vacancies` artifact.

## Resume tailoring and email

Resume tailoring and final email delivery remain separate ChatGPT tasks:
- **Адаптация резюме hh.ru** creates tailored Markdown resumes, cover letters, and one Gmail draft.
- **Проверка и отправка резюме** validates that draft and sends it only when every check passes.

The finalized GitHub artifact remains the authoritative source. After a successful scheduled catalogue finalization, the workflow now attempts to send a machine-readable Gmail notification with subject prefix `TASK2_COMPLETED`, the finalize run ID, upstream catalogue run ID, workflow URL, and artifact name.

To enable the notification, add these repository Actions secrets:
- `GMAIL_SMTP_USER`: the Gmail account used as the sender.
- `GMAIL_APP_PASSWORD`: an app password for that account (not the normal account password).

The notification is sent to `i@racers14.ru`. If either secret is missing, the workflow logs a clear skip message and does not fail finalization.

**Important limitation:** this email is a notification and data handoff, not a native ChatGPT Automation trigger. The currently available automation integration cannot subscribe to this Gmail event and start the existing ChatGPT tasks immediately. Their existing schedules remain the fallback until a supported event-to-automation bridge is configured. Do not treat receipt of the email as proof that task 3 or task 4 has started.

The legacy GitHub application-documents workflow remains manual-only. See [docs/application-pack.md](docs/application-pack.md) and [docs/gmail-notifications.md](docs/gmail-notifications.md).

## Run locally

    pip install -r requirements.txt
    python -m src.catalog_pipeline --config config/settings.yml

## Daily output

- raw_search/*.html — downloaded search pages.
- new_title_matches.json and new_title_matches.csv — full detail data for new titles matching the configured role groups.
- run_stats.json — page coverage and processing counts.
- data/catalog/registry.json — permanent vacancy ID registry.

The original full collector remains available via python -m src.main --config config/settings.yml.
