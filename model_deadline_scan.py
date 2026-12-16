#!/usr/bin/env python3
"""Scan a codebase locally for model IDs with announced retirement dates.

No network. No server. Reads files, prints a report, exits.
Registry verified 2026-12-15 against provider deprecation pages and the
Counterweight December 2026 change log. Dates can move; re-check the
provider page before you plan around one.

Usage:
  python3 model_deadline_scan.py [PATH ...] [--json] [--fail-on critical|soon|any]
                                 [--today YYYY-MM-DD] [--max-file-kb N]

Exit codes: 0 = no findings at/above --fail-on, 1 = findings, 2 = usage error.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date

VERIFIED_THROUGH = "2026-12-15"

# Each entry: provider, category, deadline, replacement, ids, note, source.
# category: shutdown (calls fail) | reroute (different model answers/bills) |
#           price (same model, price step) | watch (floor date, not a shutdown)
REGISTRY = [
    # --- Already gone: if these are in your code, it is broken or rerouted now.
    dict(provider="Anthropic", category="shutdown", deadline="2026-11-30",
         replacement="claude-sonnet-5-5",
         ids=["claude-sonnet-4-5-20250929", "claude-sonnet-4-5"],
         note="Retired on Claude API; returns not_found_error. Bedrock calendar differs (EOL 2027-04-08).",
         source="platform.claude.com model deprecations, checked 2026-12-15"),
    dict(provider="Google", category="reroute", deadline="2026-12-01",
         replacement="gemini-3.8-flash",
         ids=["gemini-2.5-pro"],
         note="Gemini API requests routed to gemini-3.8-flash and billed at its rates since 2026-12-01; that rate doubles 2027-01-01.",
         source="Google Gemini API deprecations via evalshift.dev 2026-12-13; change log 2026-12-15"),
    dict(provider="Google", category="reroute", deadline="2026-12-01",
         replacement="gemini-3.5-flash-lite (Google) — evaluate gemini-3.8-flash",
         ids=["gemini-2.5-flash"],
         note="Routed to a tier-down model since 2026-12-01, billed at replacement rates. Nothing errors; answers changed.",
         source="Google Gemini API deprecations via evalshift.dev 2026-12-13"),
    dict(provider="OpenAI", category="shutdown", deadline="2026-12-11",
         replacement="gpt-6.2-sol / gpt-6.1-terra / gpt-6-luna",
         ids=["gpt-5", "gpt-5-2025-08-07", "gpt-5-mini", "gpt-5-mini-2025-08-07",
              "gpt-5-nano", "gpt-5-nano-2025-08-07", "gpt-5-pro",
              "gpt-5-pro-2025-10-06", "o3", "o3-2025-04-16", "o3-pro",
              "o3-pro-2025-06-10"],
         note="Hard shutdown 2026-12-11. Pro models: gpt-6.2-sol with reasoning.mode=pro in Responses API.",
         source="developers.openai.com/api/docs/deprecations, checked 2026-12-15"),
    # --- January 2027
    dict(provider="Google", category="price", deadline="2027-01-01",
         replacement="same model, re-budget",
         ids=["gemini-3.8-flash"],
         note="Intro pricing ends: $0.75/$3.75 -> $1.50/$7.50 per 1M tokens; cached $0.075 -> $0.15.",
         source="Counterweight change log 2026-12-15 (two sources, high confidence)"),
    dict(provider="OpenAI", category="shutdown", deadline="2027-01-06",
         replacement="gpt-realtime-2.1-mini (Realtime API)",
         ids=["tts-1", "tts-1-hd", "gpt-4o-mini-tts",
              "gpt-4o-mini-tts-2025-03-20", "gpt-4o-mini-tts-2025-12-15"],
         note="TTS family shutdown. Replacement is a different API surface, not a string swap.",
         source="developers.openai.com/api/docs/deprecations, checked 2026-12-15"),
    dict(provider="OpenAI", category="shutdown", deadline="2027-01-14",
         replacement="gpt-6-luna",
         ids=["gpt-4o", "gpt-4o-2024-08-06", "gpt-4o-2024-11-20", "gpt-4o-mini",
              "gpt-4o-mini-2024-07-18", "gpt-4.1", "gpt-4.1-2025-04-14",
              "gpt-4.1-mini", "gpt-4.1-mini-2025-04-14"],
         note="Largest January batch. Fine-tuned ft:gpt-4.1-mini-... IDs inherit the base deadline.",
         source="developers.openai.com/api/docs/deprecations, checked 2026-12-15"),
    dict(provider="OpenAI", category="shutdown", deadline="2027-01-20",
         replacement="gpt-realtime-2.1 / gpt-realtime-2.1-mini / gpt-audio-1.5",
         ids=["gpt-realtime", "gpt-realtime-2025-08-28", "gpt-4o-realtime",
              "gpt-realtime-mini", "gpt-realtime-mini-2025-12-15",
              "gpt-4o-mini-realtime", "gpt-audio", "gpt-audio-2025-08-28",
              "gpt-4o-audio", "gpt-audio-mini", "gpt-audio-mini-2025-12-15",
              "gpt-4o-mini-audio"],
         note="First-generation realtime/audio shutdown.",
         source="developers.openai.com/api/docs/deprecations, checked 2026-12-15"),
    dict(provider="Anthropic", category="shutdown", deadline="2027-01-22",
         replacement="claude-opus-5-5",
         ids=["claude-opus-4-5-20251101", "claude-opus-4-5"],
         note="Claude API retirement (60 days notice from 2026-11-23). Bedrock EOL is 2027-05-23; route matters.",
         source="platform.claude.com model deprecations, checked 2026-12-15"),
    dict(provider="Google", category="shutdown", deadline="2027-01-28",
         replacement="gemini-4-hydrogen (Vertex) / gemini-3.8-flash (Gemini API)",
         ids=["gemini-3.6-flash", "gemini-3.7-flash"],
         note="Vertex/Agent Platform retirement 2027-01-28. Gemini API schedule differs; 3.7 already routes to 3.8-flash there.",
         source="Vertex model versions via evalshift.dev 2026-12-13"),
    # --- February 2027
    dict(provider="OpenAI", category="shutdown", deadline="2027-02-01",
         replacement="most capable cyber model available to you",
         ids=["gpt-5.5-cyber-preview"],
         note="Preview shutdown; replacement depends on account access.",
         source="developers.openai.com/api/docs/deprecations, checked 2026-12-15"),
    dict(provider="Anthropic", category="watch", deadline="2027-02-05",
         replacement="plan migration; no shutdown announced",
         ids=["claude-opus-4-6"],
         note="Floor date only: 'not sooner than 2027-02-05'. Active today. Do not treat as a shutdown.",
         source="platform.claude.com model deprecations, checked 2026-12-15"),
    dict(provider="OpenAI", category="shutdown", deadline="2027-02-10",
         replacement="gpt-image-2.6-sunburst or gpt-image-2.6-flare",
         ids=["gpt-image-2", "gpt-image-2-2026-04-21"],
         note="Image model shutdown; pick sunburst vs flare by output test, not name.",
         source="developers.openai.com/api/docs/deprecations, checked 2026-12-15"),
    dict(provider="Anthropic", category="watch", deadline="2027-02-17",
         replacement="plan migration; no shutdown announced",
         ids=["claude-sonnet-4-6"],
         note="Floor date only: 'not sooner than 2027-02-17'. Active today.",
         source="platform.claude.com model deprecations, checked 2026-12-15"),
    dict(provider="OpenAI", category="shutdown", deadline="2027-02-26",
         replacement="gpt-transcribe or gpt-live-transcribe",
         ids=["whisper-1", "gpt-4o-transcribe", "gpt-4o-mini-transcribe",
              "gpt-4o-mini-transcribe-2025-12-15", "gpt-4o-transcribe-diarize"],
         note="Transcription family shutdown; /v1/audio/translations endpoint also retires this date.",
         source="developers.openai.com/api/docs/deprecations, checked 2026-12-15"),
]

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist",
             "build", ".next", "target", "vendor", ".terraform"}
BINARY_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".zip", ".gz",
              ".tar", ".mp3", ".mp4", ".wav", ".ico", ".woff", ".woff2",
              ".ttf", ".otf", ".so", ".dylib", ".dll", ".exe", ".bin", ".pyc"}
SECRET_RE = re.compile(
    r"((?:api[_-]?key|apikey|secret|password|passwd|pwd|auth[_-]?token|"
    r"access[_-]?token|x-api-key)\s*[:=]\s*\S+"
    r"|Bearer\s+\S+"
    r"|sk-[A-Za-z0-9_-]{8,}"
    r"|(?:AKIA|ASIA)[0-9A-Z]{16}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|AIza[0-9A-Za-z_-]{10,})", re.I)


def _pattern(model_id: str) -> re.Pattern:
    # Boundary that treats - and . as part of an ID, so gpt-5 does not match
    # inside gpt-5-mini, and gpt-4o does not match inside gpt-4o-mini-tts.
    # Allow a leading ft: for fine-tuned IDs.
    return re.compile(r"(?<![A-Za-z0-9_.\-])" + re.escape(model_id) +
                      r"(?![A-Za-z0-9_.\-])")


COMPILED = [(entry, mid, _pattern(mid))
            for entry in REGISTRY for mid in entry["ids"]]


def severity(deadline: str, today: date, category: str) -> str:
    days = (date.fromisoformat(deadline) - today).days
    if category == "watch":
        return "watch"
    if days < 0:
        return "critical"      # date passed: broken or silently rerouted
    if days <= 45:
        return "soon"
    return "scheduled"


import stat as _stat


def _regular_file_size(fpath):
    """Size of fpath if it is a regular file, else None.

    Uses lstat first so FIFOs, sockets, and devices are rejected without
    ever opening them (opening a FIFO blocks waiting for a writer).
    Symlinks are followed via stat; a broken symlink returns None.
    """
    try:
        lst = os.lstat(fpath)
    except OSError:
        return None
    if _stat.S_ISLNK(lst.st_mode):
        try:
            st = os.stat(fpath)
        except OSError:
            return None
        return st.st_size if _stat.S_ISREG(st.st_mode) else None
    return lst.st_size if _stat.S_ISREG(lst.st_mode) else None


def _decode(data):
    """Decode file bytes. Returns (text, encoding) — encoding is 'utf-8'
    for the normal path, otherwise the fallback that succeeded."""
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            return data.decode("utf-16"), "utf-16"
        except UnicodeDecodeError:
            pass
    # Latin-1 maps every byte, so this never fails: a file with a stray
    # non-UTF-8 byte is scanned instead of silently discarded whole.
    return data.decode("latin-1"), "latin-1"


def scan_paths(paths, today, max_file_kb=1024):
    """Returns (findings, files_scanned, report) where report has
    'skipped' (list of {file, reason}) and 'fallback_decoded'
    (list of {file, encoding}) so nothing is dropped silently."""
    findings = []
    files_scanned = 0
    skipped = []
    fallback_decoded = []
    max_bytes = max_file_kb * 1024

    def scan_one(fpath):
        nonlocal files_scanned
        if os.path.splitext(fpath)[1].lower() in BINARY_EXT:
            return
        size = _regular_file_size(fpath)
        if size is None:
            skipped.append(dict(file=fpath,
                                reason="not a regular file (special file, "
                                       "broken symlink, or unreadable) — skipped"))
            return
        if size > max_bytes:
            skipped.append(dict(file=fpath,
                                reason=f"too large ({size} bytes > "
                                       f"{max_bytes} byte cap; raise "
                                       f"--max-file-kb to scan it) — skipped"))
            return
        try:
            with open(fpath, "rb") as fh:
                data = fh.read()
        except OSError as exc:
            skipped.append(dict(file=fpath,
                                reason=f"unreadable ({exc.__class__.__name__}) — skipped"))
            return
        text, encoding = _decode(data)
        if encoding != "utf-8":
            fallback_decoded.append(dict(file=fpath, encoding=encoding))
        files_scanned += 1
        for lineno, line in enumerate(text.splitlines(), 1):
            for entry, mid, pat in COMPILED:
                if pat.search(line):
                    snippet = SECRET_RE.sub("[redacted]", line.strip())[:160]
                    findings.append(dict(
                        file=fpath, line=lineno, model_id=mid,
                        provider=entry["provider"],
                        category=entry["category"],
                        deadline=entry["deadline"],
                        days_left=(date.fromisoformat(entry["deadline"]) - today).days,
                        severity=severity(entry["deadline"], today, entry["category"]),
                        replacement=entry["replacement"],
                        note=entry["note"], source=entry["source"],
                        snippet=snippet))

    for root_path in paths:
        if os.path.isfile(root_path) or not os.path.isdir(root_path):
            # Single-file path (the natural pre-commit / find -exec usage):
            # scan that file directly. os.walk() on a file yields nothing.
            scan_one(root_path)
            continue
        for dirpath, dirnames, filenames in os.walk(root_path):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for name in filenames:
                scan_one(os.path.join(dirpath, name))
    findings.sort(key=lambda f: (f["deadline"], f["file"], f["line"]))
    report = dict(skipped=skipped, fallback_decoded=fallback_decoded)
    return findings, files_scanned, report


def render_text(findings, files_scanned, today, report=None):
    report = report or dict(skipped=[], fallback_decoded=[])
    skipped = report.get("skipped", [])
    fallback = report.get("fallback_decoded", [])
    out = [f"Model deadline scan — registry verified through {VERIFIED_THROUGH}, "
           f"today {today.isoformat()}, {files_scanned} files scanned, "
           f"{len(findings)} finding(s), {len(skipped)} file(s) skipped.", ""]
    if not findings:
        out.append("No retiring model IDs found. That is not proof of safety: "
                   "IDs built at runtime, stored in databases, or set in "
                   "provider dashboards will not appear in source.")
    if skipped:
        out.append("")
        out.append(f"Skipped {len(skipped)} file(s) — NOT scanned:")
        for s in skipped[:20]:
            out.append(f"  {s['file']}: {s['reason']}")
        if len(skipped) > 20:
            out.append(f"  … and {len(skipped) - 20} more (see --json for all)")
    if fallback:
        names = ", ".join(f"{f['file']} ({f['encoding']})" for f in fallback[:10])
        out.append("")
        out.append(f"Decoded with fallback encoding (not UTF-8): {names}")
    if not findings:
        return "\n".join(out)
    for f in findings:
        when = (f"{-f['days_left']}d ago" if f["days_left"] < 0
                else f"in {f['days_left']}d")
        out.append(f"[{f['severity'].upper()}] {f['deadline']} ({when}) "
                   f"{f['provider']} {f['model_id']} — {f['category']}")
        out.append(f"  {f['file']}:{f['line']}  {f['snippet']}")
        out.append(f"  Replacement: {f['replacement']}")
        out.append(f"  {f['note']}")
    out.append("")
    out.append("Next: migrate critical first, then soon. Paid playbooks cover "
               "per-provider steps, parameter changes, and budget re-checks: "
               "Deadline Migration Triage by Counterweight.")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="*", default=["."])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--fail-on", choices=["critical", "soon", "any"],
                    default="critical")
    ap.add_argument("--today", default=None, help="YYYY-MM-DD (testing)")
    ap.add_argument("--max-file-kb", type=int, default=1024)
    args = ap.parse_args(argv)
    try:
        today = date.fromisoformat(args.today) if args.today else date.today()
    except ValueError:
        print("error: --today must be YYYY-MM-DD", file=sys.stderr)
        return 2
    for p in args.paths:
        if not os.path.exists(p):
            print(f"error: path not found: {p}", file=sys.stderr)
            return 2
    findings, files_scanned, report = scan_paths(args.paths, today,
                                                 args.max_file_kb)
    if report["skipped"]:
        print(f"warning: skipped {len(report['skipped'])} file(s) "
              f"(not scanned) — see report for reasons", file=sys.stderr)
    if args.json:
        print(json.dumps(dict(verified_through=VERIFIED_THROUGH,
                              today=today.isoformat(),
                              files_scanned=files_scanned,
                              files_skipped=len(report["skipped"]),
                              skipped_files=report["skipped"],
                              fallback_decoded=report["fallback_decoded"],
                              findings=findings), indent=2))
    else:
        print(render_text(findings, files_scanned, today, report))
    levels = {"critical": {"critical"},
              "soon": {"critical", "soon"},
              "any": {"critical", "soon", "scheduled", "watch"}}
    return 1 if any(f["severity"] in levels[args.fail_on] for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
