# Pokelator health reports

Production setup completed November 19, 2026: Cloudflare D1 `pokelator-usage` is bound as `USAGE_DB` in production only, with the report credential stored as secrets in Cloudflare and GitHub. Resend uses its test sender. The custom domain is live and the audit targets `https://pokelator.win`. The setup sections below are retained for recovery or another deployment.

**Pokelator health report** runs on the **1st and 15th at 14:37 UTC** and supports manual runs in GitHub Actions. Automated checks prepare the dashboard, then a Codex agent investigates the evidence and the delivery job emails both. After a failed nightly, a separate workflow waits ten minutes and checks whether a verified refresh has already resolved the incident. If needed, it retries the full update. Successful recovery publishes the verified data silently. An unresolved failure produces an email with both run links and the available diagnosis. The agent cannot modify production and does not claim that passing tests prove mechanics are current.

## Agent review and API credit

The official Codex Action is pinned to the current v1 commit. Its own job has read-only repository permissions, a read-only execution profile, dropped sudo privileges, live web search, and an eight-minute step timeout. It receives the OpenAI API key through the Action's proxy, not as a job-wide environment variable. The separate delivery job receives email credentials but no OpenAI key. Evidence includes the current audit, independent upstream captures, source provenance, coverage summaries and recent Git history. Known failed-step logs are excluded from the paid context. Its trusted prompt prioritizes silent data loss or distortion, stale mechanics despite passing checks, official patch/upstream research, evidence and uncertainty. It explicitly excludes diagnosing test/CI failures and known download errors; those are left for the owner’s coding assistant. This is a real agent investigation, not a model paraphrasing a test summary.

Add the project-scoped API key as `OPENAI_API_KEY` in Actions secrets. The default model is `gpt-6.2-sol` with medium reasoning; the Actions variable `MONITOR_AGENT_MODEL` can override it. Paid review runs only on the twice-monthly health schedule or an explicitly requested manual health report. The reusable workflow requires explicit paid-review opt-in, defaulting off. **Notify failed nightly refresh** accepts a nightly run ID for an immediate manual recovery check. It skips resolved incidents and runs one recovery for an outstanding failure. No code is automatically changed or merged.

For a modest starting budget, buy a small dollar amount of prepaid API credit and disable automatic recharge. This is not a fixed token pack: model requests and searches consume credit at their applicable rates. Prepaid exhaustion has processing delays and can produce a small negative balance; do not treat it as an instantaneous hard spending cap. Use project/organization spend controls where available, and inspect actual API usage after the first investigation. Runtime limits bound how long a review runs, not its exact dollar cost. See [OpenAI prepaid billing](https://help.openai.com/en/articles/8264644-setting-up-and-managing-prepaid-api-billing).

The delivery job does not call a model. If the agent fails because of `insufficient_quota`, `credit_balance_exhausted`, or a spend limit, the email explicitly says credit/limit exhaustion and still includes the automated report. A plain 429 is labeled rate limiting, not automatically lack of credit. Authentication, permission failures, invalid output and timeouts are also reported. There is no automatic purchase/recharge or silent substitution of automated checks for an AI assessment. The key does not need billing-admin access; this detects exhaustion when an attempted review fails, rather than continuously polling a private balance endpoint.

## The report

Emails lead with an embedded PNG dashboard: health status, refresh age, activity bars and (once history exists) period/coverage comparisons. The image is attached inline, so it needs no external image hosting. A full plain-text version and linked workflow evidence remain available. `scripts/health_figure.py` renders the figure using the existing Chromium dependency; `summary.png` and its HTML source are also retained with each report artifact. Missing counters are shown as unavailable, and zero counts get zero-length bars.

- Chromium loads the live Battle view and calculates damage. A Last Respects reference checks four fainted counts. All five builder panels must populate. JavaScript errors and mobile horizontal overflow are flagged. Desktop/mobile screenshots accompany the report for human review.
- The live engine bundles must match their published integrity manifest.
- A successful refresh older than 72 hours, source roster older than 14 days, missing usage categories, and old monthly usage are flagged. An independent upstream archive check looks for newer complete usage formats; monthly statistics are not expected to change nightly.
- Roster, learnset, move-effect and per-format usage coverage are compared with a retained report 25–50 days earlier, closest to 30 days. Losses above 10% are flagged. The first month explicitly has no historical baseline.
- Reports, snapshots and screenshots are retained as GitHub artifacts for 90 days. Automated audit warnings fail the audit job. The delivery job can still send a report about those warnings or about findings from a successful agent review.
- Activity totals count page loads, calculated Battle-view matchups, teams explicitly created/imported, Pokémon added, color edits (debounced), and palette saves. These are approximate browser actions, not unique people, real battles, existing local teams, or the default team created on first visit.

## Reviewing outgoing reports

Use the project's [GitHub Actions runs](https://github.com/arudich/pokelator-pro/actions) when the owner mentions a Pokelator email. The sender's workflow artifacts and logs are the source for these reviews.

- **Pokelator health report** (`site-health.yml`). Match the run by date and read `combined-report.md` from the `combined-health-report` artifact. It contains the automated audit and the full assessment behind the email's shorter summary. `agent-assessment` contains the structured findings, and `health-report` contains the automated audit and screenshots. A successful workflow can still email findings that need attention.
- **Notify failed nightly refresh** (`refresh-investigation.yml`). Follow the source and recovery links in the email. The recovery uses the same collection, integrity checks, regression suite, build and protected publication as the nightly, starting from current main. After a repeated Python test failure, it replays failed cases against the data and engine from the recovery checkout’s base commit. The email and recovery summary identify failures shared with that baseline, candidate-only failures and inconclusive comparisons. If the automation itself fails before starting recovery, the email identifies that stage. A successful or superseded incident ends quietly.
- **Delivery.** Look for `Resend accepted the health report for delivery.` in the email step's logs. This confirms provider acceptance. Use a signed-in GitHub browser session, an approved GitHub connection with Actions access, or an already authenticated GitHub CLI. Public run and job metadata can identify the right run, while artifact and log downloads require authentication.

With an authenticated GitHub CLI, run these commands from a temporary directory with `RUN_ID` set to the matching workflow run ID.

```sh
gh run download "$RUN_ID" --repo arudich/pokelator-pro --name combined-health-report --dir ./pokelator-sent-report
gh run view "$RUN_ID" --repo arudich/pokelator-pro --log
```

Before changing code, reproduce reported issues and check [recorded maintenance findings](../config/maintenance-findings.json) for prior dispositions and reopening criteria.

If the project's email step was skipped, also inspect **Site checks** on each published commit. GitHub Actions can issue its own failure notifications. A failed push check and a successful nightly can refer to the same published snapshot.

For a historical review, count scheduled runs by their first attempt. Associate each notification with its `SOURCE_RUN` and inspect the failed attempt even if a later retry succeeded. Verify email acceptance in the sending step itself. The test suite and historical agent evidence can also print the provider-acceptance message.

## Nightly alert review through December 5, 2026

GitHub lists 15 scheduled refresh executions through December 5. Seven failed on their first attempt. Nine manually dispatched refreshes included one additional failure. The table counts each failed source run once, including the manual follow-up. The notification workflow and its delivery jobs refer back to those source runs. The dates below use New York time.

| Date | What stopped publication | What warranted intervention |
| --- | --- | --- |
| Nov 20 | Three browser tests assumed the previous starter opponents, item selection, or row count. The candidate had passed collection and validation. | An intentional UI change had left stale test setup in the release. These assertions could already fail on the published data. [Nightly](https://github.com/arudich/pokelator-pro/actions/runs/44765080668) · [Earlier push check](https://github.com/arudich/pokelator-pro/actions/runs/44677686265) |
| Nov 21 | A Baxcalibur matchup’s usage-weighted score reached 1.0003214. The test for one-hit knockout probability also required a mean below 1. | Ordinary changes in the mix of builds exposed an unrelated numeric threshold. [Nightly](https://github.com/arudich/pokelator-pro/actions/runs/44915723175) |
| Nov 23 | Garbodor’s most popular spread used 66 points. A saved-build regression assumed today’s spread used 64. | The saved 64-point example belongs in a fixture. New builds can still be checked against today’s data. [Nightly](https://github.com/arudich/pokelator-pro/actions/runs/45238733349) |
| Nov 24, manual follow-up | Cinderace entered the Top 100. A second test expected it outside the cutoff. | The first repair had missed another instance of the same assumption. Compare the whole displayed set to current ranks. [Manual run](https://github.com/arudich/pokelator-pro/actions/runs/45421536343) |
| Nov 24, scheduled | A voice shortcut broke Space activation on item buttons. A separate Voice Lab test raced a one-millisecond timing boundary. | The keyboard regression deserved a release block. Both failures had already appeared in push CI. A developer fixed keyboard handling and made the test clock deterministic. [Nightly](https://github.com/arudich/pokelator-pro/actions/runs/45453988804) · [Earlier push check](https://github.com/arudich/pokelator-pro/actions/runs/45450135983) |
| Dec 3 | Aggron’s reported Doubles moves fell from ten to four at season turnover. The validator treated that as truncation. | It was reasonable to hold the first candidate pending verification. The source index gave independent evidence of the expected rows and all 503 published CSVs were checked. Future matching changes can be reported automatically. [Failed run](https://github.com/arudich/pokelator-pro/actions/runs/47061079220) · [Verified refresh](https://github.com/arudich/pokelator-pro/actions/runs/47112724315) |
| Dec 4 | A validator test expected exactly one form with unreported Doubles items. The snapshot plus its test case had five. | The test counted the entire changing roster while its fixture controlled one form. Four other forms were legitimate. [Failed run](https://github.com/arudich/pokelator-pro/actions/runs/47360579879) · [Verified refresh](https://github.com/arudich/pokelator-pro/actions/runs/47414940448) |
| Dec 5 | After downloading all 574 usage files, the calculator package metadata request returned HTTP 429. The fetch helper exhausted three requests with one- and two-second pauses. | The registry later returned the same package version and integrity digest already deployed. A manual retry of the unchanged workflow passed all 383 tests and published snapshot `e151a89`. [Original attempt](https://github.com/arudich/pokelator-pro/actions/runs/47538176577/attempts/1) · [Verified retry](https://github.com/arudich/pokelator-pro/actions/runs/47538176577/attempts/2) |

The health emails found issues that the nightly alerts alone would have missed. Earlier reviews reproduced wrong-species CSV acceptance, missing forms and ranks, lost percentage weights, incomplete categories, silent monthly fallback after fetch errors, and archive links missed by the parser. A size cap also truncated the independent roster evidence. These are reasons to keep identity, completeness and provenance checks. [November 19 review](https://github.com/arudich/pokelator-pro/actions/runs/44671495983) · [Follow-up review](https://github.com/arudich/pokelator-pro/actions/runs/44674759758)

The same reports identified Dire Claw’s lost secondary effect, Growth’s incorrect displayed type, and Rotom forms offered a move the calculator could not evaluate. The Last Respects concern remained a watch item after comparison with upstream. Source top-list turnover and the reviewer’s restricted network also had recorded explanations. Early manual monitoring runs exposed unconnected counters and a rate-limited review agent. These were separate from the availability of the game data. [Counter setup run](https://github.com/arudich/pokelator-pro/actions/runs/44665209102) · [Review-agent fallback](https://github.com/arudich/pokelator-pro/actions/runs/44671171875) · [Recorded dispositions](../config/maintenance-findings.json)

Initial setup also required correcting the Python cache path, pinning a runner supported by Playwright and configuring publication to the protected branch. The first two were push-check failures. The scoped publishing credential was verified in a manual refresh. [Cache check](https://github.com/arudich/pokelator-pro/actions/runs/44658225733) · [Browser setup check](https://github.com/arudich/pokelator-pro/actions/runs/44658448422) · [Verified publication](https://github.com/arudich/pokelator-pro/actions/runs/44674607057)

Mechanics that required engineering included First Impression after the opening action, damaging moves that boost the user, and Fire Boost persisting through Mega Evolution. December’s move odds and learnset additions could flow from supported sources. Newly legal forms required both roster and calculator support before becoming usable. The December 2 automated smoke checks passed while the accompanying assessment identified these gaps. [November 21 review](https://github.com/arudich/pokelator-pro/actions/runs/44916086924) · [November 23 review](https://github.com/arudich/pokelator-pro/actions/runs/45240356102) · [December 2 report](https://github.com/arudich/pokelator-pro/actions/runs/46883042419)

At the time of the December 5 audit the nightly tested the new candidate in current-data mode. Push CI tested current and shifted data on committed snapshots. On December 3 the nightly published successfully, then the shifted-data push check failed on an assumption about Sylveon’s automatic nature selection. A green check on yesterday’s snapshot leaves this combination uncovered before publication. [Published refresh](https://github.com/arudich/pokelator-pro/actions/runs/47112724315) · [Push check](https://github.com/arudich/pokelator-pro/actions/runs/47114613422)

The December 5 repair gives the refresh script’s HTTP 429 and 503 responses a bounded cooldown. It honors numeric and HTTP-date `Retry-After` values within a five-minute cumulative wait per URL and otherwise uses 30- and 120-second waits when the header is absent or malformed. A longer requested cooldown stops the attempt. The browser suite also exercises partial usage coverage in shifted mode and uses controlled inputs for named matchup regressions.

### Recommended changes to the process

1. Implemented after this audit. A failed or timed-out nightly now gets one delayed recovery through the normal publication gate. The notifier checks the source run and the latest verified snapshot before recovery and again before sending an email.
2. Recovery now replays failing Python tests on the published baseline with the same code and runner. A failure on both inputs points to a release or test issue. A candidate-only failure merits investigation of the changed input. Linking a matching push-CI failure to the incident is a further improvement.
3. As of December 10 the nightly tests each candidate in both current and shifted modes before publication. Recovery replays failures on the published baseline in the failing mode. When changing the updater, also replay a previously observed season transition. Include a verified short list, an omitted format, several forms without reported items, and ordinary rank and spread changes. Pair these with corrupted examples such as a wrong-species body, a missing declared row and lost weights. A correct gate accepts the verified examples and rejects the corrupted ones.

## One-time setup: email

1. Create a [Resend](https://resend.com/) account. Two reports per month fit its current free offering; check [pricing](https://resend.com/pricing).
2. Verify a sending domain, preferably `reports.pokelator.win`, by adding exactly the DNS records Resend supplies to Cloudflare. This can wait until the domain is active. The test sender `onboarding@resend.dev` can only send to your Resend account email before a domain is verified.
3. Create a **sending-access** API key. Add these repository **Actions secrets** under GitHub → arudich/pokelator-pro → Settings → Secrets and variables → Actions:

   | Secret | Value |
   | --- | --- |
   | `RESEND_API_KEY` | Your sending API key |
   | `HEALTH_EMAIL_TO` | Your report recipient address |
   | `HEALTH_EMAIL_FROM` | E.g. `Pokelator Health Reports <health@reports.pokelator.win>` after verifying that subdomain |
   | `USAGE_REPORT_TOKEN` | The random secret from the counter setup below |

   Keep keys and recipient addresses out of public source files and issues.
4. Optionally add the Actions **variable** `HEALTH_SITE_URL=https://pokelator.win` after the custom domain works. The auditor now defaults to `https://pokelator.win`.
5. Run **Actions → Pokelator health report → Run workflow**. Check actual inbox delivery; provider acceptance alone is not an inbox guarantee. Missing email configuration causes a visible failure instead of silently discarding a report.

## One-time setup: counters

1. In Cloudflare, create a **D1** database called `pokelator-usage`.
2. In its SQL console, run [config/usage-schema.sql](../config/usage-schema.sql). The table is keyed by date and action; it has no visitor identifiers or team contents.
3. In **Workers & Pages → pokelator-pro → Settings → Bindings**, add a production **D1 database** binding named **`USAGE_DB`**, selecting that database. Leave previews unbound.
4. Generate a secret with your password manager or `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'`. Add it as the production Cloudflare **secret** `USAGE_REPORT_TOKEN` and the identically named GitHub Actions secret. It authorizes reading totals and must never go into browser JavaScript.
5. Redeploy Pages so the bindings take effect. `/functions/api/usage.js` deploys through the existing Git integration; `/api/usage` is the only Function route.
6. Open `/api/usage` on production: it should say `{"enabled":true}`. Use the app, wait 30 seconds or switch tabs, then run the report. Automated health-check browsers do not add events.

Counters remain **off** until the database is bound. An unavailable counter is reported as unavailable, not zero. There is no backfill. The report compares the last 14 complete UTC days with the preceding 14; newly started tracking is labeled incomplete. This fixed window differs from the 1st/15th delivery schedule.

Only daily aggregate action totals are stored. Matchup contents are used locally to deduplicate redraws and never transmitted. Counters honor Do Not Track / Global Privacy Control and do not block the calculator. Same-origin checks, an event allowlist and bounded batches limit accidental pollution, but blocking, offline use, capped batches and public-endpoint abuse can skew totals. Both production hostnames share the database; previews and localhost are excluded. The [privacy page](../public/privacy.html) describes this to visitors. Aggregate totals may appear in public workflow artifacts.

The site remains static except for the counter API. D1/Functions have free-tier limits; viral traffic can exhaust counters while static assets and browser calculations continue working. Do not upgrade billing automatically. Check [D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/) and [Functions pricing](https://developers.cloudflare.com/pages/functions/pricing/).

## Limits and recovery

This is a scheduled audit, not continuous uptime monitoring. GitHub can delay schedules or disable them after prolonged inactivity; nightly bot commits are not a guarantee against suspension. Enable GitHub Actions failure notifications as a second channel. Failures before the email step (e.g. GitHub outage or dependency installation failure) cannot send this report. An independent uptime monitor would be needed for immediate outage alerts.

Health reports and agent reviews do not change live data; existing nightly validation governs publication. A game patch may need adapter changes despite passing checks. Investigate changed reference damage rather than automatically replacing expected values.

## Local preview

```sh
.venv/bin/python scripts/site_health.py --output /tmp/pokelator-health-report
```

This produces a report and screenshots without email. Add `--send` only with mail environment variables configured. Warnings return a nonzero status after writing the report and, when configured, sending it.

References: [Pages D1 bindings](https://developers.cloudflare.com/pages/functions/bindings/#d1-databases), [Resend API](https://resend.com/docs/api-reference/emails/send-email), [GitHub schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).
