# Contributing

Thanks for helping. A few rules keep the engine safe and the writing clean.

## Workflow

1. Branch from `main`. Every change goes through a pull request.
2. Keep pull requests small and focused on one change.
3. Run the checks below before you push. CI runs the same ones.
4. Update `docs/build.md`, `docs/code-map.md` and `CHANGELOG.md` when you add, move or finish something.

## Setup

Use the project's own Python so its packages never clash with other projects:

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows (PowerShell); macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
```

Activate `.venv` in every new terminal before running any command below.

## Checks

```bash
python scripts/check_no_secrets.py
python scripts/check_frontmatter.py
python scripts/check_markdown_references.py
python scripts/check_no_dashes.py
python scripts/check_text_encoding.py
PYTHONPATH=src python -m pytest -q tests
```

## House rules

- **No em dashes or en dashes**, anywhere. Use a comma, colon, "to" or a plain hyphen.
- **No secrets and no personal data** in commits. Keys go in `.env`; your X handle goes in `X_HANDLE`.
- **Never invent numbers or stories** in prompts, examples or fixtures.
- **Name the encoding** on every text read and write (`encoding="utf-8"`).
- **Tests for new logic.** Use fixtures and fake clients; tests must not make paid calls.
- **Vendored code is not edited here.** Change it upstream, then re-copy it (see `VENDORED.md`).

## License

By contributing you agree your work is released under the MIT license in `LICENSE`.
