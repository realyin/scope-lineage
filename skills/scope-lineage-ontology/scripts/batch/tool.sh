# The tool for build_run.sh, as two arrays: SL (the scope-lineage command) and PY (a Python that imports
# scope_lineage). With TOOL set (a checkout, as env.sh writes it) both run through `uv run --project "$TOOL"`, as
# runlib.sh's sl does; with TOOL empty, SL is the installed scope-lineage and PY the interpreter its launcher names
# (a pipx or venv install), else python3.
if [ -n "${TOOL:-}" ]; then
  SL=(uv run --project "$TOOL" --extra catalog scope-lineage); PY=(uv run --project "$TOOL" --extra catalog python)
else
  SL=(scope-lineage); _bt_sl=$(command -v scope-lineage 2>/dev/null); _bt_py=""
  [ -n "$_bt_sl" ] && _bt_py=$(head -1 "$_bt_sl" 2>/dev/null | sed -n 's/^#![[:space:]]*\([^[:space:]]*\).*/\1/p')
  if [ -n "$_bt_py" ] && [ -x "$_bt_py" ]; then PY=("$_bt_py"); else PY=(python3); fi
  unset _bt_sl _bt_py
fi
