"""pick - cut a page down to the parts that hold the search terms."""
import re


def pick(text, terms, budget):
    text = text or ""
    if budget <= 0 or len(text) <= budget:
        return text
    paras = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    low = [t.lower() for t in (terms or []) if t]
    if low:
        scored = []
        for i, p in enumerate(paras):
            s = sum(p.lower().count(t) for t in low)
            if s:
                scored.append((s, i))
        scored.sort(key=lambda x: (-x[0], x[1]))
        keep, used = {}, 0
        for _, i in scored:
            p = paras[i]
            if len(p) > budget - used:              # too long: keep a window around the first hit
                room = budget - used
                if room < 120:
                    continue
                pl = p.lower()
                hit = min((pl.find(t) for t in low if t in pl), default=0)
                start = max(0, hit - room // 3)
                p = p[start:start + room]
            keep[i] = p
            used += len(p)
            if used >= budget:
                break
        if keep:
            return "\n".join(keep[i] for i in sorted(keep))
    return text[:budget]
