"""usage: confirmed_kept.py PREV_MERGED RUN_MERGED [--keep FILE] [--ledger DIR] : after S10e in a later batch (appendix E2.8), what the
owner confirmed and what this batch kept came through unchanged.

  confirmed  every entry of PREV_MERGED (a top-level list element of each JSON file, and each attribute of a concept)
             with status "confirmed" or source "owner" is in RUN_MERGED, matched by id (or table / term), with the same
             content. A confirmed concept may gain attributes (a new table adds them) and its unconfirmed attributes
             may change; a list may grow (T5 points a confirmed constraint at a new table's rule, adds a spelling)
             as long as every element it had is still there -- listed under "appended" for the owner to see; any
             other change to its own fields is a finding. Drafting models append to notes of entries already there (the
             collaboration pilot saw it 5 times), which rewrites what the owner said.
  kept       the representation and the report of every table in --keep (redraft_set.py's classify/tables.keep.txt) are unchanged:
             those tables were not drafted again.

With --ledger (RUN/changes) a difference this batch recorded on purpose -- a change numbered after the one PREV_MERGED
contains, whose outcome is exactly what RUN_MERGED says -- is listed under "by_change" with the numbers, not reported.

Prints {"ok", "confirmed": N, "appended": [{"file", "entry", "fields"}], "by_change": [{"file", "entry", "fields",
"changes": [N]}] (with --ledger), "findings": [{"file", "entry", "what": changed | missing | kept_representation_changed
| kept_representation_missing | kept_report_changed | kept_report_missing, "fields"}]}; exit 1 with findings, 2 when a catalog or the ledger does not read.
The fix is S10f's: put the entry back as PREV_MERGED has it, with `catalog changes apply`.
"""
import glob, json, os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import change_ledger as CL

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
        for listed, value in (doc.items() if isinstance(doc, dict) else ()):
            for item in value if isinstance(value, list) else ():
                if not isinstance(item, dict): continue
                key = next((str(item[k]) for k in KEYS if item.get(k)), None)
                if key is None: continue
                if "table" in item and "id" not in item:  # keyed as the ledger addresses it
                    key = CL.address({"kind": "report" if listed == "reports" else "table", "table": item["table"]})
                found[(rel, key)] = item
                for attribute in item.get("attributes") or [] if "id" in item else []:
                    if isinstance(attribute, dict) and attribute.get("id"):
                        found[(rel, attribute["id"])] = attribute
    return found


def confirmed(item): return item.get("status") == "confirmed" or item.get("source") == "owner"
def own(item): return {k: v for k, v in item.items() if k != "attributes"}


def grew(old, new):
    return isinstance(old, list) and isinstance(new, list) and len(new) > len(old) and all(x in new for x in old)


NESTED = {"bindings": "column", "values": "value"}  # lists whose elements are changed one by one
GONE = object()


class Later:
    """What the changes after PREV_MERGED's last one left behind, per object."""

    def __init__(self, records, start):
        self.said = {}  # address -> {"whole": item | GONE | None, "fields": {name: value | GONE}, "changes": {name: seq}}
        for record in records:
            for effect in record["effects"] if record["seq"] > start else ():
                name = str(effect["target"].get("term") or CL.address(effect["target"]))
                if effect["change"] == "updated":
                    said = self.said.setdefault(name, {"whole": None, "fields": {}, "changes": {}})
                    for field, sides in effect["fields"].items():
                        said["fields"][field] = sides.get("after", GONE)
                        said["changes"][field] = record["seq"]
                else:
                    whole = effect["item"] if effect["change"] == "added" else GONE
                    self.said[name] = {"whole": whole, "fields": {}, "changes": {None: record["seq"]}}

    def removed(self, name):
        said = self.said.get(name)
        return [said["changes"][None]] if said and said["whole"] is GONE else None

    def field(self, name, field, value):
        """The change that left ``value`` in ``field``, or None."""
        said = self.said.get(name)
        if said is None or said["whole"] is GONE: return None
        if field in said["fields"]: return said["changes"][field] if said["fields"][field] == value else None
        if said["whole"] is not None and said["whole"].get(field, GONE) == value: return said["changes"][None]
        return None

    def explains(self, holder, field, old, new):
        """The changes that account for one differing field of an entry; None when they do not."""
        direct = self.field(holder, field, new.get(field, GONE))
        if direct: return [direct]
        if field not in NESTED: return None
        key, sides, used = NESTED[field], [], []
        for item in (old, new): sides.append({str(e.get(key)): e for e in item.get(field) or [] if isinstance(e, dict)})
        for part in sorted(set(sides[0]) | set(sides[1])):
            a, b = sides[0].get(part, {}), sides[1].get(part)
            if a == b: continue
            name = f"{holder}.{part}".lower() if field == "bindings" else f"{holder}={part}"
            found = self.removed(name) if b is None else [
                self.field(name, k, b.get(k, GONE)) for k in set(a) | set(b) if a.get(k, GONE) != b.get(k, GONE)]
            if not found or None in found: return None
            used += found
        return used or None


args = sys.argv[1:]
keep, ledger, later = [], None, None
if "--ledger" in args:
    i = args.index("--ledger"); ledger = args[i + 1]; del args[i:i + 2]
    if not os.path.isdir(ledger): die(f"not a directory: {ledger}")
if "--keep" in args:
    i = args.index("--keep"); keep = [l.strip().lower() for l in open(args[i + 1], encoding="utf-8") if l.strip()]; del args[i:i + 2]
prev, now = entries(args[0]), entries(args[1])
by_key = {key: (rel, item) for (rel, key), item in now.items()}
findings, appended, by_change, count = [], [], [], 0
if ledger:
    try: later = Later(CL.records(Path(ledger)), CL.through(Path(args[0])))
    except CL.Broken as error: die(str(error))


def unexplained(rel, name, old, new, fields):
    """``fields`` without those a later recorded change accounts for; those go to by_change."""
    found = {f: used for f in fields if later and (used := later.explains(name, f, old, new))}
    if found:
        by_change.append({"file": rel, "entry": old.get("table", name), "fields": sorted(found),
                          "changes": sorted({seq for used in found.values() for seq in used})})
    return [f for f in fields if f not in found]


def gone_on_purpose(rel, name, old):
    used = later.removed(name) if later else None
    if used: by_change.append({"file": rel, "entry": old.get("table", name), "fields": [], "changes": used})
    return bool(used)


for (rel, key), item in prev.items():
    is_report = key.startswith("report ")
    is_rep = "table" in item and "id" not in item and not is_report
    if is_rep and key not in keep: continue
    if is_rep or (is_report and key[len("report "):] in keep):
        what = "kept_report" if is_report else "kept_representation"
        other = by_key.get(key)
        if other is None:
            if not gone_on_purpose(rel, key, item):
                findings.append({"file": rel, "entry": item["table"], "what": f"{what}_missing"})
        elif other[1] != item:
            fields = sorted(k for k in set(item) | set(other[1]) if item.get(k) != other[1].get(k))
            fields = unexplained(rel, key, item, other[1], fields)
            if fields:
                findings.append({"file": rel, "entry": item["table"], "what": f"{what}_changed",
                                 "fields": fields})
        continue
    if not confirmed(item): continue
    count += 1
    other = by_key.get(key)
    if other is None:
        if not gone_on_purpose(rel, key, item):
            findings.append({"file": rel, "entry": key, "what": "missing"})
    elif own(other[1]) != own(item):
        a, b = own(item), own(other[1])
        fields = unexplained(rel, key, a, b, sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k)))
        bad = [k for k in fields if not grew(a.get(k), b.get(k))]
        if bad:
            findings.append({"file": rel, "entry": key, "what": "changed", "fields": bad})
        elif fields:
            appended.append({"file": rel, "entry": key, "fields": fields})
print(json.dumps({"ok": not findings, "confirmed": count, "appended": appended,
                  **({"by_change": by_change} if later else {}), "findings": findings}, ensure_ascii=False, indent=1))
sys.exit(1 if findings else 0)
