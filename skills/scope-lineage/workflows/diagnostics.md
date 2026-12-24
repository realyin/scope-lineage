### "这个结果可信吗 / 为什么断了" — diagnostics

Read the relevant warning and gap entries (they are in `query.py summary` counts;
details live in `diagnostics.json`: script-level ones at the top, a statement's own under
`statement_diagnostics.<statement_id>`; the `[task N, stmt:001 M]` after the warning count
says how many are where). Interpret each
type using `references/diagnostics.md` — it maps every warning/gap type to what
happened and what the user can do about it (usually: supply metadata, or accept the
documented uncertainty).
