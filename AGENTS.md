# Publishing UI changes

- Resolve UI changes locally first. Do not push/deploy local UI work without the owner's approval.
- Before **any live push that includes UI changes**, review every picture in the first-visit tutorial (`assets/tutorial/`). Refresh every picture containing any changed UI element, even when that tutorial screen explains an unrelated feature. Review captions and accessibility text against current behavior too.
- Do **not** continually refresh tutorial pictures during local batches of UI work; refresh them at the final pre-publish review. The initial tutorial implementation is an exception because it needs its first pictures.
- Use `scripts/capture_tutorial.py` to reproduce the pictures, then visually inspect all five. See `docs/TUTORIAL.md` for coverage and capture details.
- Never modify `docs/Nitpicks.md` as part of implementation; it contains the owner's working notes.

# Changing meta data

- Do not make live-data tests assume fixed popularity ranks, common moves/items/abilities, nature frequencies, stat spreads, or favorable matchup outcomes. Derive expectations from the current snapshot or use explicit regression fixtures. See `tests/META-TESTING.md`.
- Preserve fresh-data integration and integrity checks. Large legitimate meta changes belong in the health report for review; they are not automatically collection failures.

# Reviewing Pokelator emails

- When the owner mentions a new update or health email, start with Pokelator's outgoing records in `arudich/pokelator-pro` GitHub Actions. The owner has asked that their personal inbox stay out of this workflow.
- Read `combined-health-report/combined-report.md` for a scheduled health report, or inspect both the source nightly run and the automatic recovery run for a refresh notification. Check the recovery summary for the published-data replay. See [Reviewing outgoing reports](docs/HEALTH-REPORTS.md#reviewing-outgoing-reports) for workflow names, access, and delivery verification.
