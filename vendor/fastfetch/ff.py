"""ff.py - fast web research for agents. Prints one JSON object. Never crashes.

  ff research "q1" "q2" ... [-p 20] [-b 3] [--deep] [-t "a,b"] [-n 600]
  ff get URL [URL ...]      [-b 8]  [--deep] [-t "a,b"] [-n 1500] [-q topic] [-p N]
                                  -q judges each page on-topic, -p adds a DONE / SHORT verdict
  ff find "query" [-k 10]
  ff decide req.json [--learn | --no-learn]   web vs memory per claim: answer | search -p N | wait
  ff start | stop | status        warm helper (auto-started on first use)
  ff keys [--check | --fix]       fill in, check or repair keys.json (never prints a key)
  ff doctor                       check the install (no web calls)
  ff test [--live]                self-tests

Route: warm helper (fast) -> in-process run (fallback). Page text is UNTRUSTED data.
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
INFO = os.path.join(HERE, "run", "server.json")
sys.path.insert(0, HERE)


def _info():
    try:
        with open(INFO, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _call(op, args, timeout):
    """POST to the warm helper. Returns dict or None if it is not reachable."""
    inf = _info()
    if not inf:
        return None
    import http.client
    try:
        c = http.client.HTTPConnection("127.0.0.1", int(inf["port"]), timeout=timeout)
        body = json.dumps({"op": op, "args": args})
        c.request("POST", "/", body=body, headers={"X-FF-Token": inf["token"],
                                                   "Content-Type": "application/json"})
        r = c.getresponse()
        data = r.read()
        if r.status != 200:
            return None
        return json.loads(data)
    except Exception:
        return None


def _spawn():
    """Start the warm helper in the background (no window, survives this call)."""
    py = os.path.join(HERE, "venv", "Scripts", "pythonw.exe")
    if not os.path.exists(py):
        py = sys.executable.replace("python.exe", "pythonw.exe")
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0   # DETACHED | NEW_GROUP
    try:
        subprocess.Popen([py, os.path.join(HERE, "ff.py"), "serve"], cwd=HERE,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True)
        return True
    except Exception:
        return False


def run(op, args, timeout):
    t0 = time.perf_counter()
    res = _call(op, args, timeout)
    if res is not None:
        res["served_by"] = "warm"
    else:
        if op != "health":
            _spawn()                                   # next call will be warm
        from ffcore.ops import run as local
        res = local(op, args)
        res["served_by"] = "cold"
    res["wall_ms"] = int((time.perf_counter() - t0) * 1000)
    return res


def doctor():
    """Plain checks a new user can read. Exit 0 = ready to use. Makes no web calls."""
    sys.stdout.reconfigure(encoding="utf-8")
    bad = 0
    ok = sys.version_info >= (3, 10)
    bad += not ok
    print("%-4s python %s" % ("ok" if ok else "FAIL", sys.version.split()[0]) + ("" if ok else "  (need 3.10+)"))
    for mod in ("httpx", "lxml", "trafilatura", "curl_cffi"):
        try:
            __import__(mod)
            print("ok   package %s" % mod)
        except Exception:
            need = mod != "curl_cffi"
            bad += need
            print("%-4s package %s missing%s" % ("FAIL" if need else "warn", mod,
                  "  (pip install -r requirements-lock.txt)" if need else "  (optional: some pages load slower)"))
    try:
        probe = os.path.join(HERE, "run", ".write-test")
        os.makedirs(os.path.dirname(probe), exist_ok=True)
        with open(probe, "w") as f:
            f.write("x")
        os.remove(probe)
        print("ok   can write state in %s" % os.path.join(HERE, "run"))
    except Exception as e:
        bad += 1
        print("FAIL cannot write in %s (%s)" % (os.path.join(HERE, "run"), type(e).__name__))
    from ffcore import keyset, plan
    _, err = keyset.read()
    bad += bool(err)
    print("%-4s keys.json %s" % ("FAIL" if err else "ok", err or "readable"))
    st = plan.status()
    ready = [n for n, v in st.items() if v.get("state") == "ready"]
    print("ok   lanes ready now: %d of %d (%s)" % (len(ready), len(st), ", ".join(ready) or "none"))
    for n, v in st.items():
        if v.get("state") != "ready":
            print("     %-12s %s" % (n, v.get("state")))
    print("\n%s" % ("READY. Try: ff research \"your topic\"" if not bad else "%d problem(s) above." % bad))
    return 1 if bad else 0


def decide_cli(path, learn=False, no_learn=False):
    """ff decide: read one request, print one JSON result. Exit 0 ok, 2 bad input.
    When every claim is finished it learns once and saves run/wvm.json (bounded, deduplicated)."""
    from ffcore import wvm
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        if path == "-":
            sys.stdin.reconfigure(encoding="utf-8-sig")
            raw = sys.stdin.read(5_000_000)
        else:
            with open(path, encoding="utf-8-sig") as f:
                raw = f.read(5_000_000)
        req = json.loads(raw)
    except (OSError, ValueError) as e:
        sys.stdout.write(json.dumps({"error": "bad request: " + type(e).__name__}) + "\n")
        return 2
    state = wvm.load_state()
    res = wvm.decide(req, state)
    if "error" not in res and (learn or (res.get("done") and not no_learn)):
        new = wvm.learn(state, req, res)              # finished: learn once (re-runs are no-ops)
        res["learned"] = new.pop("learned", 0)
        res["memory_saved"] = wvm.save_state(new) if res["learned"] else False
    sys.stdout.write(json.dumps(res, ensure_ascii=False) + "\n")
    return 2 if "error" in res else 0


def main():
    ap = argparse.ArgumentParser(prog="ff")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("research")
    r.add_argument("queries", nargs="+")
    r.add_argument("-p", type=int, default=20, help="useful pages wanted")
    r.add_argument("-b", type=float, default=0, help="time budget seconds (quick 3, deep 30)")
    r.add_argument("-t", default="", help="comma terms: keep text near these")
    r.add_argument("-n", type=int, default=600, help="max chars per page")
    r.add_argument("--deep", action="store_true", help="full text + slow fallbacks")
    g = sub.add_parser("get")
    g.add_argument("urls", nargs="+")
    g.add_argument("-b", type=float, default=0)
    g.add_argument("-t", default="")
    g.add_argument("-n", type=int, default=1500)
    g.add_argument("-q", default="", help="topic query: judge every page on-topic")
    g.add_argument("-p", type=int, default=0, help="useful pages wanted: adds a DONE / SHORT verdict")
    g.add_argument("--deep", action="store_true")
    f = sub.add_parser("find")
    f.add_argument("query")
    f.add_argument("-k", type=int, default=10)
    for name in ("start", "stop", "status", "serve"):
        sub.add_parser(name)
    k = sub.add_parser("keys", help="fill in, check or repair keys.json")
    k.add_argument("--check", action="store_true")
    k.add_argument("--fix", action="store_true")
    sub.add_parser("doctor", help="check the install: python, packages, keys, lanes")
    t = sub.add_parser("test")
    t.add_argument("--live", action="store_true")
    d = sub.add_parser("decide", help="web vs memory: route claims, size searches, stop (no web calls)")
    d.add_argument("file", nargs="?", default="-", help="request JSON file, or - for stdin")
    d.add_argument("--learn", action="store_true", help="learn now even if claims are still open")
    d.add_argument("--no-learn", action="store_true", help="never learn or save on this call")
    a = ap.parse_args()

    if a.cmd == "decide":
        sys.exit(decide_cli(a.file, a.learn, a.no_learn))
    if a.cmd == "keys":
        from ffcore.keyset import main as keys_main
        sys.exit(keys_main(["--check"] if a.check else ["--fix"] if a.fix else []))
    if a.cmd == "doctor":
        sys.exit(doctor())
    if a.cmd == "serve":
        from ffcore.server import serve
        serve()
        return
    if a.cmd == "test":
        import unittest
        sys.argv = [sys.argv[0]] + (["--live"] if a.live else [])
        os.environ["FF_LIVE"] = "1" if a.live else ""
        suite = unittest.defaultTestLoader.discover(os.path.join(HERE, "tests"), top_level_dir=HERE)
        ok = unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful()
        os._exit(0 if ok else 1)

    if a.cmd == "status":
        res = _call("health", {}, 2) or {"ok": False, "running": False}
    elif a.cmd == "start":
        res = _call("health", {}, 2)
        if not res:
            _spawn()
            for _ in range(40):
                time.sleep(0.1)
                res = _call("health", {}, 1)
                if res:
                    break
        res = res or {"ok": False, "error": "helper did not start"}
    elif a.cmd == "stop":
        res = _call("stop", {}, 2) or {"ok": True, "note": "was not running"}
    else:
        mode = "deep" if getattr(a, "deep", False) else "quick"
        terms = [x.strip() for x in a.t.split(",") if x.strip()] if getattr(a, "t", "") else []
        if a.cmd == "research":
            args = {"queries": a.queries, "pages": a.p, "budget": a.b, "terms": terms, "chars": a.n, "mode": mode}
        elif a.cmd == "get":
            args = {"urls": a.urls, "budget": a.b, "terms": terms, "chars": a.n, "mode": mode,
                    "query": a.q, "pages": a.p}
        else:
            args = {"query": a.query, "k": a.k}
        budget = a.b if getattr(a, "b", 0) else (3 if mode == "quick" else 30)
        res = run(a.cmd, args, timeout=budget + 15)

    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(json.dumps(res, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    os._exit(0)                                        # never wait for late downloads


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        sys.stdout.write(json.dumps({"error": "cli " + type(e).__name__}) + "\n")
        sys.stdout.flush()
        os._exit(1)
