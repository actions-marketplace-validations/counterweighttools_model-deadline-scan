# Model Deadline Scanner (free)

One Python file. It greps your codebase for model IDs with announced
retirement dates — OpenAI, Anthropic, Google — and tells you the
deadline, days left, and the provider's named replacement.

```bash
python3 model_deadline_scan.py .
python3 model_deadline_scan.py . --json --fail-on soon
```

No network, no server, no dependencies (stdlib only). Registry verified
through December 15, 2026 against provider deprecation pages. It
separates shutdowns (calls fail) from reroutes (a different model
answers and bills), price steps, and floor dates that are not shutdowns.
Secrets in matched lines are redacted. Exit 1 on critical findings.

## Run it in CI

Install it once; it speaks only when a retiring model ID is actually in
your code. No network calls, no telemetry, uninstall is deleting a few
lines.

### GitHub Action

```yaml
# .github/workflows/model-deadlines.yml
name: model-deadlines
on: [push, pull_request]
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: counterweighttools/model-deadline-scan@v1
        with:
          fail-on: critical   # critical | soon | any
```

The build fails (exit 1) when a finding is at or above the `fail-on`
severity. Each finding prints one line — model ID, shutdown date, days
left, named replacement — so the failure in your build log is the whole
explanation.

### pre-commit hook

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/counterweighttools/model-deadline-scan
    rev: v1.0.0
    hooks:
      - id: model-deadline-scan
```

Same scanner, same exit code, at commit time instead of build time.

Honest limits: IDs built at runtime, stored in databases, or set in
dashboards do not appear in source. Provider dates can move; re-check
the provider page before planning around one.

The paid pack — Deadline Migration Triage ($29) by Counterweight — adds
per-provider migration playbooks, budget re-check worksheets, worked
examples, and a migration ledger for the January–February 2027
deadlines. The scanner stands alone either way.

MIT for this scanner file. Drafted with AI assistance and reviewed.
