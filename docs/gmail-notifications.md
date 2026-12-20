# Gmail completion notifications

## What is implemented

After a successful `workflow_run` execution of **Finalize and score vacancy catalogue**, the workflow attempts to send an email to `i@racers14.ru` with subject:

```text
TASK2_COMPLETED | HR pipeline | run <finalize-run-id>
```

The message contains:
- `status=success`;
- `finalize_run_id` and `catalogue_run_id`;
- GitHub Actions run URL;
- artifact name `hh-finalized-vacancies`;
- the path pattern for `pipeline-ready.json`.

The notification is sent only for the downstream `workflow_run` event, not for manual dispatch or push-based test runs. It runs after finalization and artifact upload succeed.

## GitHub configuration required

In repository **Settings → Secrets and variables → Actions → New repository secret**, add:

| Secret | Value |
|---|---|
| `GMAIL_SMTP_USER` | Gmail sender account address |
| `GMAIL_APP_PASSWORD` | Google App Password for that account |

Use an App Password, not the normal Google account password. The workflow uses Gmail SMTP over SSL on port 465. Never commit credentials to the repository.

If either secret is absent, notification sending is skipped with a log message. Finalization itself is not failed just because notification credentials have not been configured.

## What this does not do

A Gmail message does not natively start a ChatGPT Automation. The available ChatGPT automation interface in this setup does not expose a supported Gmail-event subscription or external run_now endpoint. Therefore:
- receiving `TASK2_COMPLETED` is not proof that task 3 started;
- task 3 and task 4 keep their existing schedules as a fallback;
- do not disable those schedules until a supported event bridge is installed and an end-to-end test confirms both transitions.

## Verification checklist

1. Confirm both repository secrets exist without revealing their values.
2. Run the normal scheduled catalogue → finalization chain.
3. Confirm the finalization run concludes successfully.
4. Confirm the Gmail notification step reports successful delivery.
5. Confirm the email subject, `run_id`, artifact name, and run URL.
6. Separately verify how task 3 is triggered. A successful email delivery alone does not satisfy this check.
