# Keys: where to get them, what is free

Every key is optional. Fill them in with `ff keys`, or edit `keys.json`.
Check with `ff keys --check` (shows *set* / *blank*, never the value).

Free amounts change. Check the provider's own pricing page before you rely on a number.
Numbers below were checked on 23 Oct 2026.

| Name in keys.json | Get it at | Free amount | Card? | Gives you |
|---|---|---|---|---|
| `FF_SERPER_KEY` | [serper.dev](https://serper.dev) | 2,500 searches, one time | No | Google results, page 2 |
| `FF_PARALLEL_KEY` | [platform.parallel.ai](https://platform.parallel.ai) | about 5,000 searches / month | Maybe | Fast, good excerpts |
| `FF_TAVILY_KEY` | [app.tavily.com](https://app.tavily.com) | 1,000 searches / month | No | Clean AI-ready results |
| `FF_BRAVE_KEY` | [api-dashboard.search.brave.com](https://api-dashboard.search.brave.com) | about 1,000 / month ($5 credit) | Yes | Brave's own index, page 2 |

Keyless lanes need nothing: `tavily_free`, `firecrawl`, `mwmbl`, `marginalia`, and the page copies
`bing`, `brave`, `ddg`.

## How keys are used

- A blank key switches its lane off. Nothing else changes.
- The first key lane in the list that has room leads each search. With Serper set, Serper leads
  until its day cap; then Parallel, Tavily and Brave take over.
- Caps follow `day cap × 31 ≤ free monthly amount`. If your plan is bigger, raise the caps in
  `ffcore/engines.py` (`LANES`) and run `ff test`.
- Quota or key errors (401, 402, 403, 432) rest that lane for 24 hours. A rate limit (429) rests it
  10 minutes, doubling up to 6 hours. A server `Retry-After` can make a rest longer, never shorter.

## Environment variables instead of a file

Same names. They win over `keys.json`.

```powershell
setx FF_TAVILY_KEY "your-key"          # Windows (new terminals)
```

```sh
export FF_TAVILY_KEY="your-key"        # macOS / Linux (add to ~/.profile to keep it)
```

## Safety

- `keys.json` is git-ignored. Do not remove it from `.gitignore`.
- Do not paste keys into chats, tickets or screenshots. If one leaks, make a new key at the provider
  and delete the old one.
- A broken `keys.json` (missing comma, Notepad BOM) still keeps every readable key, and
  `ff keys --check` / `ff doctor` say it is broken. `ff keys --fix` rewrites it cleanly.
