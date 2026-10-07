---
name: x-content-planner
description: "Plan X (Twitter) content by day or week from briefs, a theme and content pillars. Fills the daily mix (default 3 single tweets, 2 threads, 1 X article) with per-slot recommendations: format, X hook formula, pillar, angle, slot time and primary goal, plus a goal-mix balance check across replies, reposts, likes and bookmarks. Use to plan a day or week of X content instead of ad-hoc posting. Not for drafting one tweet (use x-post-writer) or one thread (use x-thread-builder)."
---

# X Content Planner

Produce a daily or weekly X plan built around a pillar discipline. The default
daily mix comes from `config/settings.yaml` (`output.daily`): **3 single
tweets, 2 threads and 1 X article per day**, so at least 5 posts and 1 article.

## When to use

- User asks "plan my day / week on X" or "what should I post this week"
- The daily job has a set of scored briefs and needs them assigned to slots
- Before a launch week (the plan aligns a product pillar)

## Input

- **Briefs** (optional): scored briefs from the pipeline (YouTube, Reddit pain
  points, Digg/news, competitor ideas), each with a suggested angle and format
- **Theme** (optional): e.g. "shipping an AI agent in public"
- **Audience description**
- **Pillar mix** (optional): `pillars` in `config/settings.yaml` once confirmed;
  otherwise defaults to 40% Build-in-Public / 30% Insight / 20% Engagement /
  10% Promotion
- **Daily mix** (optional): defaults to 3 singles, 2 threads, 1 article
- **Slot times** (optional): `schedule.post_slots` / `schedule.article_slot`;
  `auto` means derived from when the user's past tweets got the most engagement

## Output

A markdown plan with one row per slot, per day:

| Day | Slot | Format | Pillar | Formula | 1-line angle | Brief / source | Goal | Time |
|---|---|---|---|---|---|---|---|---|
| Mon | 1 | single | Insight | X1 One-Liner Contrarian | {angle} | {brief id} | reposts | {slot} |
| Mon | 2 | thread | Build-in-Public | X10 How-I Teardown | {angle} | {brief id} | bookmarks | {slot} |
| Mon | 3 | single | Insight | X2 Data-Point | {angle} | {brief id} | bookmarks | {slot} |
| Mon | 4 | thread | Insight | X7 Listicle-Thread | {angle} | {brief id} | bookmarks | {slot} |
| Mon | 5 | single | Engagement | X6 Relatable | {angle} | {brief id} | likes | {slot} |
| Mon | A | article | Insight | article structure | {title idea} | {brief id} | bookmarks | {article slot} |

The skill fills real angles from the briefs and theme. Every slot names its
source brief so drafts stay traceable.

### Daily balance check

- [ ] The day hits the configured mix (default 3 singles, 2 threads, 1 article)
- [ ] No formula used twice in the same day
- [ ] At least 2 different goals across the day's posts
- [ ] At most 1 Promotion post per day

### Weekly balance check

- [ ] At least 1 build-in-public post (real number from the story bank)
- [ ] At least 2 bookmark-bait posts (list, framework, or how-to)
- [ ] No pillar over 60% of the week's posts
- [ ] No formula repeated more than 4 times in the week
- [ ] Goal mix spread (see below): not every post chases the same signal

## Goal mix (balance the week)

Every formula earns a primary signal. A week that is all bookmark-bait or all
reply-bait reads as engineered. Spread the goals:

| Goal | Formulas | Weekly target |
|---|---|---|
| Replies | X3, X9, X1 | at least 3 |
| Reposts | X1, X8, X11 | at least 3 |
| Likes | X6, X8 | at least 3 |
| Bookmarks | X2, X5, X7, X10, X11 | at least 5 (bookmarks are the underrated lever) |

## Rules

- **Quality gates the count.** The daily target is 5 posts and 1 article, but
  never pad a weak brief to fill a slot; flag a short queue instead.
- **Singles for presence, threads for depth, the article for authority.**
- **Weekday mornings and an early-afternoon bump** are the usual windows; when
  slot times are `auto`, use the user's own engagement history instead.
- **Promotion pillar max 1 post per day.** Overuse kills trust.
- **One formula per slot, varied across the day.**
- **English only.** Replies and quote tweets are out of scope; plan original
  posts, threads and articles only.

## Formula -> pillar mapping

| Pillar | Preferred formulas |
|---|---|
| Build-in-Public | X3 Confession, X10 How-I Teardown, X8 Story Thread |
| Insight | X1 Contrarian, X2 Data-Point, X7 Listicle-Thread, X9 Curiosity-Gap, X11 Case-Study |
| Engagement | X6 Relatable, X5 Mini-List |
| Promotion | X10 (results that imply the product), X2 (your own data) |

## Steps

1. Gather inputs. Read `config/settings.yaml` for the mix and slots; ask for
   theme, audience and pillar preferences if not provided.
2. Validate the pillar mix sums to 100%; warn if any pillar is over 60%.
3. For each day and slot, pick: format (single/thread/article), pillar, formula
   (do not over-repeat), angle, source brief, slot time, goal.
4. Run the daily and weekly balance checks and the goal-mix check; flag anything
   missing.
5. Return as markdown, plus optional JSON for import.

## Files

- `SKILL.md` - this file
- `references/pillars-framework.md` - the X pillar discipline explained

## Related skills

- `x-post-writer` - draft each single tweet from the plan
- `x-thread-builder` - draft each thread from the plan
- `x-hook-extractor` - study competitors' posts while planning
