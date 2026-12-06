"""Minimal web UI (standard library HTTP server + static single-page app).

The UI never runs agent logic itself: it starts ``python -m asr run`` as a subprocess and
reads the same files the CLI writes (run.json, events.jsonl, evaluation.json, report.md).
"""
