# No en dashes or em dashes

Nihal's rule for everything this project writes. The one exception is
vendored upstream code listed in `VENDORED.md` (for example
`.kiro/skills/last30days/`): it stays byte-identical to upstream, so never
"fix" dashes there. Text produced from it (briefs, drafts) still follows the rule.

## The rule

Never write an em dash (U+2014) or an en dash (U+2013). This covers:
- tweet, thread and article drafts, and every rewrite of them
- Slack messages, Linear projects, milestones, issues and comments
- code, comments, strings, JSON, YAML, SQL and config
- Markdown docs, steering files, skills, references and reports
- commit messages, branch names, PR titles, PR bodies and review comments

## What to use instead

- A break inside a sentence: a comma, colon, semicolon, period or parentheses.
  Inside a tweet draft, never a period where a dash was (it stacks fragments).
- A range: "to" or a plain hyphen, for example "5 to 10" or "5-10".
- A compound word or a list bullet: a plain hyphen (-).

## Where the rule is enforced

- `voice-rules.md` hard rule 1 applies it to every draft.
- The `x-humanizer` scrub treats any em dash or en dash as a forensic hit: one hit is replaced.
- Skill files and references may still name the characters (U+2014, U+2013) so the
  scrub can find them. They never use them as punctuation.

## Before you finish

Search your own output for the two characters and replace every hit before you
present, commit, push or post it.
