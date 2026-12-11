"""Unikat answer-list maintenance, usable locally and inside the Composio workbench.
apply_pins(s, pins)  -> s   pins = {"YYYY-MM-DD": [question sk text, ...]}  (adds days not yet pinned)
apply_spec(s, spec)  -> (s, problems)   spec = {"<category sk>": {"add": [[pos, item]], "mod": [[old, new]]}, "ENN": {...}}
"""
import json, re, unicodedata as u

DAILY_OLD = 'const DAILY=DAY<"2026-12-09"?pick(rng(hash("unikat10"+DAY)),DAY<"2026-12-05",true):pick2(rng(hash("unikat10"+DAY)),{th:THD,xm:XMAS,boss:BOSSDAY});'
DAILY_NEW = ('/* pinned daily sets (question text per day), so later answer-list changes never reshuffle a day */\n'
             'const DFX={};\n'
             'const DAILY=(()=>{const f=DFX[DAY];if(f){const qt=q=>(q.txt&&q.txt.sk)||q.sk;const ix=f.map(t=>Q.findIndex(q=>qt(q)===t));if(ix.every(i=>i>=0))return ix}\n'
             '  return DAY<"2026-12-09"?pick(rng(hash("unikat10"+DAY)),DAY<"2026-12-05",true):pick2(rng(hash("unikat10"+DAY)),{th:THD,xm:XMAS,boss:BOSSDAY})})();')


def apply_pins(s, pins):
    if "const DFX=" not in s:
        assert s.count(DAILY_OLD) == 1
        s = s.replace(DAILY_OLD, DAILY_NEW)
    i = s.index("const DFX=") + len("const DFX=")
    d, end = json.JSONDecoder().raw_decode(s[i:])
    old = "const DFX=" + s[i:i + end] + ";"
    for k, v in pins.items():
        d.setdefault(k, v)
    new = "const DFX=" + json.dumps(dict(sorted(d.items())), ensure_ascii=False, separators=(",", ":")) + ";"
    assert s.count(old) == 1
    return s.replace(old, new)


def norm(x):
    x = str(x).lower().replace("ł", "l")
    x = u.normalize("NFD", x)
    x = "".join(c for c in x if not u.combining(c))
    return re.sub(r"[^a-z0-9]", "", x)


def keys(e):
    body = e.partition("~")[0]
    n, _, al = body.partition("|")
    ks = [x.strip() for x in n.split("/") if x.strip()] + [a for a in al.split(",") if a.strip()]
    return {norm(k) for k in ks} - {""}


def check_item(e):
    assert '"' not in e and "\\" not in e and ";" not in e, e
    assert e.count("~") == 1 and e.count("|") <= 1, e
    tg = e.split("~")[1]
    assert tg and set(tg) <= set("schpx"), e


def apply_spec(s, spec):
    problems = []
    pi = s.index("const P=[")
    pe = s.index("const ENN=")
    for cat, ops in spec.items():
        if cat == "ENN":
            continue
        hits = list(re.finditer(r'\{(?:sk:|"sk": )"' + re.escape(cat) + r'"', s[pi:pe]))
        if len(hits) != 1:
            problems.append(f"category not found exactly once: {cat} ({len(hits)})")
            continue
        st = pi + hits[0].start()
        am0 = re.compile(r'(?:\ba:|"a": )"([^"]*)"').search(s, st)
        nxt = re.compile(r'\n\{(?:sk:|"sk": )"').search(s, st + 5)
        if not am0 or (nxt and nxt.start() < am0.start()):
            problems.append(f"answer list not found for: {cat}")
            continue
        line = s[st:am0.end()]
        a0 = am0.group(1)
        a = a0
        for old, new in ops.get("mod", []):
            check_item(new)
            items = a.split(";")
            if items.count(old) != 1:
                problems.append(f"mod target not found: {cat}: {old}")
                continue
            items[items.index(old)] = new
            a = ";".join(items)
        items = a.split(";")
        ex = {}
        for it in items:
            for k in keys(it):
                ex.setdefault(k, it.split("|")[0].split("~")[0])
        for pos, e in sorted(ops.get("add", []), key=lambda x: -x[0]):
            check_item(e)
            k = keys(e)
            clash = {kk: ex[kk] for kk in k if kk in ex}
            if clash:
                problems.append(f"clash in {cat}: {e} -> {clash}")
                continue
            items.insert(min(pos, len(items)), e)
            for kk in k:
                ex[kk] = e.split("|")[0]
        a = ";".join(items)
        if a != a0:
            new_line = line[: len(line) - len(a0) - 1] + a + '"'
            assert line.endswith(a0 + '"') and s.count(line) == 1
            s = s.replace(line, new_line)
    enn = spec.get("ENN") or {}
    if enn:
        i = s.index("const ENN=") + len("const ENN=")
        d, end = json.JSONDecoder().raw_decode(s[i:])
        new = {k: v for k, v in enn.items() if k not in d}
        for k in set(enn) & set(d):
            problems.append(f"ENN already has: {k}")
        if new:
            j = i + end - 1
            assert s[j] == "}"
            ins = ", " + ", ".join(json.dumps(k, ensure_ascii=False) + ": " + json.dumps(v, ensure_ascii=False) for k, v in new.items())
            s = s[:j] + ins + s[j:]
    return s, problems
