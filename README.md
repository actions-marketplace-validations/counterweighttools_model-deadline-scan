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

Honest limits: IDs built at runtime, stored in databases, or set in
dashboards do not appear in source. Provider dates can move; re-check
the provider page before planning around one.

The paid pack — Deadline Migration Triage ($29) by Counterweight — adds
per-provider migration playbooks, budget re-check worksheets, worked
examples, and a migration ledger for the January–February 2027
deadlines. The scanner stands alone either way.

MIT for this scanner file. Drafted with AI assistance and reviewed.
