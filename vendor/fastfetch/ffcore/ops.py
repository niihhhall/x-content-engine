"""ops - the single entry point. Validates input, never raises, always returns a dict."""
import time

LIMITS = {"queries": 10, "urls": 60, "pages": 40, "chars": 20000, "budget": 60.0, "k": 30}


def _num(v, lo, hi, default):
    try:
        v = type(default)(v)
    except Exception:
        return default
    if v != v or v in (float("inf"), float("-inf")):        # NaN / infinity never pass
        return default
    return max(lo, min(hi, v))


def run(op, args):
    t0 = time.monotonic()
    try:
        args = args or {}
        mode = "deep" if args.get("mode") == "deep" else "quick"
        terms = [str(t)[:60] for t in (args.get("terms") or [])][:12]
        if op == "research":
            from .pipeline import research
            qs = [str(q) for q in (args.get("queries") or [])][:LIMITS["queries"]]
            if not qs:
                return {"error": "no queries"}
            return research(qs, pages=_num(args.get("pages", 20), 1, LIMITS["pages"], 20), mode=mode,
                            budget=_num(args.get("budget", 0), 0.0, LIMITS["budget"], 0.0),
                            terms=terms, chars=_num(args.get("chars", 600), 50, LIMITS["chars"], 600))
        if op == "get":
            from .pipeline import get
            urls = [str(u) for u in (args.get("urls") or [])][:LIMITS["urls"]]
            if not urls:
                return {"error": "no urls"}
            return get(urls, mode=mode, budget=_num(args.get("budget", 0), 0.0, LIMITS["budget"], 0.0),
                       terms=terms, chars=_num(args.get("chars", 1500), 50, LIMITS["chars"], 1500),
                       query=str(args.get("query") or "")[:300], pages=_num(args.get("pages", 0), 0, LIMITS["pages"], 0))
        if op == "find":
            from .search import search
            r = search(str(args.get("query", "")), _num(args.get("k", 10), 1, LIMITS["k"], 10))
            r["ms"] = int((time.monotonic() - t0) * 1000)
            return r
        if op == "health":
            from . import net, search
            return {"ok": True, "chrome_tls": net.HAS_CHROME, "search": search.status()}
        return {"error": "unknown op " + str(op)[:20]}
    except Exception as e:
        return {"error": "internal " + type(e).__name__, "ms": int((time.monotonic() - t0) * 1000)}
