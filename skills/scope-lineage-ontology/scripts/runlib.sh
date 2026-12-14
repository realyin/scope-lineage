# The shell functions of a scope-lineage run. Sourced by the last line of $RUN/env.sh
# (written by scripts/init_run.py); every Bash call of a run starts with `. "$RUN/env.sh"`.
# Works under bash and zsh. Reads TOOL, SKILL, LINEAGE_SKILL, RUN from the environment env.sh set.
# SKILL is this skill (scope-lineage-ontology); LINEAGE_SKILL is the scope-lineage skill beside it.

: "${SKILL:=${TOOL:+$TOOL/skills/scope-lineage-ontology}}"
: "${LINEAGE_SKILL:=${SKILL:+$(dirname "$SKILL")/scope-lineage}}"
export SKILL LINEAGE_SKILL

# The run's domain-profile/1 file (init_run.py --domain-profile): every tool command that takes
# --domain-profile reads SCOPE_LINEAGE_DOMAIN_PROFILE when the flag is not given, so one export
# covers semantic packet, semantic validate and ontology, the subagent templates' calls included.
# env.sh is the run's record: without a profile there, one left in the shell is dropped.
if [ -n "${DOMAIN_PROFILE:-}" ]; then export SCOPE_LINEAGE_DOMAIN_PROFILE="$DOMAIN_PROFILE"; else unset SCOPE_LINEAGE_DOMAIN_PROFILE; fi

# The tool: a checkout when TOOL is set, the installed package when it is empty.
sl() { if [ -n "$TOOL" ]; then uv run --project "$TOOL" --extra catalog scope-lineage "$@"; else scope-lineage "$@"; fi; }

# A Python that imports the tool, for the scripts that need it (scripts/batch/): the checkout's when TOOL is set,
# otherwise the interpreter the installed scope-lineage launcher names, else python3.
slpy() {
  if [ -n "$TOOL" ]; then uv run --project "$TOOL" --extra catalog python "$@"; return; fi
  local launcher interp; launcher=$(command -v scope-lineage 2>/dev/null)
  [ -n "$launcher" ] && interp=$(head -1 "$launcher" 2>/dev/null | sed -n 's/^#![[:space:]]*\([^[:space:]]*\).*/\1/p')
  if [ -n "$interp" ] && [ -x "$interp" ]; then "$interp" "$@"; else python3 "$@"; fi
}

# The run's identity, for a review's reviewed_run_id (appendix E): printed only in a run built by build_run.sh
# (it has inputs.json); nothing otherwise.
batch_run_id() { [ -f "$RUN/inputs.json" ] && slpy "$SKILL/scripts/batch/doc_runs.py" run-id "$RUN"; return 0; }

# The tool's JSON Schemas: in the checkout, or found in the installed package.
export SCHEMAS="${SCHEMAS:-${TOOL:+$TOOL/scope_lineage/schemas}}"
[ -n "$SCHEMAS" ] || SCHEMAS="$(python3 -c 'import importlib.util as u, os; print(os.path.join(u.find_spec("scope_lineage").submodule_search_locations[0], "schemas"))' 2>/dev/null)"

# tables.txt into the array TABLES; fails when it holds no table.
load_tables() {   # load_tables [FILE]: tables.txt, or the list a step names (appendix E2.8: classify/tables.redraft.txt)
  TABLES=(); while IFS= read -r t; do [ -n "$t" ] && TABLES+=("$t"); done < "${1:-$RUN/tables.txt}"
  echo "tables=${#TABLES[@]}"; [ "${#TABLES[@]}" -gt 0 ]
}

# One line in the ledger: the last command of every step, e.g. note "S4 派 T1 demo_dwd.x 第1轮"
note() {
  printf -- '- %s %s\n' "$(date '+%F %T')" "$*" >> "$RUN/ledger.md"
}

# Fill a subagent prompt template: fill <template> <output file> KEY=value ...
fill() { python3 "$SKILL/scripts/fill.py" "$@"; }

set -o pipefail
