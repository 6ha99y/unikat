"""Unikat answer-list maintenance, usable locally and inside the Composio workbench.
gh_read(px, path)            -> (text, sha)  px = proxy_execute; falls back to the blob API for files over 1 MB
gh_write(px, path, text, sha, msg) -> new blob sha  (PUT via the contents API, branch main)
apply_pins(s, pins)  -> s   pins = {"YYYY-MM-DD": [question sk text, ...]}  (adds days not yet pinned)
apply_spec(s, spec)  -> (s, problems)   spec = {"<category sk>": {"add": [[pos, item]], "mod": [[old, new]]}, "ENN": {...}}
category_items(s, cat) -> (main_items, add_items)   everything the game accepts for a category
A category's answers live in two places: its a:"..." string in const P=[...], and an extra
string in const ADD=/*ADD*/{...} that the game appends at load. apply_spec checks clashes
against both, and "mod" edits an item wherever it lives. New items always go into the main list.
"""
import base64, json, re, unicodedata as u

REPO = "/repos/6ha99y/unikat"


def _data(r):
    return r.get("data", r) if isinstance(r, dict) else r


def gh_read(px, path, ref="main"):
    r, e = px("GET", f"{REPO}/contents/{path}", "github", query_params={"ref": ref})
    if e:
        raise RuntimeError(f"read {path}: {e}")
    d = _data(r)
    c = d.get("content") or ""
    if not c:  # files over 1 MB come back empty from the contents API
        r, e = px("GET", f"{REPO}/git/blobs/{d['sha']}", "github")
        if e:
            raise RuntimeError(f"blob {path}: {e}")
        c = _data(r)["content"]
    return base64.b64decode(c).decode("utf-8"), d["sha"]


def gh_write(px, path, text, sha, msg, branch="main"):
    body = {"message": msg, "content": base64.b64encode(text.encode("utf-8")).decode(), "sha": sha, "branch": branch}
    r, e = px("PUT", f"{REPO}/contents/{path}", "github", body=body)
    if e:
        raise RuntimeError(f"write {path}: {e}")
    new = _data(r)["content"]["sha"]
    back, _ = gh_read(px, path, ref=branch)
    assert back == text, f"verify failed for {path}"
    return new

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


ADD_MARK = "const ADD=/*ADD*/"


def _add_block(s):
    i = s.index(ADD_MARK) + len(ADD_MARK)
    d, _ = json.JSONDecoder().raw_decode(s[i:])
    return d


def _add_entry(cat, val):
    return json.dumps(cat, ensure_ascii=False) + ": " + json.dumps(val, ensure_ascii=False)


def _main_list(s, cat):
    pe = s.index("const ENN=")
    pi = s.rindex("const P=[", 0, pe)
    hits = list(re.finditer(r'\{(?:sk:|"sk": )"' + re.escape(cat) + r'"', s[pi:pe]))
    if len(hits) != 1:
        return None, f"category not found exactly once: {cat} ({len(hits)})"
    st = pi + hits[0].start()
    am0 = re.compile(r'(?:\ba:|"a": )"([^"]*)"').search(s, st)
    nxt = re.compile(r'\n\{(?:sk:|"sk": )"').search(s, st + 5)
    if not am0 or (nxt and nxt.start() < am0.start()):
        return None, f"answer list not found for: {cat}"
    return (st, am0), None


def category_items(s, cat):
    m, err = _main_list(s, cat)
    if err:
        raise KeyError(err)
    extra = _add_block(s).get(cat, "")
    return m[1].group(1).split(";"), [x for x in extra.split(";") if x]


def apply_spec(s, spec):
    problems = []
    for cat, ops in spec.items():
        if cat == "ENN":
            continue
        m, err = _main_list(s, cat)
        if err:
            problems.append(err)
            continue
        st, am0 = m
        line = s[st:am0.end()]
        a0 = am0.group(1)
        items = a0.split(";")
        addd = _add_block(s)
        x0 = addd.get(cat, "")
        xitems = [x for x in x0.split(";") if x]
        for old, new in ops.get("mod", []):
            check_item(new)
            if items.count(old) == 1:
                items[items.index(old)] = new
            elif xitems.count(old) == 1:
                xitems[xitems.index(old)] = new
            else:
                problems.append(f"mod target not found: {cat}: {old}")
                continue
            # a modified item must not take another item's name or alias
            k = keys(new)
            for it in items + xitems:
                if it is not new and it != new and keys(it) & k:
                    problems.append(f"mod clash in {cat}: {new} <-> {it} ({sorted(keys(it) & k)})")
        ex = {}
        for it in items + xitems:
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
        x1 = ";".join(xitems)
        if x1 != x0:
            old_e = _add_entry(cat, x0)
            assert s.count(old_e) == 1, f"ADD entry not unique: {cat}"
            s = s.replace(old_e, _add_entry(cat, x1))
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
