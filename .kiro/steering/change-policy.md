---
inclusion: always
---

# Change policy: ask first, then replace (no old versions)

Applies whenever the user asks to audit, recraft, fix, remove, or add anything in this workspace: code, skills, steering, PRD, docs, config, schemas, prompts or reports.

## 1. Ask before changing
Before editing, tell the user in one short message:
- what will change, and in which files
- which old files or versions will be deleted as a result

Wait for a clear yes before making the change.

## 2. Replace, don't duplicate
Once approved:
- Edit files in place, or replace them outright.
- Delete the version that was superseded.
- Never leave copies behind: no `_v2`, `_old`, `_backup`, `.bak`, `copy-of-`, dated duplicates, or a stale draft next to the new one.
- Delete reports, plans and notes that the new version makes outdated. Point to the new file instead of keeping both.
- Git history is the only backup. If the workspace is a git repo, mention that the old version can be recovered from git.
- Commit and push each finished change set, after its checks and status-file updates (`git-workflow.md` rule 7).

## 3. Never delete without separate, explicit confirmation
- Anything under `data/`: the database, raw Apify downloads and scraped content.
- `.env` and any file holding credentials.
- Personal voice data: the voice profile, story bank and voice corpus.
- Anything outside this workspace.

For these, name the exact path and ask again, even if the overall change was already approved.

## 4. Keep context lean
- Keep one current file per topic.
- When summarizing results, refer to the current file. Don't restate old versions.
