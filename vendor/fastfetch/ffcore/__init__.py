"""ffcore - atomic web research tools. Each module does one job.

guard    -> is a URL safe and not junk
net      -> download one URL (chrome-like TLS, browser UA, bot UA)
extract  -> HTML to plain text (fast lxml / full trafilatura)
pick     -> keep only text near the search terms
cache    -> 1-hour disk cache
search   -> one web search: cache -> plan -> engines -> rank
plan     -> caps, pace, rest per service; books services; saves to run/lanes.json
engines  -> every search service + the table that orders them
rank     -> on-topic check, clean, merge answers from many services
govern   -> the math: how many pages to open, learned wait times, site spread,
            page relevance, the DONE / SHORT verdict and report line
wvm      -> web vs memory: per claim, which source, how hard to search, when to stop
adapters -> site APIs for sites that block scraping (Reddit)
route    -> fallback chain for one page
pipeline -> search + fetch in parallel with a time budget, sizing and automatic fill
ops      -> one entry point used by the server and the CLI
server   -> warm local helper (127.0.0.1 + token)
"""
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(BASE, "cache")
RUN_DIR = os.path.join(BASE, "run")
