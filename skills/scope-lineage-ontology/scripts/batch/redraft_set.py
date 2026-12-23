"""usage: redraft_set.py RUN PREV : in a later batch (appendix E2.8), the tables S10 drafts again.

PREV is the previous run (the one carry_over.py carried from); its merged/ is where this batch's catalog starts
(S10a). What the owner confirmed there stays; S10 drafts again only the tables whose meaning may have moved:
  new                a table in tables.txt with no document carried from the previous run (carried_from.json);
  changed            a carried document whose body (doc_runs.body: without packet_digest and the registrations
                     restamp.py copies) differs from the body it was carried with -- rewritten or fixed here;
  no_representation  the starting catalog has no representation of it and does not register it as a report.
Every other table keeps the representation (and the report) the starting catalog holds. retired: a table in PREV/tables.txt that is
not in this tables.txt; its representation and report are stripped too. outside: a table the catalog maps that neither batch
lists (another domain's, an earlier owner's); it is kept as it is.

Writes, under RUN/classify/:
  tables.redraft.txt  S10b's and S10c's table list;
  tables.strip.txt    S10a: the representations and reports to take out of the starting catalog (empty: S10a goes A);
  tables.keep.txt     confirmed_kept.py: representations that must come through unchanged (keep + outside);
  skips.carried.txt   the skip lines of PREV/catalog_changes.md, except those naming a table drafted again or
                      retired, or a concept or attribute such a table was bound to: S10g checks the whole catalog,
                      and what the previous batch settled stays settled unless this batch drafts it again.
and copies PREV/changes (the record of what was changed in PREV/merged, when there is one) to RUN/changes, so that
S10f can replay it onto this batch's merge.
Prints {"ok", "redraft": {table: reason}, "keep", "retired", "outside"} and, with a ledger, "changes": records carried.
Stops (exit 2, {"stop", ...}): not_a_later_batch (no carried_from.json: S10a A or B as usual), previous_run (PREV
has no tables.txt), no_document (a table in tables.txt has no document: S9 is not done), start_catalog (PREV/merged
has no JSON mapping/ files or a YAML one: S10a C takes an all-JSON catalog), ledger (PREV/changes cannot be
carried as it is; the hint says why: unfinished, unreadable, not all of it in PREV/merged, or RUN/changes holds another).
"""
import glob, json, os, shutil, sys
from pathlib import Path
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
import change_ledger as CL
import doc_runs as DR


def stop(reason, **more):
    print(json.dumps({"ok": False, "stop": reason, **more}, ensure_ascii=False, indent=1)); sys.exit(2)


run, prev = sys.argv[1:3]
start = f"{prev}/merged"
carried = DR.carried(run)
if carried is None:
    stop("not_a_later_batch", hint="no carried_from.json: this run carried nothing, so S10a goes A or B as usual")
def lines(path): return [l.strip() for l in open(path, encoding="utf-8") if l.strip()]


if not os.path.isfile(f"{prev}/tables.txt"):
    stop("previous_run", hint=f"{prev} has no tables.txt: give the run carry_over.py carried from")
tables, before = lines(f"{run}/tables.txt"), {t.lower() for t in lines(f"{prev}/tables.txt")}
missing = [t for t in tables if not os.path.exists(f"{run}/docs/{t}.json")]
if missing:
    stop("no_document", tables=missing, hint="every table in tables.txt needs its document before S10 (S9)")
files = sorted(glob.glob(f"{start}/mapping/*.json"))
if not files or glob.glob(f"{start}/**/*.y*ml", recursive=True):
    stop("start_catalog", hint="the starting catalog must be all JSON with mapping/*.json (the previous run's merged/)")
try:
    ledger, contained = CL.files(Path(prev, "changes")), CL.through(Path(start))
    held = CL.files(Path(run, "changes"))
except CL.Broken as error:
    stop("ledger", hint=str(error))
if os.path.exists(f"{prev}/changes/{CL.TXN}"):
    stop("ledger", hint=f"a change of {prev} was interrupted: run `catalog changes log {prev}`, which finishes it")
if contained != len(ledger):
    stop("ledger", hint=f"{start} contains {contained} of {len(ledger)} recorded change(s): "
                        "finish S10f there (catalog changes replay), or bring its changes/ back")
if held and [(p.name, p.read_bytes()) for p in held[:len(ledger)]] != [(p.name, p.read_bytes()) for p in ledger]:
    stop("ledger", hint=f"{run}/changes does not begin with the records of {prev}/changes")
mapped, refs = {}, {}
for f in files + sorted(glob.glob(f"{start}/reports/*.json")):
    document = json.load(open(f, encoding="utf-8"))
    for rep in [*(document.get("representations") or []), *(document.get("reports") or [])]:
        key = str(rep.get("table")).lower()
        mapped.setdefault(key, str(rep.get("table")))
        refs.setdefault(key, set()).update([rep.get("concept")] + [b.get("ref") for b in rep.get("bindings") or []])
redraft, keep = {}, []
for t in tables:
    base = carried["docs"].get(t)
    if base is None:
        redraft[t] = "new"
    elif DR.body(json.load(open(f"{run}/docs/{t}.json", encoding="utf-8"))) != base:
        redraft[t] = "changed"
    elif t.lower() not in mapped:
        redraft[t] = "no_representation"
    else:
        keep.append(t)
listed = {t.lower() for t in tables}
retired = sorted(name for key, name in mapped.items() if key not in listed and key in before)
outside = sorted(name for key, name in mapped.items() if key not in listed and key not in before)
strip = [t for t in redraft if t.lower() in mapped] + retired
gone = {t.lower() for t in list(redraft) + retired}
touched = set().union(*(refs.get(t, set()) for t in gone))  # concepts and attributes those tables were bound to
skips = []
if os.path.isfile(f"{prev}/catalog_changes.md"):
    for line in open(f"{prev}/catalog_changes.md", encoding="utf-8"):
        head = line.split(" ", 1)[0].lower()
        if " skip:" in line and line.split(" ", 1)[0] not in touched and not any(
                head.startswith(t) and head[len(t):len(t) + 1] in ("#", ".", "") for t in gone):
            skips.append(line.rstrip("\n"))
if ledger and not held:
    os.makedirs(f"{run}/changes", exist_ok=True)
    for record in ledger: shutil.copy2(record, f"{run}/changes/{record.name}")
os.makedirs(f"{run}/classify", exist_ok=True)
for name, rows in (("tables.redraft.txt", list(redraft)), ("tables.strip.txt", strip), ("tables.keep.txt", keep + outside),
                   ("skips.carried.txt", skips)):
    with open(f"{run}/classify/{name}", "w", encoding="utf-8") as f:
        f.write("".join(t + "\n" for t in rows))
print(json.dumps({"ok": True, "redraft": redraft, "keep": keep, "retired": retired,
                  "outside": outside, **({"changes": len(ledger)} if ledger else {})}, ensure_ascii=False, indent=1))
