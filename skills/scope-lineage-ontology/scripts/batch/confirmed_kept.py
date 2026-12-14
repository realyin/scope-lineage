"""usage: confirmed_kept.py PREV_MERGED RUN_MERGED [--keep FILE] : after S10e in a later batch (appendix E2.8), what the
owner confirmed and what this batch kept came through unchanged.

  confirmed  every entry of PREV_MERGED (a top-level list element of each JSON file, and each attribute of a concept)
             with status "confirmed" or source "owner" is in RUN_MERGED, matched by id (or table / term), with the same
             content. A confirmed concept may gain attributes (a new table adds them) and its unconfirmed attributes
             may change; a list may grow (T5 points a confirmed constraint at a new table's rule, adds a spelling)
             as long as every element it had is still there -- listed under "appended" for the owner to see; any
             other change to its own fields is a finding. Drafting models append to notes of entries already there (the
             collaboration pilot saw it 5 times), which rewrites what the owner said.
  kept       the representation of every table in --keep (redraft_set.py's classify/tables.keep.txt) is unchanged:
             those tables were not drafted again.

Prints {"ok", "confirmed": N, "appended": [{"file", "entry", "fields"}], "findings": [{"file", "entry", "what": changed | missing | kept_representation_changed
| kept_representation_missing, "fields"}]}; exit 1 with findings, 2 when a catalog does not read.
The fix is S10f's: put the entry back as PREV_MERGED has it, and write the line in catalog_changes.md.
"""
import glob, json, os, sys

KEYS = ("id", "table", "term")


def die(msg):
    print(json.dumps({"ok": False, "stop": msg}, ensure_ascii=False)); sys.exit(2)


def entries(root):
    """{(file, key): entry} for each top-level list element, and attributes under ("concepts/..", attr id)."""
    found = {}
    if not os.path.isdir(root): die(f"not a directory: {root}")
    for path in sorted(glob.glob(f"{root}/**/*.json", recursive=True)):
        rel = os.path.relpath(path, root)
        if rel == "catalog.json": continue
        try: doc = json.load(open(path, encoding="utf-8"))
        except ValueError: die(f"{rel} is not JSON")
        for value in (doc.values() if isinstance(doc, dict) else ()):
            for item in value if isinstance(value, list) else ():
                if not isinstance(item, dict): continue
                key = next((str(item[k]) for k in KEYS if item.get(k)), None)
                if key is None: continue
                found[(rel, key.lower() if "table" in item and "id" not in item else key)] = item
                for attribute in item.get("attributes") or [] if "id" in item else []:
                    if isinstance(attribute, dict) and attribute.get("id"):
                        found[(rel, attribute["id"])] = attribute
    return found


def confirmed(item): return item.get("status") == "confirmed" or item.get("source") == "owner"
def own(item): return {k: v for k, v in item.items() if k != "attributes"}


def grew(old, new):
    return isinstance(old, list) and isinstance(new, list) and len(new) > len(old) and all(x in new for x in old)


args = sys.argv[1:]
keep = []
if "--keep" in args:
    i = args.index("--keep"); keep = [l.strip().lower() for l in open(args[i + 1], encoding="utf-8") if l.strip()]; del args[i:i + 2]
prev, now = entries(args[0]), entries(args[1])
by_key = {key: (rel, item) for (rel, key), item in now.items()}
findings, appended, count = [], [], 0
for (rel, key), item in prev.items():
    is_rep = "table" in item and "id" not in item
    if is_rep:
        if key not in keep: continue
        other = by_key.get(key)
        if other is None:
            findings.append({"file": rel, "entry": item["table"], "what": "kept_representation_missing"})
        elif other[1] != item:
            findings.append({"file": rel, "entry": item["table"], "what": "kept_representation_changed",
                             "fields": sorted(k for k in set(item) | set(other[1]) if item.get(k) != other[1].get(k))})
        continue
    if not confirmed(item): continue
    count += 1
    other = by_key.get(key)
    if other is None:
        findings.append({"file": rel, "entry": key, "what": "missing"})
    elif own(other[1]) != own(item):
        a, b = own(item), own(other[1])
        fields = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
        bad = [k for k in fields if not grew(a.get(k), b.get(k))]
        if bad:
            findings.append({"file": rel, "entry": key, "what": "changed", "fields": bad})
        else:
            appended.append({"file": rel, "entry": key, "fields": fields})
print(json.dumps({"ok": not findings, "confirmed": count, "appended": appended,
                  "findings": findings}, ensure_ascii=False, indent=1))
sys.exit(1 if findings else 0)
