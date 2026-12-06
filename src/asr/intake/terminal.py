"""Terminal front-end of the review/approval workflow.

Presentation only: every decision goes through :mod:`asr.intake.service`, which the web UI will
call in the same way. ``ask``/``say`` are injectable so the dialogue is testable.
"""
from __future__ import annotations

import textwrap
from typing import Any, Callable

from asr.intake import service

Ask = Callable[[str], str]
Say = Callable[[str], None]


def _wrap(text: str, indent: str = "  ") -> str:
    out = []
    for para in (text or "").splitlines() or [""]:
        out.append(textwrap.fill(para, 100, initial_indent=indent, subsequent_indent=indent) if para else "")
    return "\n".join(out)


def render_review(d: dict[str, Any]) -> str:
    r, v, f, lk = d["repository"], d["verification"], d["files"], d["leakage"]
    rule = lambda t: f"-- {t} " + "-" * max(4, 96 - len(t))  # noqa: E731
    L = [f"TASK {d['id']}    mode: {d['mode']}    status: {d['status'].upper()}    split: {d['split']['value']} "
         f"({d['split']['reason']})", "",
         rule("1. Repository and commit"),
         f"  {r['url']}"]
    fd = d.get("finding")
    if fd:
        L += [f"  scanned revision (agent works here): {r['buggy_revision']}",
              f"  finding {fd['id']} ({fd['rule']}, confidence {fd['confidence']}):",
              f"    {fd['file']}:{fd['line']} {fd['function']}() - {fd['statement']}",
              f"    {fd['description']}",
              "  exploratory task: no fix and no oracle exist", ""]
    else:
        L += [f"  buggy revision (agent works here): {r['buggy_revision']}",
              f"  fix revision (hidden):             {r['fix_revision']}  {r.get('fix_date') or ''}",
              f"  fix commit message (hidden):       {r.get('fix_subject') or ''}", ""]
    L += [rule("2. Links"),
         f"  commit:       {d['links'].get('commit') or '-'}",
         f"  pull request: {d['links'].get('pull_request') or '-'}",
         f"  issue:        {d['links'].get('issue') or '- (no linked issue found)'}"
         "   (links are curator-side; the agent never sees them)", "",
         rule(f"3. Bug description shown to the agent (source: {d['description']['source']})"),
         f"  Title: {d['description']['title'] or '(missing)'}",
         _wrap(d['description']['report'] or "(missing)"), ""]
    for alt in d["description"].get("alternatives", []):
        L.append(f"  alternative from {alt['source']} ([c] to use it): {alt['title'][:90]}")
    if d["description"].get("alternatives"):
        L.append("")
    if not fd:
        L.append("  Explanation for the reviewer (hidden from the agent):")
    for file, fns in d["explanation"]["fix_scope"].items():
        L.append(f"    fix changes {file}: {', '.join(fns) or '(module level)'}")
    if d["explanation"]["mutants"]:
        L.append("    mutation operators applicable to the fix: " +
                 ", ".join(f"{k} x{n}" for k, n in sorted(d["explanation"]["mutants"].items())))
    for h in d["explanation"]["hidden_tests"][:8]:
        L.append(f"    {h['category']:<22} {h['nodeid']}")
        if h["message"]:
            L.append(f"      on buggy: {h['message'][:110]}")
    if len(d["explanation"]["hidden_tests"]) > 8:
        L.append(f"    ... {len(d['explanation']['hidden_tests']) - 8} more fail-to-pass node(s)")
    L += ["", rule(f"4. Relevant source files (hints policy: {f['hints_policy']})")]
    for h in f["source_hints"] or ["(none)"]:
        L.append(f"  hint: {h}" + (f"   <- {f['hint_reasons'][h]}" if h in f["hint_reasons"] else ""))
    if not fd:
        L.append(f"  files changed by the fix (hidden): {', '.join(f['fix_source_files']) or '-'}")
    L.append(f"  regression tests: {', '.join(f['regression']) or '(none)'}   style reference: {f['style_reference'] or '-'}")
    L.append(f"  (reference tests: {f.get('reference_tests_origin')})")
    env = d["environment"]["settings"]
    L += ["", rule("5. Environment and tests"),
          f"  environment source: {d['environment']['source']}",
          f"  executor {env.get('executor')} · image {env.get('base_image')} · install {env.get('install', 'pythonpath')} · "
          f"pytest {' '.join(env.get('pytest_args', []))}",
          f"  {'environment check' if fd else 'oracle verification'}: {v['verdict']} - {v['reason']}"]
    if v.get("baseline"):
        L.append(f"  reference tests at the scanned revision: {v['baseline']}")
    if v.get("full_runs"):
        L.append(f"  full run of changed test modules: fixed {v['full_runs']['fixed']} | buggy {v['full_runs']['buggy']}")
    if v.get("counts") and "fail_to_pass" in v["counts"]:
        c = v["counts"]
        L.append(f"  fail-to-pass {c['fail_to_pass']} · pass-to-pass {c['pass_to_pass']} · fail on fixed {c['fail_on_fixed']}"
                 f" · reruns {v.get('reruns')}")
    for t in v.get("hidden_tests") or []:
        L.append(f"  hidden test: {t}")
    L += ["", rule("6. Uncertainty / missing information")]
    L += [f"  ! {u}" for u in d["uncertainties"]] or ["  (none)"]
    L += ["", rule("7. Might the description reveal the fix?")]
    mark = {"block": "BLOCK", "warn": "WARN ", "info": "info "}
    L += [f"  {mark[x['severity']]} [{x['field']}] {x['message']}" for x in lk["findings"]] or ["  no finding"]
    L += ["", f"  can approve: {'yes' if d['checks']['can_approve'] else 'no'}"
          + (f"  (blockers: {'; '.join(d['checks']['blockers'])})" if d['checks']['blockers'] else "")]
    return "\n".join(L)


def _read_block(ask: Ask, say: Say) -> str:
    say("Enter the new description. Finish with a line containing only a single '.'")
    lines = []
    while True:
        line = ask("")
        if line.strip() == ".":
            return "\n".join(lines).strip()
        lines.append(line)


MENU = ("[a] approve  [t] edit title  [d] edit description  [c] use other description source  "
        "[m] model leakage check  [h] edit source hints  [s] split  [r] reject  [v] view again  [q] quit (keep draft)")


def interactive_review(task_id: str, ask: Ask = input, say: Say = print, provider=None) -> str:
    """Returns the final status of the task."""
    data = service.review_data(task_id)
    say(render_review(data))
    if data["status"] != "draft":
        say(f"\n{task_id} is {data['status']}; nothing to review.")
        return data["status"]
    while True:
        try:
            choice = ask(f"\n{MENU}\n> ").strip().lower()
            if choice == "q":
                say(f"kept as draft. Edit tasks/{task_id}/task.toml by hand or run: asr task review {task_id}")
                return "draft"
            if choice == "v":
                data = service.review_data(task_id)
                say(render_review(data))
            elif choice == "t":
                data = service.update_draft(task_id, title=ask("new title: "))
                say(render_review(data))
            elif choice == "d":
                data = service.update_draft(task_id, report=_read_block(ask, say))
                say(render_review(data))
            elif choice == "c":
                srcs = [a["source"] for a in data["description"].get("alternatives", [])]
                src = ask(f"use description from [{'/'.join(srcs + ['model'] if provider else srcs)}]: ").strip()
                if src in srcs:
                    data = service.use_description(task_id, src)
                else:
                    data = service.describe_task(task_id, src, provider=provider, log=say)
                say(render_review(data))
            elif choice == "m":
                if provider is None:
                    say("no model provider: start the review with --provider claude-code|anthropic")
                    continue
                data = service.check_leakage_model(task_id, provider)
                say(render_review(data))
            elif choice == "h":
                hints = [h.strip() for h in ask("source hints (comma separated, empty = none): ").split(",") if h.strip()]
                data = service.update_draft(task_id, source_hints=hints)
                say(render_review(data))
            elif choice == "s":
                data = service.update_draft(task_id, split=ask("split [development/heldout]: ").strip())
                say(f"split: {data['split']['value']}")
            elif choice == "r":
                service.reject(task_id, ask("reason for rejection: ").strip() or "rejected by reviewer")
                say(f"{task_id} rejected.")
                return "rejected"
            elif choice == "a":
                data = service.review_data(task_id)
                if data["checks"]["blockers"]:
                    say("cannot approve: " + "; ".join(data["checks"]["blockers"]))
                    continue
                warns = [x["message"] for x in data["leakage"]["findings"] if x["severity"] == "warn"]
                for w in warns:
                    say(f"  WARN {w}")
                q = (f"acknowledge {len(warns)} leakage warning(s) and approve {task_id}? [y/N] " if warns
                     else f"approve {task_id} as a ready task? [y/N] ")
                if ask(q).strip().lower() != "y":
                    continue
                note = ask("note for the record (optional): ").strip()
                data = service.approve(task_id, acknowledge_warnings=bool(warns), note=note,
                                       review_text=render_review(data))
                say(f"{task_id} approved (status ready). Run it with: asr run {task_id}")
                return data["status"]
            else:
                say("unknown choice")
        except service.IntakeError as exc:
            say(f"error: {exc}")
        except EOFError:
            say("\ninput closed; kept as draft")
            return "draft"
