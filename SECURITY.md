# Security

## Reporting a problem

Please report a security problem privately through GitHub's
"Report a vulnerability" button on this repository (Security tab). Do not open
a public issue for it. You should get a reply within 7 days.

## What this project protects

- **Secrets stay in `.env`.** It is gitignored. `.env.example` holds key names only.
  `scripts/check_no_secrets.py` runs locally and in CI and fails on a committed
  `.env`, on common key shapes, and on the owner's X handle (CI reads it from the
  `X_HANDLE` repository secret; pull requests from forks skip the handle part).
- **Personal voice data stays local.** The voice profile, story bank and everything
  under `data/` are gitignored.
- **Nothing is published without approval.** The publisher (planned) refuses any
  draft whose approved content hash does not match the text being sent.
- **Fetched content is data, not instructions.** See `references/untrusted-content.md`.
- **Scraping uses spare accounts only**, never your main X account.
- **Paid calls are capped.** Every Apify run sends a spend cap, and its real cost is logged.

## If a key leaks

Rotate it at the provider first, then remove it from git history. Removing it in
a later commit is not enough: the old blob stays reachable.
