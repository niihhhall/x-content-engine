# Upstream issues in vendored code

Bugs that review bots found in vendored copies (`VENDORED.md`). We do not edit
vendored files here; each one should be fixed upstream, then re-copied.

## fastfetch (unik47/fastfetch, commit 7c07ccf)

Found by CodeRabbit on PR 4, 2026-10-29.

| File | Issue | Severity |
|---|---|---|
| `ffcore/guard.py` | `safe_url` checks the host before the request, so a DNS answer that changes between check and connect can reach a private address (SSRF, time-of-check time-of-use). Check the connected IP too. | major |
| `ffcore/wvm.py` (`claim`) | Claim ids are cut to 60 characters, but `deps` and `learn` use the full ids, so long ids lose their dependencies. | major |
| `ffcore/net.py` (`_read`) | The overall deadline is not checked while reading the body; a slow server can hold a worker until the size cap. | minor |
| `ffcore/route.py` | The page cache key has no mode, so a `deep` fetch can return a cached `quick` result. | minor |
| `ffcore/cache.py` (`put`) | The temp file name uses only the process id; two threads writing the same key can corrupt it. | minor |
| `ffcore/wvm.py` (`save_state`) | `os.makedirs` and `mkstemp` are outside the `try`, so an I/O error crashes instead of returning `False`. | minor |
| `ffcore/keyset.py` | `keys.json` is written without owner-only file permissions. | minor |
| `install.sh`, `install.ps1` | A failed `ff doctor` is ignored, and the offline tests run twice. | minor |
| `tests/test_new_lanes.py` | A cap test does not match the `day cap x 31` rule for some lanes. | minor |

How these affect us today: we call ff only from our own wrapper
(`src/engine/research/fastfetch.py`), which never uses the installers or `keys.json`
(keys come from `.env`). The SSRF item matters only if ff runs as a shared service; it runs
locally here.

## last30days (mvanhorn/last30days-skill, v3.31.0)

Found by CodeRabbit on PR 3, 2026-10-29.

| File | Issue | Severity |
|---|---|---|
| `scripts/lib/github.py` | `rstrip(".git")` strips characters, not the suffix (`openai/gpt` becomes `openai/gp`). Use `removesuffix`. | minor |
| `scripts/lib/jobs.py` (`_domain`) | `lstrip("www.")` strips characters, not the prefix (`wework.com` becomes `ework.com`). | minor |
