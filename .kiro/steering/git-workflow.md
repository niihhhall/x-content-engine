---
inclusion: always
---

# Git workflow: branch and pull request for every change

Repo: https://github.com/niihhhall/x-content-engine (private). Default branch `main`.

## Rules
1. **Never commit or push to `main` directly.** `main` changes only when Nihal merges a pull request.
2. **Every change goes on a branch.** This covers every fix, feature, data-loading code change and doc or steering edit.
   - The default working branch is `x-content-updater`. (Git doesn't allow spaces, so "x content updater" becomes this name.)
   - If a PR from `x-content-updater` is still open and unrelated work starts, cut a separate branch from `main` named `x-content-updater-<topic>`, for example `x-content-updater-youtube-source`.
   - Once its PR is merged, update the branch from `main` before reusing it: `git checkout x-content-updater` then `git pull origin main`.
3. **Open a pull request into `main`** with `gh pr create`.
   - Title: under 70 characters.
   - Body: summary of changes, what was tested, anything left out or blocked.
4. **Review every PR** with the `pr-review-expert` skill:
   - blast radius
   - secrets
   - tests
   - breaking changes, especially to `db/schema.sql` and config keys

   Post the review as a PR comment.
   **Review bots.** Every code PR is also reviewed by three bots. Wait for all of them, read
   every finding, fix the valid ones (or reply with the reason), push, and wait for their
   next round:
   - **CodeRabbit** (`coderabbitai`): reviews automatically.
   - **Alex** (`alexreview-ai`): reviews automatically. If it fails, comment `/alex` to retry.
   - **Macroscope** (`macroscopeapp`): if it has not posted about 5 minutes after the PR opens
     or after a push, comment `@macroscope-app please review this PR.`
   Findings inside vendored code (`VENDORED.md`) are not edited here: reply, and add them
   to `docs/upstream-issues.md`.
   Limits, so a silent or looping bot never blocks the work: wait up to 15 minutes per
   round and retry a silent bot once. If it stays silent, or repeats a finding that
   already has a fix or a reasoned reply, note that in a PR comment and report it to
   Nihal. The PR is ready when CI is green and no new actionable finding is open.
5. **CI must be green** before telling Nihal the PR is ready. Check it with `gh pr checks <n>`. If CI fails, fix it on the same branch.
6. **Before every commit:**
   - Run the local checks: `scripts/check_frontmatter.py`, `scripts/check_markdown_references.py`, `scripts/check_no_secrets.py`, `scripts/check_no_dashes.py`, `scripts/check_text_encoding.py`, and `pytest` (with `PYTHONPATH=src`). CI runs all six.
   - Update `docs/build.md`, `docs/code-map.md` and the Linear issue (see `build-tracking.md`).
   - Confirm `.env`, `data/`, `voice-profile.md` and `story-bank.md` are not staged.
   - Stage files by name or with `git add -A` only after reviewing `git status`.
7. **Always commit each finished change set.** When a piece of work is done (code, docs,
   steering, config, tests or skills), run the checks in rule 6, update the status files,
   then commit everything on the working branch and push it, before you tell Nihal the
   work is done. The status-file edits go in the same commit. Never end a turn with
   uncommitted changes: `git status` must be clean, apart from gitignored files.
8. **Never** force-push, `reset --hard`, delete branches or skip hooks without Nihal's explicit permission. Merging is Nihal's call.
