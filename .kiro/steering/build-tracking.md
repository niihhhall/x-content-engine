# Build tracking: keep status files and Linear current

Any session, or a context handover, must be able to tell what we are building,
where we are and what is tested, from three places:

| Place | Holds |
|---|---|
| `docs/build.md` | What we are building, done, now, left in build order, future, tests done and left, decisions waiting on Nihal, things to add, live system facts |
| `docs/code-map.md` | Every file and folder and what it does, built or planned |
| Linear project "X Content Engine" (team Markeye) | One issue per piece of work, grouped in milestones M0 to M7 |

## At the start of a session
1. Read `docs/build.md` and `docs/code-map.md`.
2. Run `git fetch` and `git status`, and compare with "Now" in `docs/build.md`.
3. Check the Linear project for issues that changed.

## When you start a piece of work
- Set its Linear issue to In Progress. If there is no issue, create one in the right milestone.

## When you finish a piece of work (before saying "done")
1. `docs/build.md`: while the PR is open, keep the item in "Now" with state "In review" and the PR link. After Nihal merges, move it to "Done" with its proof. Update the tests table, the decisions table and the date either way.
2. `docs/code-map.md`: add, move or remove the files you touched; change "planned" to "built".
3. Linear: same states as `docs/build.md` (In Review while the PR is open, Done after merge), plus a short comment with the PR link.
4. If a new need appears, add it to "What we should add" and create a Linear issue.
5. Commit and push the finished change set together with these status files (`git-workflow.md` rule 7).

## Rules
- One current file per topic. Edit these files in place; never add copies.
- Use the Linear issue ids (MARKEYE-n) in `docs/build.md` so both stay linked.
- Never write secret values in these files. Name keys only.
- No em dashes or en dashes (`no-dashes.md`).
