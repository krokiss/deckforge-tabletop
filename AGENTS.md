# AGENTS.md — project rules for AI agents

> Two identical copies of this file are maintained on purpose: here at the
> workspace root (so every session finds it first) and at
> `Project Doc Builder/.freebuff/AGENTS.md` (committed to git). If the rule
> changes, update **both** so they stay identical.

## Standing rule: always commit, push, and back up

After **any** change or update in this project — code, docs, data, config —
complete all of the following before reporting the work done:

1. **Commit** the change to git with a clear, one-topic message.
   The git repository root is `Project Doc Builder/.freebuff/`.
2. **Push** to `origin/main` (remote: github.com/krokiss/deckforge-tabletop).
   Every push triggers the Render auto-deploy (~10 minutes on the free
   tier); mention the deploy in the report.
3. **Update both backups** from the repo root:

   ```
   python sync.py backup
   ```

   This mirrors the files to
   `E:\Project-Doc-Builder-Backup\Project Doc Builder\.freebuff` and
   fast-forwards that backup clone to origin/main.
4. **Verify all three locations agree** before finishing:

   ```
   git rev-parse HEAD                                            # local
   git ls-remote origin refs/heads/main                          # GitHub (authoritative)
   git -C "E:\Project-Doc-Builder-Backup\Project Doc Builder\.freebuff" rev-parse HEAD
   ```

   All three SHAs must be identical, `git status --porcelain` must be
   empty **both** locally and in the backup clone, and
   `python sync.py status` must show "ahead 0, behind 0" plus backup
   "up to date with local".

Do not report a change as finished while anything is uncommitted,
unpushed, or missing from the backups.

## Push gate — do not bypass

`python sync.py push` runs `node --check static/app.js` before staging
anything. A JavaScript syntax error blocks the push (exit 1) before a
single file is staged; fix the error — never weaken or skip the check
just to get a push through. If node is not installed the check prints
SKIPPED (warning) and the push proceeds.

## Transcript review agentic

A new offline review step prepares each AAR before it is issued:

- `python transcript_review.py <history.json>` reviews the transcript and written
  responses, runs local grammar and spelling checks when LanguageTool is installed,
  and writes a `.reviewed.json` sidecar next to the history file.
- The sidecar carries a curated transcript summary, a per-question review with
  auto-corrected candidates, and an audit checklist.
- Each auto-correction is only a draft. The review records one draft per LanguageTool
  suggestion and one suggestion per text range, so a person can accept or reject the
  whole draft for that range. The `.grammar_decisions.json` sidecar records only the
  human accept/reject decision for the summary the AAR should actually use.
- Both sidecars record `history_sha256`, the SHA-256 of the history file they
  came from. When the history file changes, an old review sidecar is stale and
  is reviewed again, and old decisions are stale and are not applied.
- Auto-corrections are not applied to the AAR until a person accepts them. When there
  is no accept record, the original summary is kept and the correction stays a draft.
- The audit checklist uses one explicit rule: an AAR is audit-ready only when the
  curated transcript summary is not empty, every slide question has a captured
  response or summary, and the rendered AAR has no placeholder or uncaptured answer
  cells.
- LanguageTool is used locally when available (`pip install language_tool_python`,
  Java 17+ required). When it is not installed, the review still checks structure,
  coverage and placeholders.
- The CI gate is `python tests/audit_ready.py --all`. It reviews every completed
  exercise history and fails the job when any AAR is not audit-ready.

Install once, then run from a network-connected machine before going offline:

    pip install language_tool_python

The app keeps everything local. No transcript text leaves this machine.

## Environment notes

- Node.js (v24 LTS, v24.22.1; npm 11.19.1 — briefly moved to v26.12.1
  then reverted the same day, 2026-10-28) is installed user-locally at
  `%LOCALAPPDATA%\Programs\nodejs` and on the user PATH; `sync.py`
  falls back to that location when PATH does not resolve node.
- The workspace's physical path lives under
  `E:\Project-Doc-Builder-Backup\`. Absolute paths that appear in tool
  output showing that tree ARE the real project — not a stray copy.
- `sync.py` commands (`status`, `pull`, `backup`, `zip`, `push`, `sync`)
  are documented in its module docstring at the repo root.
