#!/bin/bash
# usage: build_run.sh RUN_DIR TABLES task-files...
#   Builds a run in the batch layout: tasks/ (a copy of the task files), artifacts/ (parse), corpus/ (tables, glossary),
#   packets/ (semantic packet for TABLES), inputs/ (a copy of every run-level input), inputs.json (what was used, with
#   the digests a run is known by) and inputs/history.json (every task's versions, from the first batch on).
#   RUN_DIR is built beside itself in a temporary directory and put in place only when the build succeeded.
#   TABLES: a file with one table per line (tables.txt), or the tables separated by spaces.
# env: SCHEMA (required) PATCH DDL OVERRIDES DOMAIN_PROFILE PARSE_EXTRA PACKET_FAIL_OK REHASH;
#      HISTORY=FILE (merge.py's --history-out) or FIRST_BATCH=1 -- one is required;
#      NO_TEMPLATES=1 / ACCEPT_INSTANCE="id ..." (first batch only); TOOL as in env.sh (a checkout: uv run --project).
# The run keeps a copy of every run-level input under inputs/ and records it in inputs.json, so a file edited in
# place between two batches still compares different.
# History: decided by runprep.py before the parse; see its docstring.
# NO_TEMPLATES=1 records that this platform's exports carry no template SQL; merge and classify read it from inputs.json.
# The run's bookkeeping (env.sh, ledger.md, TOOL_VERSION, tables.txt, candidates.tsv, source_candidates.tsv, profile/)
# is kept across a rebuild; documents, reviews and records are not (see below).
X=$(cd "$(dirname "$0")" && pwd); . "$X/tool.sh"
[ $# -ge 3 ] || { echo "usage: build_run.sh RUN_DIR TABLES task-files..." >&2; exit 2; }
case "$1" in /*) FINAL=$1;; *) FINAL=$PWD/$1;; esac; FINAL=${FINAL%/}; shift
ROOT=$(dirname "$FINAL"); N=$(basename "$FINAL")
if [ -f "$1" ]; then T=$(grep -v '^[[:space:]]*$' "$1" | tr '\n' ' '); else T="$1"; fi; shift
[ -n "${T// /}" ] || { echo "build_run.sh: no table given" >&2; exit 2; }
[ -n "$SCHEMA" ] || { echo "build_run.sh: SCHEMA is required (the table metadata the run is parsed with)" >&2; exit 2; }
# review-v12 I2: build in a temporary directory beside the target and replace the target only when the run is built,
# so a refused or failed run leaves the previous run (and its history) as it was, and a rebuild from the run's own
# tasks/ reads them before anything is removed
mkdir -p "$ROOT"
# draft 25 (review-v24 minor 1): a rebuild replaces the whole directory, documents included. Their place is the new
# run (carry_over.py before the rebuild); replacing a run that holds documents asks to be confirmed
held=""; for d in docs reviews confirmations; do [ -n "$(ls -A "$FINAL/$d" 2>/dev/null)" ] && held="$held $d/"; done; [ -s "$FINAL/doc_runs.json" ] && held="$held doc_runs.json"
if [ -n "$held" ] && [ -z "$REBUILD_DROPS_DOCS" ]; then        # draft 26 (review-v25 minor 1, I2): all four; draft 27 (review-v26 I1): move aside, never a hand copy, and a message that never ends in losing the only copy
  echo "build_run.sh: $FINAL holds$held, which the rebuild removes. If no later run holds them (carry_over.py copied them there), move this run aside first (mv to another name in the same directory: a run is found by its identity, not its name) and carry its documents from there with carry_over.py, so they are classified from the run they were written in. A first-batch run built before the digest scheme is adopted (doc_runs.py adopt), not rebuilt. To drop them, set REBUILD_DROPS_DOCS=1" >&2; exit 2; fi
# draft 15 (review-v14 minor 4, Rd): kill -9 runs no trap. A killed swap leaves the previous run as .old.NAME.PID and
# no target: say where it is and refuse until it is moved back. Leftover .build.NAME.* (a killed build) are named.
# review-v15 minor 3: only NAME's own leftovers (.old.NAME.<digits>, .build.NAME.<6 chars>), so a run "x.y" is not taken
# for "x"; with the target missing a leftover always stops the build, live PID or not (a reused PID proves nothing)
for o in "$ROOT"/.old.$N.*; do [ -e "$o" ] || continue; pid=${o#"$ROOT/.old.$N."}; case $pid in ''|*[!0-9]*) continue;; esac
  live=""; ps -p "$pid" -o command= 2>/dev/null | grep -q 'run\.sh' && live=" (pid $pid is a running build_run.sh: wait for it)"
  if [ ! -e "$FINAL" ]; then echo "build_run.sh: $o is the previous run of $N, left by a build_run.sh stopped while replacing it$live; move it back to $FINAL before building" >&2; exit 2; fi
  echo "build_run.sh: note: $o was left by a build_run.sh stopped while replacing $N$live; $FINAL exists, so it is an older copy: remove it once checked" >&2; done
for o in "$ROOT"/.build.$N.*; do [ -e "$o" ] || continue; r=${o#"$ROOT/.build.$N."}; [ ${#r} = 6 ] && case $r in *.*) false;; esac && \
  echo "build_run.sh: note: $o is a temporary directory left by a killed build (or one still running): remove it once checked" >&2; done
D=$(mktemp -d "$ROOT/.build.$N.XXXXXX") || exit 2
fail(){ echo "build_run.sh: $1: the previous run, if any, is left as it was" >&2; rm -rf "$D"; exit 2; }
# review-v13 I1 (R8): a killed or failed build leaves no temporary directory. review-v14 I2: the old run is moved aside
# (not removed) before the new one takes its place; if anything stops the swap, the old run is moved back.
OLD=""
cleanup(){ rm -rf "$D"; if [ -n "$OLD" ] && [ -e "$OLD" ]; then if [ -e "$FINAL" ]; then rm -rf "$OLD"; else mv "$OLD" "$FINAL"; fi; fi; }
trap cleanup EXIT
mkdir -p "$D/tasks" "$D/inputs"; cp -R "$@" "$D/tasks/" || fail "copying the tasks failed"
"${PY[@]}" "$X/runprep.py" "$D" "$@" || fail "refused before the parse"                       # history, form, task format: before anything is parsed
snap(){ [ -n "$2" ] || return 0; local n=$1; [ -f "$2" ] && case "$2" in *.*) n="$1.${2##*.}";; esac; cp -R "$2" "$D/inputs/$n" || return 1; echo "inputs/$n"; }
# review-v13 I1 (R1): an input that cannot be copied stops the build; the target is not replaced
SC=$(snap schema "$SCHEMA") || fail "SCHEMA cannot be copied"
PA=$(snap patch "$PATCH") || fail "PATCH cannot be copied"; DL=$(snap ddl "$DDL") || fail "DDL cannot be copied"
OV=$(snap overrides "$OVERRIDES") || fail "OVERRIDES cannot be copied"; DP=$(snap domain_profile "$DOMAIN_PROFILE") || fail "DOMAIN_PROFILE cannot be copied"; # history: written by runprep.py above
export SCOPE_LINEAGE_DOMAIN_PROFILE=$DP
cd "$D" || fail "cd"
"${SL[@]}" parse --input-dir tasks --schema $SC ${DL:+--target-ddl-metadata $DL} --out artifacts $PARSE_EXTRA > parse.log 2>&1; PE=$?; echo "$N parse exit=$PE $(grep -o '(tasks=.*' parse.log | tail -1 | cut -c1-100)"
# review-v13 I1 (R1b): exit 1 = some tasks failed, results written (classify stops "parse" on it, as before);
# anything else, or no summary line, = the parse did not run: the target is not replaced
if [ $PE -gt 1 ] || ! grep -q 'tasks=[0-9]' parse.log; then tail -3 parse.log >&2; fail "the parse exited $PE without a summary"; fi
# packet failures: recorded in inputs.json (packet_exit) and stopped on by classify. Draft 15 (review-v14 minor 4, Rf):
# a failed packet does not replace an existing run (a first build with one is still built, as before)
"${SL[@]}" tables --lineage artifacts --schema $SC --out corpus > /dev/null 2>&1
"${SL[@]}" glossary --lineage artifacts ${OV:+--overrides $OV} --out corpus > /dev/null 2>&1
"${SL[@]}" semantic packet --lineage artifacts --tasks tasks --schema $SC --tables corpus/tables.json --glossary corpus/glossary.json ${PA:+--metadata-patch $PA} --out packets --only $T > packet.log 2>&1; PX=$?; echo "  packet exit=$PX"
if [ $PX != 0 ] && [ -z "$PACKET_FAIL_OK" ] && [ -e "$FINAL" ]; then tail -2 packet.log >&2; fail "the packet step exited $PX; set PACKET_FAIL_OK=1 to replace $N anyway"; fi
PARSE_EXIT=$PE PACKET_EXIT=$PX "${PY[@]}" - "$PARSE_EXTRA" "$("${SL[@]}" --version 2>&1 | tail -1)" "${SCOPE_LINEAGE_CATALOG_PREFIXES:-}" "$X" "${NO_TEMPLATES:-}" <<'PY' || fail "writing inputs.json failed"
import glob, hashlib, json, os, sys
extra, version, prefixes, lib, no_templates = sys.argv[1:6]
sys.path.insert(0, lib); import version_lib as V; version = V.tool_version()      # same string runprep and merge compare (review-v14 I3)
def digest(p):
    if not os.path.exists(p): return None
    h = hashlib.sha256()
    for root, dirs, files in sorted(os.walk(p)) if os.path.isdir(p) else [(os.path.dirname(p), [], [os.path.basename(p)])]:
        dirs[:] = sorted(x for x in dirs if not x.startswith("."))
        for f in sorted(x for x in files if not x.startswith(".")):   # dot files (.DS_Store) are no input (review-v12 minor 2)
            h.update(os.path.relpath(os.path.join(root, f), p if os.path.isdir(p) else os.path.dirname(p)).encode())
            h.update(open(os.path.join(root, f), "rb").read())
    return h.hexdigest()
DIGEST_SCHEME = 3      # relative paths in, dot files out; tasks/ artifacts/ packets/ corpus/ (review-v13 minor 6)
def found(k):
    m = [p for p in glob.glob(f"inputs/{k}") + glob.glob(f"inputs/{k}.*")]
    return m[0] if m else None
H = json.load(open("inputs/history.json")); batch = H.get("batch")
inputs = {k: found(k) for k in ("schema", "patch", "ddl", "overrides", "domain_profile")}
json.dump({**inputs, "sha256": {k: digest(v) for k, v in inputs.items() if v}, "parse_args": extra.split(),
           "tool_version": version, "catalog_prefixes": prefixes or None, "packet_exit": int(os.environ.get("PACKET_EXIT", "0")), "parse_exit": int(os.environ.get("PARSE_EXIT", "0")),
           "no_templates": bool(H.get("no_templates")), "batch": batch,
           "digest_scheme": DIGEST_SCHEME, "tasks_sha256": digest("tasks"), "artifacts_sha256": digest("artifacts"),
           "packets_sha256": digest("packets"), "corpus_sha256": digest("corpus")}, open("inputs.json", "w"), indent=1)
PY
mkdir -p docs reviews reviews_prev prev/docs blocked/docs   # the handbook layout (S0)
for k in env.sh ledger.md TOOL_VERSION tables.txt candidates.tsv source_candidates.tsv profile; do
  [ -e "$FINAL/$k" ] && [ ! -e "$D/$k" ] && { cp -R "$FINAL/$k" "$D/$k" || fail "keeping $k failed"; }; done
cd "$ROOT" || fail "cd"
# review-v15 minor 3 (Rc'): a TERM during the swap killed bash while its mv went on, so the trap ran before the old run
# was moved aside and nothing moved it back. The two renames now run with TERM, INT and HUP ignored (they take
# milliseconds); a signal sent then is lost and the run completes. kill -9 is still pointed to by the next run.
# review-v16 minor 4: removing the old run can take long, so signals are restored before it; a signal then leaves the
# new run in place and the EXIT trap removes the old one (or the next run names it as an older copy)
trap '' TERM INT HUP
if [ -e "$FINAL" ]; then OLD="$ROOT/.old.$N.$$"; mv "$FINAL" "$OLD" || { OLD=""; fail "moving the old run aside failed"; }; fi
if ! mv "$D" "$FINAL"; then      # cleanup (the EXIT trap) moves the old run back: the one place that does it
  echo "build_run.sh: putting the new run in place failed; the previous run, if any, is moved back" >&2; exit 2
fi
trap - TERM INT HUP; rm -rf "$OLD"; OLD=""
