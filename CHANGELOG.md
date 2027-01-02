# Changelog

## Unreleased
- **New (`check-sql`): a SUM over rows that tie two objects of one kind asks whose figure it is** (`catalog.linked`),
  a loan and the loan it was turned into, say. The figure may belong to the other object and be stored on each row that
  points to it. `measure_repeat_unchecked` was silent, and looking for repeats by the whole row key finds none.
- **Changed (`catalog changes apply` / `preview`): a change on material may say that nothing repeats (`repeats_over: []`)
  only where something shows what makes a row** -- the key measured unique, or, unmeasured, a grain the SQL proves. Readers
  already gave such a list no credit elsewhere. Measurements come from the new `--table-profiles`, or `RUN/inputs/profiles`
  when it is there. The owner may still say it, and naming the repeated columns needs no proof.
- **Changed (`catalog_check.py`): `empty_repeats_on_shared_grain` also reports a grain nothing shows** (declared or inferred
  and not measured, or measured with empty keys), not only one known to repeat.
- **Changed (`catalog digest --leads`): what the platform measured of each row key is read with `--table-profiles`.** Each
  table says whether anything proves its rows; one whose single grain column the data repeats is now listed; a measure that
  also stands on a table of a coarser grain is named; a grain column the catalog lacks is told. Beside two measures of
  one name, the columns that hold only 0 or nothing in the partition it read are named.
- **Changed (ontology skill)**: a `contrasts` sentence names both measures (readers show it on both, so "here" points at
  the wrong one on the other side) and says which columns hold no number; a synonym only the table semantics uses is none.
- **New (`catalog validate`): `contrast_told_twice` (warning)** when two measures each describe how they differ from the
  other; the message prints both sentences, which may disagree.
- **Upgrading for the new catalog checks: run `catalog digest` and `catalog build --table-profiles` again.** An older
  version refuses the new ontology, so upgrade every reader first. An existing catalog may show new findings; correct
  them or answer each with its skip line. `catalog_check.py` belongs to the ontology skill: update the checkout too.
- **New (`catalog digest`): the dimension tables that column comments name** (`dimension_references`). When several tables
  point at one dimension, their columns hold the key of one object, product or channel say, and the draft often had
  no concept for it. `catalog_check.py` asks for a concept or a reason (`dimension_without_concept`).
- **New (`catalog_check.py`): `measured_values_unlisted`**: values the platform read that the column's code set lacks. A
  few are named one by one; a set missing more than twenty only has to say which table lists them.
- **Fixed (`catalog digest`): a column whose formula differs by write branch lost it.** `digest.json` copied `derivation`
  but not `branches`, where the document puts such formulas, so a drafter saw no derivation at all.
- **New (`catalog context`): a column found blank is said to be blank**, with the rows read and whether that was the whole
  table. A measure with no unit shows the unit the exporter guessed, as an unconfirmed candidate.
- **Fixed (ontology skill): the drafting prompt said `digest.md` and `digest.json` hold the same.** Derivations, the
  meaning of NULL and a column's cautions are only in `digest.json`; it now says when to look there.
- **Changed (`check-sql --semantics`): an open question on what tells rows apart keeps a column's name from settling a sum.**
  When the table's own semantics document still asks it about the object and one of several open columns,
  `measure_repeat_unchecked` names the question (`catalog.questions`), asks for both forms and writes the groupings out.
  Without such a question the message is what it was.
- **Changed (`check-sql`): keeping one row by another column than the recorded key is told too** (`catalog.kept_by`),
  when the platform counted several rows of that key. It was silent.
- **Changed (question walk): three instructions that led to a wrong main SQL.** A state nobody asked about, whose codes
  nobody explained, no longer empties it; a source the asker did not name means all of them; a measure that mixes
  meanings is shown apart by the column its note names, then summed.
- **Fixed (`check-sql`): a SUM over a table the catalog spells with capitals no longer crashes the check.**
- **Changed (`check-sql`): `unreplaced_parameter` also sees a parameter without quotes (`dt = ${bizdate}`) or inside a
  function (`DATE_SUB('${bizdate}', 1)`)**, in any condition. Such a query now makes `check-sql` exit with 1.
- **Changed (`check-sql`): `measure_repeated` knows a DISTINCT.** A subquery that deduplicates the repeated figure is
  silent; one that only leaves the column out keeps every row, and is a warning instead of a note.
- **New (`table_detail_to_profile.py`, `semantic packet`): what the platform declares and its exporter suspects is kept.**
  The profile now holds the table's long description, the unique / nullable / enum marks, the quality checks with the
  sources they expect, sources expected but not read, and, as candidates with their source, each column's category and
  additivity, business dates, sensitive columns, the grain choice, pitfalls and join advice. Packet section 7 sets a
  declared key beside the grain measured for it, and lists the guesses apart as unconfirmed (7.8). What is left out is
  named in `dropped` with the reason. Run `table_detail_to_profile.py` and `semantic packet` again to get them. An older
  version refuses a profile with the new fields, so upgrade every reader first.
- **Upgrading: run `table_detail_to_profile.py` and `semantic packet` again to get the long descriptions.** A document
  whose packet gains one turns `packet_stale`; write it again where a description explains its codes, re-stamp it
  otherwise. An older version refuses a profile with the new fields, so upgrade every reader first.
- **New (`semantic packet`): a column's long description reaches the packet** (`columnDesc` in the metadata, else the
  platform profile's) beside the comment, when it says more. It was never read. It often says what each code means or
  which dimension table explains it, and `semantic validate` now accepts it as a source for both. Lineage is unchanged.
- **New (`semantic validate`): a hint when the platform's primary key questions the written grain.** Only where the key
  is measured unique, and is a part of the grain or the grain has measured duplicates. It never fails a document.
- **Fixed (`semantic validate`): in a code list written without separators, the number of the next code is no longer
  read as part of a meaning** (`0:no1:yes`).
- **Upgrading for the platform's joins: run `catalog build --table-profiles` again.** An older version refuses the new
  ontology, so upgrade every reader first. `catalog_check.py` belongs to the ontology skill: update the checkout too.
- **New (`catalog build --table-profiles`): the platform's joins are sorted again by the finished catalog**, in
  `profile-digest.json` beside `ontology.json`. The digest made before drafting calls every join unmapped, so the
  completeness check had nothing to ask. It now reads the new file, reports a stale one (`profile_digest_stale`), and
  also asks about a key joined to a column not bound as that key (`join_key_unbound`).
- **New: a join to a table outside the catalog can support a relation** (`outside_joins`, basis `platform_outside`), when
  the other column is recognisably the same identifier. It is filed apart from joins inside the catalog and ranks below
  them. `catalog_check.py` lists the missing tables joined most, as suggestions.
- **New (`catalog context`): how many platform tasks join on each column pair.** The skeleton takes the backed pair most
  of them use. Two or three tasks are followed only to a pair the catalog shows to be no coarser, so that one report's
  habit does not make sums count twice. Pairs the catalog does not back are named and never joined on.
- **New (`check-sql`): `join_differs_from_platform` (info)** when a backed join is not on the pair most tasks use.
- **Upgrading: run `catalog build --table-profiles` again to get the reader counts and the tables left out.** An older
  version refuses the new ontology, so upgrade every reader first.
- **New (`catalog build --table-profiles`): how many downstream tasks read each table.** `catalog search` names the
  tables of a hit most read first, with the counts, and puts deprecated and intermediate tables last; `catalog context`
  says the count. It is a hint for choosing between similar tables, not a proof. Without profiles nothing changes.
- **New: a table that was profiled but is missing from the catalog is named as such** by `catalog search`,
  `catalog context` and `check-sql`, instead of looking like a table nobody knows (`evidence.unmapped_tables`).
- **Changed (`catalog context --brief`): shorter packs.** The first 10 downstream readers are named and the rest counted,
  and a column that joins many tables names them on one line.
- **Fixed (`check-sql`): the partition format measured in the data wins over the one a document describes.** A wrong
  description used to produce a warning against a correct condition.
- **Fixed (`semantic validate`): a code set off by underscores in a comment, or spelled with its meaning in the table's
  description, is found.** Such documents were refused.
- **Fixed (`semantic pack`): a column whose values the export left out is no longer described as having none.**
- **New (`catalog build`): a warning when the catalog maps no table.** The build still succeeds.
- **Changed (ask guide): a question that can be read in two ways is answered "cannot be settled" first.** When one
  wording fits two date columns, amount columns or metrics, the result differs, and neither the asker nor the material
  says which, the answer opens with that and the readings, asks for one, and then gives SQL that runs on a stated reading.
  Until now it could pick one and name the others further down. A reading the material settles is used as before.
- **Changed (ask guide, table-semantics-prompt@28): an unconfirmed unit, or a few negative rows, is no reason not to sum a
  column.** The answer says so beside the sum.
- **Changed (ask guide): an answer runs even when a definition is missing.** The query takes the best founded reading, kept
  behind a `/* 待确认：… */` comment, and the answer states the assumption first and lists the other readings. The bare
  `'待确认'` filler remains only when there is no ground at all, next to a query that runs without the condition.
- **New (`check-sql`): `unreplaced_parameter`, `measure_repeated`, `measure_repeat_unchecked`.** A scheduler parameter left in a
  condition, and a SUM over rows that store the same figure. Where nobody knows whether they do, the note gives
  the form that counts each figure once, and the ask guide has the answer carry both statements.
  Where the platform counted several rows of a table's recorded row key, the note says so, with both readings (the grain
  lacks a column, or a figure is stored twice) and the query that tells them apart; also when the query kept one row of
  that key. The ask guide no longer deduplicates a sum when nothing says by what: it gives both statements.
  `placeholder_value_compared` is now a warning that lists the values when the column has some whose meaning is known;
  such a query makes `check-sql` exit with 1.
- **New (`catalog search`): measures close in meaning side by side (`like_measures`).** When a text asks for a measure, up to
  8 candidates with their definition, column, what a row is, readers and why each is listed. The order of the hits is
  unchanged. A profiled table left out of the catalog is named only when the text is about it.
- **New (catalog): `synonyms` and `contrasts` on an attribute, `repeats_over` on a binding.** Other names, how a measure differs
  from another, and the columns over which a table repeats one number. All optional; a catalog without them builds byte for
  byte as before. An older version reads the new ontology but refuses catalog files that use the fields. An unconfirmed
  `repeats_over: []` is believed only where the table's grain is proven or measured unique; elsewhere `catalog context`
  says so, with the duplicates the platform counted.
- **New (`catalog_check.py`): `empty_repeats_on_shared_grain`** reports an unconfirmed `repeats_over: []` on a table whose
  grain is known not to be unique.
- **New (`catalog digest --leads`)**: what the materials say on each of the three, with sources, so an existing catalog can be
  filled without rewriting table semantics. A wording that says no more than the name is left out, one that is already
  another attribute's name says whose, and values nobody adds up or with no source column are listed apart.
- **New (`catalog context`)**: shows the three fields, marked when unconfirmed (a repeated value that is never added, such
  as days or a rate, is told to be read from one row), and, for a column nobody read values of, the
  values the same attribute holds in other tables (`values_elsewhere`), which `check-sql` does not count as this table's.
- **Fixed (`catalog context`, `check-sql`): a grain made of another object's identifier is known.** Such a table was said to have
  no recorded grain, so joins and sums that count rows twice went unmentioned.
- **Changed (ontology skill)**: a repeated measure is recorded in `repeats_over` instead of `notes`; `table-semantics-prompt@29`
  asks for repeated measures and keeps the material's own wordings. Existing documents need no rewrite.
- **New (`parse`): the SQL of a workflow's subtasks is read.** A workflow exported as one task JSON used to fail as an
  input. Each subtask is now a task of its own, named `<workflow>__<subtask>`, ordered by the workflow's DAG.
  `semantic packet` quotes the right subtask. An incremental batch of the ontology skill still stops on such a task.
- **Changed (`parse`): a task with no SQL is reported apart, no longer as `input_failed`** (`no_sql=` in the summary,
  `tasks_without_sql.json` in a batch). SQL that was lost is still a failure. Any other input gives the same output.

## 0.35.0
- **Upgrading: upgrade first, then run `table_detail_to_profile.py`, `glossary` and `catalog build` again, in that
  order, to get the values below.** An older version refuses a profile that has the new dimension fields; it still reads
  the new ontology, without the new output. No document has to be written again and none turns `packet_stale`.
  `table_detail_to_profile.py` is part of the ontology skill, which the pip package does not contain: update the
  repository checkout too.
- **New (`catalog build --table-profiles`): a value list the exporter cut short is kept** when it holds at least 80% of
  the column's non-empty rows, marked `complete: false` with its `coverage` and the number of distinct values. Until now
  such a column lost every value. Cut lists of keys, digests or ciphertext, and masked ones, stay out.
  Free text is kept by the same rule, to be found by its words; `check-sql` still warns against comparing it with `=`.
- **New (`catalog build --glossary`): `value_meanings` says what a read value means and whose word that is** -- the code
  dictionary, a dimension table, or a guess of the exporter. A guess is always shown as one.
- **New (`glossary --dictionary`): a column that stores the dictionary's words (`by_meaning`) or several codes in a cell
  (`by_pieces`) is bound too.** What was bound before is unchanged.
- **New (`catalog build --table-profiles`): a dimension table read for one column also explains the columns of the same
  name** that have none, when at least 90% of the column's values are its codes and two or more of those are longer than
  one character. A column that does not fit is left alone. The meaning is filed as `dimension_same_name` with the column
  it comes from, and shown as unconfirmed. A profile now keeps the whole selection for it
  (`dimension.other_meanings`, `dimension.filter`).
- **Fixed (`table_detail_to_profile.py`): a grain test the exporter reports as failed no longer stops the conversion.**
  It is listed in `dropped`. A selection written in a column comment is no longer read as a code.
- **New (`catalog context`): the values read in a column without a code set**, with their rows, how much of the column
  they cover and what they mean.
- **New (`catalog search`, `catalog query value`): words lead to the stored value.** The words beside a code, a code
  inside a cell of several and a meaning all find it. When nothing matches, the hit lists what the column stores and the
  values that read most like the text. A value written out in the text now ranks its column like a name does.
  A code of four digits or more takes part too, unless the text measures with it. The word
  beside it picks the column that stores it (`2001渠道`); one that may as well be a year or an amount is not matched but
  listed in `numbers_unclear` with the columns that store it, for the asker to settle.
- **Changed (ask guide): an undefined condition is always left as `'待确认'`.** The guide used to let the agent fill in
  one of the column's codes, which ran and looked like an answer; it now lists the candidates for the asker to pick.
- **Changed (`semantic validate`, table-semantics-prompt@27): a value that is words itself may say what it reads** with
  `profile` as its source. Two new warnings: such a value written as 「含义未知」, and a cut list called complete.

## 0.34.0
- **Upgrading: re-parse scripts that use `CREATE TEMPORARY TABLE`**, rebuild what was made from those lineages and
  re-stamp the documents that turn `packet_stale`. Other scripts parse as before and need no rebuild.
- **Upgrading: `scope-lineage-service` now needs `scope-lineage` 0.34 or later.** Upgrade both together: the new service
  does not start on an older core.
- **Upgrading: an existing catalog may show new findings** in `catalog_check.py`, each cleared by a fix or a reason.
  A catalog or document that uses a new optional field is refused by older versions, so upgrade every reader first.
- **New (`semantic status`): `leads_unread` names finished documents that were not read against dates or units the packet
  now shows.** Those stay out of `packet_digest`, so a run packed again by a newer version kept reading as done. The flag
  lists the columns: a date column with more than one value inside one partition (which may hold several copies of the
  data), and a unit a comment or the SQL states. It moves no stage and puts no table in a `--next` batch; `next_step.py`
  shows it and S3 says when to write the table again. `profile.json` carries `leads` and `leads_digest`, names only, so a
  daily export changes nothing; a document copies the digest as `profile_leads_digest` (optional; older versions refuse a
  document that has it).
- **New (ontology skill, on trial): an optional step S11b that evaluates a catalog against the raw material.**
  `eval_facts.py` states what the run was given and what the catalog leaves unknown: tables left out, columns the
  dictionary bound, unexplained codes, upstream tasks the scheduler registers whose SQL the run lacks. A number it
  cannot read is 「读不到」, never 0. `eval_list.py` numbers what the catalog says about a few chosen tables, so that
  reviewers share one denominator; it refuses the run's own documents as evidence, also when the run links to them
  elsewhere. `eval_report.py` checks each reviewer's file (missed numbers, quotes that are not in the material), lists
  what two reviewers judged differently and writes the report. What nobody or only one person judged is never counted as
  right, and tables not read are named as not read. Four prompts cover checking statements, finding what is missing,
  modelling, and settling differences. The step blocks nothing and changes no catalog. A new guide says when to use it
  and how to read the report, and has a prompt to hand to another agent.
- **New (catalog): `inner_snapshot` on a representation, for a table whose one partition holds several copies.** It names
  the column that tells the copies apart and whether there are `many`, `one` or `unknown`. Optional: a catalog without
  it builds, reads and checks byte-for-byte as before. Older versions refuse a catalog that has it.
- **New (`catalog check-sql`): `inner_snapshot_added_up` (warning) and `inner_snapshot_unchecked` (info)** when a SUM,
  COUNT or AVG over such a table neither holds that column to one value nor groups by it. `catalog context` says so under
  the table, and the join skeleton pins the column.
- **New (table semantics): `refresh.inner_snapshot`** says the same in a document, with its `sources`
  (table-semantics-prompt@21). `semantic validate` checks the column, and warns when the reader is not told or the open
  question is missing; the page and `catalog digest` carry it; `catalog_check.py --digest` reports a representation that
  left it out (`inner_snapshot_not_carried`). Optional; older versions refuse a document that has it.
- **New (`semantic packet`): the conditions downstream tasks filter a written table by**, as `reader_filters` in
  packet.json and 4.4.1 in packet.md. A writer can now tell a column every reader holds to one value from one read as a
  range (table-semantics-prompt@22). Readers with a condition that cannot be listed are named (`not_listed`). They are the readers' own choice and stay out of `packet_digest`, so no document
  becomes stale. An `--only` run with `--tables` now also reads the documents of the tasks that read the table.
- **Changed (`semantic packet --table-profiles`): 7.4 says how many distinct values each date column holds** in the
  measured partition, with 约 when the export only estimated it. table-semantics-prompt@23 has a writer also judge a column
  whose name or comment says which issue the data belongs to and that holds more than one value: at most `unknown`, with
  a question. The count alone is never a ground. Counts stay out of `packet_digest`, so no document becomes stale.
- **New (ontology skill, S12): sentences marked 已确认 are checked against the answers they rest on.** A writer tended to
  put what follows from an answer in front of the mark, and an unproven premise of an answer became advice marked as
  confirmed. `scripts/confirmed_check.py` lists the marked sentences beside their confirmations and remembers which were
  judged; template T10 has a model that did not write the table judge each mark; T4 gains the mode 收窄, which narrows only
  those. `next_step.py` names the tables left from S9 on. table-semantics-prompt@24, T1, T4, T-probes and S12 say what a
  mark covers and ask for the columns that identify "the same X".
- **Changed (table semantics): three things a write-back of query results left wrong.** Check 3 no longer warns that a
  `time` or `measure` column has observed values and no code list. An input table counted with duplicates is said to
  multiply rows when it is joined directly; a join that removes the duplicates on those columns first is not affected
  (`semantic facts`, the table card in `catalog context`, the page). table-semantics-prompt@25 keeps whether a column is
  unique out of its `meaning` and out of `upstream[].provides`, and T4's check mode may take that half sentence out once
  it was counted.
- **Changed (table semantics): an `id` without duplicates no longer rules out several copies in one partition.** Each
  copy may give its rows ids of their own, so only a number the business knows the record by counts as a reason.
  table-semantics-prompt@26 says so, and the review prompt no longer accepts that reason or names a count of signs.
- **New (catalog): `reports/` registers summary tables whose rows may not all be added up.** A report names the rows
  that add up (`additive_rows`, with `rest` for members that come and go), what the other rows repeat, the columns to pin
  first (`fix`), and the metric each measure column holds. Optional: a catalog without one builds byte-for-byte as before.
- **New (`catalog check-sql`): `report_view_not_fixed`, `report_rows_overlap` (warnings) and `report_rows_unchecked`
  (info)** for a SUM, COUNT or AVG over a registered report. `catalog context` lists under a metric the report columns
  that hold it, and under a table the condition of the rows that add up. A table registered as a report with no representation is found by
  `catalog search`, answered by `catalog query` and `catalog context`, and listed on a new page `reports.md`.
- **New (catalog): `variant_of` on a metric** names the metric it differs from and says how (`metric_variant` when it leads
  nowhere). `catalog context` and the concept page show it from both sides. A report, its row groups and its measures can
  name the table-semantics `rules` they carry.
- **New (`catalog probes`): `report_rows` and `report_total`** check a registered report against one period of its data:
  the rows it names, and whether a total equals the rows it covers. Four `observed_report_*` warnings; the result is shown
  under the report.
- **New (service): tables registered only as reports are listed, counted and marked 「报表」.** A metric's page lists the
  report columns that already hold it, with period and unit; concept pages and the map name the related reports; the ask
  panel considers those columns without claiming a grain for a report.
- **New (ontology skill): drafting registers a report instead of inventing a concept for its row.** T5 tells the two kinds
  of summary table apart and writes `reports/`; `catalog digest --catalog` no longer calls a registered report a table
  without a representation; a later batch keeps, strips and guards reports as it does representations. `catalog_check.py`
  gains `report_row_concept`, `metrics_differ_unsaid` and `report_column_left_out`, so an existing catalog may show new
  findings (each can be cleared with a reason).
- **New (catalog): `catalog changes preview | apply | undo | log | replay`** edit a run's merged catalog through an
  append-only ledger (`catalog-changes/1` in `RUN/changes/`). Each change is applied whole or not at all, can be undone,
  and is put back after the drafts are merged again. The ontology runbook uses it in S10e-S10g.
- **New (`catalog changes`): `merge` and `move`** make two objects one, or give one another id, and every reference
  follows. Attributes of one name are never taken for the same: the change has to say. An undo gives both objects back,
  and a replay carries the merge out again, so that references only the new drafts contain follow too.
- **New (catalog): `value_kind` on a code set, `free_text` on an attribute.** `value_kind: label` says the values are
  names that say themselves (`kind` for one value, `members_of` for the concept they name): an empty meaning is then
  nothing to confirm. `free_text: true` marks a column people write freely, which gets no list. Optional: a catalog
  without them builds as before; older versions refuse one that has them.
- **New (`catalog query value`): from a stored value to the columns that hold it**: code sets, a column's `code_map`,
  report rows, and values only a platform read found, each with the partitions read. `catalog search` matches values
  written in words too. With `--table-profiles`, `catalog build` files `seen_values` for an attribute's column that has no
  codes when the platform listed every value (not for measures, times or free text).
- **New (`catalog check-sql`): `free_text_compared`, `identifier_codes_unconfirmed` (warnings) and `value_not_seen`
  (info).** The second needs `codes_unconfirmed` on an identifier's spelling: taken for one identifier while nobody has
  confirmed one set of codes. `code_value_unknown` now also says whether the partitions read hold the value.
- **New (ontology skill): names are no longer asked about as if they were codes.** T6 says how to tell codes, names and free
  text apart; `catalog_check.py` gains `label_values_unsaid` and `code_sets_alike`, so an existing catalog may show new
  findings. `glossary --dictionary` warns when the dictionary explains no column, and S2 then stops to ask the owner.
- **New (catalog): `replaced_by` on a deprecated concept, attribute or metric** names what to use instead (a new
  `replaced_by` error when it leads nowhere). **Changed: `catalog search` no longer offers deprecated objects, deprecated
  tables included**; the closest are listed apart under `deprecated` with what replaces them. `context` leaves a
  deprecated metric out of its concept's list and says what to use. A name shared with an object in use means that one.
- **New (ask): one turn can answer several asks.** The walk writes one SQL unless the grain differs, no join path exists
  or a person must look first, and says which asks it can give, must confirm or cannot give. Each ask with its own SQL
  is a topic of its own: versions, checks, comparison and follow-ups no longer mix. The page and `ask` over MCP show
  every ask's SQL, and `add_pending` records its placeholders. The verdict above the reasoning steps counts every SQL;
  before, it could say an answer runs while the second SQL had a placeholder. In the panel, `check_sql` no longer reports
  another ask's items as missing when the model says which ask a SQL is for.
- **Fixed (ask): stopping a question whose model endpoint stalls** no longer waits, now and then, for the 300-second read
  timeout. The time cap had the same fault.
- **Fixed (ask): an answer that mentions "```sql" inside a sentence no longer has its prose saved as the current SQL.**
  Only a fence that opens a line starts a block.
- **New (ask): `--ask-trace` says how much the model thought in each turn** (`thinking`: `blocks`, `chars`, `hidden`),
  never the thinking itself. Endpoints that stream it as `reasoning_content` or `reasoning` are counted too.
- **New (ontology skill): `table_detail_to_profile.py` keeps more of a platform's table details.** `table-profile/1`
  gains optional quantiles and mean, frequent values of low-cardinality columns, and the join cardinality the platform
  counted, apart from the joins it could not check. The exporter's guessed units and code meanings are kept under
  `candidates`, with source, confidence and evidence. Older profiles stay valid.
- **New (table semantics): packet section 7 shows these facts with their partition and marks the guesses 「候选」.** A new
  7.7 (`unit_evidence` in `profile.json`) compares what speaks of each numeric column's unit: comments, the constants
  the SQL converts by, the exporter's guess and the size of the values. The result is suggested, conflict or candidate,
  never confirmed, and sizes alone never name a unit. Check 15 warns on a `unit` the evidence disputes. packet.json and
  `packet_digest` do not change, so no document turns `packet_stale`. Writing prompt @20, review prompt @16.
- **New (catalog): counted joins as evidence for relations.** With `--table-profiles`, `catalog build` files
  `cardinality_check` on a `platform_joins` pair and `catalog digest` files `key_check`, each with the partition read.
  Only a side read whole raises a relation's cardinality basis to `measured`; a check that does not fit the declared
  cardinality is a `relation_cardinality_measured_weak` warning.
- **New (ontology skill): `catalog_check.py --lineage` reports `same_source_bound_apart`**: columns of different tables
  that the lineage takes unchanged from one upstream column, bound to different identifiers, so the catalog cannot join
  the tables on them. Two attributes of one concept with one source are listed for a look, not counted. Clear a finding
  with `<db.table.column> source skip: <reason>`. The runbook's S10g passes the option, so an existing catalog may show
  new findings; without it the output says the check was not made. T5 now compares the source columns before it calls
  two numberings different.
- **Fixed (ontology skill): T5 and T6 disagreed about a state column that describes another object** (a customer status
  beside the customer number of a loan table). One rule sent it to that object's concept, another to the table's own, so
  drafts of the same material differed and the object could be left without its status. What the column is about now
  decides, not the kind of table: the row's own state, an event's included, stays; another object's state goes to that
  object and binds as `foreign_attribute`; a value the material says was taken at the row's moment stays with the row,
  named with that moment. T5 may now write `states` on an entity already in the catalog that has none. No format or check
  changes, and catalogs already drafted stay valid.
- **Fixed (ontology skill, T5 and T6; the manual): three places where a catalog writer had to guess.** A constraint's
  `predicate` now names a column of every table in its `rules`; a condition on a source table's column goes into
  `expression`, because a reader who copies the predicate would filter on a column the table does not have. A state
  value nobody can explain is named 「<码>（含义待确认）」; a code that already reads as a name is copied. A code column
  whose object has no concept becomes a plain attribute with a question for the owner, on the row's own concept or, when
  it describes another object beside it, on that object's. Wording only: the format and the checks are unchanged, and a
  catalog that has such a predicate still validates.
- **Fixed (ontology skill, T5): when an object that has no table of its own gets a concept.** T5 never said, so drafts of
  the same material differed. The writer first rules out codes that name no business object (types, states, reasons,
  regions, phone numbers, numbers kept only to trace a row), then builds the concept when one reason holds: the table
  has a column about the object, a name included; two or more tables of the run point at it; or the row is about it.
  Otherwise the code stays a plain attribute with a question for the owner. The same rule now decides for event tables.
  Wording only; a catalog already drafted stays valid.
- **Fixed (skill `query.py trace`): a whole-table trace no longer links unrelated statements of one task.** It joined
  every table a task reads to every table the task writes. A written table is now linked to what its own statements read,
  and to what the staging tables and temporary views it reads were built from, in script order. Tables read only by a
  DELETE or UPDATE are linked too. `concept-impact` uses the same edges. The routing index has a new format; an index
  written by an older version is rebuilt on the next run.
- **Fixed (skill `query.py trace` and `concept-impact`): a temporary view no longer joins two tasks that use the same
  name.** Views, `CACHE TABLE ... AS` relations and temporary tables are matched only inside the task that
  creates them, for whole tables and columns, upstream and downstream. A view and a stored table of one name
  are kept apart too. A column trace now follows a view that is dropped or defined again to the definition that was read;
  before, that hop was missing. A trace that starts from a view name says which tasks have it. The routing index is
  rebuilt once on the next run.
- **Fixed (skill `query.py summary`): `warnings` counts what single statements produced.** It read the task level only, so
  a task whose statements had warnings showed 0. The line now ends with where they are (`[task 0, stmt:001 3]`), and says
  the statement level is unknown when `diagnostics.json` is missing. `fact_gaps` was already complete.
- **Fixed (`render`, `describe`): one lineage gap is listed once, under its own statement.** `diagnostics.json` holds a
  statement's gap at both levels, and mapping.md listed both; it also listed a gap in the sections of the task's other
  statements. `fact_gap_count` and `fact_gap_types` in semantic.json counted the same way and can be lower now. The
  contract files are unchanged, and no table-semantics document becomes stale.
- **Fixed (lineage): a temporary table filled after it is created is marked as a session relation.** Only
  `CREATE TEMPORARY TABLE ... AS SELECT` was. A table declared with columns or `LIKE` and filled by INSERT looked like a
  stored table, and a second INSERT lost the marker. Each statement that writes such a table now carries
  `is_session_scoped_relation`, and each source that reads it `session_scoped`, until it is dropped. Its first INSERT no
  longer names an earlier state of the table, which was empty. `fold_session_scoped`, the table-semantics packet and the
  catalog evidence read through it to the tables behind every INSERT. See the upgrade note above.

## 0.33.0
- **Upgrading: re-parse Hive scripts.** Lineage of scripts that use `USE db`, `SET var = value`, Hive control
  statements, a scheduler expression in a table name or the two-argument `last_value` / `first_value` changes: table
  names gain the `USE` database, `SET` variables resolve, statements that were unsupported are ignored or modelled.
  Rebuild what was made from those lineages and re-stamp the documents that turn `packet_stale`. Other scripts parse
  as before.
- **Changed (task lineage): Hive scripts parse more completely.** After `USE db`, unqualified relation names in later
  statements are qualified with that database, so a table written and read under the same `USE` connects; outputs of
  scripts that use `USE` therefore name such tables `db.t` instead of `t`. Spark temporary views and cached relations
  stay unqualified, since they belong to no database. `SET var = value` is substituted into later `${var}`
  (warning `hive_variables_substituted`); a balanced scheduler expression such as `${clock.format("yyyyMMdd")}` spliced
  into a name is one parameter and keeps its case in table names (`MM` and `mm` differ; the letters around it are still
  lower-cased), and its dots no longer split the name; `ADD JAR`, `CREATE [TEMPORARY] FUNCTION`, `MSCK`, `ANALYZE`, `RESET` and
  `ALTER TABLE ... ADD PARTITION` are ignored control statements; `ALTER TABLE ... DROP PARTITION` is a `row_mutation`;
  the legacy two-argument `last_value` / `first_value` parses (warning `hive_window_arguments_normalized_for_parse`).
- **Docs:** the input formats describe `table_detail_to_profile.py --schema-out`.

## 0.32.0
- **Upgrading: nothing to rebuild.** Platform table details (`table-profile/1`, from
  `scripts/table_detail_to_profile.py`) and an owner's code dictionary (`code-dictionary/1`, from
  `scripts/enum_csv_to_dictionary.py`) are new optional inputs. Without them every lineage, packet, digest, catalog and
  page is as before; with them, rebuild packets and re-stamp what turns `packet_stale`, then rebuild the catalog
  (runbook S0, S3, S10b and S10g take them through `init_run.py --table-details / --code-dictionary`).
- **New (ontology skill): two adapters for optional platform exports, and their formats.** `scripts/table_detail_to_profile.py`
  turns a platform's per-table export into `table-profile/1` (one file a table: platform facts, probe results, value
  counts, grain tests, and how the platform's other SQL joins and filters the table); `scripts/enum_csv_to_dictionary.py`
  turns an owner's code dictionary CSV into `code-dictionary/1`. Both schemas ship in `scope_lineage/schemas`. Facts
  only: owners, e-mail addresses and the exporter's own inference are left out, an empty probe keeps no measurement,
  zero-width characters are removed, and a join condition counts as the table's only when its alias says so. Nothing
  reads these files yet; without them every step is as before.
- **New (table semantics): packets carry a platform's measurements.** `semantic packet --table-profiles DIR` reads
  `table-profile/1` files: a named table's packet gains `profile` (the conclusions a document is written from: unique
  key sets, columns with complete value lists, NULL and '' together, source values, platform filters on the table),
  packet.md section 7 with every measurement and how the platform's other SQL reads the table, and `profile.json`
  beside it. Only conclusions enter `packet_digest`: a re-export moves it only when a conclusion changed. A partitioned
  table's value lists bind only a document judging each partition a full snapshot, through the new root key
  `profile_values_digest`. `table-semantics/1` gains the source tags `profile`, `dictionary`, `dimension` and
  `platform_sql`, and a code value's `observed: none | none_in_partition`. `semantic validate` runs a fifteenth check,
  `profile` (warnings only), beside such a packet. Writing prompt @19, review prompt @15; runbook S0 and S3 and
  `init_run.py --table-details / --code-dictionary` take the optional inputs. Without the option every packet,
  digest and report is as before.
- **New (glossary): `glossary --dictionary` binds an owner's code dictionary to columns by their values.** A
  `code-dictionary/1` set is a candidate for a column whose comment contains the set's name; the set sharing strictly
  the most known values (SQL literals, plus measured values with `--table-profiles`) is bound, a tie only when the
  tied sets agree. The new `dictionary_applied` block lists bound, ambiguous, unbound and name-only columns, values the
  dictionary lacks, conflicts with human-confirmed meanings, and families (one dictionary group bound on several
  tables); glossary.md gains a 「码值字典」 section. No value's `meaning` changes. `semantic packet --glossary` gives a
  column the bound meanings as `dictionary_values` (below `confirmed_values`, a 「字典码值」 column in packet.md);
  check 3 accepts them as a basis and check 12 warns when a value they explain is left 待确认. Runbook S2 passes the
  dictionary when there is one. Without `--dictionary` the glossary, every packet and every report are as before.
- **New (runbook): platform table details also help choose tables and fill missing structures.**
  `table_detail_to_profile.py --schema-out` writes each exported table's columns as rich table metadata, which
  S1–S3 pass as `--schema-fallback` (the schema file still wins for tables it has). S3's new
  `table_candidates.py` lists the corpus tables with their platform-wide downstream task counts, the dimension
  tables that code meanings come from, and joined tables the corpus never mentions (shown to the owner, never
  chosen on their own). `catalog build --table-profiles` files the table's stated sensitivity / data level and
  the tables its downstream SQL writes under `evidence.representations`, and `catalog context` names the
  sensitivity level in the table's fetch pack.
- **New (catalog): measured code values beside the catalog (`--table-profiles`).** `catalog build` files, per bound
  column, the NULL / empty rows and -- for a column with codes -- each measured value with its rows and share, the
  values no code set lists, the listed values no row holds (said as "none" only when every value was seen over the
  whole table) and cells that split into several codes. `catalog validate` reports `code_value_form_mismatch` (error)
  when a column stores another form than its codes, and `catalog context` carries the measurement into the column's
  fetch pack as facts. A profile whose probe is `partial` now counts everywhere; only an `empty` one is skipped.
- **New (catalog): `catalog digest --table-profiles` writes a platform-material digest for drafting.**
  `profile-digest.md` / `.json` beside the digest list, as facts with their source: the platform's joins between the
  run's tables sorted into direct and self relation candidates, paths through a third concept, binding gaps and
  unmapped tables; joins to tables outside the run; differently spelled key pairs; columns whose every value was seen;
  values a code set does not list; possible multi-code cells; and, with `--glossary` / `--dictionary`, attribute
  families and condition definitions. The ontology skill's S10b passes the profiles, T5/T6 tell the drafter how to use
  each section, and `catalog_check.py --profile-digest` reports a direct or self candidate with neither a relation nor a
  `candidate skip` line (`relation_candidate_unanswered`). Without the flag the digest is as before.
- **New (catalog): `catalog build / validate --table-profiles` use a platform's joins and key measurements.**
  `build` files each grain key's measured uniqueness (`key_uniqueness`, saying whether it covers the whole table), the
  platform's joins behind each relation (`platform_joins`, counted once per task and key pair), and each relation's
  `basis` told facet by facet (link, cardinality, meaning); joins two relations cannot be told apart by go to
  `relation_pairs_unassigned`. Concept pages say 「依据：连接 …；基数 …；含义 …」. `validate` adds
  `grain_not_unique_measured` and `relation_cardinality_measured` (errors, whole-table measurements only; the latter
  replaces `relation_cardinality_reversed` on the same relation), `relation_cardinality_measured_weak` and
  `grain_not_measured` (warnings). Runbook S10g passes the profiles when there are some. Without the flag every
  document, page and report is as before.

## 0.31.0
- **Upgrading: re-parse, rebuild packets, then re-stamp what turns `packet_stale`.** A few tasks' `lineage.json`
  change (filters on a UNION's column, conjuncts reading a CTE or subquery constant column), and a few packets get a
  new `packet_digest`; review the packet change and re-stamp them (runbook S3 and S4). An `observations.json` holding
  the new probe kinds needs this version or later, so everyone sharing a catalog upgrades together. A catalog with
  recorded observations shows them in its pages and in `catalog context` (facts only); without observations every
  output is as before.
- **Changed (service): requires `scope-lineage>=0.31`.** The browse service shows recorded data checks the core now
  returns.
- **Fix (packet): 4.2 no longer says 「分区过滤：是」 for a filter on a column a subquery or CTE fills with constants.**
  `WITH c AS (SELECT '20260101' AS dt, k FROM t) … WHERE c.dt = '…'` compares no table's column, yet the lineage's
  whole-`WHERE` name rule marked it, and 4.2 said 「是」 while 第 3 节 and `partition_filters` said no partition was
  read. The semantic profile now marks such a reference: a filter rule's `scope_fields[]` item carries
  `generated: true` when the lineage resolves that column to generated values alone (`source_kind: generated`:
  literals, quoted run parameters, system values; an additive key, present only when true). A filter whose every
  reference is so marked is on no table (`partition_basis: "no_table"`), as `1 = 1` is. A column one UNION branch
  takes from a table, an aggregate, and a rule the flag already denied keep what they had.
  **Upgrading:** only packets with such a rule get a new `packet_digest`; re-stamp their documents after checking
  that none said the condition reads a partition. `describe` output gains the key on such references.
- **Fix (lineage, mapping.md, packet): a filter on a UNION's column is each branch table's filter.**
  `(SELECT k, dt FROM a UNION ALL SELECT k, dt FROM b) h WHERE h.dt = '…'` named no table: a WHERE / HAVING
  conjunct's reference to a subquery or CTE was pierced only down exact pass-throughs, and a UNION column stopped it.
  4.2 kept the lineage's whole-`WHERE` flag 「是」 while 第 3 节 and `partition_filters` of both inputs said no
  partition was read, the inputs' columns lacked their `filter` usage, and mapping.md listed the condition under
  「其他过滤」. The contract now follows a UNION [ALL] column branch by branch: a branch that hands a table column up
  unchanged makes the condition that table's filter (`physical_source_fields`), a branch through a ranking or LIMIT
  goes to `after_row_selection_fields`, a branch that computes the column adds nothing (`partially_resolved`). A
  LIMIT / OFFSET on the UNION itself selects rows; INTERSECT and EXCEPT, nested in a UNION or not, are not followed,
  nor is a UNION with a LIMIT / OFFSET on a UNION nested in it. mapping.md files a WHERE condition the same way
  (`经 … 直传（UNION 分支）`; a JOIN ON condition is not followed, as before; branch tables of one UNION read through
  one alias are not `跨表` to each other, through two aliases -- a self-join -- they are), and the packet, table cards
  and source packets read the new tables.
  **Upgrading:** re-parse; the `lineage.json` of tasks with such a condition changes, and so do the packets and table
  cards that read them -- re-stamp the documents that turn `packet_stale` after reading the added tables.
- **Fix (packet): a renamed date column is judged where the condition writes it.** A filter on a date column a subquery
  or CTE renames (`biz_dt AS d`) was judged by the whole condition, so in `CASE WHEN m.code IN (…) THEN m.d < c.d
  ELSE TRUE END` the code's comparison with a list made the date a date filter, listed in 第 3 节 with a fixed bound
  (`cutoff`). The semantic profile's filter rules now name, per scope reference, the table columns it hands up
  unchanged under another name (`scope_fields[].renamed_from`, `[{table, column, comment}]` like `fields`; an additive
  key present only when not empty; a window, aggregate or expression column gets none), and the packet judges the
  date column at those places, as it judges one written under its own name.
  **Upgrading:** packets and domain-profile evidence with such a condition change; re-stamp the documents that turn
  `packet_stale`. `describe` output gains the key.
- **Fix (lineage): a filter conjunct reading a subquery's or CTE's constant column is resolved.** In
  `WITH c AS (SELECT '${dt}' AS dt …) … WHERE c.dt = '…'` the conjunct's `expression_resolution` stayed `unresolved` with
  `no_physical_source_fields` and `alias_not_bound_to_input_source:c`, although `c` is bound and its `dt` resolved to a
  generated value: the refresh after the scopes have outputs only pierced pass-throughs to tables. A reference whose
  column the lineage resolves to generated values alone now adds those values to the conjunct's `generated_sources` and
  counts as bound, as a literal in the condition does: such a conjunct is `resolved` / `generated`, or `mixed` beside a
  table column (also on the WHERE's own `expression_resolution`). Which tables a condition filters is unchanged.
  **Upgrading:** re-parse; the `lineage.json` (and `lineage_digest`) of tasks with such a condition changes.
- **New (catalog): `catalog probes` checks more of the catalog.** Three new kinds: `overlap` (a column bound as
  its table's own identifier under another name than the identifier's reference tables give it, against the keys of
  those tables), `lookup` (a column holding the codes of looked-up code sets, against the codes of the dictionary
  tables with their `filter`, every partition up to the day: a partition read so carries `"op": "<="`) and
  `agreement` (two columns bound to one attribute of one instance, joined on its identifier; numbers compare by
  value, text as written, NULL counts apart). `reference` and `fanout` now read an identifier unique only per
  another concept (`scope.per`) together with the column naming its parent instead of skipping it; they skip it when
  no such column is bound, on both sides to one same identifier of the parent, or when the table binds two or more
  columns to the identifier. New warnings, each stating what it may also mean: `observed_spellings_disjoint` (no
  key shared: a wrong binding, or tables holding disjoint instances), `observed_code_not_in_lookup` (a value the
  lookup finds nothing for, assuming the dictionary kept its old codes) and `observed_attribute_values_disagree`
  (equal on no instance, judged for `descriptive` and `time` attributes only). `generate` counts the `agreement`
  probes never warned on apart, and `--attribute-category` keeps the agreements of the categories named.
  `unique` constraints, attributes sharing a name and references to identifiers with no snapshot table are listed
  in `skipped` with their reason; no probe reads them.
  **Upgrading:** probes and observations of the first version keep their ids and SQL; `catalog-probes/1` and
  `observations.json` keep their format names and gain the new kinds and the optional `op`. An
  `observations.json` holding an observation of a new kind needs this version or later: an earlier tool reports it
  as a schema error, so everyone recording into or building one catalog upgrades together. A catalog with no
  `observations.json` builds and validates exactly as before.
- **New (catalog): readers show the recorded data checks.** The pages, `catalog context`, `catalog query` (JSON)
  and the browsing service now show the latest current observation of each probe -- the one `catalog validate`
  judges -- with the partitions read and the run date: a table's grain (keys repeating inside a partition, or
  only across a partition column read whole), each carrying column's keys found in the reference tables and keys
  held by several holders, a code column's values with 「清单没有」 on a value no listed set has (validate's own
  judgement), each foreign key on the identifier page. Facts and their strict consequences only (rows an INNER
  JOIN cannot meet, keys meeting several rows), never what SQL to write. A stale observation, a kind no reader
  knows and a malformed result are never shown; `governance.md` counts them. `fk_without_relation` ends with the
  observed share of a column a reference probe checked.
  The new kinds (`overlap`, `lookup`, `agreement`) are counted on `governance.md`, not shown yet; a key compared
  with its parent's column says so.
  **Upgrading:** a catalog with recorded observations (`observations.json`) gets new lines and `observed` keys in
  its pages, query answers and the service pages after upgrade, and **`catalog context` -- the pack the ask agent
  reads -- shows the observations** (facts and where they were read, no advice); `fk_without_relation` messages
  gain a tail. A catalog with none renders, packs, answers and validates byte for byte as before.

## 0.30.0
- **Upgrading: rebuild table cards with `--schema`, rebuild packets, then re-stamp what turns `packet_stale`.** A few
  source packets (readers with several statements, or a condition above a ranking or LIMIT layer) and a few packets
  with a 4.2 rule on no table get a new `packet_digest`; review the packet change and re-stamp them (runbook S3 and
  S4). `catalog probes` is new and optional: a catalog with no `observations.json` builds and validates exactly as
  before.
- **Fix (packet): a source packet's reader that reads the table in several statements lists what every statement reads.**
  第 6 节 「读到的列」 (`readers[].read_columns`) and 「读法」 (`role_in_task`) were taken from the reader's last statement
  only: the table card has one consumer entry per statement and the packet kept one per task. A column only an earlier
  statement read -- even the partition column whose filter the same reader's rule table listed as 「分区过滤：是」 --
  was missing. The reader now merges every statement's columns the way 第 3 节 merges an input's statements, and
  takes the most specific role among them. A reader with one statement is unchanged.
  **Upgrading:** only source packets with such a reader get a new `packet_digest`; re-stamp their documents after
  reading the added columns.
- **Fix (packet): 4.2 no longer says 「分区过滤：是」 for a filter shown to be on no table.**
  The lineage's partition flag is a name rule over a whole `WHERE`, and the packet re-judged only the conjuncts that
  read a table's column. A constant conjunct beside a partition condition (`1 = 1 AND dt = '…'`), or a condition on
  one partition-named column of a subquery read above a ranking or LIMIT layer, kept the flag, so 4.2 said 「是」
  while 第 3 节 and `partition_filters` (which list only conditions on a table) said no partition was read. Such a
  filter is now no partition filter, with `partition_basis: "no_table"` (a new value). A rule the flag already
  denied keeps `lineage`, and a column the lineage could not trace to a table keeps the flag, as before.
  Type-comparison findings in a packet follow the same judgment.
  **Upgrading:** only packets with such a rule get a new `packet_digest`; re-stamp their documents after checking
  that none said the condition reads a partition.
- **New (catalog): `catalog probes` -- read-only data checks of a built catalog, and what they showed.**
  `catalog probes generate` writes `catalog-probes/1`: one SELECT per code column (`code_values`), per foreign
  identifier against the tables that own its identifier (`reference`, with the reference's own key count so an
  empty reference proves nothing), per foreign identifier whose relation says one holder per key (`fanout`, holders
  counted by the table concept's identifier, not by rows) and per grain (`grain`, NULL keys apart, repeats inside
  one partition apart from repeats across partitions read whole). Only metadata says a table's partitions: a table
  whose partitions are not known is skipped, and so is a fanout on a table keeping its instances' history. Each query
  passes the same checks `semantic probes check` applies (now `semantics.probes.check_query`, shared) before it is written; a target that
  cannot be checked is listed in `skipped` with its reason. The tool runs nothing. `catalog probes record` adds a
  platform result to the catalog's `observations.json` only when it ran the generated SQL unchanged, every date
  placeholder on one day, with consistent counts. `catalog build` carries them as `observations` (each `current` or
  `stale`) and `catalog validate` warns on what the data showed: `observed_no_match`,
  `observed_cardinality_contradicted`, `observed_grain_duplicates` (a repeat inside one partition),
  `observed_grain_repeats_across_partitions` (only across partitions read whole: no contradiction by itself, the
  message says what it may mean), `observed_code_unlisted`, `observation_stale` (silent once the same check has a
  current observation; `catalog probes drop-stale` removes stale entries).
  New schemas `catalog-probes` and `catalog-observations`; `ontology-json/3` registers the optional
  `observations` list. Without `observations.json` (or with an empty one) build and validate are byte-identical
  to before.
- **New (tables): `scope-lineage tables --schema` counts a consumer's 「分区过滤」 the way a packet marks it.**
  A table card's `consumer_usage_counts` (and so the key-fold ontology's `observed_roles`, tables.md's consumer-usage
  column and the 「怎么用」 column of 「谁消费」) took `partition_filter` from the lineage's whole-WHERE name rule:
  `dt = '…' AND st = 0`, a partition column the metadata declares outside the name list, and an ON condition that
  picks the right table's partitions were counted as `filter` / `join_condition`, while `semantic packet --schema`
  marked them 「分区过滤」. With `--schema` (and `--schema-fallback`, as `semantic packet` takes them) the card now
  applies the packet's own judgment to each consumer statement -- the same rules and the same walk a source packet's
  readers use -- so a card marks the columns the consumer's own packet marks in 第 3 节. Without `--schema` the output is byte-identical to before,
  and the docs (tables-doc, ontology-doc) now say what `partition_filter` counts then. The incremental cache
  keys on the schema files' names and contents and on which option named them. The runbook's S2 and
  `build_run.sh` pass the run's `SCHEMA`.
  **Upgrading:** rebuild the cards with `--schema`. Packets built with `--tables` take only the cards' consumers and
  usages they already re-judged, so their content does not change.
- **Fix (packet): a source packet's readers list the condition they put above a ranking or LIMIT layer.**
  `WHERE rn = 1 AND st = 0` over a ranked subquery reads the source table's `st` after the ranking has chosen its
  rows. The reader's card calls `st` a filter, so 第 6 节 「读到的列」 said 「过滤」, but the rule itself was dropped (it
  names no table: it is no filter on the table), leaving a filter with no rule. The rule is now listed with
  `columns_after_row_selection`, 「—（见说明）」 in its column cell and the note 4.2 gives it in the reader's own packet;
  it never says 「分区过滤：是」, since it picks none of the table's partitions.
  **Upgrading:** only source packets with such a reader get a new `packet_digest`; re-stamp their documents after
  reading the added rule.

## 0.29.0
- **Upgrading: rebuild packets, then re-stamp what turns `packet_stale`.** 第 3 节 now marks a partition read the
  way 4.2 does, so packets whose §3 gains 「分区过滤」 (and a few whose type-comparison findings drop a partition
  filter) get a new `packet_digest`. The documents' text needs no change; review the packet change and re-stamp them
  (runbook S3 and S4). mapping.md changes only where a JOIN ON condition sits above a ranking or LIMIT layer.
- **Fix (mapping.md): a JOIN ON condition above a ranking or LIMIT layer is no longer listed as the table's filter.**
  `ON a.k = h.k AND h.dt = '…'` where `h` is a subquery that ranks (`ROW_NUMBER() OVER …`), limits, samples or has
  no SQL to read chooses among the rows that layer already kept, not among the table's rows. mapping.md's source
  table filters stopped a WHERE condition there (h3-subq) but let an ON condition pierce to the table; both now stop
  at the same layer and the ON condition is listed under 「其他过滤」 with 「在选行层之后，列出自 <表>，不是该表上的过滤」.
  mapping.md and the material packet now agree on who owns such a condition. Material packets are unchanged.
- **Fix (packet): 第 3 节's 「分区过滤」 usage, and the type-comparison findings a packet quotes, now say what 4.2 says.**
  An input column's `partition_filter` usage came from the lineage's flag, a name rule over the whole WHERE: in
  `WHERE dt = '…' AND st = 0` neither half is flagged, so 4.2 said 「分区过滤：是」 (judged per conjunct, metadata first)
  while 第 3 节 listed `dt` as a plain `filter`; a partition column outside the name list (one the metadata flags) and
  an ON condition that picks the right table's partitions were never marked. 第 3 节 now marks exactly the columns the
  conditions in `partition_filters` compare, from the same walk, and a source packet's readers' `read_columns` do the
  same. The findings `numeric_compare_on_string` / `string_compare_on_numeric` leave a partition filter out; in a
  packet they now tell one by the packet's judgment too, so `dt = 20261018` on a string partition column beside
  another condition is no longer a finding there (`describe` on its own, with no packet judgment, is unchanged).
  **Upgrading: rebuild packets, then re-stamp.** Every packet with such an input gets a new `packet_digest` and its
  document turns `packet_stale`; the content change is the added 「分区过滤」 usage word (and, where it applied, the
  dropped type finding), so a reviewed document needs only a new stamp.

## 0.28.0
- **Upgrading: rebuild packets, then re-review what turns `packet_stale`.** Many fixes in this release change what a
  material packet says (partition reads, filters on subquery aliases, date filters, session relations, join notes,
  UNION branches, header comments, two-day reads, FULL OUTER JOINs), so a run directory made with 0.27.0 gets new
  `packet_digest` values for the tables those touch. Rebuild its packets; every document whose packet changed is then
  `packet_stale` and is reviewed again (runbook S3 and S4). Where only quoted header lines were added the text needs
  no change, only a new stamp. A corpus whose task templates bind a dotted parameter value (`${db}.t` with
  `db = cat.db`) gets real table names, so those packets are renamed.
- **Changed (service): requires `scope-lineage>=0.28`.** The question board's catalog view no longer stalls on a large
  catalog with a pending file; that fix is in the core package.
- **Fix (profile): a fan-out note no longer calls a fixed partition column unaligned; a LEFT JOIN its own WHERE turns
  into an inner join is said to be one; a card's candidate key behind a GROUP BY no longer caps its proven key.** A
  join's conditional claim listed every partition column of the right table as unaligned (「连接没有按分区列 dt、…
  对齐」) although the WHERE, or the ON (`AND d.dt = '…'`), fixed it, or it was a join key; `conditions` now leaves
  out the columns already fixed or aligned. An ON equality counts as fixing a right-side column only when the
  contract binds the column to the right input, it is compared with a literal or a parameter, and, on a derived
  right side, the column reaches the table unchanged; with every partition column fixed in the ON the claim is
  proven. A LEFT / RIGHT JOIN whose padded rows the same layer's WHERE drops in full (`r.c = 'x'`, `r.c IN (…)`,
  `LIKE`, `BETWEEN`, `IS NOT NULL` on the padded side) now says 「经同一层的 WHERE 后：右侧无匹配的左行被丢弃，效果同内关联」
  in `null_semantics` and the 「关联：」 line, and its columns are no longer `nullable_by_join` (「关联未命中时为空」).
  A join judged `safe` on a table card's candidate key caps the statement's `key_confidence` at `candidate` only when
  it comes after the grouping that proves the key; before it the key stays `proven` (B12). **Tables with such joins,
  and readers whose packets quote those table cards, get a new `packet_digest`**: re-review the join notes.
- **Fix (packet, catalog evidence, domain-profile evidence, check 6): a CACHE TABLE or temporary view is no upstream
  table; check 6 accepts the tables 第 3 节 lists.** A session relation a task builds with `CACHE [LAZY] TABLE r AS …`
  or `CREATE TEMPORARY VIEW r AS …` and reads in the statement that writes the target was listed in the packet's 4.4
  上游表 and given a §3 section like a table, so documents wrote it into `summary.upstream`; the catalog evidence's
  `upstream_tables` / `downstream_tables` and the domain-profile evidence counted it as a table. All three now read
  the relation through to the tables its definition read, as it stood when it was read (a redefined view names the
  definition that was read; a name read before any session definition is the table of that name), down a chain of
  such relations -- the same answer the contract's column fold gives, from one shared module
  (`scope_lineage/session_relations.py`). The §3 section says 「（会话关系）」 and is marked `session_scoped`. When its
  tables cannot be resolved (its definition reads no table, the chain loops or runs too long) 4.4 keeps its name,
  the packet says so (`session_unresolved` on the §3 item, `unresolved_session_relations` beside 4.4) and the page
  says the name is no table; a view named like the table it reads (`CREATE TEMPORARY VIEW t AS … FROM t`) resolves
  to that table. Check 6 (`neighbours`) now accepts an upstream table listed in 4.4 or in 第 3 节, the tables an
  intermediate statement of the same task feeds in through (`via`), and rejects every session relation name; the
  message reads 「上游只能写材料包 4.4 或第 3 节列出的表」. **Packets of tables written from a session relation get a
  new `packet_digest`: rewrite their upstream.** `observed_inputs` is not widened.
- **Fix (contract, profile, packet, mapping.md): a WHERE on a subquery / CTE alias names the table it filters;
  a condition above a ranking or LIMIT reads its columns without being that table's filter; a date column compared
  with another column is no date filter.** A filter conjunct was resolved before the subqueries it reads had
  outputs, so `… FROM (SELECT k, v FROM t) h WHERE h.v > 0` left the rule's `tables` empty, the column was listed
  as 读入未用 in §3 and a state-column lead could say no condition read it. The conjunct is now resolved again when
  the statement is finished: a column handed up unchanged (`DIRECT`, one source, not `*`) is followed to its table,
  and the condition is that table's filter, as in mapping.md. It is not followed through a layer that selects rows
  by other rows -- a window function (QUALIFY included), LIMIT, OFFSET, TABLESAMPLE, or a layer with no readable
  SQL -- because `WHERE rn = 1 AND st = 0` above a ranking keeps other rows than `st = 0` on the table: such a
  column is recorded in the new optional `after_row_selection_fields` (contract conjunct resolution, profile rule)
  and the packet rule's `columns_after_row_selection`, keeps `tables` empty, counts as a `filter` usage of the column
  and says 「作用于选行层之后的中间结果（不是表上的过滤；…）」 in 4.2. mapping.md uses the same judgment
  (`scope_lineage/row_selection.py`) for WHERE conditions and lists such a condition under 其他过滤 with
  「在选行层之后，列出自 <表>，不是该表上的过滤」; JOIN ON conditions are unchanged. Separately, `date_filters` only
  collects a date column compared with a value (a literal, a parameter, the current date, a day computed from
  them, a subquery); `a.end_dt >= b.start_dt` stays a 4.2 filter rule and is no longer a fixed-start cutoff. **Packets
  of tables with such filters, and of their sources' readers, get a new `packet_digest`**: re-review where a document
  says a column is unused or a filter acts only on an intermediate result. Table cards' consumer usage counts and the
  catalog's observed roles can gain a `filter` for such columns.
- **Fix (parse): repeated lines in a script's header comment are kept; UNION branch columns are no longer renamed
  into duplicates.** Two lines of the same comment group with the same text (a separator line written twice, a
  repeated `--` line) were merged into one, so `header_comments` lost lines and a bracketed note could come out
  unbalanced. A line is now dropped only when an earlier comment group already has it; inside one group a line
  written twice is two lines of one quotation. Separately, when the branches of a UNION listed their columns in a different order, a branch column could
  be renamed after the union-level name set into a name another column already had, and the source and steps of
  those target columns were read by the wrong position; a branch keeps its own column names. **Packets whose
  scripts repeat a header line get a new `packet_digest` with only the quoted header lines added; re-review and
  re-stamp them, the text needs no change.** Tables fed by such a UNION get corrected column sources.
- **Fix (parse): a scheduler parameter whose value is a dotted name now binds in a table name.** With
  `meta.task_sql` and `meta.task_parameters`, `INSERT … ${db}.t` and `FROM ${db}.src` were bound only when the
  value was a plain identifier, so a value such as `cat.db` left the table id as `${db}.t`: no metadata, an
  `input_incomplete` result, and a packet named `${db}.t`. A dotted identifier is now bound like a plain one; the
  existing check still undoes a binding that leaves a name of more than three parts, a number, a reserved word or a
  worse parse. **Tables read or written through such a parameter get their real names, so packets of templates with
  dotted values are renamed and their neighbours' packets change**; a corpus whose task SQL already has the values
  substituted is unchanged.
- **New (packet): a column summary says which part is the metadata comment; an intermediate write's FULL JOIN is
  explained where the table is read through it.** A table card's column summary is 「<注释>：<写法>」, and packet.md
  printed it unlabelled in 「生产任务怎么写这些列」 and in a source table's reader columns, so a metadata comment read
  as the tool's account of the SQL. The comment now travels beside the summary (`comment` on those packet.json
  items, taken from the card, not re-cut from the text), and packet.md prints 「元数据注释原文「…」；写法：…」; a
  summary that does not open with its comment is printed as it was. The 「经同任务中间语句读入」 pointer of §3 now
  carries the intermediate statement's `outer_branches` (on the `via` item of packet.json) when its FULL JOIN is in
  the layer that writes that table (`write_layer` on the profile's branches): the root scope of a single
  `SELECT … FROM … JOIN … WHERE`, one join, no other clause, no subquery in the WHERE. When other statements of the
  task also write that table, the pointer says their rows are not covered. It is a pointer, not a rule of this
  table: `lineage.rules` is unchanged, so checks 5 and 10 hold no document to it. **Tables whose producer columns
  or reader columns carry a comment get a new `packet_digest`, so their documents read `packet_stale`**; for most of
  them only the new field differs, and a re-review needs no change to the text.
- **New (profile, packet): what a FULL OUTER JOIN's own WHERE keeps of its three kinds of row.** A FULL JOIN said
  only 「任一侧无匹配都保留，对侧字段为空」, also where the WHERE of the same layer drops a kind (a change table's
  `WHERE c.k IS NULL OR (… h.hd <> c.hd)` drops every row only on the `c` side). The profile now reads that WHERE in
  three-valued logic for each kind -- left only, right only, matched -- and publishes `outer_branches`
  (`left_aliases`, `right_aliases`, `left_only` / `right_only` / `matched` = `kept`, `dropped` or `conditional`,
  optional `null_key_kept`, `decided_by`) on the join rule of semantic.json and on the packet's join rule, where
  the 说明 column reads 「经 p3 后：只在 h 侧有的行保留；只在 c 侧有的行丢弃（c 侧连接键为空的行除外）；两侧都有的行按条件取舍」.
  With `outer_branches`, the rule's `null_semantics` and semantic.md's 「关联：」 line say that sentence instead of the
  join type's. Published only when it can be proven: each side of the FULL JOIN is one input (a table or a
  subquery, not a join result) and no other JOIN is in the layer; a WHERE column's side is the contract's binding
  of it, and a column bound to neither input is read as unknown; only a bare `l.k = r.k` key of the ON counts as
  non-null on a matched row. 「保留」 means passing the WHERE (and QUALIFY) of that layer; a HAVING, an outer query
  or a later statement may still drop the row. LEFT / RIGHT JOINs are unchanged. **Tables with such a join get a
  new `packet_digest`, so their documents read `packet_stale`**; re-review those tables when convenient (S8/S9).
- **Fix (packet): two days of a full table read side by side are no longer a single full snapshot.** An input read
  with separate equalities on its day partition column at different values (`dt = '${d2}'` in one subquery,
  `dt = '${d1}'` in another, as a change table comparing yesterday's and today's snapshot does) was
  `partition_read: equality`, `full_snapshot: true`, and check 9 failed `refresh.time = incremental` on it.
  Partition conditions are now read one way, per column (`partition_values_by_column`), for `partition_read`,
  packet.md's fixed-partition text and the batch values of date shapes. An input's day columns are its partition
  columns named `dt`, `ds`, `pt` or `p_date` (the names the tool already reads as a day partition); with none of
  those, every partition column. A day column at more than one value is `multi_equality` (`full_snapshot: false`).
  Behaviour changes:
  - equality → multi_equality: several equalities fixing a day column to different values (the case above), and two
    statements of one task each reading their own day; check 9 no longer fails `incremental` there, including a
    full snapshot that LEFT JOINs yesterday's copy (a day-over-day table) -- the fact, two partitions read, is true.
  - multi_equality → equality: one day of `dt` / `ds` / `pt` / `p_date` read beside several values of another
    partition column written as an IN list or an OR (`dt = '${d1}' AND src IN ('x', 'y')`, a source or batch
    slice): one day's copy, as the same slices written as separate equalities already were; check 9 now fails
    `incremental` there. Known limitation, locked by a test: an hour or month level beside `dt` is read as such a
    slice too.
  - packet.md's 「读 N 个固定分区」 lists only the values of the day column read at several values, not a source or
    month value beside them.
  **Tables with such an input get a new `packet_digest`, so their documents read `packet_stale`**; re-review those
  tables when convenient (S8/S9). A later batch carrying old documents sees the same change.
- **Fix (catalog): the question board no longer stalls on a large catalog when a pending file is given.** Any
  pending text, even an empty file, made the pending report build the full search index, and that index re-walked
  every attribute for every code set. The service passes the pending file's text on every `/api/questions` call, so
  with `--pending` the business overview page could wait minutes. `CatalogView` now indexes `attributes_coded_by`
  and `columns_translated_by` once per view (same answers, same order), and the pending report builds the search
  index only when it has lines to check. Search and catalog pages that ask about every code set get the same saving.
- **Fix (profile, packet): JOINs under an aggregate are judged; a GROUP BY below a projection proves the right side.**
  - `fan_out_risks[].path = anchor` changes meaning: it is now every JOIN in the input subtree of **any** aggregating
    scope (GROUP BY or an aggregate function, the same test the stage's aggregate action uses), not only the
    subtree of the aggregate a metric anchors to less that metric's grain path. JOINs that read 「位于聚合 … 之下：
    …工具未判定」 or 「在 pN 右侧内部」 while feeding an aggregate get a verdict. The enum is unchanged.
  - A right side that projects from a scope grouped by the join keys (`(SELECT a.k … FROM (… GROUP BY k) a) r`) is
    `safe`, its reason 「右侧取自 <scope> 按 … GROUP BY 的行，键集原样传到右侧并被连接键覆盖」. A bare column with an
    inline `/* */` comment is no longer read as derived.
  - packet.md: an `anchor` verdict reads 「（位于聚合 X 之下，不复制输出行）」 when safe and adds
    「右侧未证按连接键唯一：聚合前的行可能重复」 otherwise; an `argument` verdict keeps its old sentence.
  **Tables with such a JOIN get a new `packet_digest`, so their documents read `packet_stale`**; re-review those
  tables when convenient (S8/S9). A later batch carrying old documents sees the same change.
- **New (lineage contract): `row_expansion` logic block.** A construct that makes one row several -- a SELECT-list
  generator (`subtype` = its name, per Spark 4.0.0's `FunctionRegistry`: explode, posexplode, inline, stack,
  json_tuple, variant_explode and their `_outer` forms), a `TRANSFORM … USING` script (`transform`) or an UNPIVOT
  (`unpivot`) -- gets one block. A new `logic_type` value; `schema_version` is unchanged, and a statement with such
  a construct gets a new `pattern_signature`. The profile reads it everywhere a layer that adds rows matters: a key
  proven below it is not carried up (JOIN fan-out, the lower GROUP BY and `row_number() = 1` proofs), a scope that
  groups then expands is not keyed by its GROUP BY, ROOT's GROUP BY / `rn = 1` does not survive a SELECT-list
  expansion, and a ranking below ROOT does not survive an UNPIVOT on ROOT. Previously such shapes could read
  `safe` / `proven`. A custom table function is not recognised (known gap).
- **Fix (packet): partition reads are judged on the parsed condition.** `partition_read` counted characters, so
  equalities on one partition column joined by OR (`dt = '${d}' OR dt = '99991231'`) read as `range`, and
  `dt = '…'` beside `NOT src IN ('a', 'b')` read as `multi_equality` with `'a'`, `'b'` listed as fixed partitions.
  Now an equality is a top-level `bare partition column = a literal, a parameter or a day computed from constants`;
  an OR of such equalities on one column is `multi_equality` (「否（读 2 个固定分区 …）」); `NOT`, a function
  around the partition column, `IS NULL`, `LIKE`, an OR with another column or a bound, and a side that reads a
  column are `range`; a comment inside the filter no longer turns an equality into a range. Known limitations,
  locked by tests: a one-to-one function around the column (`CAST(dt AS STRING) = …`, `TO_DATE(dt) = …`) is read
  as `range` too, and an unquoted parameter (`@dt`) is listed as `${dt}`. `full_snapshot` and check 9 read the
  same verdicts. **Inputs read this way get a new `packet_digest`, so their tables' documents read
  `packet_stale`**; re-review those tables when convenient (S8/S9).
- **Fix (packet): an INSERT with no PARTITION clause into a partitioned table names its partition columns.** 4.3
  said 「—，—，无分区值」 and the partition columns' `producers[].role` was `constant`, `attribute` or even
  `measure`: the lineage records the clause as written and names no partition column, and the profile reads only
  the lineage. `semantic packet --schema` now hands the target metadata's partition columns to the profile
  (`build_semantic_profile(..., target_partitions=)`, optional), which reads such a write as `mode: no_clause` once
  `target_field_binding.status` is `applied`. 4.3 says the basis per binding: 「取值按 SELECT 与目标表列的位置对应推定
  （Spark 的写入规则，工具未在引擎上核对）」 by position, 「取值按 INSERT 列清单对应」 by the column list; unbound, it
  takes no value by alias and says 「取值未知」 (`unbound_columns`). Three outputs change: 4.3 and
  `lineage.partition[]` (new `mode` `no_clause`, optional `binding`, `unbound_columns`), the partition columns'
  `producers[].role` (now `partition`; a MERGE's too), and the candidate keys, which now leave the partition columns
  out as a dynamic PARTITION clause does. The lineage contract is unchanged; `describe`, `tables`, `ontology` and
  `catalog` hand no metadata and are unchanged. **Every table written this way gets a new `packet_digest`, so its
  document reads `packet_stale`**; re-review those tables when convenient (S8/S9). A later batch carrying old
  documents sees the same change.
- **Changed (packet): another table's own column algorithm is counted, not listed.** Under a table, a constraint
  from a table with no lineage relation to it that is a `derivation` on the concept drafted from that one table
  says how *that* table computes one of its columns; it read like a second formula for the same thing. It is now
  counted in `constraints_unrelated_derivations` (an integer beside `constraints_unbound`) and the unrelated
  segment ends with how many were left out. Filters, thresholds, uniqueness and every other kind stay listed, as do
  derivations from several tables, upstream, downstream or this table's own. Nothing is left out when either
  table's lineage evidence names a table without its database. The concept pack, concept page, `catalog query` and
  `scopes.md` list everything as before; `doc_format` is unchanged.
- **New (ontology runbook): `relation_without_carrier` in `catalog_check.py`.** An association or composition
  whose two ends have tables of their own while no foreign identifier column links them rests only on its
  definition. S10g reports it; fix the binding, drop the relation, or clear it with
  `<relation id> carrier skip: <reason>` in `catalog_changes.md`.
- **Fix (ontology runbook): an event's table pointing at another event no longer asks for a participant.**
  `missing_participant` told the drafter to list the other event as a participant, which `catalog validate`
  refuses (only an entity or a role can be one), and no relation between the two events cleared it, so the only
  way out was rebinding the column as a plain attribute and losing the link. Such a column is now
  `event_reference_without_relation` in `catalog_check.py`: draft an association (or composition) between the two
  events, or clear it with `<db.table.column> link skip: <reason>`. A role among the participants now counts for its
  player's identifier, and `code_attribute_without_relation` on an event's table asks for a relation, not a
  participant, when the column names another event. Known limitations: one role of an entity among the
  participants passes every column holding that entity's identifier; one relation between two events clears every
  column naming the other. A catalog whose drafter already rebound such columns as attributes does not get the
  link back by itself: rebind them as foreign identifiers and draft the relation in the next rework.
- **New (catalog): `fk_without_relation` and `duplicate_attribute_name` warnings.** `catalog validate` warns when
  a column holds another concept's identifier while no relation (an event's participation included) joins the two
  concepts, one warning per pair listing the columns; and when two attributes of one concept have the same name
  (NFKC, trimmed), one warning per group saying whether the definitions are the same. Both report only.
- **New (catalog pages): a relation row says what carries it.** An association or composition row on a concept
  page ends with its carrier columns (「承载列：…（n 个）」), or says no column links the ends, or that an end has no
  table. The "does this column carry this relation" judgement is shared by validation, the page and
  `catalog_check.py`, and a test keeps the three the same.
- **Fix (validate): check 5 cites a subquery filter whose projection `qualify` named.** SQLGlot's `qualify` names
  every unaliased projection of a subquery after its output name, or `_col_<position>` when it has none, so the
  lineage renders `NOT EXISTS (select 1 from …)` as ``NOT EXISTS(SELECT 1 AS `1` FROM …)`` and a scalar
  `(select avg(x) from …)` as `(SELECT AVG(x) AS _col_0 FROM …)`. Check 5 only dropped `col AS col`, so quoting the
  script cited nothing and quoting the packet was "not in the task SQL". Its comparison form now drops every alias
  `qualify` would have written itself; an alias that renames (`1 AS flag`) stays. Lineage, packets and
  `packet_digest` are unchanged; a check 5 result can only go from fail to pass.
- **Fix (packet): a long UNION column's steps cell says each branch.** 4.1's 「计算步骤」 drops direct projections, so
  a branch that only reads a column vanished and the cell read as if every row held another branch's constant
  (「计算步骤：常量 ''（略去 …）」). `producers[].union_segments` now records where each branch's steps are, cut
  from the contract's scopes and step types, nested for a branch's own union. A cell that would say 「计算步骤」
  says 「按分支：分支 b01（…）：…。…」 instead. Other cells, `literal_outputs` and the document schema are unchanged.
  **Every table with a cut column gets a new `packet_digest`, so its document reads `packet_stale`**; re-review
  those tables when convenient (S8/S9). A later batch carrying old documents sees the same change.
- **New (catalog): `relation_cardinality_reversed` warning.** `catalog validate` warns when an association or
  composition relation's cardinality is exactly the reverse of the foreign identifiers that carry it: concept A's
  tables bind B's identifier, B's bind none of A's, so each A has one B, yet A's end says `1` / `0..1` and B's
  `0..*` / `1..*`. Bindings that name the relation with `relation` decide alone. A foreign identifier held only on
  the "one" side (a wide table's "latest such-and-such") warns too; the message says to read the definition. T5
  and the catalog docs now spell out how to read each end, with an example.
- **Changed (ontology runbook): drafting is judgement, not generated content.** T1, T5 and T6 say not to write
  programs that generate document columns, catalog entries or fragment bindings, nor to fill many columns with one
  sentence pattern. S10e says a merge conflict goes back to T6, never to a script that picks one side.
- **Fix (ontology runbook): T3 is self-contained.** The re-review template sent the reviewer to T2 for its start
  commands, front matter and self-check, but T2 is not on the list T3 lets it read. They are written out in T3.

## 0.27.0
- **Changed (service): requires `scope-lineage>=0.27`.** The ask panel scopes its search to concepts and records a
  gap as a term; both arguments are new in the core package.
- **Changed (collaboration template): fixes and a fuller spec from a three-domain rehearsal.** The template under
  `examples/ontology-collab-repo` (not part of the package) was run on a local GitLab with three domains and 13
  merge requests. A moved file now counts for both its old and new path in `reviewers.py`, `approval_check.py` and
  `reports.py`. The gate reports why GitLab would refuse a merge (open threads, behind `main`, conflicts). A rebase
  that only grows the report's not-counted notes keeps approvals. `resolve_shared.py` takes a later commit's version
  of an entry an earlier commit of the same round created. `check_export.py --head` reads the changes file from that
  commit. The spec gains a reconfirm line for changed confirmed entries, an export script, a table move in four
  steps, the release in seven steps, and a check of imported documents on day one.
- **Fix (ontology runbook): a later batch keeps the catalog the owner confirmed.** Appendix E's S10 started from an
  empty catalog when no starting point was named, which drops what the owner confirmed in the previous catalog. Now
  a later batch starts from the previous run's `merged/` (new appendix E2.8):
  - `scripts/batch/redraft_set.py RUN PREV` lists the tables drafted again: a table is drafted again when it is new,
    when its document's body changed since it was carried, or when it has no representation. Every other table keeps
    its representation, including tables that neither batch lists (another domain's).
  - It also carries the previous batch's skip lines, except those for what is drafted again.
  - S10a goes A when only new tables come in and C otherwise; S10b and S10c take the redraft list, and T5 is told to
    leave the other tables out of the group plan.
  - In incremental mode T5 no longer edits a confirmed entry in place; it writes a `suggest` line instead.
  - `scripts/batch/confirmed_kept.py` runs after S10e. It reports a confirmed entry that changed or went missing,
    and a kept table whose representation changed. A list that only grew on a confirmed entry is listed, not
    reported.
  - `load_tables` in `runlib.sh` takes an optional list file.
- **New (ask): the SQL check names the question's items the SQL left out.** Once `choose` has run, `check_sql` in
  the panel adds 「问题的各项」: each 筛选 or 时间 item whose chosen column is not in a condition of the SQL (WHERE,
  JOIN ON, HAVING, or a CASE WHEN / IF condition), and each 分组 item whose column is not in GROUP BY. Items with
  nothing found, items kept from the last answer, and references that name no column are not judged. A new
  `plan` needs a new `choose` before this check runs again. `query_facts` marks a reference inside a CASE WHEN / IF
  condition with `condition: true`.
- **New (catalog search): scope to concepts.** `catalog search --concept <id>` (repeatable), `concept` on
  `GET /api/search`, and `concepts` on MCP and the ask tool keep what belongs to those concepts; with `--table`, what
  both keep.
- **New (ask): the panel answers in steps it checks.** The model plans first (`plan`: the question's kind and the
  things to find, each with an id); each search names the item it is for, and the third search for one item says
  what is left; `search_catalog` takes `tables` to look only at what lives on given tables, and the walk searches
  each filter twice (whole catalog, and on the measure's tables). Before the first `catalog_context` or
  `check_sql` the model calls `choose`, which lays the candidate tables against the items already matched to
  columns. A search hit found by one of the object's registered names (a term or a synonym) says so. The SQL check
  reads a partition value's format from the partition column's own definition when no literal shows it.
- **New (ask): batch 4 -- conflicting conditions, a table that cannot answer, a question too vague to start.**
  - The walk answers conflicting conditions (one column asked to hold two values at once) both ways and asks which.
  - A table or layer the asker names that cannot hold what is asked for is swapped on the first turn too, and the
    answer's first sentence says why and what the count now covers.
  - A question that names neither a number nor a thing to find is answered with one question and 2-3 options from
    the catalog and no SQL: the `plan` kind `先澄清`, whose items may be empty; the steps view's top line reads
    「先回答上面这个问题」.
  - A code value the asker typed that the catalog does not list is kept: `check_sql` in the panel adds that the
    value is the asker's and asks for it to be confirmed against the listed values (the CLI message is unchanged).
- **New (catalog pending): a gap can be typed as a term.** `catalog pending add --gap-type term` (and `gap_type` on
  `POST /api/pending` and MCP `add_pending`) records an asker's word for a catalog object; `list` carries `gap_type`
  on such an item only. The ask page offers it under an item found only approximately (the asker trims the prefilled words to their word first), and the question board
  labels such items 「待确认的说法」. The catalog's `terms` stay the owner's to change.
- **Changed (ask walk): a state the question names is a condition.** When a word in the question is the meaning of a
  code value, the walk puts that value in the main SQL instead of listing it as an alternative under 「假设」. The skill
  copy and the service copy are the same file.
- **New (service): more SQL shapes read as sentences in the reasoning view.** These shapes now have sentences:
  conditional aggregates (SUM / COUNT / COUNT DISTINCT over a one-branch CASE or IF), OR, more latest-partition forms,
  comparing the first N characters of a column, a negated value, GROUP BY COALESCE, `COUNT(1)` and a constant in
  brackets. A shape no template takes whole still falls back to its own row.
- **Fixed (service): reasoning view.** Three fixes:
  - a WHERE column named like a SELECT alias stays the source column;
  - a ROW_NUMBER inside a CASE is no longer counted twice;
  - a SQL comment is no longer read into a value or taken as a placeholder.

  `MAX` of a non-measure column now reads as the largest value.
- **New (service): the ask trace keeps what the model said before its tool calls.** A `turn` line has `says`: the
  model's text in a turn that ends calling tools (`""` when it said nothing); null on other turns, whose text is the
  answer already on the `run` line.
- **New (ontology runbook): `catalog_check` reports `metric_evidence_unbound`.** A metric with a `measure` whose
  `evidence` names a column (`db.table.column`) that is not bound to that measure -- bound to another attribute, or
  to none -- is reported, with the attribute it is bound to and the columns that do carry the measure. The metric
  and the column bindings are written in different steps; a reader answering from the catalog is led to the
  measure's columns and never to the one the metric was written from. Evidence on a table the catalog does not
  hold, evidence that is not a column, and metrics with no measure are not compared. S10g lists the rework.
- **New (ontology runbook): add a batch of tables after delivery.** Appendix E of the `scope-lineage-ontology`
  runbook and the scripts under `scripts/batch/` take a later batch of tasks (new tables, edited tasks, a re-export)
  into a new run without redoing the tables nothing touched. `merge.py` merges the batch onto the previous run's
  tasks and stops on a likely re-export artefact (`suspect_export`, `--confirm-export`); `build_run.sh` builds a run
  that records its inputs and identity (`inputs.json`); `carry_over.py` moves the documents (recording each body
  before copying, so a rerun after a stop still treats them as carried); `classify_docs.py` gives each table one piece
  of work (`move_record`, `restamp`, `rewrite`, `recheck`, `retire`) from the run its document was written in;
  `restamp.py`, `recheck_prepare.py` / `recheck_finish.py` do the mechanical parts; `doc_runs.py mark` records a table
  only when its review in this run covers the current document and packet and the work asked for was done.
  Appendix F lists the stops and refusals. A run built by the current steps (no `inputs.json`) is told to be rebuilt
  this way, with its documents rewritten. The review templates T2/T3/T9 write `reviewed_run_id` in such a run
  (`runlib.sh` gains `slpy` and `batch_run_id`), `next_step.py` asks for `mark` before S9 in a run with `inputs.json`,
  and `run_map.py` knows the new files. Runs without `inputs.json` behave as before.

## 0.26.0
- **Changed (service): requires `scope-lineage>=0.26`.** The redesigned catalog page filters lists in the core
  package, and the ask views read source-table documents.
- **New: source tables get table semantics.** A table that tasks only read and no task in the corpus writes can
  now be packed (`semantic packet --only <table>`), written, validated, reviewed and rendered like a written table.
  Its packet (`"kind": "source"`) has its metadata and, per reading task, the columns read, the reader's rules on
  it and the columns written from it. A table no task reads is packed from its metadata alone when named (an
  ontology input on the owner's list; the summary says `metadata only`); packing refuses a name neither the corpus
  nor the metadata knows, a table its card says another batch writes, a source table without metadata, and a
  table some task's SQL writes while the lineage has no such write. The ontology runbook turns the owner's table
  list (plain or CSV) into `tables.txt` with `scripts/tables_from_list.py`. A source document says
  `"kind": "source"` and has no `task` / `tasks` / `steps`; validation keeps its numbered checks and judges a few of
  them for a source (no rules, upstream or lineage sources, no proven grain, a scope never inferred from readers,
  code values only from comments and confirmations). `catalog digest` marks it `Source table` and the draft summary
  counts source tables apart from unwritten ones. `catalog context`, the page, the ask process view and the walk say
  a source table has no task writing it; a table without a document now lists its readers from lineage under
  「## 下游」 and says no task in the lineage writes it. Prompts: `table-semantics-prompt@18`, with matching review and
  fix prompts; the ontology runbook lists source candidates (`source_candidates.tsv`) in S3 and says how a source
  table is represented in the catalog. Packets of written tables, and the default `semantic packet` run, are
  unchanged. A tool older than this release refuses a `kind: source` document as a schema error; the service
  needs a core package that knows source tables.
- **Fixed (ask page): a conversation reopened from the history shows its answers as a live answer does.** A turn
  read back from the ask store was shown as its raw answer text. A finished turn's record now also keeps its
  answer view (SQL, brief, process view, memory event, placeholders and usage), and the page draws a stored turn
  with the same parts as a live one: how it was answered, conclusion, SQL, tables and joins, conditions,
  assumptions, placeholders, the mark bar and the usage. A turn recorded before this keeps no view; it gets the
  SQL and the brief read from its answer text, without process view or usage. A stored turn has no raw tool
  results, so its process steps have no 「看原始结果」.
- **Changed (ask page): the send keys are written out, and 新对话 moved away from 提问.** The page says
  「Ctrl + Enter 或 ⌘ + Enter 发送」 beside the send button (both keys send on every system, as before). 提问 and 停止
  take the same place, one shown at a time. 新对话 sits above the history list, outside its fold. The question
  limit is in the box's placeholder; the note under the box shows only from 80% of the limit.
- **New: three binding checks in `catalog_check.py`.** Each is counted and has its own skip line in
  `catalog_changes.md`. `binding_kind_mismatch`: a code column (`*_code`, `*_no`, `*_id`, `*_cd`) bound to a name
  attribute, a name column (`*_name`, `*_nm`, `*_desc`) bound to a code attribute, or a name column bound as an
  identifier; an attribute's kind comes from the last part of its id and the ending of its name, and nothing is
  reported when either side's kind is unknown or the two clues disagree (`<db.table.column> kind skip: …`).
  `columns_share_attribute`: two or more columns of one table bound to one attribute through the same `via` (or
  none) and the same `holds`, one finding per group; columns told apart by role (different `via`) and a code column
  beside the column holding its meaning are not reported (`<db.table.column> shared skip: …` on any column of the
  group). `column_spells_other_identifier`: a column bound as identifier Y whose name is in another identifier's
  `spellings` and not in Y's (`<db.table.column> spelling skip: …`). A column already reported as
  `code_attribute_without_relation` or `attribute_beside_foreign_identifier` is not reported again, and a code
  column counted by `binding_kind_mismatch` leaves the uncounted list. `ontology.json` carries no column comment,
  so a column's kind comes from its name only. Runbook S10g lists the three.
- **Changed (ontology skill, S12): an answer backed by a platform query stays within the partitions it read.**
  The confirmation write-back step already said an observation entry describes only the partitions and the day the
  query read. The same now holds for a free-text `question:` answer written from a query result: it names the
  partitions, the day and the counts, does not turn one observation into a general rule or a general reading
  instruction, and a pattern is only stated after a second, non-adjacent partition was checked.
- **Changed (ask walk): comparing two points in time leads with two snapshots even when the table offers a
  previous-period column.** When a table also has a ready-made previous-period, difference or period-over-period
  column whose definition the catalog leaves open, the answer's main SQL now still subtracts two separately
  aggregated snapshots, and the ready-made column goes only into a cross-check with its open question cited -- also
  when the table semantics' 「适用」 line names that column as the way to do it. Before, the walk asked for both
  writings without saying which leads, and an answer often led with the undefined column. Table semantics written
  with `table-semantics-prompt@17` already avoid such a 「适用」 line; this covers catalogs written before it.

## 0.25.0
- **Fixed (service): the ask store works on Windows.** Since 0.23.0 every saved conversation called `os.fchmod`,
  which Windows does not have, so every question on the ask panel failed with `internal` (`AttributeError`) and
  left an empty `.tmp-*.json` in the store. The call is gone (the temporary file is already created readable by
  its owner only on POSIX), and a save that fails for any reason now removes its temporary file. The check
  whether another process still answers in a shared store used `os.kill(pid, 0)`, which on Windows sends
  Ctrl+C or terminates that process instead of probing it; on Windows it now looks the process up.
- **Fixed (service): a conversation that could not be written says so.** Windows refuses to replace a file another
  process holds open (a page and an MCP server reading the same record), and a failed write was only logged, so
  the asker never knew the answer was not in the history. Replacing is now tried again for about two seconds on
  Windows; if the record still cannot be written, the turn's `finished` event carries `store_problem` (the page
  shows it under the answer, an MCP `ask` reply passes it on), and a rename, mark or delete answers 503
  `not_saved` instead of 500 `internal`.
- **Changed (catalog): an entity whose only own tables are state-history tables lists them.** After 0.24.0's
  fallback (summary and identifier-map tables), an entity the catalog sees only through state-history tables still
  showed an empty 「数据在哪」. As a last resort those tables are now listed, each marked 「状态历史表」, and they
  drop out of the 「另有 N 张表」 count. An entity with a core, extension, summary or identifier-map table is
  unchanged (its state-history tables are not added beside them); intermediate and dependent tables are never
  listed there.
- **Fixed (contract): a JOIN ON / WHERE that pins a constant row set's columns filters its rows (L3-b).** Since a
  multi-row `VALUES` keeps every row, a field reading it under `LEFT JOIN dict g ON a.status = g.code AND
  g.kind = 'TypeA'` still traced to the rows the condition rules out. The reading source ref now carries
  `row_filter: {scope, rows, conditions}`, and `root_source_fields`, `end_to_end_lineage`, the reading output's
  `expression_resolution.generated_sources` and its `expanded_expression` keep only the kept rows' values
  (`('Zero', 'One')` instead of `('Zero', 'One', 'Nil')`); the row-set scope still lists every row. Only top-level
  `AND` conjuncts `<alias>.<col> = <literal>` / `IN (<literals>)` count, ON conjuncts only on a side the join
  does not preserve, and whatever cannot be decided statically (another operator, a cross-type comparison, a
  non-literal cell, `RIGHT` / `FULL` joins) keeps every row. A condition no row satisfies keeps every row and
  adds a `constant_row_filter_matches_no_row` warning. A pin filters only the refs bound in its own `SELECT`: a
  scalar or `IN` subquery that reads the set again sees every row, while a correlated reference to the outer
  alias stays filtered. A read through a hop that is itself filtered counts only the hop's rows. The semantic
  profile restates the filtered rows only when they agree with what the field traces to (not, say, when another
  `UNION` branch reads every row), and still publishes no `value_domain` for such a field. A `UNION ALL`
  dictionary is not filtered. `row_filter` is declared once in the schema (`definitions.row_filter`) for
  `columns[].sources[]`, `outputs[].sources[]` and `logic_blocks[].fields[]`; lineage-json.md and
  diagnostics-json.md (zh/en) document it and the warning.
- **Fixed (contract): `INLINE` / `STACK` over literals is a constant row set, like a multi-row `VALUES` (L3-c).**
  `SELECT INLINE(ARRAY(STRUCT(...), ...)) AS (c1, c2, ...)` used as an inline dictionary minted every column with
  no source, so a field reading it had `root_source_fields == []` and no generated sources. Each column now takes
  its per-row constants, the expression `(<row 1>, <row 2>, ...)` and the `VALUES` classification rule, and a
  pinning JOIN filter narrows it (L3-b). The same holds for the `LATERAL VIEW INLINE(...) t AS ...` spelling
  (which traced every column to the whole call as one constant), an unaliased `SELECT INLINE(...)` (one column
  named by the call; now one column per struct field, `col1..` for unnamed fields), and `STACK(n, ...)` in a
  `SELECT` list or `LATERAL VIEW` (unaliased: `col0..`). A generator that reads a column, an array that is not a
  literal `ARRAY` of `STRUCT`s of one width, or a `STACK` whose values do not fill its rows keeps the previous
  shape.
- **Fixed (contract): a JOIN key pair's right side carries that JOIN's own alias (L1-c).** Off the self-join
  path, `join_relation_detail.join_key_pairs` matched the two sides of an equality by source id only. When the
  joined source is also read under another alias, an equality naming that other alias became this JOIN's key: in
  `FROM t_a a JOIN t_d b ON a.k1 = b.v JOIN t_d c ON c.v = a.k2 AND b.p = a.x`, the JOIN of `c` listed
  `(a.x, b.p)` as a key with `b` on its right, and a JOIN whose ON names only another alias of its source got a
  key it does not have. A qualified ref on the right must now carry the JOIN's own alias; otherwise the equality
  is a `condition_filters` entry (and a JOIN left with no key is `partial` with `missing_join_key_pairs`, as any
  JOIN without a key is). Unqualified refs, keys across different sources or CTE / subquery branches, and the
  self-join paths are unchanged. No golden output changes.

## 0.24.0
- **Changed (catalog): an entity with no core or extension table lists its summary and identifier-map tables.**
  On a concept page and in `catalog query concept`, an entity's 「数据在哪」 listed only core and extension tables,
  so an entity the catalog sees only through summary or identifier-map tables showed an empty line. Those tables
  are now listed instead, each marked 「汇总表」 or 「标识映射表」 (the overview's `data` items carry a `note`), and
  they drop out of the 「另有 N 张表带本概念的标识」 count. Entities with a core or extension table, events and roles
  are unchanged, and the catalog is not rewritten.
- **Added (skill): a run-directory map.** `skills/scope-lineage-ontology/scripts/run_map.py RUN` writes what each
  item of a run directory is, which step wrote it and whether it is a deliverable, a process file or a setting,
  from one fixed table; it opens with where to look for each use (the three files 问数 needs, with the
  `scope-lineage-service http/mcp` and `catalog search` commands filled in, creating an absent pending file
  first) and lists items the table does not know instead of guessing. S13 writes it to `$RUN/RUN_MAP.md`, and
  the delivery report links it instead of a hand-written file list. A test keeps every `$RUN/<name>` the skill
  mentions in the table.
- **Changed (ask walk): a reference to the previous result keeps its rows.** 「同一批」「这些」「上面那 20 个」 now
  mean the rows of the last answer, its ordering and `LIMIT` / `TOP` / `HAVING` included (as a CTE or
  `IN (subquery)`), with the all-rows reading given as an assumption; 「同样的表」 still means the same query with
  new conditions. Before, a follow-up about 「同一批项目」 usually re-ran the filter over all rows.
- **Fixed (service): `mcp` no longer logs every HTTP request to stderr.** The MCP SDK sets the root logger to
  INFO, which made the model client print a line per request; the HTTP client loggers now stay at WARNING.

## 0.23.0
**Upgrade note:** the ask panel (`scope-lineage-service http --ask`, and now `mcp --ask`) writes every
conversation to disk by default, under `$SCOPE_LINEAGE_HOME/ask/` (`~/.scope-lineage` when unset): the asker's
words, pasted SQL and the answers. Pass `--no-ask-store` to keep them in memory only, as before.

- **Added (service): ask over MCP.** `scope-lineage-service mcp ... --ask` (with the `http` server's `--ask-*`
  options) offers the 问数 page's service to another agent as `ask` and `ask_result`: the same walk, conversation
  memory, service-side check-sql and reference cases, writing to the same store (turns record `via: "mcp"`, and
  the page's history says so). `ask` waits up to `--ask-mcp-wait` seconds (default 45) and otherwise returns
  `status=running` with the ids for `ask_result`; every tool call is reported as progress; a cancelled call
  cancels the run. The answer comes between marked lines, after the rule that the asker sees only the calling
  agent's reply: copy it in full, every SQL word for word. `add_pending(conversation, run)` records an answer's placeholders as the page's button does.
  The catalog tools are left out unless `--with-catalog-tools`. The `scope-lineage-ask` skill now prefers the
  `ask` tool when it exists (pass the asker's own words, pass the answer on unchanged).
- **Changed (service): the page's server and an MCP server can share one ask store.** A question running in
  one process keeps `<id>.running` in the store; the other neither marks it interrupted nor asks in that
  conversation meanwhile, and reads a conversation again when another process changed its file, keeping marks
  and titles made elsewhere.
- **Changed (service): the reference-case rule is stricter.** With no case used or found, the answer writes no
  「参考了案例」 line at all (no 「参考了案例：无」); every difference from a case it names cites this turn's material,
  and a difference it cannot cite is no reason to rewrite.
- **Fixed (service): a question asked after a restart shows as 追问 again.** Whether a run is a follow-up came
  from the previous answer's brief, which lives in memory only, so the first question after a restart lost its 追问
  badge (and `follow_up` read false in `POST /api/ask` and the events). The service now sets it from the turn number.
- **Changed (service): the ask panel keeps its conversations on disk by default.** Without options the record goes
  to `$SCOPE_LINEAGE_HOME/ask/<folder>-<hash>/` (`~/.scope-lineage` when the variable is unset), one folder per
  catalog keyed by the absolute path of its `ontology.json`; before, nothing was written unless `--ask-store DIR`
  was given. The record holds the asker's words, pasted SQL and the answers (directory 0700, files 0600). New
  `--no-ask-store` keeps conversations in memory only; `--ask-store DIR` still puts them elsewhere; the start
  message prints the place.
- **Added (service): conversation history on the ask panel.** A list beside the panel shows every conversation
  (title, number of questions, last update) and opens one to continue it; each can be renamed or deleted, and a
  deleted record moves to the store's `trash/` folder. New endpoints `GET /api/ask/conversations`,
  `POST /api/ask/conversation/title` and `POST /api/ask/conversation/delete`; on a server others reach
  (`--allow-host`) they answer 403 unless started with `--ask-allow-remote`. Records gain two optional fields,
  `title` and `owner` (the local user, recorded only); older records are read and continued as they are.
- **Added (service): mark answers, search the history, and let the model find marked answers as leads.**
  Under a finished answer the asker can mark it 有用 or 确认为标准答案 (with an optional note), or clear the mark;
  the mark is kept on that turn of the record, and the list counts marked answers. A search box above the list
  finds turns of every conversation by their words. A new panel-only tool, `search_cases(text)`, returns at most
  three marked answers of other conversations -- question, level, date, catalog version then and now, and the SQL,
  never the answer text; the preamble tells the model to treat them as leads to check again, never as sources, and
  to say when it used one. Nothing is injected without the tool call. New endpoints `GET /api/ask/search` and
  `POST /api/ask/mark` (403 on a server others reach unless `--ask-allow-remote`); each turn now records the
  catalog version it was answered under. The packaged walk is unchanged: the rule lives in the service preamble.
- **Changed (skills): 问数 is its own skill, `skills/scope-lineage-ask/`.** Its `SKILL.md` triggers on data questions
  against an ontology catalog and holds the walk (`references/catalog-answers.md`, moved from
  `skills/scope-lineage/workflows/`) and the "what is X" reference (`references/catalog-questions.md`, moved from
  `skills/scope-lineage/references/`). It reaches into neither other skill, so it can be installed alone; a test keeps
  it that way and keeps the other two from reaching into it. The `scope-lineage` entry still routes 问数, now to this
  skill, and its description no longer claims 问数 / 取数 SQL. The walk's text is unchanged except two paths and the
  hand-off to lineage impact analysis, which now names the `scope-lineage` skill instead of a file; the service's
  packaged copies follow. Codex: link `skills/scope-lineage-ask` beside the other two (see `docs/en/agent-skill.md`).

## 0.22.2
- **Fixed (service): the ask panel no longer fails as 服务内部错误 on replies, inputs and records of a shape it did not
  expect.**
  - A gateway that leaves a key out of a streamed event (a text / thinking block's `text`, a delta's `text` or
    `partial_json`, a message start's `content` or `usage`, a message delta's `usage`) or sends null there: the
    gateway transport fills it in before the `anthropic` SDK reads it (the entry below covered a null text only).
  - A stream cut mid-way is a `connection` error; a reply that is not a Messages API / chat-completions stream (no
    `event:` lines, a whole JSON body, a delta for a block never started, a data line that is not JSON) is the new
    `bad_response` error. Only the SDK's own "tool parameter JSON" error still means an invalid tool input.
  - Both model seams read with a 300-second timeout (the SDKs wait 600) and close a stalled stream when the stop
    button or the question's time cap fires, instead of waiting on the network.
  - A tool call without an id gets one; one without a name is asked again (`invalid_tool_input`). An empty reply
    (no text, or thinking only) is asked again once, then ends as `empty_reply`; a stop reason the loop does not
    know (the context window, a provider's own limit) ends as `stop_reason` instead of showing a cut answer as done.
  - OpenAI-compatible endpoints: tool-call pieces without `index` stay separate calls; object arguments and list
    content are read.
  - A null optional tool argument reads as left out.
  - A follow-up asked the moment the page sees `finished` reads the state that answer left: the turn's record is
    committed before the run ends, and the status changes with the `finished` event in one step.
  - A stored conversation of a shape this build cannot read opens read-only instead of failing; an unexpected
    error in an HTTP handler answers 500 `internal` instead of dropping the connection.

- **Fixed (service): the ask panel no longer fails on a gateway that streams a null block text.** A gateway
  (`base_url`) that starts a streamed text or thinking block with `"text": null` / `"thinking": null` (or sends a
  null delta) made the `anthropic` SDK fail adding the first delta, and the panel showed 服务内部错误 (`TypeError:
  unsupported operand type(s) for +=: 'NoneType' and 'str'`). For a gateway model the service now gives the SDK its
  default HTTP client over a transport that turns those nulls into `""` before the SDK reads them; other events and
  the official API are unchanged.

## 0.22.1
- **Added (example): `examples/ontology-collab-repo/`, a GitLab repository template for several people building
  one catalog, one business domain each.** It holds the collaboration spec (in Chinese), an offline CI pipeline for
  GitLab free tier, and standard-library scripts: who must approve a merge request (by file and by the entries it
  appends to in shared files), an add-only check against the starting commit, per-entry merging of shared-file
  conflicts, local report fingerprints, and a merge gate the merger runs from their own machine. Unit tests run with
  `python3 -m unittest discover -s tools/tests` inside the template. Install packages and skills are not included;
  `vendor/README.md` says how to fetch them for a given version.

## 0.22.0
- **Changed (prompt): the catalog drafting template T5 leaves values already in the catalog alone.** A new section
  at the head of 「写什么」, for both modes, says what may be added to an entry the starting catalog already has (a new
  spelling, a rule number and table on a constraint's `rules` / `evidence`, an attribute or identifier on a concept)
  and that none of its existing values (`notes`, `definition`, `expression`, `scope`, `name` …) is rewritten,
  extended or removed, nor a descriptive field it lacked added. In new mode, a mismatch with the digest or a sentence
  the drafter wants to add becomes one line `<file> <id> suggest: <change>；依据：<where in the digest>` in
  `catalog_changes.md`, counted in a new 「建议」 reply line. The incremental section now says outright that none of
  it applies in new mode and that in-place edits are limited to the listed entries. A suggest line clears no
  `catalog_check` finding (only `… skip` lines do); a test pins this.

## 0.21.0
- **Changed (prompt): `table-semantics-prompt@17` keeps `good_for` off columns whose meaning is undefined.** A use is
  not written as "compute with this column" when the material leaves the column's meaning, basis or unit open (a
  question asks about it, or its `meaning` says the material does not say). For ready-made prior-period, difference
  or ratio columns the writer gives the method the material supports (comparing two points in time: one partition
  each, summed and aligned, then subtracted) and names the ready-made column as "undefined (qN), for checking only".
- **Changed (walk): `workflows/catalog-answers.md` step 2 also turns a 注意 note about an unfiltered deletion flag
  into a condition.** When a table's 注意 says the table did not filter its own deletion / invalid flag and names a
  column of this table (`[column:is_deleted]`), the SQL filters on it (value from the column's code set) and cites
  the note, or the answer says why not; a note about a dimension or upstream table's flag, which this table does not
  carry, adds no condition and is only mentioned. The service's copy of the walk changes the same way.
- **Changed (output change of a published command): an event with no event-detail table is still recorded
  somewhere.** On a concept page and in `catalog query concept`, an event's 「记录在」 lists its event-detail tables
  as before; when it has none, it now lists the event's core and extension tables instead of nothing (drafting
  sometimes types an event's own table `core`). Those tables then drop out of 「另有 N 张表带本概念的标识」. Entities and
  roles are unchanged, and the catalog itself is not rewritten: the table's kind is still `core`.

## 0.20.0
- **Changed (output change of a published command): `catalog search` shows a code set's stored values.** A
  code-set hit's summary is now `value=meaning` (`Y=是、N=否`), not the meanings alone; what is searched is
  unchanged.
- **Added (output change of a published command): `catalog context` shows how same-source tables use a column
  whose values it does not know.** A column with no code values of its own (none in its semantics, no code set
  bound) gains `same_source`: other tables reading the same upstream table whose rule SQL compares a column of that
  name with a non-empty literal (table, rule, SQL, the shared upstream, and `ambiguous_with`: the table's other
  upstreams that lineage shows carrying a column of that name too, so the rule may be about them; unambiguous
  entries first, at most five). The text calls it a reference, not the table's definition
  (「同源用法 … 只作参考」). Few columns gain it: most pass-through columns have no sibling filtering them.
- **Changed (output change of a published command): `catalog query` answers terms spelled another way, and says
  how.** When a term matches nothing as given, two exact re-spellings are tried and the result says which one
  answered (`resolved: {term, how}`; the text starts 「原样查不到，按 … 查到」): an id written without its prefix
  (`loan.status` for `attribute` → `attr:loan.status`; `customer` for `concept`), and, for `attribute`, `identifier`
  and `column`, a physical column name (the attributes or identifiers bound to columns of that name, or every
  `db.table.column` with it). Still nothing: `nearest` lists up to three ids or names that look closest, as
  suggestions only (「最像的是（只是建议，没有替你查）」). Exact matches are unchanged. Replaying recorded ask-panel
  calls, queries that matched nothing fell from 27% to the ones naming tables the catalog does not have.
- **Changed (output change of a published command): `catalog context` takes column spellings agents use.** A
  `--column` that is not `db.table.column` (a bare name, `table.col`) goes to the requested tables when some are
  given; a leading `column ` / `列 ` word is dropped in both `--column` and `--columns`. A column still not found
  carries `nearest`, the table's closest column names (「最像的列：…」).
- **Changed (service): `search_catalog` takes kinds it used to refuse.** `kind` for `kinds`; `column` (and plurals,
  `field`) read as their kind; an unknown kind is dropped with a note at the top of the result instead of failing
  the call.
- **Added (service): the process view.** Each answer event carries `process`: one sentence on how the answer was
  reached and, for every tool call, what the step is for (fixed by tool, plus the model's own line when it wrote
  one), what was done, what came back (summarised: hits, each table's row, partition reading and format, rule /
  constraint / open question ids, check findings) and how the result shows in the final answer -- judged by code: a
  table or column the final SQL reads, an id the answer cites, a partition filtered to one value, a check finding
  gone in the next check; what was not used is said plainly. Steps are grouped as 找候选 / 读表 / 写 SQL 并检查 /
  回看. The page shows the sentence above the answer and the steps in a fold, each step's raw result folded under
  it. Context results carry `facts` per table for it. Known limit: an id such as `q1` that two read tables both have
  is marked under both.

## 0.19.0
- **Changed (skill walk, behaviour change of the published skill): two points in time, a missing partition, and
  arithmetic between columns.** `workflows/catalog-answers.md`, step 3: comparing two points in time takes one partition
  per point, sums each and subtracts aligned on the key (never adds the partitions); a ready-made difference column whose
  meaning the catalog leaves open is offered alongside, with the difference said. A target day that may have no
  partition is read as `dt = (SELECT MAX(dt) FROM <table> WHERE dt <= '<day>')`, stated as an assumption. An arithmetic
  relation between columns is a fact only when the pack records it (a derivation rule, constraint or 加工 line); one
  read from wording or names is said to be unproven, with a checking SQL when useful. The packaged copy stays
  byte-identical.
- **Changed (context): three lines say how far the catalog vouches for what they print.** A drafted metric's
  `可加性` reads `additive（目录草拟，未经确认）` (as the unit already does when the material gives none). The `分区`
  line gives the value format when every literal the table semantics compare the partition column with shares one
  date shape (`yyyyMMdd` / `yyyy-MM-dd`), with an example; the JSON partition item gains `format`. The notes of an
  attribute bound to several tables are printed as 「备注（共享属性，绑定在 N 张表上；写的可能是其中另一张表，是否适用于本表
  目录没说）」 and the column's catalog item gains `notes_shared`. `check-sql`'s partition format check and `context`
  share one helper (`render/date_shapes.py`).
- **Changed (skill walk, behaviour change of the published skill): a challenged conclusion the catalog registers is kept.**
  `workflows/catalog-answers.md`: when the asker disputes a conclusion, it is kept and cited when the pack registers
  it (a definition, constraint, rule, code value, column comment or note, conflict notes included), with a separate
  version on the asker's reading if asked; only a conclusion inferred from wording or names is withdrawn as unproven
  with a checking SQL. The earlier wording let an answer back down on a registered definition because it had "only a
  comment". The packaged copy stays byte-identical.
- **Added (check-sql): `partition_value_format` (warning) and `placeholder_value_compared` (info).** `catalog check-sql`
  takes `--semantics DIR`; the service passes its semantics. A partition column (`time_role: partition`) compared to a
  date literal in another shape (`yyyyMMdd` / `yyyy-MM-dd`) than every literal compared with that column in the table's
  semantics document is a warning (silent without semantics, without such literals, or when they disagree). A
  comparison with the placeholder filler `'待确认'` is a note: as written `=` / `IN` match no row and `NOT IN` excludes
  none (and drops NULL rows), so the answer must say so; the filler is no longer also reported as `code_value_unknown`.
- **Changed (skill walk, behaviour change of the published skill): four rules that pushed answers the wrong way.**
  `workflows/catalog-answers.md`: uniqueness that is only unproven (no statement that a key repeats) gets no dedup
  and no placeholder, one 「假设」 line instead; a `'待确认'` filler is explained (what the SQL returns until filled), and
  an exclusion may use a constraint or code set of a table the pack marks 同源 on the same source column, saying where
  it comes from; a challenged conclusion that was inferred (from a definition's wording, a column name) is withdrawn
  as unproven with a checking SQL instead of defended; a metric whose measure table mixes several kinds of numbers in
  one undecided column gets a placeholder there instead of a full sum, and a metric the catalog does not define is said
  first. Step 5 runs `check-sql --semantics`. The packaged copy stays byte-identical.
- **Changed (service): the state card keeps the gaps proposed in a topic.** A 提议缺口 of a valid increment block is
  kept on its topic (once per definition, newest turn, at most 5) and the card lists them on later turns of that topic,
  so the next answer does not treat the definition as settled.
- **Changed (skill walk, behaviour change of the published skill): numbers, code values, open choices and a
  switched main table.** `workflows/catalog-answers.md`, rules for every question: counts about the catalog
  (tables, rules, code values) and thresholds with their comparison words (不低于 / 超过 / 以内) are copied from
  this turn's tool output, never counted or reworded; a count no tool printed is answered 「工具没给数」. A column
  has code values only when the package lists them (「—」 or no list: not registered). A choice the catalog leaves
  open that changes the result (which date column, which amount column, which status values) is listed with its
  alternatives in one 「假设」 line even when one is picked. Switching a topic's main table is said in one sentence:
  why, and what changes in the rows counted. The packaged copy stays byte-identical.
- **Changed (service): the answer says when a new version reads other tables.** When a new 当前版 in the same
  topic stops reading a table the topic's previous version read (both from check-sql; only adding a table, such as a
  lookup join, stays quiet), one line is
  added to the answer: 「这一版换了表：去掉 A，加了 B——取数范围可能变了，上一版是 #n vN。」, unless the answer's
  prose (outside its SQL blocks) already names every removed table. The topic's current SQL keeps its check-sql
  tables; the memory event and the `--ask-trace` memory record gain `table_switch` (removed, added, previous
  version, whether the answer named the removed tables, the line shown).
- **Fixed (service dev tool): `service/tools/ask_driver.py` accepts a conversation id that starts with "-".** Ids are random and some start with a dash, which the argument parser read as an option (the driver test failed now and then). `--conversation ID` is passed as `--conversation=ID` and `show`'s id after `--`.
- **Changed (skill walk, behaviour change of the published skill): catalog claims carry their source;
  placeholders only for real gaps.** `workflows/catalog-answers.md`, rules for every question: each statement
  about the catalog in an answer (which table a rule or constraint belongs to, which column a metric measures,
  whether a table has open questions, what a table reads) names where it was read this turn (`表 · 节 · 规则 r?`,
  `q?`, constraint id) or the state card; with no source it is not stated, or the answer says 「材料没说」; a
  condition's basis on the card was written in an earlier turn and is checked against this turn's material
  before it is repeated. An absence (no open questions, no rules) is asserted only when that section was read in
  full: a package saying 「略去 N 条」 was not, so rerun without `--focus` or say 「未查全」. Step 4: a `待确认`
  placeholder is only for a definition the SQL needs and the catalog lacks; a choice the catalog leaves open but
  the asker can make (whether a stage counts, whether empty values count) gets a chosen value in the SQL and a
  line in 「假设」, not a placeholder; `1 = 1` (or any no-op) is never a placeholder body, and the example no
  longer shows one (`check-sql` still reads such placeholders). The packaged copy stays byte-identical.
- **Changed (service): the state card keeps what code can see and stops passing on unverified bases.** A
  条件's basis carried from an earlier turn is shown as 「上轮写的依据，复述前要在本轮材料里核对：…」 (the
  condition itself stays; a basis citing only 提问者第 N 轮 or 假设 is shown as is). The card always names the
  current topic's tables: a table the SQL reads (from check-sql) that no 表 line names gets
  「表：<库.表>（服务从第 N 轮的 SQL 读出；增量块没写这张表）」. When a turn's increment block is missing or
  invalid, the previous topic fields are kept as before, and code now also records the tables of that turn's SQL
  and the literal values the asker typed that turn which the SQL uses (quoted strings, numbers of three digits or
  more, outside comments, matched as whole tokens) as 「提问者给的取值：第 N 轮「…」」, kept in the topic (at most
  20); the card also says the turn's SQL was not recorded as a version and to `recall(turn=N)` before building on
  it. The page's memory view gains `asker_values`; the preamble explains both card lines.
- **Changed (output change of a published command): `catalog context` names a table's upstream and what
  shares it.** Each table gains `upstream` (text: a `## 上游` section after 目录): the tables it is produced
  from, from the lineage evidence's `upstream_tables` and the table-semantics document's upstream lines, each
  with `evidence` (`lineage` / `table_semantics`), `in_catalog`, the document's `role` and `provides`
  (`--brief` drops `provides`), and `also_read_by` -- the other catalog tables reading the same table (text:
  `- 同源：A、B 也读 <上游表>`); no lineage evidence adds `lineage: false`. Two requested tables reading a
  common table gain `same_source` in their link (`- 同源：两表都读 …`). Only facts the catalog and semantics
  already hold. `doc_format` stays `catalog-context/1`.
- **Changed (output change of a published command): `catalog context --focus` keeps what decides how a
  table is read, and says what it left out.** Under `--focus` a `coverage` watch item, an item naming a grain
  column or citing a `filter` / `dedup` rule, and every open question now stay whatever columns they name.
  The focus line now reads `聚焦 …：另有 N 条注意 / 规则 / 待确认问题未列出（去掉 --focus 看全部）——…` when
  anything was left out, and `…都已列出，没有略去` when nothing was (`semantics.focus.left_out` unchanged in
  shape).
- **Added: `catalog query <O> readers <db.table>`.** Which catalog tables read a table, in the catalog or not
  (from the lineage evidence's `upstream_tables`), each with its concept and the metrics measured on it, then
  the catalog tables reached from those hop after hop (`further`, with `via`), and for a catalog table its
  readers outside the catalog. `catalog query table` (and `readers`) take a bare table name when exactly one
  table has it; a bare name several tables share lists them (`candidates`). The service's ask panel and MCP
  `query_catalog` offer the new kind. The walk (`workflows/catalog-answers.md` and its packaged copy) uses it
  in the impact row, points at 上游 / 同源, and says a pack reading 「另有 N 条未列出」 never supports "none".
- **Changed (skill walk, behaviour change of the published skill): when to ask, and what a pasted SQL
  means.** `workflows/catalog-answers.md`: a term covering several concepts is still answered for each, but the
  answer now opens by saying it found several meanings, lists them, and ends with 「你要的是哪一种？」 (never
  one picked silently). A new paragraph caps clarifying questions at one per question (reminders, the
  record-gap question and page buttons do not count), each saying what is done if unanswered: a
  back-reference (那个表 / 刚才那个 SQL / 第一个问题) with two or more equally fitting candidates gets one short
  question listing them, and one clear fit is named in the answer; a bare 「这个数不对」 asks what number was
  expected and where it was seen, lists likely causes (missing filter, join fan-out, time window, partition)
  and does not change the definition until the asker gives information; 「解释 / 审查这段 SQL」 means the SQL
  the asker pasted unless they name the revised one, with one line saying a revised version exists. The rest
  of the walk is unchanged; the packaged copy stays byte-identical.
- **Changed (service): an answer cut by the output cap is asked once more, concisely.** A turn that ends with
  `stop_reason` `max_tokens` is dropped (its tool calls are not run, as before) and asked again once with an
  instruction appended to the last user message (keep the SQL complete, shorten explanations, do not repeat);
  the page shows a `retry` step (reason `max_tokens`) and `--ask-trace` writes a new `retry` line (`turn`,
  `reason`; `invalid_tool_input` retries are now recorded too). A second `max_tokens` in the question stops it
  as before.
- **Added (skill): a thin entry that routes the request first.** `skills/scope-lineage/SKILL.md` opens with
  "Entry: route the request first": one line naming the branch taken, then 问数 (numbers, tables, columns, SQL
  review → `workflows/catalog-answers.md` with its multi-turn rules), 建设 (加表、建本体、重跑 → the
  `scope-lineage-ontology` skill and its progress script), 看待办 (`catalog pending list`, plus the service's
  open table-semantics questions when it runs) or, when unclear, one short question offering the three. No
  new capability; the existing rules hold (a question never changes the ontology; gaps only with consent).
  `tests/architecture/fixtures/entry_routing.json` holds ten phrasings with their expected branch.
- **Changed (skill walk, behaviour change of the published skill): relative time is resolved against
  today's date, and the multi-turn brief is the increment block.** `workflows/catalog-answers.md` step 3
  item 4 now says to turn relative time (今年、上个月、最近 7 天) into concrete dates in the parameter comment
  (`-- 参数 期间 = 2026-10-01 ~ 2026-10-31（上个月，按今天 2026-11-25 解析）`), with today taken from the
  message's leading `今天：YYYY-MM-DD` line, or, with no such line (Claude Code), from what the model knows,
  saying the date is assumed; dates in the catalog's examples are not "the latest". The multi-turn brief
  gains `话题` (first line: `#n 名称`, or `新：名称`), `SQL角色` (`段1=当前版（改了什么）；段2=备选…；段3=诊断`,
  numbering the answer's SQL blocks), `说法` (`第 N 轮「原话」— 范围：#n；表 …[；SQL：<表达式>]`, only a business
  rule, definition or correction the asker states -- not the question, not this turn's choice of table, column
  or dimension, not a reply to a reminder; with two positive and three negative examples), `提议缺口` (gaps that are not
  SQL placeholders), `条件` bases written as `本体 · 出处 / 提问者第 N 轮 / 假设`, and four optional lines
  (`撤销说法`, `名字映射`, `偏好`, `未决问题`); its other lines and rules are unchanged. One format for both
  paths.
- **Added (service): the ask panel remembers a conversation.** Every question's message now starts with
  `今天：YYYY-MM-DD（时区 ±HH:MM）` from the server clock (read for each question) followed by a **state card**
  that replaces the previous question's brief: the turn number, the catalog version (first 12 hex digits of
  the ontology file's sha256), the topic index with each topic's turn range and SQL versions, the current SQL
  (only the segment the block marks 当前版; versions assigned by code; the answer's `sql` is now that segment
  instead of always the first), its check-sql result run again by code, the topic's tables, joins,
  conditions and assumptions (replaced as a group from the block), the asker's statements copied word for
  word from the asker's message (a quote that is not word for word, or a correction with no statement
  marked, keeps the whole message as a 待定说法), withdrawn statements, name mappings, preferences and the one
  open question. A missing or invalid block leaves the model's fields as they were (the next card asks for
  the block); a topic number the card lacks makes that topic when the line names it (the model's number is
  remembered) and otherwise keeps the current topic, without invalidating the block. The system prompt is
  unchanged between requests; its preamble now explains the card and a new panel-only, read-only tool,
  `recall(turn | topic, version)`, which returns an earlier turn's question, answer and SQL from the record
  of this conversation only (bound by the service). A **guard** adds 「这次没有沿用你第 N 轮说的「X」，要不要
  加上？」 to the answer, once per statement, when a question with a new current SQL in a statement's topic
  (or reading a table in its scope) does not keep it -- kept means its turn is cited in a 条件, 关联 or 表 line,
  or the SQL contains the expression its 说法 line tied to it; 待定说法 and same-turn statements never prompt.
  The next card says the reminder was shown; the model reports the asker's reply as `提醒答复：第 N 轮 加上 /
  不加` (不加 marks the statement 不适用 in that topic; 加上 while still not kept gives one more line), and a
  reply is never recorded as a statement. The card has a budget (`--ask-card-budget N`, default 6,000
  characters): older topics are archived to one index line, then older SQL versions are listed by number and
  note; statements are never archived and past 1,500 characters (待定说法 not counted) the answer asks which
  to drop. Each conversation keeps a full
  record (at most 200 questions); **`--ask-store DIR`** (off unless given, no default place; directory 0700,
  files 0600, atomic rewrites, `schema: "ask-store/1"`, older versions read-only) keeps it on disk with the
  question text (pasted SQL and data included), the answer, every SQL with its role and version, the parsed
  block, the card after the turn and the tool calls' names and arguments (never their results), so a
  conversation continues after a restart; a question running at the restart is marked `interrupted`.
  `--ask-today YYYY-MM-DD` fixes the date for tests. `GET /api/ask/conversation` adds `turns`, `memory`,
  `read_only` and `stored`; the answer event adds `memory` (topic, version, block status, the added lines,
  what is in effect); `POST /api/ask` answers 409 `conversation_full` and `read_only`; `--ask-trace` run
  lines add `memory` (block present / valid, card sizes, archive events, guard lines). The page shows each
  answer's topic and SQL version, the added lines and the statements and assumptions in effect, and draws a
  conversation read back from the store. **Without the new options every other behaviour is as before,
  except that each question now carries the date line and the state card instead of the previous brief,
  the model is offered `recall`, and the answer may end with the guard's or the budget's lines.**
  `service/tools/ask_driver.py send` prints the answer's `memory`.
- **Changed (skill walk, behaviour change of the published skill): gaps are no longer recorded
  automatically.** `workflows/catalog-answers.md` step 6 used to run `catalog pending add` for every
  `/* 待确认：… */` placeholder; it now lists the gaps in the answer's 待确认 part and asks the asker whether
  to record them, and runs `catalog pending add` only after the asker agrees (in a conversation the asker
  says to record; on the service page the asker clicks). Only some agreed: one `--missing … --column …` run
  each. Step 7 and the multi-turn brief write each gap as `未记入 / 已按提问者同意记入 <P>` instead of
  `已记入 <P>`; with subagents, the main conversation (not the subagent) asks and records. `check-sql`'s
  `pending_definition` message now says to record the gap after the asker agrees.
- **Changed (service): the ask panel's model no longer has a tool that writes the pending file.**
  `add_pending` is gone from the panel's tools and from the preamble's command mapping; the preamble says
  the asker records a gap with the page's 「记入待确认」 button and that the model must not claim it recorded
  anything. One click records a gap (the definition box may be left empty). `POST /api/pending` takes an
  optional `unless_recorded`: with it, a `missing` the pending file already names (grouped as
  `catalog pending list` groups, closed items included) appends nothing and answers 200 with
  `appended: 0` and the existing item as `recorded`; the page sends it and says 「已有人记过」. Without the
  field the endpoint appends as before. New core helper `cli_catalog_answers.pending_recorded`. The MCP
  `add_pending` tool stays (its client's own user decides) and its description now says to call it only
  after the asker agrees.
- **Changed (service): an ask-panel question may be up to 20,000 characters** (was 4000), so a SQL can be
  pasted for review; longer is still 400 `bad_input`, now saying to send it in parts. `GET /api/ask/status`
  carries `max_question_chars`; the page shows the limit and, over it, asks for the paste in parts
  (请分段贴) instead of sending (the box no longer cuts a paste silently at a `maxlength`).
- **Added (service): `http --ask --ask-trace DIR` records every ask-panel run, read-only.** Each
  conversation appends JSON lines (`schema: "ask-trace/1"`) to `DIR/<conversation id>.jsonl` (mode 0600,
  one append per line): per model turn its time, stop reason, token usage (and whether estimated), the
  characters of the message list sent, the largest tool result in it and how many there are; per tool call
  its name, arguments, outcome and result size (never the catalog text); per run its status, the error kind
  and the first 300 characters of a provider error, the question and answer text, whether SQL and a brief
  came back, the elapsed time, turns, tool calls and token totals. Off unless given, with no default place;
  a failed write is logged and the run goes on. Without it every response, event and output is byte for
  byte as before. A developer tool outside both packages, `service/tools/ask_driver.py` (standard library
  only), drives a running server's ask endpoints turn by turn (`send`, `show`) for multi-turn evaluation
  scenarios.

## 0.18.0
- **Added: `semantic-confirmations/1` entries take an optional `evidence`, a reference to the platform
  query they rest on** -- `{probe, partition, on, sha256}`: the `question-probes/1` item's id, the partition
  its result read, the date it ran and the probes file's sha256; never the result's rows. `semantic
  confirm` keeps it in the confirmations file and judges nothing by it; the documents gain no key, and an
  entry without it applies exactly as before. New `scope_lineage.semantics.probe_results`: from one pasted
  result JSON (`sql_id, status, run_on, bizdate, sql_executed, columns, rows, note`, cells as the platform
  prints them) `draft_observation` drafts the observation confirmation for the item's `lands` target --
  only when `sql_id` is the item's, `status` is `ok`, `sql_executed` is the item's SQL with its placeholders
  filled in (whitespace aside), the columns are exactly the query's own top-level output columns and the
  fixed columns of its shape, the counts are non-negative integers that agree (`rows` at least 1,
  `duplicate_keys <= keys <= rows`, no duplicates exactly when `rows == keys`; a null count, as an empty
  table returns, is refused), a value set has at most 51 rows and no value twice, and no non-integer cell
  has a contact shape. The partition comes from the item's `partitions` with the values the query ran with
  (`requested` when the result's `bizdate` says it fell back); the item's `filter` and `engine` are carried.
  `evidence_reference` gives only the reference for a result of an item that lands nothing.
- **Added (service): platform results are pasted back on the questions board (`http --probes FILE`).** With a
  `question-probes/1` file each table-semantics card lists its question's queries (SQL with a copy button,
  how to read the result, where it may land, `stale` when the question was rewritten). A result pasted for a
  query that lands is drafted by the core (`POST /api/probe-results/draft`; every number, the partition and
  the query id are shown; nothing is stored) or refused with the reason; 「确认」 with the answerer's name
  (`POST /api/observations`) reads the pasted text again -- 409 when the draft is not the one shown --,
  checks the entry against the document on disk as `semantic confirm` would, and stores it under a new
  optional `observations` key of the answers file (`by` the person who confirmed; one per slot, a later one
  replacing it; `POST /api/observations/withdraw` deletes one). Observations are never overlaid: their slots
  are listed in `unwritten_slots` and marked 「观测未写回」 on the table page, the board lists them above the
  export, and the export (`/api/answers/export`, `answers export`) writes them as observation confirmations
  with `evidence`; a document that holds the value deletes the record. A result of a query that lands
  nothing can back a sentence answer (`probe_result` on `POST /api/answers`, only with `--probes`): the
  record's `source` is `{kind: query, probe, partition, on, sha256}` and its exported `question:` entry
  carries the same `evidence`. No row of a result is kept. The same guards as answers: writes refused (403)
  on a server others reach without `--answers-allow-remote`, pasted text at most 64 K characters. Without
  `--probes` every output is unchanged, and an answers file without `observations` reads and writes byte for
  byte as before. Runbook S12 (and S9b) now say to paste results on the page rather than hand-write the
  entries. The service needs the core's `probe_results`, first shipped in 0.18.0 (its lower bound is raised to it).

## 0.17.0
- **Changed: `semantic probes check` C9 holds a landing query to what it can stand for.** A value set read
  on an input column lands only when the packet's lineage passes that one column through to the target
  (one producer, `sources` exactly that column, no `case_outputs`, nothing `computed_by`, every step a
  direct projection) -- the rule check 3 compares observed values by, now one shared function; a
  condition column or a computed source fails, and the check no longer needs `--docs` for it (it used to
  accept any of the document's `source_columns`). `question-probes/1` items take an optional one-line
  `filter` (the task's own read conditions beyond partitions); a landing query that keeps only some rows of
  a partition -- a predicate on a non-partition column, or a dedup on a window column -- fails without it.
  An own-row uniqueness count over fewer columns than the document's grain warns: a zero proves the grain
  unique, a positive count says nothing about it. T-probes says the same, adds the partition rule for
  questions that read across partitions, and S9b gives the person running the queries three rules (replace
  only placeholders, record errors verbatim, table names as written).
- **Added (runbook): optional step S9b -- platform queries for the open questions.** After S9 an agent (new
  template T-probes, `fill probes … MODE=首写|返工`) splits each open question into sub-questions classed
  `data` / `human` / `corpus` and writes `$RUN/probes/question-probes.json` (`question-probes/1`): aggregates
  only, `LIMIT` at most 50 (51 for a value set), a partition filter with `want` and `fallback` or a
  `full_scan` reason, no sensitive or identifier column's values, `asked` the question's exact text,
  `engine` (default `spark`) and `placeholders` with example values. A sub-question that can land as an
  observation -- the uniqueness of the table's grain or of an input table's join key, a column's value set
  -- uses the fixed output columns (`rows, keys, duplicate_keys`; `value, cnt` with `LIMIT 51`) and sets
  `lands`; the template carries one worked example of each. The orchestrator runs `semantic probes check`
  into `$RUN/probes/check.txt` (the owner's `$RUN/sensitive-columns.txt` is read when present) and sends
  failures back for at most two rounds, then hands the file to the person who runs the queries; one result
  JSON per query (`sql_id, status, run_on, bizdate, sql_executed, columns, rows, note`) comes back under
  `$RUN/probes/results/`, entered as observation confirmations by hand as S12 describes. The tool never
  runs a query. `next_step.py` lists S9b (`[-]` without a probes file) but never makes it current; when the
  probes file is newer than `check.txt`, or there is no report, it prints the check command under the
  checklist.
- **Added: `catalog pending reply` -- the owner's reply to a missing definition, appended to the same
  `catalog-pending/1` file.** A reply is a line of its own (`kind: reply`, `missing`, `reply`, `status`,
  optional `by`, `date`), keyed by the `missing` text the way `list` groups entries; it is not a hit -- no
  count, no question, no date moves. `--status` is `answered` (defined, not in the catalog yet), `resolved`
  or `rejected` (both close the item). Texts must fit on one line (no line break or control character;
  2000 characters, 100 for `--by`), refused with exit 2; a `missing` no entry names is refused with exit 1;
  nothing is written on a refusal. `catalog pending list` shows each item's latest reply and status and by
  default leaves out closed items (new `--status active|open|answered|resolved|rejected|all`); its JSON
  gains `status`/`reply` per item and `replies`/`status`/`closed` only when the file has a reply, so a file
  without replies lists byte for byte as before. A malformed reply line, or one naming no entry, is a line
  that cannot be read (exit 1); older versions read every reply line that way. The service's
  `list_pending` / `GET /api/pending` follow `list`'s default; its question board counts a replied pending
  item as answered and the page shows the reply. The service writes no replies.
- **Added: `catalog digest` carries an answered question with its answer.** A question answered by
  `semantic confirm` used to leave the digest altogether: only `open` questions were listed, so the drafter of
  a catalog saw less after the owner answered than before. Each table now has `answered_questions`
  (`[{id, text, answer}]`, plus `answered_by` and `answered_on` when recorded), printed in `digest.md` as
  `- Answered q1: <question> -> <answer> (<by>, <on>)`. A table with no answered question has no such key and
  no such line, so its digest is byte for byte what it was; a question marked `answered` without answer text
  carries nothing. Only answers written into the documents count: one a browsing page still holds in its
  record file is not read.
- **Changed (runbook): the catalog drafter follows those answers, and confirmation rebuilds the digest.** T5
  takes an `- Answered` line as the owner's answer for that table only: it writes `scope`, `maps_to` and the
  rest accordingly with 「依据 digest Answered qN」 in `notes`, asks no 「待 owner 确认」 on a point already
  answered, and follows an answer in tension with the table's SQL while recording the tension; its reply
  counts the answers used. After S12, a run that already has a catalog reruns S10b (no model) and edits the
  catalog by hand in S10f instead of re-drafting at S10c, then S10g. `next_step.py` sends the run back to S10b
  when a document of the run's tables is newer than `digest.md` or `digest.json`, to S10f (listing the
  digest's answered questions) when `catalog_changes.md` is older than the digest, and to S10g when
  `onto/ontology.json` or `catalog_check.txt` is older than `catalog_changes.md`.
- **Added: structured page answers in the core overlay and the context pack.** `overlay_answers` applies,
  besides `question:<id>`, the three shapes a browsing page produces: `summary.row` with exactly `{unique,
  grain_columns}`, `column:<c>.meaning` with a text, and `column:<c>.code_values` with one `{value, meaning}`
  object (never a list); every other shape is refused with the new reason `ONLY_PAGE_TARGETS` (it was
  `ONLY_QUESTIONS`, kept as a name). New keyword `indexed=True`: each refusal carries `index`, the entry's
  position, so a caller maps refusals back to its records (`ConfirmResult.unmatched_at` gives the same for
  `apply_confirmations`). `page_index` takes `(table, slot)` keys (`row`, `column:<c>.meaning`,
  `column:<c>.code_values:<value>`, state `{"written": false}` only); the pack marks the row `written: false`
  and a column `unwritten: [...]`, its text adding 「（页面填写，尚未写回）」. Without slot keys, and for an overlay
  of `question:` entries only, every output is as before. The overlay has no groups; the docs say that a replay
  under `--require-asked` applies a structured entry whose question was rewritten.
- **Added (service): structured answers on the browse page.** Beside 一句话, a card answers with 行粒度
  (`summary.row` `{unique, grain_columns}`), 列含义 (`column:<c>.meaning`) or 码值 (`column:<c>.code_values`, 1--50
  `{value, meaning}`); the server writes the question's sentence from the value (「否：按 (a, b) 不唯一」, 「列 c 的
  含义：…」, 「列 c 的码值：1=…；2=…」) and an optional note follows it. `question-answers/1` records gain the optional
  `target`, `value` and `slot_base` (the slot on disk when answered); the judgement holds the slot too (written
  back: sentence and slot on disk; in effect: question and slot unchanged; a column gone: missing). Guards: the
  table's own columns, 1--8 grain columns, no code values on identifier columns, and no row answer on a
  `proven` grain (400, D-H1); `POST /api/answers` takes `target`, `value` and `seen.slot` (409 when the slot
  shown is not the slot now); a slot another question's page answer holds is refused (400), and of two such
  records in a file only the first is overlaid. A record's slot and question entries are overlaid together:
  refusals are traced to records by entry and the overlay repeats until nothing is refused (capped). The export
  writes one single-object entry per code value, then the `question:` entry; structured entries carry no
  `asked`. The pack marks overlaid slots, `/api/semantics` adds `unwritten_slots`, and the board's summary adds
  `export_notes` when a code value's meaning on disk was changed (a replay cannot withdraw it: remove the old
  entry). A code value the SQL never writes fails at validation (「确认与 SQL 矛盾，交回 owner」), not before; the
  README and S12 say so. Without structured records every output is byte for byte as before.
- **Added: platform queries for open questions -- the new `question-probes/1` format and `semantic probes
  check`.** A probes file lists, per open question of a table, its sub-questions (`class`: `data`, `human`,
  `corpus`), and for each one the data can answer one Spark SELECT with its `shape`, `partitions` (`want`,
  `fallback`), `engine`, `how_to_read` and the observation target its result may become (`lands`:
  `summary.row.observed`, `column:<c>.observed_values`, `input:<db.table>`, or none). `scope-lineage semantic
  probes check PROBES --packets DIR [--docs DIR] [--sensitive FILE] [--json]` never runs a query: it reads each
  query's syntax tree (sqlglot) and holds it to C1 parses, C2 one read-only SELECT, C3 tables and columns from
  the packet, C4 partition filters or a flagged `full_scan`, C5 no sensitive column's values in the output
  (traced through derived tables and CTEs; the documents' identifier columns and their source columns, plus the
  run's own list -- `--sensitive`, or `sensitive-columns.txt` in the run directory; without a list one warning
  says only identifier columns are blocked), C6 more than one row only under `LIMIT` 50 (51 for a `value_set`),
  C7 the question still reads as `asked` (with `--docs`), C8 each class has what it needs, and C9 a query with
  `lands` outputs exactly the fixed columns -- `rows, keys, duplicate_keys` or `value, cnt` -- with expressions
  of the documented forms, so a wrong expression renamed to a fixed name fails. A data item without `engine`
  warns. Exit 0 / 1 / 2 as `semantic validate`; `--json` prints `question-probes-check/1`. New format only:
  nothing existing changes.
- **Added: observed facts -- what a platform query found -- as three confirmation targets that `semantic
  confirm` replays into slots of their own.** `summary.row.observed` writes `summary.row.observed` and turns an
  `inferred` grain into the new `grain_source: observed` (grain columns: the columns the query counted, unless
  it found them unique and the document's grain columns contain them); a `declared` or `proven` grain only
  gains the observation, and the owner's row confirmation turns `observed` into `declared` (`proven` >
  `declared` > `observed` > `inferred`). `column:<c>.observed_values` writes the column's `observed_values`,
  beside its code values and never into them. `input:<db.table>` writes one item of the new top-level
  `observed_inputs` per input table (catalog prefix ignored) and set of columns; its `confirmed[]` record
  carries `columns`, so two sets of columns on one table are two records. Every observation carries the query,
  the date it ran, the partitions it read and its row count, at least 1; counts and at most 50 values only,
  never detail rows, counts only on identifier columns; anything else is unmatched. An observation is not a
  definition and gains no `confirmed` in `sources`. **Changed:** a `summary.row` object that sets `observed` or
  `grain_source: observed` is now unmatched and adds nothing to the confirmed state. This extends
  `table-semantics/1` and `semantic-confirmations/1` in place (no new version): documents and confirmations
  files without observations read and replay byte for byte as before, but a document or confirmations file
  with observations needs this version -- an older one refuses it. The page says 观测 for an observed grain.
- **Added: `semantic facts` prints the observations.** After the confirmed facts, one line per observation --
  the row's, each column's, each input table's -- starting 「观测：」 with the partitions, the query, the day it
  ran and the row count (「在分区 … 内（查询 …，… 执行，N 行）」). A row or an input table is 「按 (columns)
  计数无重复」 or 「计数有重复」 with the key counts, never 「唯一」; a column gives its values with their counts,
  whether they are all of them, the values asked about and not seen, and says it is no code list. New optional
  `--documents DIR`: the row's line then says when the counted columns are not the document's grain columns.
  Without observations the output is byte for byte as before.
- **Added: validation holds a document's observations to the confirmations files (checks 3, 4, 6).** Check 4:
  a `declared` grain the confirmed row observation agrees with passes, and so does one of `unique: unknown` on
  the counted columns; one it contradicts (yes against no, other columns) warns; `inferred`
  with a row observation fails; `grain_source: observed` must carry `row.observed` and say its `unique` and
  counted columns, and its prose should say 观测 (warn); `proven` is judged as before and never met by an
  observation. Check 3: an observed value is never a code (written as one without `unconfirmed` it still
  fails, the message saying it was observed); observed values off the code list warn once per column, a code
  value asked about and not seen is not reported (no writer could clear it; the page shows 「没有出现 …」), and
  only a column that passes its single source column through is
  compared with an observation of that source; values on an identifier column fail. Check 6: an observed input
  table must be a lineage input. Every observation slot must be the confirmation's: `validate_document` now
  tells no confirmations path (warn 「无法核对观测来源」) from a path with nothing for the table (fail) and from
  entries for the table. **Changed:** a confirmations directory with no confirmations file -- the run's
  `confirmations/` nobody answered into -- is now a path with nothing in it, not "no path" (`read_confirmations`
  returns an empty `Confirmations`, not None): an observation a document claims there fails. Nothing is announced
  on stderr and no report gains a `confirmations` key for it; a failure the writer cannot fix says
  「拿回确认文件改」. Without observations every report is byte for byte as before.
- **Changed: check 10 (`fan_out`) reads observations of a join's right side.** Naming a join whose right side
  is not proven unique stays required. A sentence calling it harmless to the row count no longer warns when the
  right side is a single table T (`right_tables` is `[T]`, a physical table or a one-table subquery), the
  confirmations hold an `input:T` observation that found T unique on columns among the join's keys on T, and
  the sentence says 观测 and names the observed partition; a clause about every join (都, 所有 …) does not
  qualify, every no-fan-out clause keeps to the observed partition (该分区 / 这些分区, a partition value, 全表:
  「别的分区同样不放大」 does not qualify), a sentence claiming proof (已证明, 保证, 一定, 必然, unless negated) does
  not qualify, and every join the sentence speaks of needs its own observation (a pN picks among the joins onto
  its own right side only: another right table the sentence names still counts). **New warning:** a sentence in the
  observation form 「观测（查询 …」 about a join the confirmations hold no observation of. An observation that
  found duplicates relaxes nothing and is quoted in the failure to name the join. Without a confirmations path
  the check is byte for byte as before. A one-table subquery that multiplies T's rows (explode, self-join,
  UNION ALL of T) would also match: the packet does not say whether a subquery keeps T's rows; none occurs in
  the samples read.
- **Changed: every reader states an observation as one, with its partition and date, never as unique
  outright.** The table page writes an `observed` grain as 「在分区 … 内（查询 …，… 执行，N 行）按 (k) 计数无重复
  …，只说明这些分区，不是定义」 instead of 「全表唯一」 (a `declared` or `proven` grain keeps its words and gains the
  observation), closes a column's 口径 with its observed values (off-list values and unseen codes marked when the
  query read the column itself; an empty-string value reads 「''（空串）」, `'' (empty string)` in the digest) and
  lists each observed input table as 「上游观测：」 under 数据从哪来.
  `catalog digest` carries `grain.observed`, a column's `observed_values` and `observed_inputs`, and its Grain
  line reads `observed in <partition> on <date> (...): no duplicate by (...) -- not a definition` instead of
  `unique: yes`. The context pack's `row` gains `grain_source` and `observed` when there is an observation, its
  columns `observed_values`, its semantics `observed_inputs`, and its text says the observation instead of
  「唯一：yes」. The catalog index writes 「无重复（观测：分区 …，… 执行）」 in the 表语义的说法 cell. The service page
  knows `grain_source: observed` and shows the same words. The wording lives in the new leaf module
  `scope_lineage/observation_words.py` that `semantic facts` and these readers share. Without observations
  every output is byte for byte as before.
- **Changed: the writers, reviewers and the runbook know the observations.** The writer prompt is
  `table-semantics-prompt@16`: a new 「观测事实」 section says an observation is no definition and gives its
  sentence forms -- the row's 「观测（查询 …，分区 …，… 执行）：本表按 (k) 无重复；只说明这些分区，不是定义」 and the join's
  「观测（查询 …，分区 …，… 执行）：T 按 (k) 无重复，pN 在该分区内不放大；别的分区未观测，若出现重复会放大行数」, the form
  check 10 relaxes for (one join per sentence, a pN is enough without the table's name, 该分区 in every no-fan-out
  clause, no 都 / 所有, no 已证明 / 保证 / 一定 / 必然); an observation counted under a condition (「条件 …」) keeps
  the condition; never `proven`, never a bare 唯一; an observation is no proof, so a pN still listed as unproven
  beside it is no contradiction; observed values are no codes, a value seen only in the data is written
  `unconfirmed: true` with a question; the observation slots are the tool's. T1 and T4 say the same of the 「观测：」
  lines in FACTS; T4's check mode covers a written-back observation and may also change what `rules[].text` /
  `rules[].watch` say about whether that join multiplies rows (`rules[].sql` stays untouched). The review prompt is
  `table-semantics-review@14`: item 14 records a medium finding for an observation written as a definition, carried
  to other partitions or tables, a join claim without its query, partition and date, a value seen only in the data
  written as a code, prose that contradicts an observation without both sides, or a conditioned observation written
  unconditionally -- not for a pN kept as unproven beside an observation; T2, T3 and T9 point to it. S5 keeps two more
  WARNs without a T1 round: 「声明与观测不一致」 when the note already states both side by side with a `conflict`
  watch, and 「有观测取值、没有码值表」 on a column that is no code column. T5 and T6 (and the fragment prompt) write an observed grain into the catalog as
  `grain.source: inferred` with a note 「观测（查询 …，分区 …，… 执行）：按 (k) 无重复」, never `declared`, and an observed
  grain is no proof of a global identifier. S12 lists the three observation targets as confirmation entries and how a
  pasted query result (`sql_id, status, run_on, bizdate, …`) becomes one; such an entry sends the table to one T4
  round like any structured confirmation. Every `semantic facts` call of the runbook passes `--documents "$RUN/docs"`.
  With no FACTS the rendered templates change only by these static sentences.
- **Changed: the runbook passes the owner's confirmations to every writer and reviewer, replays them after
  every write, and a confirmed slot sends a table to one revision.** The skill's T1 (write, rewrite, repair),
  T2 / T9 (review), T3 (re-review) and T4 (fix) prompts take `FACTS=@<file>` written by `semantic facts
  --confirmations "$RUN/confirmations"` (shown in a text block; a run without confirmations still gets
  `无`), and S4 / S5 replay `semantic confirm --only <table>` before validating a written document, as T4
  does before `semantic fixed`, so the fix record is the replayed document's. `semantic confirm` gains
  `--only TABLE ...` (only those documents and their confirmations; a named table without a document exits 1).
  **Changed:** `semantic confirm` carries a table's fix record to the confirmed document only when every entry
  that changed it was a `question:` target; an entry that changed `summary.row`, a column's `meaning` or its
  `code_values` leaves the record behind, prints `fix record not carried: …`, and the table stands at
  `reviewed fix_unconfirmed` (`valid review_stale` when its review had no high or medium finding), so S12 now
  dispatches one T4 round for it. `semantic facts` prints `无` alone when none of the tables asked for has a
  confirmed fact. `next_step.py` routes those tables to T4 and asks a run without `confirmations/` to make it;
  `catalog digest --confirmations` is documented. New `semantic confirm --require-asked`: a `question:` entry
  without `asked` is unmatched (a rewrite renumbers questions, so its id may name another question); without
  the flag nothing changes. Every runbook replay passes it and S12 asks for `asked` on every answer.
  **Changed:** `semantic facts` leaves out answers without `asked`. `make_corrections.py` reads every fix-log
  section of a review in order (a later `已改` / `不成立` decides, a later `未改` or silence keeps the
  earlier verdict) instead of only the last, so a second revision of the same review no longer drops what
  the first one fixed. The writer prompt is `table-semantics-prompt@15`: `confirmed` in `sources` is only for
  the three replayed slots (row grain, column meaning, code values); a sentence taken from an answered question
  ends with 「（已确认）」 and applies only to what it speaks about. T1 / T4 spell out what a confirmed grain
  changes in the row prose, T4's check mode may edit only the prose around the confirmed slots, and S7 sends a
  table back for one more round when a confirmed grain left `summary.row.text` and `note` unchanged.
- **Changed: validation reads the owner's confirmations, which changes `semantic validate` verdicts when
  confirmations exist.** `semantic validate`, `semantic status`, `semantic fixed`, `semantic render` and
  `catalog digest` take `--confirmations PATH` (a `semantic-confirmations/1` file, or a directory of them
  read in file-name order); without it they read the run's `confirmations/` directory when it exists
  (`<run>/confirmations` for `status` / `fixed`, `confirmations/` beside the documents directory for the
  others), and every caller of the validator gets the same confirmations. Check 3 (`code_values`) passes a
  value the owner confirmed for that table and column even when no comment or SQL mentions it, and fails a
  confirmed value the document leaves out, marks `unconfirmed` or gives another meaning, with a message that
  says to write it as confirmed (never to downgrade it); a confirmed value a constant-only column never
  writes, or a confirmed `''` no producer writes, fails as a confirmation that contradicts the SQL. Check 4
  (`grain`) fails a document whose `grain_columns` or `unique` differs from a confirmed row, or that writes
  `grain_source: inferred` against one. Confirmations that were read are announced on stderr, the `--json`
  validation report gains a top-level `confirmations` object and the status report's `directories` gains
  `confirmations`; with no confirmations file found every output is byte for byte as before. A confirmations
  file that cannot be read, or that its schema refuses, exits 2. `semantic confirm --confirmations` also
  takes a directory, and replaying the same confirmations changes no byte and logs nothing new (its
  summary line now counts a table as changed only when its document differs at the end), so a run can
  replay them after every write; onto a rewritten document they restore the confirmed slots. A `summary.row`
  confirmation that sets `grain_columns` or `unique` but not `grain_source` now turns an `inferred` grain into
  `declared` (a `declared` or `proven` one stays; an explicit `grain_source` is written as given). New
  `semantic facts --confirmations PATH --table T [...]` prints each table's confirmed facts one per line
  (`无` when there are none), the text a writing or review prompt takes as its confirmed facts.
- **Changed: `semantic confirm` holds an answer to the question that was asked.** A `question:<id>` entry of
  `semantic-confirmations/1` may carry two new optional fields: `asked`, the question's text as the person
  saw it, and `replace`. With `asked`, an entry whose question now reads otherwise (compared after NFKC and
  folding whitespace, letter case kept) is unmatched (`question was rewritten`); one whose question already
  holds the same answer, by the same person on the same date, is skipped -- nothing changes, nothing is
  logged, and the summary line ends `(unmatched=K, skipped=S)`; one whose question holds another answer is
  unmatched (`question already answered differently`) unless it says `replace: true`. `asked` on any other
  target is unmatched. Entries without `asked` are applied exactly as before, whatever `replace` says, and
  the summary line is unchanged when nothing is skipped. The browse page's export
  (`scope-lineage-service`) now writes `asked` on every entry and `replace: true` on an answer that changes
  one already in the document, so a question rewritten after the export is refused by `semantic confirm`
  itself; the page's overlay is unchanged. The question-text comparison moved into the core
  (`semantics.names.folded_text`); the service imports it.
- **New: answered questions carry their answers into the context pack and the questions board.** A
  table-semantics question whose status is `answered` now carries `answer`, `answered_by` and `answered_on`
  in `catalog context` (under a table and under a named column) and on the board (`questions`); the text
  pack gives the answer on the line after the question as `  - 回答：…（who，date）`. Before, the answer was
  dropped and a reader saw only that the question was answered. Questions not answered print as before.
- **New: page states for a browsing page (library only, no command flag).** `context_pack`,
  `questions_board` and their `cli_catalog_answers` wrappers (`context`, `questions`) take an optional
  `page_states`, keyed by `(table, question id)`: `{"written": false}` marks an answer the page overlaid but
  has not written back (`written: false`; text `回答（页面填写，尚未写回）：…`), and a page note
  (`partial`, `deferred`, `redirect`, `invalid`, `not_applicable`) adds `page`; the last two set the question
  aside (`status: "set_aside"`, listed apart in the text as `已搁置：…`). The board takes the status
  `set_aside` only when given `page_states` (`BOARD_PAGE_STATUSES`; `BOARD_STATUSES` is unchanged). The
  documents never gain a key, and without `page_states` every output is as before apart from the answers
  above. New `cli_catalog_answers.overlay_answers(semantics, confirmations)` applies a page's
  `question:<id>` answers with `semantic confirm`'s own code to copies of the documents it names only,
  keeping every other document the same object, and returns what it could not apply (other targets are
  refused, not applied).
- **New: answer table-semantics questions on the browse page (`scope-lineage-service http --answers
  FILE`).** The questions board takes an answer (optionally 是 / 否) or one of five notes (部分回答, 暂时确认不了,
  该问某某 with a name, 问题有误, 不适用) on each table-semantics question, with who answered (a name kept in
  the browser) and the server's date; a record can be changed or withdrawn. They are kept in a
  `question-answers/1` file -- one record per question, holding the question as asked and what the document
  held then -- never in the semantics directory. Each record is judged against the documents on disk
  whenever either changes: a question gone or rewritten, or a document that changed under an answer, leaves
  it not matched (listed at the bottom of the board with what the document holds now, neither overlaid nor
  exported); an answer the document now holds exactly, or a note on a question now answered, is deleted.
  Answers in effect are overlaid on the documents, so the context pack, the board, `/api/semantics`, the
  ask panel's tools and MCP (`mcp --answers FILE`, read-only) read them, marked as not written back; notes
  never leave the answers file. New endpoints `POST /api/answers` (409 when the page saw something else
  than what is there), `POST /api/answers/withdraw` and `GET /api/answers/export`, and the command
  `scope-lineage-service answers export ANSWERS --semantics DIR --out FILE`, write the answers in effect as
  a `semantic-confirmations/1` file for `semantic confirm`. Texts are stored as typed (stripped only; full-width
  punctuation kept) and refused with a line break, a control character or past 1000 characters (60 for a
  name). A server other machines can reach (a
  non-loopback `--host` or any `--allow-host`) refuses answers unless started with
  `--answers-allow-remote`, which warns at start. `/health` now lists the files the server writes
  (`writes`) instead of `read_only: true`; without `--answers` every other output is unchanged. The page's
  answers need the core from this release (until it ships, install the core from the same checkout).
- **Fixed: the ask panel puts the newest question first (`scope-lineage-service`).** Each new question
  was added below the earlier ones, so its answer sat at the bottom of the page. The newest question is
  now directly under the form, and once a question has an answer its steps fold into one line that opens
  on a click, so the answer shows right under the question. A question still being answered, or one that
  ended without an answer, keeps its steps in view.

## 0.16.0
- **New: several models on the ask panel (`scope-lineage-service http --ask --ask-models FILE`).** A JSON
  file lists models -- `anthropic` (the official API, or a gateway speaking the Messages API through a
  per-model `base_url`, with the refusal fallback, prompt caching, streamed tool input, adaptive thinking and
  effort each switchable off for gateways that reject them) or `openai-compatible` (any endpoint speaking the
  OpenAI Chat Completions API with tool calls, such as a privately hosted model; new optional
  `[ask-openai]` extra on the official `openai` SDK). The asker picks the model per question on the page
  (unavailable ones shown disabled with the reason; the last choice remembered in the browser; each answer
  labelled with its model); a follow-up may switch. Keys come from environment variables the file names
  (`api_key_env`); a file that looks like it holds a secret is refused, and plain `http://` to another
  machine needs `allow_insecure_http`. A model whose SDK or key is missing is listed as unavailable instead
  of stopping the server. Every request respects the model's own `max_tokens`; the caps apply to every
  model. `GET /api/ask/status` adds `models` and `default` (never URLs or variable names), `POST /api/ask`
  takes `model`, and the events name the model that answered. On the OpenAI-compatible path there is no
  prompt caching or refusal fallback, missing usage is estimated, and answer quality with weaker models is
  unverified. Without the file, `--ask-model`/`--ask-effort` behave as before.
- **New: an opt-in ask panel on the browse page (`scope-lineage-service http --ask`).** A person types a
  data question; a model on the server -- never in the browser -- answers it by the skill's own walk
  (`catalog-answers.md`, packaged as an exact copy that a test holds to the skill file) with the catalog
  answers as its only tools (search, context, query, check-sql, and pending add with `--pending`). The page
  shows each step as it happens (candidates, the tables and columns taken, each check-sql round), the final
  SQL, the basis of each condition and every 待确认 placeholder, beside which the reader can type a
  definition that is appended to the pending file. Follow-ups carry the previous brief; conversations live
  in server memory. Per-question caps on turns, tool calls, output tokens and wall time; cancel; token
  usage per question. It never runs SQL, costs money and sends catalog text to the model provider, so it
  is off by default; the `anthropic` SDK is an optional `[ask]` extra of the service only, credentials come
  from the server's environment. `--ask-dev-fake-model` (a development aid, clearly marked on the page)
  walks the page through scripted real tool calls with no model and no network.
- **Every POST to `scope-lineage-service http` must come from its own origin.** An `Origin` header naming
  another host or port (another port on the same machine included), or a `Sec-Fetch-Site` other than
  `same-origin`, is refused with 403; clients that send neither header are unaffected.
- **New: a metric's and an attribute's `notes` reach the asking agent.** `catalog context` gives a
  metric entry (in a `--concept` pack) its `notes`, and a column's full answer the bound attribute's
  `notes` (`catalog.notes`), each printed as 「备注：…」; `catalog query attribute` gives the attribute's
  (`notes`, 「备注：…」). `--brief` keeps them. Where the answer already marks the unit as not given by
  the material (`material_unit` with `given: false`), the sentence 「待 owner 确认：单位」 is left out of the
  printed notes; every other sentence is kept as written. An item with no notes answers byte for byte
  as before.
- **Changed: T5, T6 and the fragment prompt record a measure repeated within its table's grain in
  `notes`, not in `additivity`.** When the digest gives a measure's column `joined in through … on <keys>`
  and the keys do not cover the table's grain, the measure attribute's `notes` (and a metric's over it)
  say 「在 <库.表> 里同 <键> 的多行带同一个值，按 <键> 每组取一行后再加」, the metric keeps finer
  dimensions of that table out, and `additivity` stays what the definitions give: the value is still
  additive at its own grain. The line is a lead; a value the SQL shows does not repeat is closed with
  `<attribute id> repeats skip: <reason>`. Otherwise the derivation is read as before. This replaces the
  earlier T5 sentence that said to write `non_additive`. The `measure_repeats_within_grain` finding now
  gives that note (or the skip line) as its remedy. The definitions of the additivity values are
  unchanged.
- **New: `catalog_check.py --digest` finding `measure_repeats_within_grain`.** An `additive` measure
  attribute bound to a column whose digest `joined_in` names a JOIN whose keys leave a grain column of
  that table out is reported: rows sharing the key carry the same value, so adding across rows counts
  it again. One finding per attribute lists each such table, column, JOIN, keys, grain (declared,
  inferred or proven) and fan-out status, and names the `sum` + `additive` metrics over it; an empty
  grain is not compared, and a table where the keys cover the grain is not listed. Cleared when the
  attribute is no longer `additive`, when its `notes` name every listed table, or by
  `<attribute id> repeats skip: <reason>` in `catalog_changes.md`. S10g, S10c and SKILL.md list it.
- **New: `catalog digest --lineage` says which JOINs a measure's value is brought in through
  (`joined_in`).** Each measure column gains a list of `{rule, keys, fan_out}`: the JOIN whose right side
  the value enters through (its logic block id, the numbering `lookups[].rule` uses), its left join
  keys as columns of this table, and the fan-out status the statement alone gives that JOIN (`safe` /
  `risk` / `unknown`; no table cards). Only JOINs above the first aggregate on the path count, an entry
  is written only when every key reaches a column of this table, and several statements writing the
  column add their own entries with `source`. Nothing is compared or filtered; `digest.md` adds
  `joined in through <rule> on <keys> (fan-out: <status>)` under "Joined inputs read". Contract
  decision: `catalog-digest/1` does not move (an additive key). Without `--lineage` the digest is
  unchanged; the runbook always passes `--lineage`, so every drafting input built that way gains
  these lines.
- **Changed: a table-semantics document may hold up to eight open questions (was five).** Check 7
  (`sources`) fails above eight. The writer prompt (`table-semantics-prompt@14`) says at most eight,
  ordered by impact, with no padding by questions that do not change how the table is read; the fix
  prompt is `table-semantics-fix@9` with the same cap. The schema's description and the docs follow.
  The page, the context pack and `catalog pending` already list every question. Its effect on the
  quality of the questions is not verified.
- **New: `semantic validate` check 14 `placeholder`.** A free-text field of a table-semantics document
  holding a format placeholder nothing filled in (`%s`, `%d`, `%(name)s`, `{}`, `{{` / `}}`, `{name}`)
  is warned, one WARN per placeholder; text in backticks or quotes, `${param}`, and a set written
  after `∈` / `in` / `属于` are not. It reads the summary's sentences, `steps`, the rules' text and the
  columns' explanations, never `rules[].sql` or `derivation`. It only finds the placeholder (the
  writer's script leaves it), and it is not a WARN a writer may keep. A document with none gets one
  `pass`, so every clean document's "N/N checks passed" is one higher than before.
- **Changed: a table rebuilt whole every run may keep its `[9 time]` WARN.** The warning itself says a
  table rebuilt per batch that only picks a version from upstream or cuts a span of history is still a
  snapshot, but the keep lists allowed it only on zipper and dimension tables. T1, S5 and T4 now also
  allow it on a table rebuilt whole each run whose date filter only picks one version from upstream or
  cuts a span of history, when `how_to_read` says how to read it and which day the filter picks. The
  review prompt (`table-semantics-review@13`) checks that day, and reads a packet saying SQL 取自调度模板
  as a template. Wording only; its effect on drafting is not verified.
- **Changed: a template task's date literals are fixed values in the packet.** In a task whose SQL is
  its scheduling template nothing was replaced by a run's value, so an offset from the expected run
  date means nothing. `packet.json` now gives such a task `sql_from_template: true` and `date_literals[]`
  entries of `{literal, count}` only (no `days_from_expect_date`); section 2 of `packet.md` lists them
  as 写死的日期字面量（模板里没有被参数替换，不随运行日变化）, and the note beside a rule reads
  写死的日期字面量 '…'. A template with no parameter left and none bound says SQL 取自调度模板，没有参数
  instead of SQL 里没有 `${…}` 参数. The fact comes from the task record (its SQL was read from the
  template), not from whether any parameter remains. Run-instance packets are byte-identical. Packets
  of template tasks change, so documents written from them read `packet_stale` until rewritten. The
  writer prompt is `table-semantics-prompt@14`: the template paragraph also applies to a packet saying
  SQL 取自调度模板.
- **Changed: the service's `/health` no longer reports where its files live.** `ontology.path`,
  `semantics.path` and `pending.path` carry only the file or directory name, not the absolute path,
  so a server reachable off loopback does not reveal the operator's directory layout. Every other field
  is unchanged. Error text sent over HTTP -- `/health`'s `problem` and every error body -- has the
  paths of the three inputs (and of files under the semantics directory) cut to their names too; the
  command line's messages keep full paths.
- **New: relation evidence counts each column's JOINs (`by_column`).** `catalog build --lineage`
  adds `by_column` (`db.table.column` → n) to a relation's `source_joins` (the foreign key each JOIN
  fills) and to its `joins` when it has any (the catalog column on either side), and keeps one sample
  per column while the limit of three allows. `catalog context` takes a join column's count from it,
  and a column whose JOINs kept no sample gets a count-only line. A document built before this, whose
  samples were cut short, no longer drops a column none of whose kept samples is its own: the pack
  says how many JOINs were not sampled and that whether they are the column's is not recorded
  (`unsampled`, `relation_count`); rebuild to know. Additive: the schema accepts `by_column`, and older
  documents still read.
- **Changed: template T5 checks a measure's summary keys against the row before calling it
  additive.** When a column's derivation sums by fewer keys than the table's row, the same value
  repeats across rows: the metric (and its measure attribute) is not written `additive`, its `notes`
  say which keys to take one row per before adding, and dimensions that would repeat the value stay
  out. No check enforces it. The answering workflow (`catalog-answers.md`) says which partition to read
  follows the pack's 「取数」 paragraph.
- **Fixed: a join column in `catalog context` lists only the JOINs about it, once.** The corpus
  evidence is per relation, and a foreign-identifier column naming no `relation` realises every
  parallel relation between the two concepts, so one JOIN was printed once a relation, and a
  relation's samples were printed under every column realising it whichever column they filled.
  `joins[].seen` now keeps the samples that involve the column (a JOIN inside a producing task by the
  column it fills, one between catalog tables by its two sides) and one entry for the same evidence
  (`relations` names the relations carrying it); `count` is the relation's when every sample is the
  column's, else the number that are. With `--brief`, samples whose two tables are both outside the
  catalog are folded into one count (`seen_outside_catalog`); a JOIN involving a catalog table is
  always listed.
- **New: a column bound to an attribute shows the attribute's type.** The context pack's column
  answer (`catalog.type`, printed 「类型：…」), `catalog query table`'s column list and `catalog query
  column` (`type`, printed 「；类型 …」) give the catalog attribute's `type` for a column bound as
  `attribute` or `foreign_attribute`. Identifier, technical and unmapped columns have no type in the
  catalog and print nothing extra. `catalog query attribute` keeps the type in its first line only.
- **Fixed: a literal `unknown` schedule cycle no longer hides the cron.** Some task exports write
  `unknown` as `schedule_cycle`; the evidence `catalog build` attaches (`refresh`) and the table card's
  更新频率 took it as the value. Both now read `table_cards.refresh_cadence`: a missing or `unknown`
  cycle (any case) gives way to the cron, and `unknown` stays only when there is no cron either; a real
  cycle reads as before. A catalog built from such task metadata shows the cron after a rebuild. The
  context pack's 刷新 line adds the cycle the table-semantics document wrote (表语义写的周期), and
  `catalog query table` prints the representation's `refresh` as a 刷新 line (none without it).
- **Changed: a table's constraints in `catalog context` say how their source tables relate to it.**
  Which tables a constraint comes from is now one judgement (`catalog_scopes.constraint_tables`): the
  tables its `rules` name, or those its `evidence` or expression cites. `catalog query table`,
  `scopes.md`, the index's count of rules citing a table, `catalog query scope` and the concept page
  (A6 adds 来源表) all use it; a constraint whose `rules` name a table its evidence does not cite now
  appears under that table too, and none listed before is dropped. Under a table the pack gives each
  constraint `tables` and `relation` (`this_table`, `upstream`, `downstream`, `unrelated`; `other_table`
  without lineage evidence; `also_downstream` for a source on both sides) and prints one segment a
  relation with what it means for the table: from upstream, carried in when the rows come from that
  table, not applicable when it is only joined for extra fields; a `unique` from upstream may not hold
  at this grain. A constraint from another table on an attribute the table binds no column to is
  counted (`constraints_unbound`), not listed; one from this table's own rules is always listed. A constraint naming no table is listed as before. `--concept`
  constraints carry `tables`. `doc_format` stays `catalog-context/1`.
- **New: `parse` reads a task JSON's scheduling template and parameter list.** A task JSON may carry
  `meta.task_sql` (the script with its `${name}` parameters) and `meta.task_parameters` (an object
  `{name: definition}`, or a list of `{"name", "value"}` items with `paramKey` / `paramValue` accepted
  and an optional `description`) beside the run instance `meta.sql`. With a non-empty `task_sql`,
  `parse` reads it. Only a parameter the parser finds in a table id is bound, when its value is a plain
  identifier: replaced on the token stream (never in a string or a comment; inside backticks too),
  parsed again, and kept only when every such table is still there under the bound name and the syntax
  status got no worse -- otherwise undone and reported as `input_incomplete`, as before. A parameter
  used bare elsewhere as well is replaced there too. New `warnings[]` type `task_template_sql_used`
  with `bound_parameters` (`{name: places}`). `parse --instance-sql` reads `meta.sql` as before. A
  `task_sql` that is not a string, a malformed parameter list, or one name with two definitions is an
  input error. A task JSON without `task_sql`, or without `meta`, parses exactly as before.
- **New: packets of a template-read task list its scheduling parameters.** `semantic packet --tasks`
  takes the SQL a task's lineage was built from, decided by that lineage's `task_template_sql_used`
  warning (none: the run instance, as before). Section 2 gets a line 调度参数 after 期望日期: each
  parameter the SQL still holds outside comments with its definition verbatim, its count and the
  user's description, the bound table-name parameters apart, and 参数表未给定义 for one the list lacks;
  `packet.json` carries it as `tasks[].scheduling_parameters`. With the run instance section 2 is
  byte-identical.
- **New: date-filter shape `parameter_equality` (等于调度参数).** On an input whose partitioning the
  metadata does not state, a filter that is wholly one column equal to one scheduling parameter
  (quoted or not, either side; not `IN`, nothing computed, no inequality) is no longer a `window`:
  without metadata the tool cannot tell it reads a partition, and the parameter's day is the
  scheduler's. Check 9 and `domain-profile evidence`'s window-filtered writes do not count it; inputs
  the metadata describes keep their shapes. `read_facts` / `input_time_facts` take
  `partition_known`.
- **Changed: prompts `table-semantics-prompt@13` and `table-semantics-review@12`.** A packet that lists
  scheduling parameters is written from them: dates as parameters, definitions quoted as given (a
  user's description used when there is one, otherwise 「按任务平台对该参数的定义」), no run's date and
  no 「推断」; a literal without a parameter is a fixed value noted under `watch`; rule `sql` keeps
  `${…}`; a parameter without a definition is named, not guessed. Template T8 and runbook S1 say a
  task JSON may carry the template.
- **Compatibility, for task JSON carrying the two fields** (none of this applies without them):
  `lineage.json` keeps its fields but their values change -- normalized SQL, expression text and
  `target_partition_spec` values read as parameter text where the instance had dates; `glossary.json`
  no longer records a run's date as a column value, and lists more `parameters`; every packet digest
  of such a task changes, so its existing documents read `packet_stale` and are rewritten;
  `packet.json`'s `date_filters[].shape` has one more value, which a reader knowing only the older
  values would take for `window`; a lineage parsed before this release has no disclosure, so
  `semantic packet` packs the instance until the task is parsed again; `task_meta` stays a whitelist,
  so neither field reaches it.
- **New (service): the browse page shows 「用之前先看」 and 「按表看」.** The home view shows the summary
  `index.md` opens with (same rows, same numbers, same two sentences; the table-semantics rows only when the
  server has `--semantics`), and the table list carries the by-table columns with the same definitions and
  `—` for a table without a document. Both come from the core functions that write `index.md`
  (`catalog_pages.use_first_rows`, `catalog_index_tables.table_figures` / `figure_cells`, split out of the
  Markdown writer without changing its output). `GET /api/list` takes `sort` (tables only: the name, or one
  by-table number, `-` for largest first), applied by the server to the whole filtered list; there is no
  score and the default stays the table name. Added fields: `use_first` on `/api/browse`; `query.sort` on
  `/api/list`, and, with `--semantics`, `by_table` on a table list and on each table row. New
  `GET /api/units` gives a table's measure units with the context pack's 「材料未给」 mark. The
  whole-catalog counts are computed once per loaded catalog, and the semantics directory's change check
  walks with `os.scandir` (about 30 ms to 5 ms for 1,700 documents).
- **Changed (service): the relations graph draws one line and one label per related pair.** Relations of
  the same two concepts share a line, a label line per relation; a participation is labelled 「参与者」
  (with the number of roles) instead of its `role_name`, which stays in the tooltip and the table; labels are
  placed so that none meets another or a concept, and a shortened one keeps its full text in the tooltip.
  Labels are drawn up to 24 concepts. A wide table's column list gets a filter box and binding choice, shows
  code values and derivation only under the columns that have them, and shows each measure's unit with the
  context pack's mark.
- **Changed: `catalog render`'s `index.md` opens with what to look at before using the catalog.**
  The governance gap summary moves from the end of the page to before the concept listing, under
  「用之前先看」, after two fixed sentences: the page states what the catalog has and lacks
  structurally (whether answers are right is a matter of acceptance testing), and question answering
  uses the built catalog file together with the table-semantics documents. The rest of the page,
  and every other page, is unchanged.
- **New: `catalog render --docs <dir>`** takes the directory of table-semantics documents (the one
  `catalog context --semantics` takes; `--semantics` keeps meaning the rendered table pages, used for
  links). With it the summary gains two rows -- tables whose unique key lineage proved, and how many
  of those their document calls not unique (only for a catalog built with `--lineage`); measure
  attributes whose unit the material supports -- and a section 「按表看」 lists every table in name
  order: concept, key evidence and what the document says about uniqueness (with lineage evidence
  only), measure columns and how many of them have no unit in the material, unmapped columns, and
  watch items with how many contradict the material. A table no document covers shows `—` in the
  cells that need one, and the totals say how many tables they count. Without `--docs` nothing is
  added. Runbook step S10g passes `--docs`.
- **Changed (internal): the rule deciding whether the material supports a measure's unit lives in
  `render/catalog_units.py`** and tells supported, not supported and cannot be judged apart; the
  context pack and the index both use it, and the context pack's output is unchanged.
- **Changed: a measure whose unit the material does not give gets no unit, instead of a provisional
  one.** The catalog drafting templates (T5, T6 in skill `scope-lineage-ontology`) used to tell the
  drafter to fill in a unit from the column comment when the digest gave none, so a guessed unit read
  like a confirmed one. Now the unit comes from the digest; when no column an attribute is bound to has
  one, the drafter writes no `unit` and the sentence 「待 owner 确认：单位」 in `notes`, and a metric
  over such a measure has no unit either. `catalog validate` no longer warns `measure_without_unit`
  for a measure carrying that sentence (one with neither is warned as before), so the
  `attribute_unit` coverage of a catalog drafted this way is lower. `catalog_check.py` follows:
  such a measure, and a metric over it, are no longer findings; they are listed for the owner with a
  count, beside a new list (with `--digest`) of measures whose unit no bound column has in the
  digest; a new finding `unit_in_digest` reports a measure carrying the sentence while the digest
  does give a unit for a column bound to it -- an existing catalog may gain findings from it. The
  runbook steps S10c, S10d and S10g say who reworks what and that the orchestrator copies both lists
  into `RESULT.md`'s pending-confirmation summary.
- **New: `catalog context` marks a measure's unit the table semantics do not give.** With
  `--semantics`, a `measure` attribute's unit on a column's binding, and a metric's unit over that
  measure (`--concept` with a concept or a metric), are compared with the table semantics per
  attribute: a unit no bound column has in the material is printed with
  「（材料未给，目录所填未经确认）」, no unit with 「单位：材料未给」, and a unit only the material has
  with 「（目录未填）」; the JSON gains `material_unit` (`doc_format` unchanged). Without `--semantics`
  the pack is unchanged. The same answer reaches `cli_catalog_answers.context` and the service. The
  answering workflow (`catalog-answers.md`) now fetches a metric with `--semantics` and treats a unit
  marked 「材料未给」 as an assumption or a pending item, not a conclusion.
- **New: a read-only browse page for a built catalog, served by `scope-lineage-service http` at
  `/`.** Domains, concepts, metrics and tables with hash links; a concept's neighbourhood drawn as an
  SVG relations graph with each relation's join conditions; a table's catalog facts beside its
  table-semantics document (sections collapsible); and a board of the open questions from the
  table-semantics documents and the pending file, filterable by table, concept, status, source and
  text, marking what the catalog does not carry. Plain HTML, CSS and JavaScript packaged with the
  service (no build step, nothing loaded from the network), served from a fixed list of paths under a
  restrictive `Content-Security-Policy`; catalog text is only ever placed as text. Lists are paged on
  the server, so a large catalog is never sent whole. New JSON-only endpoints
  `/api/browse`, `/api/list`, `/api/neighbourhood`, `/api/semantics` and `/api/questions`. `GET /`
  now serves the page; the endpoint list stays at `GET /api`.
- **New: browse answers in `scope_lineage.cli_catalog_answers`** (`browse_index`, `browse_list`,
  `neighbourhood`, `table_semantics`, `questions`, shaped in `render/catalog_browse.py`): a page of
  concepts, tables or metrics, a concept's neighbourhood, one table's semantics document and the
  questions board. They have no command; the command line keeps `query`, `context` and `render`.
- **`catalog pending list` checks a large catalog faster.** The catalog's names are read once for the
  whole report instead of once for each item (`named_finder` in `render/catalog_search.py`); the
  output is unchanged.
- **New: the catalog answers as a service, in a separately packaged `service/` directory.**
  `scope-lineage-service http ONTOLOGY [--semantics DIR] [--pending FILE]` serves `search`,
  `context`, `query`, `check-sql` and `pending list/add` as JSON endpoints (standard library only,
  `127.0.0.1` by default, `GET /api` lists them, `GET /health`); `scope-lineage-service mcp ...`
  offers the same as MCP tools over stdio (official Python SDK), text by default and JSON on
  request. Each answer is what `--json` prints for the same input, the exit code travels with it,
  nothing runs SQL, and the pending file is the only thing written. Files changed on disk are read
  again on the next request. The core package does not include the directory and gains no
  dependency. See [service/README.md](service/README.md).
- **New: `scope_lineage.cli_catalog_answers`**, the catalog answer commands as functions returning
  what `--json` prints (and the text, and the exit code) or raising `CatalogAnswerError` with the
  command's sentence. The `catalog search/query/context/check-sql/pending` commands now call it;
  their output and exit codes are unchanged.
- **`catalog context --columns` works with several `--table` values.** A bare name goes to
  every requested table that has the column -- bound in the catalog, or described by the
  table's semantics document, ignoring case -- so a join key spelled the same on both sides
  comes from both; `table.col` pins the requested table of that name and `db.table.col` is
  taken as written. A name no requested table has is listed once in `missing` with the tables
  tried (`tables`), and a term already asked is not asked again. One `--table` behaves as
  before; `--columns` without a `--table` still exits 2.
- **`catalog context --concept` takes a metric.** A term no concept matches is tried as a
  metric (`metric:<id>`, the id without `metric:`, its name or a term): the pack gives the
  metric's concept with that metric first and says which metric led there (`via_metric`, and
  「由指标 … 找到」 / 「（所问）」 in the text). A metric whose `on` is no concept of the catalog
  is listed in `missing` with the metric. `doc_format` stays `catalog-context/1`; both
  additions are optional fields. The `catalog-answers` walk uses both.

## 0.15.0
- **New: draft a `domain-profile/1` from the corpus.** `scope-lineage domain-profile evidence
  --lineage --schema --out` counts, per table-name suffix, how statements read and write the
  tables' partitions, and collects the column, key and table comments and table-name words a
  writer drafts qualifiers and concept words from (`evidence.json`, `domain-profile-evidence/1`,
  and `evidence.md`). Range reads suggest `incremental`; single-partition reads are only ever
  pending, because reads cannot tell a daily full snapshot from a daily increment -- the tool
  never suggests `full`. `scope-lineage domain-profile check` holds a draft to that evidence: a
  word must hit the material under the downstream command's own matcher, every entry needs a
  reason line, and a `full` suffix needs a person's accept in a
  `domain-profile-confirmations/1` file (`--confirmed`). The runbook gains the optional step
  S2a (writing prompt `references/domain-profile-prompt.md`, template `T-domain-profile`), and
  `next_step.py` points to it when `env.sh` names no profile. See
  [domain-profile](docs/en/domain-profile.md#drafting-a-profile-from-the-corpus).

## 0.14.0
- **Re-parsing after `describe` no longer fails; it deletes the old `semantic.*`.** `describe`
  writes `semantic.json` / `semantic.md` next to `lineage.json` by default, but the task writer
  did not know those names and refused to replace the directory (`input_failed=1`). They are now
  treated like `mapping.md` / `warnings.md`: views derived from the old contract, removed when a
  new parse generation replaces the task directory. Run `describe` again after re-parsing.
- **`tables --merge` no longer crashes on a bare name another corpus makes ambiguous.** A bare
  `t` that one corpus folded into `ods.t` became its own group once a second corpus brought
  `dwd.t`, and no card answered for it (`IndexError`). The merge now matches cards by table and
  aliases, so `t` gets a card with `ambiguous_bare_name` that keeps the bare-name reader; a group
  no card answers for gets a card holding only that finding.
- **A comment in target DDL no longer hangs `parse`.** `id BIGINT, -- user's id` hid the column
  list from the keyword-column rewrite, so a column named `not` reached sqlglot unquoted and the
  load never returned. Comments are now skipped in the same pass that tracks quotes; a `--`
  inside a `COMMENT '...'` string is still text.
- **A metadata file holding only a UTF-8 BOM is reported as empty** (`MetadataFileError`)
  instead of failing with `IndexError`.
- **One unusable file in a `--target-ddl-metadata` directory costs only that file.** An empty
  file, a file that is not UTF-8, or a JSON array used to abort the whole directory; like a
  malformed JSON file, it is now recorded in `metadata_conflicts` (`metadata_rejected`) and the
  rest loads. A single named file still raises, and so does a directory where nothing loaded.
- **`questions`: a file whose top level is not an object exits 2 and says so.** The reader
  returned the int 2 for "cannot read" and handed any other JSON value on, so a file holding
  `false` or `0` exited 0 with no output, `7` exited 7 and `300` exited 44. Every
  `questions` subcommand now reports `top level is <type>, not an object` and exits 2 (a
  top-level list or null, which used to exit 1 with a doc_format message, exits 2 too). Who is affected: scripts that matched on exit code 1 (or on 0 for a file holding `false` or `0`) for a `questions` file whose top level is not an object.
- **`questions grading-sheet` reads code fences the CommonMark way.** A line like
  ```` ```dt``` 是分区列 ```` opened a fence, and a ```` ```bash ```` line inside a block closed
  it, so every later answer heading was swallowed into the first answer ("no answer for ...").
  A backtick fence's info string may not hold a backtick, and a closing fence is the opener's
  character, at least as long, with nothing else on the line.
- **`glossary --template t.json` writes `t.md` and `t.json`.** It used to write the form to
  `t.json` and then overwrite it with the data, leaving no form.
- **`--only A B` run inside `packets/` no longer takes `B` for the directory.** The last word was
  read as the directory whenever a folder of that name existed, so `semantic status` silently
  dropped a table and `semantic validate` read a packet folder as the documents directory. A
  `db.table`-shaped word is now never a path; the missing directory is a usage error (exit 2).
- **The batch `metadata_gaps.json` lists unbound parameter tables, as documented.** A batch
  `parse` wrote the manifest without `unbound_parameter_tables` (only `--metadata-preflight`
  filled it) and wrote none when unbound tables were the only gap. Both are fixed.
- **Breaking -- a SELECT-list name that is also a source column reads the column, not an
  earlier alias.** No format changes number; the source of existing outputs changes. In
  `SELECT fee AS amt, amt AS fee FROM ods.x` sqlglot expanded the second `amt` into the alias,
  so both outputs came from `fee` with `trace_complete` true and no warning; likewise
  `SELECT new_code AS status, status AS old_status` gave `old_status <- new_code`. Spark reads
  the FROM clause's columns before a lateral column alias ("A local column reference takes
  precedence, over a lateral column alias",
  https://docs.databricks.com/en/sql/language-manual/sql-ref-name-resolution.html;
  SPARK-27561). The GROUP BY shield of 0.11.2 now covers the SELECT list under the same
  condition: when Schema, a derived table's or a CTE's listed columns prove a source has the
  name, the column is kept. A name no source has is still the lateral alias. A name the
  metadata cannot settle (a table without Schema, a `SELECT *` CTE) keeps the alias reading and
  carries the new warning `lateral_alias_ambiguous`, reported only where sqlglot actually
  expanded the alias. Who is affected: any stored lineage, profile or table-semantics packet
  built from such a projection; `sources`, `expression`, `field_mapping_chains` and
  `end_to_end_lineage` of those outputs change. What to do: re-run `parse`, rebuild packets in
  a table-semantics run, and treat `lateral_alias_ambiguous` like `ambiguous_unqualified` (see
  the READMEs' migration section). The 0.11.1 test that pinned the alias reading now asserts
  the source column.
- **Fixed: a WHERE or GROUP BY column no longer comes out as `__lineage_where_column__<name>`.**
  The shields added in 0.11.1 and 0.11.2 rename a column while sqlglot qualifies the statement
  and rename it back afterwards, but only the node objects they saved. Expanding a lateral,
  GROUP BY or HAVING alias copies the aliased expression -- a scalar subquery with a shielded
  WHERE, say -- and every copy kept the placeholder, which reached `raw_sql`, the column list and
  the physical sources as if the table had such a column. The restore now scans the whole
  qualified tree and qualifies each restored column by its own nearest SELECT; a placeholder
  that still survives fails the test suite and, in production, is stripped after a Python
  warning (`ShieldPlaceholderLeak`). Both shields also compare alias names case-insensitively,
  as Spark and sqlglot do, so `SELECT 'ALL' AS BIZ ... WHERE biz = ...` keeps its filter.
- **`join_key_pairs[].left` / `.right` gain an optional `bare` field; uniqueness proofs only
  read pairs whose right side is a bare column.** `ON t.region = substr(u.user_id, 1, 2)` is
  still recorded as a key pair (so `trace_status` and warnings do not change), but many right
  rows share one prefix, and the fan-out verdict and the ontology's table relations used to
  prove the JOIN safe / `many_to_one proven` from it. Both now skip a pair whose right side is
  not a bare column; a contract written before the field existed is read by parsing the pair's
  `expression`, and an expression that does not parse counts as not bare. The incremental
  cache payload version is bumped, so cached facts are recomputed once. Not breaking: existing
  fields keep their values. Some fan-out verdicts change from `safe` to `risk`.
- **Uniqueness proofs no longer borrow evidence about other rows** (`describe`, `tables`,
  `ontology`). A `row_number() ... = 1` filter now proves a JOIN's right side unique only when
  it reads the window column through that JOIN's own right input -- a sibling CTE filtering the
  same window, or `WHERE r.rn = 1` beside a second alias `r2`, no longer counts; `rn = 1` under
  an OR, a NOT or a CASE no longer counts anywhere; and a ROOT `WHERE r.rn = 1` on a joined side
  no longer makes ROOT's output "deduplicated by the partition key". An equality pin
  (`WHERE a.status = 'X'`) now drops only the grouping key read from the same input (by
  `input_ref_id`), so `GROUP BY a.user_id, b.status` keeps `b.status`; an `AMBIGUOUS` column
  pins nothing, and `ORDER BY b.dt` over `WHERE a.dt = ...` is no longer read as ordering by a
  pinned column. A bare table name that several qualified tables in the corpus could be no
  longer borrows the first one's card key. Some `candidate_keys`, `key_confidence`, fan-out and
  window-intent values change toward the weaker, correct answer.
- **`catalog build --lineage`: no false `grain_mismatch` for a renamed or pinned key.** The
  evidence compared the catalog's declared grain (target columns) with the logical keys of the
  scope that decides the grain -- a CTE's own column names, keys a WHERE pins included -- so a
  write that renames its key in the outer SELECT, or pins one grouping column, was reported as a
  mismatch. `grain_proof.keys` now reads the statement's `candidate_keys` at every confidence. A
  key that holds but is not written on target columns (`proven_unexposed`) reports the new
  conflict rule `grain_not_exposed` instead of `grain_not_proven`.
- **`catalog search`: from a business word or a whole question to the catalog's own names.**
  `catalog query` matches names exactly, so a reader holding a colloquial word got exit 1.
  `search` ranks concepts, metrics, attributes, identifiers, code sets and tables against the
  text and prints the best few (kind, id, name, one line, where it lives) to choose from. The
  match is lexical -- two-character windows over CJK text, words over letters and digits -- and
  needs nothing beyond the standard library; `--semantics` also matches what each table's
  semantics document says the table is. It offers candidates and never decides.
- **`catalog search`: a question that names two things lists both.** One concept's attributes,
  identifiers and tables could fill the first places and push out the concept for the other
  thing the question asks about. Now a concept's members take at most two places before every
  concept the text names (in its own name, synonym, term or id) is listed; the rest follow by
  score. Words that only frame a question (每个, 多少, 是否, a window holding 的 ...) are left
  out of the text. A text about one thing, and `--kind` without `concept`, keep plain score
  order; the JSON shape is unchanged.
- **`catalog context`: what one query needs about a few tables, in one answer.** A table's
  semantics page is the whole document, tens of kilobytes a table. `context --table` returns
  the catalog facts (grain, time columns with their roles, the table and column each foreign key
  joins to with the JOINs the corpus showed, constraints, metric names, evidence conflicts) and
  the parts of the table-semantics document a query depends on (how to read it, not-for, watch,
  open questions, the rules its scope cites, its downstream readers, one line a column); `--column` answers one column in
  full; `--concept` gives a concept's constraints and its metrics spelled out. A table with no
  semantics document says so. `--json` prints `catalog-context/1`.
- **`catalog context --brief`, `--focus`, `--columns`: a smaller pack in fewer calls.** `--brief`
  keeps every catalog fact and every reading caveat (what a row is, how to read it, scope, not-for,
  watch items, open questions, the text of cited rules) and shortens the rest: columns by name
  grouped by category, cited rules without SQL, downstream readers by table, and a column whose table
  is in the same pack points to the table's notes instead of repeating them. `--columns a,b,c` names
  columns of the one `--table`, answered in full in the same pack. `--focus` narrows each table's
  watch items, open questions and cited rules to the requested columns by their `column:<name>`
  references; items that name no column always stay, and the pack counts what was left out
  (`semantics.focus.left_out`). The default pack is unchanged; `query` gains `brief` / `focus`
  only when given.
- **`catalog context` with two or more `--table`: how each pair joins (`links`).** One entry per
  pair of requested tables: the column pairs the catalog backs between them (shared identifier or
  a recorded corpus JOIN, each saying which -- the same judgement `check-sql` makes, now in one
  shared module `render/catalog_joins.py`), whether the join columns cover each side's recorded
  grain (one row per key, one row once a snapshot's partition / a zipper window is pinned, several
  rows per key naming the open grain columns, or not known when no grain is recorded), the filters
  each table needs (a `snapshot` table's partition, a zipper's window), the partitions that are
  not filters (`partitions`: an `incremental` table's partition is the write batch, not the event
  day, with the event-time columns to filter a period on; or a form the catalog does not record),
  and a SQL skeleton (`FROM a JOIN b ON … WHERE …` with string placeholders, plain `JOIN`, the
  cautions as comments; no partition predicate for an incremental table, a
  `'<period_start>'` / `'<period_end>'` range on its one event-time column instead). `ON` does not AND every backed
  pair -- they are often different paths -- but takes the one meeting the most grain columns plus
  pairs that close an open grain column; the rest are commented alternatives. With no backed pair
  there is no skeleton and `bridges` names the tables backed to both (one hop). Every demo
  skeleton passes `check-sql` with no `join_not_recorded` or `missing_partition_filter`. A single
  `--table` pack gains `partition` when the table has a partition column, and its 「目录」 block
  says beside the time columns whether each partition is a full copy (read one), the write batch
  (filter the period on the event time) or not recorded; `doc_format` stays `catalog-context/1`.
- **`catalog check-sql`: check the query an agent wrote against the catalog.** `check-sql
  <ontology.json> <sql-file | ->` parses the SELECT statements, and the query inside INSERT and
  CTAS, with the lineage parser (CTEs,
  subqueries, UNION branches and aliases resolved to physical tables, `scope.query_facts`) and
  reports `table_not_in_catalog` (info), `unknown_column` (error), `column_unchecked` (info),
  `join_not_recorded`, `missing_partition_filter`, `fan_out_unaggregated` and
  `code_value_unknown` (warnings), each with what the catalog records instead. A column is called
  absent only when the table card count (`build --tables`) shows the bindings are every column the
  table has; a JOIN is judged as a whole, so pairs that only narrow a recorded join stay silent;
  `missing_partition_filter` judges a partition only on a `snapshot` table (each partition a full
  copy) -- an `incremental` table's partition is the write batch and a period is read across
  partitions, and a zipper's or an `unknown` form's partition is not judged either -- and a
  zipper's validity window on every zipper;
  the fan-out rule fires when a SUM / COUNT over one directly read table meets another directly
  read table whose grain the join columns and pinned columns leave open. `--json` prints
  `catalog-sql-check/1`; exit 0 clean (info allowed), 1 an error or warning, 2 unreadable input or
  SQL that does not parse (with line, column and the text around it).
- **`catalog check-sql` lists `/* 待确认：… */` placeholders; `catalog pending` keeps them for
  the owner.** An agent that meets a business word the catalog does not define writes the SQL
  with a placeholder comment beside a neutral predicate or value (`AND /* 待确认：… */ 1 = 1`,
  `col IN (/* 待确认：… */ 'v')`) instead of guessing. `check-sql` now returns `placeholders`
  (statement, text, and the physical `table` / `column` when the comment sits right after
  `<column> <op>` or `<column> IN (`, else none) and one `pending_definition` info finding each;
  the exit code is unchanged. The comments are read from the token stream
  (`scope.sql_placeholders`), because sqlglot attaches a comment to a nearby node that does not
  say what it sits next to. `catalog pending add <file>` appends one `catalog-pending/1` JSON
  line per missing definition -- from `--missing` (with `--term`, `--table`, `--column`,
  `--proposed`) or from a SQL file's placeholders (`--from-sql`), always with `--question` and a
  date (`--date`, default today) -- and never rewrites a line. `catalog pending list <file>
  [--ontology] [--semantics] [--json]` groups entries by normalised text (no fuzzy merging),
  counts hits and questions, and marks the question a table-semantics document already records
  about the same column and the catalog objects whose own name, synonym, term or id now is the
  entry's text or term. It records and reports; it never edits the catalog.
- **Skill: answering a data question by writing SQL is one walk.** `workflows/catalog-answers.md`
  in the `scope-lineage` skill now goes `search` → one `context` call for all the tables
  (`--columns` / `--column`, `--brief --focus`; the join section and skeleton for two tables;
  `--concept` for a metric) → write the SQL → `/* 待确认：… */` placeholders for what the
  material does not define → `check-sql` (at most three runs) → `pending add --from-sql` → a
  fixed answer layout. It keeps the discipline that held up on a small private sample
  (read how each table is read; leave undefined definitions open; do not hedge what the material
  settles) and adds three rules: use a catalog metric's definition as written, state inputs the
  asker did not give as parameters, and say what makes rows unique (dedupe by the key the
  material names, not just warn). Date columns follow the pack's partition line: one partition of
  a snapshot table, the event-time column (never a partition predicate) for an incremental one;
  a `check-sql` warning is fixed only when the pack agrees. Column names come from `catalog
  query <O> table <T>` before the one `context` call. A routing table at the top sends value,
  impact and "can rows repeat" questions to their commands, answered direct answer first; the
  seven-part layout is for questions answered with SQL. For a run of questions each
  question goes to a sub-agent and the main conversation keeps a brief of at most 5 KB.
  `references/catalog-questions.md` keeps the `catalog query` lookups and the seven reporting
  rules and points to the walk for SQL.
- **`expression_features.functions` / `has_udf`: a CAST type or a comment is not a call.**
  `CAST(x AS DECIMAL(18, 2))` published `decimal` as a function, and a block comment kept inside
  an expression (`/* note(x) */`) published `note`; neither is in the function catalog, so an
  ordinary CAST or a commented expression was marked a UDF black box. Literals and comments are
  now skipped by one shared splitter (`scope/sql_text_spans.py`), and a name written where a type
  goes (after `AS` or `::`) is not collected; `char(65)` called as a function still is.
- **Text rewrites leave string literals and comments alone.** Expansion rewrote a reference
  inside a literal or comment (`CONCAT('see c.v now', c.v)` published `'see (amt * 2) now'` in
  `expanded_expression`), the qualify-fallback substitution did the same to unqualified names,
  keyword repair quoted a word inside a literal (`'no using here'` became ``'no `using` here'``
  in `expression`), and a literal ending in a backslash (`'\\'`) hid the reference after it, so
  `expanded_expression` dropped the call around it or kept a local alias. All of these now go
  through the shared splitter. `display_expression` no longer drops a struct field named like the
  table alias (`u.profile.u.name` displays as `` `profile`.`u`.`name` ``).
- **`expanded_expression` keeps operator precedence.** An upstream expression substituted into
  a later one was left unwrapped when it merely started with `(` and ended with `)`:
  `(x + 1) + COALESCE(y, 0)` substituted into `v * 10` published
  `(x + 1) + COALESCE(y, 0) * 10`. It is now left unwrapped only when its first `(` is the one
  its last `)` closes.
- **Each GROUP BY / PARTITION BY / ORDER BY key carries its own `source_fields`.** The per-item
  fields of `aggregation_detail.group_by_items` and `window_specification.partition_by` /
  `order_by` were cut from the clause's flat reference list by counting columns, which the list's
  de-duplication does not preserve: `GROUP BY 'c', a.y` gave the constant `y` and left `a.y`
  with no field. Each item now takes the references resolved for it.
- **`magic_number` no longer warns about a type's precision.** `CAST(x AS DECIMAL(18, 2))` was
  warned about the literal `18`; a literal inside a type's parameters is now skipped, and a value
  literal in the same expression is still warned about.
- **Comment masking: a date after an offset is no longer a phone number.** The international
  phone rule had no boundary, so `T+1 20260802`, `UTC+8 20260802` and `金额 +1000000` became
  `<phone>`, and a 20-digit key lost its head (`<phone>890`). The rule now needs 9 to 15 digits
  of country code and number, refuses a run that continues with another digit, and refuses a
  number part that is exactly an 8-digit date. A number glued to an ASCII label (`tel+86…`) is
  still masked. Two narrow shapes are deliberately let through: 8 digits or fewer in total, and
  a number part that reads as a real date (`+86 20231215`). An 18-digit ID number must now have a
  birth year from 1900 to the current year, so `110101000101011234` is left as written.
- **`--metadata-patch`: a refused entry is reported, not dropped.** A column key with only two
  parts (`a.amt`) and a table fact containing `@` vanished without a word: counted nowhere, not
  in `unmatched`. The run now prints `rejected=N (key (reason), …)` (`patch_rejected=N` under
  `describe`), by key and reason only, never the refused text.
- **A table fact refused for holding `@` leaves a warning.** The privacy rule is unchanged
  (any `@`-bearing value is still refused), but `metadata_coverage.metadata_conflicts` now
  records `{"reason": "privacy_refused", "issues": ["<key> contains @, refused by privacy rule"]}`
  and `semantic.json` lists it under `findings[]` as a `metadata_conflicts` warning naming the
  keys, never the value.
- **`semantic validate` check 5: a qualified quote cites only its own filter.** The comparison
  dropped every table qualifier, so quoting `a.is_deleted = 0` also cited `b.is_deleted = 0`,
  and a dot inside a string literal was stripped too (`x = 'p.q'` matched `x = 'q'`). A quote
  that writes a qualifier is now held to it (the filter's own qualifier or its table's name);
  an unqualified quote still matches loosely, and literals are kept as written. Some documents
  that passed check 5 now fail it: they cite one side of a pair and must cite the other.
- **Check 5: a quote with a dangling `AND` still cites its conjuncts.** An unparsed quote is
  tried again without a leading or trailing `AND` / `OR`; the last-resort split counts
  parentheses, skips strings and keeps `BETWEEN x AND y` whole, and parentheses around a
  conjunction are looked through.
- **Check 12: a number glued to a unit is not a code.** `近30天活跃标志` read as code `30` =
  `天活跃标志`, so a document that left `30` unconfirmed failed. Glued pairs now follow the
  glossary's rule (shared as `glossary_values.glued_pairs_hold`: two or more pairs, one code
  width, distinct labels) and no label may open with 天 / 元 / 年 / 月 / 日 / 个 / 次 / %.
  `0未推送，1已推送` still reads as two codes.
- **Check 11: negating phrases and a second producer.** `未能通过`, `无法正常使用`, `不曾成功`
  are no longer success-like (a phrase is matched whole, so `非常成功` still is). When two tasks
  write the same value and one cannot list its source values, the other's list is kept
  instead of being erased, so the merged-value warning no longer disappears.
- **`semantic status`: a review whose digest is a placeholder is `review_malformed`.**
  `reviewed_doc_digest` and a present `reviewed_packet_digest` must be sixteen lower-case hex
  digits. A copied placeholder (`<doc_digest>`, `TODO`) used to read as "the review read
  another packet" (`review_packet_stale`) and its findings were dropped; it is now
  `reviewed review_unparsed review_malformed` and no step dispatches it. The status JSON's
  `summary.flags` gains the `review_malformed` key.
- **`window_context_sources` and MERGE condition entries say which state they read.** Like
  `value_sources` and `row_membership_sources`, an entry naming a relation the script wrote
  now carries `source_state`, and `session_scoped: true` when that relation is a temp view.
  This covers `window_context_sources` (beside `role`), a MERGE's `value_condition_sources`,
  and `effect.rowset_effect.membership_sources`. New optional keys; entries naming a table the
  script never wrote are unchanged.
- **`fold_session_scoped` no longer drops or leaves behind what a temp view decided.**
  - A value read through a view keeps the view's own row conditions: `SELECT id FROM tv`
    over `tv ... WHERE amt > 0` now folds `amt` into `row_membership_sources` (every hop of a
    chain), as the equivalent CTE does. The row used to say `value_sources_folded: true`
    with the condition gone.
  - `window_context_sources` and `value_condition_sources` are folded too, so a window or
    MERGE condition read through a view no longer names the view after it is dropped. An
    unstamped entry naming a session relation (a document from an older producer) makes the
    row `value_sources_folded: false` with the new reason `session_scoped_reference_unmarked`.
  - A temp view nobody reads is dropped from `end_to_end_lineage` and `final_table_states`.
  - `COUNT(*)` through a view that reads another view folds through every hop, with each
    hop's row conditions, instead of stopping at `rowset_relation_unresolved`.
  - A chain of views whose conditions all read the previous view folded in time exponential
    in its length (N=13 took seconds); answers are now cached per column and state, and the
    walk is linear.
- **`--cache-from` borrows across layouts.** A fact file was found only by the task's path
  under `--lineage`, so a superset corpus borrowed nothing from a subset run (`task_a` vs
  `domain_a/task_a`), nor from a single-file run, whose fact file was also a hidden
  `.-<digest>.json`. Each cache now lists its fact files by `lineage.json` digest in
  `.cache/by-content/index.json`, and a borrow falls back to that list; every candidate is
  still judged on its own fingerprints and options digest. The single-file fact file has a
  visible name. `payload_version` is 3, so existing caches are recomputed once.
- **`tables` and `ontology` remove the pages they no longer publish.** A card for a table
  no task touches any more, or a concept page merged away, stayed in `tables/` /
  `concepts/` and kept answering -- with or without `--incremental`. A run that publishes
  markdown now deletes the `tables/*.md` (and, for `ontology`, `concepts/*.md`) that this
  command's own record of its last run names and this run did not write: the index's
  `written` list, or the `tables.json` / `ontology.json` the last run wrote. Files you put
  there, and cards another command wrote into a shared `--out`, are left alone.
- **Breaking -- `set_op` reads UNION's de-duplication, and EXCEPT / INTERSECT are modelled.**
  No format changes number; existing `set_op` values change. sqlglot keeps UNION's DISTINCT in
  `args["distinct"]`, but the builder read `args["kind"]` (always empty), so every UNION was
  labelled `UNION_ALL`. A de-duplicating UNION is now `UNION`. A flattened chain is labelled by
  the operator that produces its output: `A UNION ALL B UNION C` is one `UNION` scope, while in
  `A UNION B UNION ALL C` the DISTINCT pair keeps its own nested `kind=union` scope labelled
  `UNION` under the `UNION_ALL` one, since only those two branches are de-duplicated. The label
  is not used to infer keys. Separately, `EXCEPT` and `INTERSECT` were not recognised at all:
  the statement came out with zero columns, no edges and no gap. They are now `kind=union`
  scopes with `set_op` `EXCEPT` / `INTERSECT`; only the first (left) branch supplies column
  values, and the other branches, which decide which rows survive, are reported by the new
  fact gap `set_operation_semantics_partial` (`root_impact`, so `analysis_status` is
  `partial`). `duplicate_table_in_union` is not raised for them: the same table on both sides
  is the set form of an anti-/semi-join. Who is affected: consumers that compare `set_op` with `UNION_ALL`, and stored
  lineage of statements with a DISTINCT UNION, EXCEPT or INTERSECT. What to do: accept the four
  values, read EXCEPT / INTERSECT values from the first branch only, and re-run `parse` (see
  the READMEs' migration section).
- **Fixed: `GROUP BY CUBE / ROLLUP / GROUPING SETS` keeps its keys and no longer proves a
  single row.** sqlglot keeps those keys outside `group.expressions`, so the scope had no
  GROUP BY and the semantic profile published `single_row` with a `proven` empty key -- a wrong
  uniqueness claim that reached table cards. The keys are now read from every form, the scope
  gains the optional field `grouping_kind` (`cube`, `rollup`, `grouping_sets`, `with_cube`,
  `with_rollup`, `mixed`; absent for a plain GROUP BY), and the profile lowers such keys to
  `candidate` with the reason in `key_evidence`: subtotal rows carry NULL in the rolled-up keys,
  and a NULL already in the data shares a key tuple with one.
- **Fixed: Hive's FROM-first multi-table insert is modelled.** `FROM src INSERT OVERWRITE TABLE
  t1 SELECT ... INSERT ... t2 SELECT ...` is not parsed by sqlglot: every INSERT clause was
  dropped and the task reported one unsupported `SELECT` with no word about the targets. The
  statement is now split before parsing, on sqlglot's tokens, into one `INSERT ... SELECT
  <projection> FROM <shared FROM> <branch clauses>` per target, disclosed by the new task
  warning `multi_table_insert_split`; statement ids and `table_state_graph` follow the split
  statements, and the script keeps its line count. A statement whose targets the shared FROM
  also reads is not split (Hive reads the source once; sequential INSERTs would read the first
  branch's output) and gets the new task gap `multi_table_insert_unsupported` listing every
  target.
- **A named window reads the columns of its definition.** `ROW_NUMBER() OVER w` with
  `WINDOW w AS (PARTITION BY user_id ORDER BY ts)` was a CONSTANT and `SUM(amt) OVER w` lost
  `user_id` and `ts`: the partition and order sit in the WINDOW clause, which nothing read.
  Named windows are now inlined into every `OVER` that names them before scopes are built,
  including a window built on another (`w2 AS (w1 ORDER BY ts)`, `w2 AS w1`) and an `OVER`
  that refines one (`OVER (w ORDER BY ts)`). The window's `expression` / `raw_expression`
  text now shows the inlined specification.
- **QUALIFY is read (new `predicate_type="qualify"`).** The clause was ignored: no logic
  block, role `pass_through`, and the window's columns appeared only in the raw SQL. It is now
  a `logic_type=filter` block with `filter_predicate_detail.predicate_type="qualify"` (id
  `logic:<scope>:qualify:<n>`), and each window function the clause computes gets its own
  window block (`output_field` null, the testing conjunct in `filter_after_window`). A
  ranking window pinned to a small constant makes the scope `dedup`, and `ROW_NUMBER() ... =
  1` at ROOT proves its partition keys unique in the semantic profile, the same reading the
  subquery form already had. The statement's output columns are unchanged (the clause is not
  rewritten into a subquery). Consumers that list WHERE conditions from `logic_type=filter`
  blocks should skip `predicate_type` other than `where`, as `mapping.md` does.
- **A member of MAX_BY / MIN_BY / FIRST / LAST of a STRUCT keeps the aggregate.**
  `MAX_BY(NAMED_STRUCT('val', a.amount), a.ts)` read through `.val` came back as the bare
  `amount`: the aggregate and the `ts` that chooses the row were dropped. Only MAX / MIN were
  recognised. The member now moves inside the aggregate (`MAX_BY(amount, ts)`), so its
  sources are the member's columns plus the ordering column, with transform `AGGREGATE`.
  Members are found in the AST by name, so a computed member of a plain STRUCT
  (`NAMED_STRUCT('a', COALESCE(c1, 0), 'b', c2)` read through `.a`) reads only `c1` instead
  of every column of the STRUCT.
- **Breaking -- PIVOT and UNPIVOT produce Spark's column set.** A `SELECT *` over a PIVOT returned only
  the IN-value columns, marked `DIRECT`, without the FOR column, and one column for several
  aggregates; an outer reference to a grouping column was dropped as dangling. It now
  returns the implicit grouping columns (the relation's columns neither aggregated nor
  pivoted on) followed by one `AGGREGATE` column per IN value and aggregate, named
  `<value>_<alias>` when there are several aggregates, each reading the aggregate's columns
  and the FOR column; the grouping columns are recorded as the scope's GROUP BY, so the
  semantic profile keys the output by them instead of calling it a single row. `p.<grouping
  column>` through a pivot alias resolves. An UNPIVOT, which was silently expanded as the
  original table, now gives the columns outside its IN list, the name column (`CONSTANT`,
  one literal per IN item) and the value column read from the IN columns. Explicit
  unqualified references to pivoted or unpivoted columns (`SELECT dept, q1 FROM ... PIVOT`)
  are still reported as unresolved. Who is affected and what to do: see the next PIVOT entry.
- **A `JOIN ... USING` key is the side Spark outputs.** sqlglot expands a merged USING column
  into `COALESCE(left, right)`, so an INNER join's key was published as a `cleaning`
  EXPRESSION over both tables. INNER, LEFT, SEMI and ANTI now read the left key, RIGHT the
  right key, and only FULL OUTER keeps the coalesce -- in the SELECT list, WHERE and GROUP BY
  alike; a later USING join of the same column matches that carried key in its ON. A
  `COALESCE` the author wrote is left alone.
- **A ranking window is `dedup` only when a reader pins its own column.** The window scope's own
  `WHERE a.rn = 1` (evaluated before the projection, so a source column) and a reader's
  `o.rn = 1` on another table both used to make the scope `dedup`; both are `window` now.
- **A MERGE's ON and WHEN conditions are on its ROOT.** ON is recorded in `scopes.ROOT.joins`
  (`join_type: "MERGE"`, target to USING), so a MERGE whose actions read only constants still
  depends on its USING relation; each WHEN condition is a `filter` logic block with
  `filter_predicate_detail.predicate_type: "merge_when"`. ROOT's `role` follows (`join`), and the
  target a condition reads is not added to `depends_on`.
- **`struct_col.field.leaf` without an alias, in a SELECT over several tables, binds to the one
  input with that struct column** (AMBIGUOUS when several have it) instead of reading `field`
  as a table alias.
- **`LATERAL VIEW JSON_TUPLE(...) t` / `STACK(n, ...) t` without column aliases** name their
  outputs `c0, c1, ...` and `col0, col1, ...` as Spark does. INLINE without metadata is still a
  gap.
- **An AMBIGUOUS reference keeps its candidate tables as inputs.** `related_metadata` took it for
  a table named `AMBIGUOUS` and dropped it, so a table read only through an ambiguous column
  vanished from `input_tables`; each candidate table is now an input with the column used.
- **`has_aggregate` finds an aggregate wrapped in another function.** It is read off the AST (any
  aggregate function, plus a Spark name table for calls sqlglot does not type), so
  `ROUND(STDDEV(x), 2)` and `COALESCE(MAX_BY(v, dt), 0)` are `aggregate_expression` with
  `grain_effect: changed` instead of `preserved`.
- **A DELETE / UPDATE / MERGE condition column no table can be proven to own is a gap.** An
  unqualified column in a condition subquery over several tables was written as
  `{"table": "UNKNOWN"}` beside `trace_complete: true`. The schema now settles it when exactly
  one of the tables has the column; otherwise the field gets no name and the task document
  records the new `row_condition_source_unresolved` fact gap (`root_impact: true`), the same as
  an INSERT condition: `trace_complete` keeps answering only whether the values were traced. An
  UPDATE assignment whose value reads such a column is a value, so that column keeps the
  `UNKNOWN` value source and gets `trace_complete: false` with that missing reason.
- **`scope_profile` tells tables from session relations one way.** `direct_source_tables`
  required a dot in the name and `physical_source_tables` did not, so a bare table read
  directly was summarized as "上游可追溯至" (traced back to). Both lists now count any name that
  is not a scope of the statement; in a task document a temporary view or cached relation an
  earlier statement defined is a session relation and is in neither list (it stays in
  `direct_inputs`), and `business_summary` follows.
- **Breaking -- key-fold candidates: a leading `id_` / `no_` stays in the key stem.** `key_stem` took `id`
  / `no` off the front of a key as well as the back, so `id_card_no` reduced to `card` and an
  identity-card table folded into one concept with a bank card's `card_no`. Only a trailing
  `id` / `no` is a key marker now (the other affixes are still taken off both ends), and the
  role names read from column names follow. Concept ids change where a key column starts with
  `id_` or `no_` (`concept:card` → `concept:id_card` in that example). Who is affected: corpora with a key column
  that starts with `id_` or `no_`, and any `concepts.overrides.json` that names such a concept by
  its old id. What to do: an entry that names the old id is reported as unknown on the next run;
  rename it to the id `ontology.json` now publishes (the `identity.stem` of the concept holding
  those tables) (see the READMEs' migration section).
- **Key-fold candidates: one English comment no longer retires a key stem.** The generic-stem
  evidence rule intersected the Chinese two-character fragments of three or more different
  comments, and an English comment has none, so `客户编号` / `客户号` / `Customer ID` retired
  `customer`. Only comments containing Chinese take part; with none, the rule does not apply.
- **Table cards keep the producer's grain evidence and never write `None` as a key.**
  `tables.json` `produced_by[].grain` gains an optional `evidence` (the producer's own
  `output_shape.grain.evidence`, present only when non-empty), so a reader's `grain_text` for a
  producer that could not decide its grain gives that producer's reason (a UNION, say) instead
  of 「结构未记录原因」. A logical key the SELECT never projected is written as its expression
  (`UPPER(a.k)`) instead of the string `None`. The unused producer-side type pass is removed;
  column types still come from the target's metadata.
- **`ontology --export shacl,linkml` escapes every control character.** A comment holding a
  carriage return went out raw, which made the Turtle file invalid and was folded to a space by
  a YAML reader. `\r` is now escaped, and the rest of C0 and DEL go out as `\uXXXX`.
- **Catalog pages: a rule cites a table by its whole name.** `scopes.md` and `catalog query`
  matched a rule's expression by substring, so a rule about `db.t_order_refund` was listed under
  `db.t_order` too. The name must now stand alone or be followed by `.column`.
- **Catalog pages count metrics in the drafted share.** `catalog validate` counted metrics, but
  `index.md` (whole document) and each concept's `governance.md` row and page line left them
  out. A metric now counts on the document and on the concept it is `on`. The ontology-json/3
  schema lists `metrics` under `required`; `catalog build` has always written it.
- **Breaking -- `catalog validate` checks whose attributes a metric uses.** A metric's `measure` and its
  attribute dimensions must belong to `on` or to a concept linked to `on` (a linked role with
  its player); otherwise `metric_measure` / `metric_dimension` is an error. Catalogs whose
  metrics measured or broke down by an unrelated concept's attribute used to pass and now fail.
  New warning `grain_identifier_unbound`: a representation's grain names an identifier no
  column of the table binds. Who is affected: catalogs with a metric whose `measure` or attribute dimension belongs to a concept that is neither `on` nor linked to it. What to do: point the metric at an attribute of `on` or of a linked concept, add the missing relation or participant, or move the metric to the concept that owns the attribute (see the READMEs' migration section).
- **`catalog merge --atomic`.** New option (with `--out` or `--in-place`): the merge goes into a
  hidden staging copy, is validated there, and reaches the target only with no conflicts, no
  unknown concepts and no validation errors; otherwise nothing is written and stderr says so.
  The default is unchanged: without `--atomic` a merge with validation errors is written, so the
  errors can be read in place.
- **`glossary --template` refuses a path over the dictionary's own files.**
  `--template <out>/glossary.md` wrote the form's JSON over `<out>/glossary.json` (and
  `<out>/glossary.json` the form over `glossary.md`). Such a path is now a usage error, exit 2,
  before anything is written.
- **`validate` checks more references and the task document's own rows.**
  `validate_cross_references` now also checks, in each statement document, every scope's
  `depends_on` and each join's `left_scope` / `right_scope` (a scope or graph node; a MERGE's
  target is accepted as a join side), `input_edges[].source_id` when `source_type` is `scope`,
  and `outputs[].source_logic_blocks` (must be ids of the same scope's `logic_blocks`); in a
  task document, every `source_state` in `value_sources`, `row_membership_sources`,
  `value_condition_sources` and `window_context_sources` must be a `table_state_graph` node.
  `validate_contract_invariants` now checks a task document's `end_to_end_lineage` rows too: a
  row with `trace_complete: true` must not name `UNKNOWN` or `AMBIGUOUS` as a table in its
  value, row-membership or value-condition sources. Each rule had zero violations over the
  example corpus, the golden files and a full private corpus before it was added. A document
  an older version wrote with one of these shapes now fails `validate`; parse it again.
- **Two more ways a row condition published a placeholder table are fixed.** An INSERT whose
  WHERE / JOIN / HAVING read a bare column two joined tables both have put
  `{"table": "AMBIGUOUS"}` into `row_membership_sources`. Like any condition field that reaches
  no physical column, it now gets no name and is a `row_condition_source_unresolved` gap
  (`scope_id: "AMBIGUOUS"`). In a DELETE / UPDATE / MERGE condition, a qualifier is now
  resolved through the query it sits in, each enclosing query, then the written table (its
  alias, else its name): a correlated `t.id` against `DELETE FROM mart.t t` used to be
  published as table `t` and is now `mart.t`. A qualifier none of them declares is treated
  like an unqualified column no table can be proven to own (no name in a condition, `UNKNOWN`
  in an UPDATE value, the `row_condition_source_unresolved` gap either way); it used to be
  published as a table of that name.
- **Breaking -- one table identity in every layer; a catalog is dropped only when configured.**
  No format changes number; table names in existing outputs change. Four rules used to
  disagree: metadata lookup cut any three-part name to its last two segments, table cards
  grouped by dotted suffix, the glossary bucketed by the last two segments exactly, and the
  catalog view kept the last two segments without dropping quotes. So the glossary filed
  `cat2.ods.t`'s codes under `cat1.ods.t`, a bare `orders` read was one card but its own
  glossary owner beside `ods.orders`, and two catalogs' columns were merged with no conflict.
  The target table was not lower-cased either: `SPARK_CATALOG.mart.y` kept its catalog with
  `spark_catalog` configured, and `MART.Y` and `mart.y` were two table states. The new
  `scope_lineage.table_identity` module owns the rule and every layer calls it: quotes dropped,
  lower case, a leading catalog dropped only when `SCOPE_LINEAGE_CATALOG_PREFIXES` names it;
  spellings grouped by dotted suffix, a less qualified name joining only the one table it could
  be (an `ods.t` beside `cat1.ods.t` and `cat2.ods.t` now joins neither and is flagged
  `ambiguous_bare_name`). Lookups -- Schema, target metadata, metadata patches, column samples,
  table cards, glossary value domains -- take an exact name first and otherwise the one
  candidate the suffix rule allows, so Schema keyed `ods.t` still describes a `lake.ods.t`
  read. `normalize_schema_map` records a `catalog_collision` in `metadata_conflicts` when two
  spellings fold to one name, and keeps the first. The two card lookups share
  `table_identity.find_card`. The catalog match key drops quotes and case and a configured
  catalog, then keeps `db.table` (the catalog's own form). Who is affected: lineage whose
  target was written in upper case; glossaries and overrides keyed by a `column_ref` whose
  owner was a bare name or one of two catalogs; corpora with same-named tables in two
  unconfigured catalogs. What to do: re-run `parse`, rebuild `tables` and `glossary`,
  re-key overrides, and configure catalog prefixes where two catalogs are in fact one table
  (see the READMEs' migration section).
- **Breaking -- a HAVING or QUALIFY name that is also a source column reads the column, not the
  SELECT alias.** No format changes number; the source of existing filter blocks changes. In
  `SELECT g, MAX(fee) AS amt FROM ods.x GROUP BY g HAVING amt > 0`, where `ods.x` has its own
  `amt`, sqlglot expanded the name into the alias and the HAVING block read
  `MAX(x.fee) > 0` with fields `fee`; QUALIFY did the same. Spark's rule is "HAVING prefers the
  table column over the SELECT list alias", and QUALIFY follows HAVING
  (https://docs.databricks.com/en/sql/language-manual/sql-ref-name-resolution.html). The shield
  that keeps such a name in GROUP BY and the SELECT list now covers HAVING and QUALIFY under the
  same condition (Schema, a derived table's or a CTE's columns prove a source has it). A name no
  source has, or one the metadata cannot settle, still reads the alias; ORDER BY, which prefers
  the alias, is unchanged. Who is affected: stored lineage whose HAVING or QUALIFY uses such a
  name; the `raw_expression` and `fields` of that filter block change. What to do: re-run
  `parse` (see the READMEs' migration section).
- **Breaking -- `SELECT now() AS ts` is no longer reported as a UDF.** sqlglot parses `now()` as an
  anonymous call, and a projection that was one anonymous call got the `udf` subtype without
  the function catalog being asked, so `has_udf` was true and the output was typed
  `udf_expression` although the catalog lists `now`. The subtype now consults the catalog; an
  unknown name is still a UDF. Such an output now reads `has_udf: false`,
  `expression_type: function_expression`, and its column carries no `transform_subkind`
  (it was `udf`). `current_timestamp()`, `current_date()` and `unix_timestamp()`
  parse to named nodes and were never affected. No format changes number; existing values change. Who is affected: stored lineage, profiles and table-semantics packets of statements whose projection is a single `now()` call; consumers that count `has_udf` or match `transform_subkind == "udf"` see fewer hits. What to do: re-run `parse` and rebuild packets (see the READMEs' migration section).
- **`describe` no longer describes EXCEPT / INTERSECT as a UNION.** The profile read every set
  operation as a sum of branches: the grain blocker said 「行数为各分支之和」, the stage action
  「合并 2 个分支」, the shape line 合并型, and every branch's table was `driving`. EXCEPT keeps
  the first branch's rows no other branch has and INTERSECT those every other branch also has,
  so the stage action now reads 「差集：取 A 的行，去掉在 B 中出现的行」 / 「交集：取 A 的行，只留在 B
  中也出现的行」, the shape line 差集型 / 交集型 (the `shape` value stays `union_merge`), the grain
  blocker says where the rows come from, only the first branch is on the driving path, and the
  tables of the later branches are `filter_partner` instead of `driving` / `union_branch`.
  `key_confidence` is unchanged (`none`): nothing here proves a key.
- **Breaking -- no warehouse naming convention and no business-domain words ship as defaults;
  a `domain-profile/1` file brings them (`--domain-profile`).** No format changes number; default
  verdicts change. (1) `semantic packet` no longer reads table-name suffixes: without a
  configured `table_name_convention` every input's `name_convention` is `unknown` and none is a
  `full_snapshot`, so **check 9 no longer fails an `incremental` document whose inputs were
  judged full snapshots only because their names end in `_df` / `_da` / `_full` /
  `_snapshot`** -- that failure rested on the name alone, and a table so named that is really
  incremental was failed wrongly. With a convention configured the failure still fires, and its
  message now says it rests on the name convention. (2) Check 12's built-in qualifiers are
  增值税 / 税 / 手续费 / 测试 (罚息 and 冲正 are gone), and a Chinese term counts only where it
  stands as a word: 纳税人识别号, 税务登记号 and 测试结果 no longer raise a qualifier warning,
  while 含税金额, 税前收入 and 含测试客户 still do. (3) The concept layer's lending words
  (回款 as an event word; 欠款 as a measure suffix; 已到期 / 未到期 / 已还 / 未还 / 已结清 /
  未结清 / 首期 as filter words) are gone; generic words stay. (4) The concept layer
  (`ontology`) no longer reads table-name suffixes either (`_df` / `_hf` / `_mf` / `_wf` /
  `_all` as a full snapshot, `_di` / `_hi` / `_mi` / `_wi` as a period increment): it reads
  the same `table_name_convention`, and without one a member with no columns outside its key
  is `primary` rather than `snapshot` by its `_di` name, a folded provisional member is never
  re-roled `snapshot` by its suffix, the `increment_with_event_time` kind vote is never cast,
  incremental tables no longer block the `all_members_full_snapshot` vote, and a table with
  no comment is named by its whole short name (`gadget_df`, not `gadget`); a name read off
  the most representative members' comments can follow the changed roles. Concept ids do not
  change (they come from key stems and table names). Who is affected: a run whose
  tables follow such a suffix convention (packets change `name_convention`, `full_snapshot` and
  therefore `packet_digest`, so documents become `packet_stale`; concepts change member roles,
  kind votes and the stem-only names), and corpora whose comments used those words. What to
  do: write a `domain-profile/1` file -- the example
  `examples/domain-profile/domain-profile.json` carries the union of the packet's and the
  concept layer's old suffix lists (list only one layer's old suffixes to keep that layer's
  reading word for word) -- and pass it to
  `semantic packet`, `semantic validate` and `ontology` with `--domain-profile`; see
  `docs/en/domain-profile.md` and the READMEs' migration section. A new architecture test
  (`tests/architecture/test_domain_neutral_literals.py`) fails on a public lending or finance
  word in a package string literal, and on a literal that is a table-name suffix (`df`, `di`,
  ...) outside the one constant it exempts with its reason (the comment-tail trim).
- **`expression_features.operators` ignores comments and string literals.** The operator list
  was scanned over the raw expression, so the `*` and `/` of a `/* ... */` remark or the `-` of
  `'2024-01-01'` were listed as operators. It now reads code only, as `functions` already did.
- **A STRUCT path whose member is named like the table alias expands correctly.**
  `u.profile.u.name` expanded to `` `s.users`.`profile`.`s.users`.`name` `` (or, after the
  pass-through step, lost its member path), and `physical_source_fields` listed a column
  `s.users.name` that does not exist. The `u`.`name` inside a path is no longer read as a
  reference to `u`. The physical-field rewrite also no longer rewrites references inside a string
  literal (`'see a.x'` stays as written in `expanded_expression`).
- **The parser's memo caches are bounded.** Five module-level caches (compiled patterns,
  field-reference extraction, two STRUCT-access probes, literal-skipping patterns) were plain
  dicts, so a process parsing many statements kept every key it had seen. Each is now an LRU of
  4096 entries, an order of magnitude above what the largest statements measured need; output
  and single-parse time are unchanged.
- **`semantic validate --json`: a failed `digest` item carries `reason_code`** (`no_packet` or
  `stale`). `semantic render --validation` now decides `no_packet` / `packet_stale` by it rather
  than by the message wording; a report without the field (written by an earlier version) is
  still read by the `no packet` prefix. Additive: no other field and no exit code changes.
- **A STRUCT path of three or more segments traces complete.** `u.info.addr.city` (any depth
  past two, with or without an alias, in a projection, filter, grouping key or derived table)
  reported `trace_complete: false` with `alias_not_bound_to_input_source:addr`, although its
  source `s.users.info` was right; `u.info.addr` was complete. The field-reference scan read
  the `addr`.`city` inside the path as a column of a source aliased `addr`. The guard added for
  the alias-named member above covers this shape too; new tests and
  `examples/sql/struct_access_nested_member.sql` pin it.
- **A run parameter spliced into a table name keeps the whole name.** `FROM db.src_${region}`
  tokenizes as the word `src_` followed by a parameter, which sqlglot cannot place: the
  statement fell back to syntax recovery, the table became `db.src_` and was reported as
  missing metadata, and a table JOINed after it disappeared from the lineage. Such a name part
  is now backtick-quoted before parsing (only in name positions: a dotted name, or right after
  `FROM` / `JOIN` / `TABLE` / `INTO` / `VIEW`; a `${...}` in a value is untouched), so the table
  id is `db.src_${region}`, it is listed under `unbound_parameter_tables` with
  `input_incomplete` instead of `missing_tables`, the rest of the statement survives, and the
  quoting is disclosed as a new `parameter_names_quoted_for_parse` warning. Who is affected:
  scripts with a parameter inside a table-name part; their `source_tables`, metadata coverage
  and `analysis_status` change (`syntax_recovered` gives way to `input_incomplete`).
- **`parse` reports an unusable metadata file as an input error instead of a Traceback.** A
  `--schema` or `--target-ddl-metadata` file that is missing, empty after its BOM, not UTF-8
  or not valid JSON raised `MetadataFileError` out of the CLI: a Python Traceback and exit
  code 1, the code that means "a task failed". `parse` now prints the error's message on
  stderr (first line: cause and file) and exits 2, like a bad `--metadata-patch`. Who is
  affected: scripts that matched on exit code 1 or on the Traceback text for this case.
- **`has_udf` no longer depends on the installed sqlglot version.** The function catalog folded
  in the names the installed sqlglot's Spark / Spark2 / Hive registries held, and those differ
  across the supported range: 30.0.0 lacks 26 names 30.17.0 has (`try_divide`, `negative`,
  `rint`, `nanvl`, `shuffle`, `regexp_substr` ...), and 30.16.0 dropped `hex_encode`. So
  `try_divide(a, b)` was a UDF on 30.0.0 and not on 30.17.0. The registry names are now a
  snapshot taken from sqlglot 30.17.0 (`scope_lineage/_function_names_snapshot.py`); a test
  reports what a newer sqlglot registers beyond it without changing output. Who is affected:
  nobody on 30.16.0 / 30.17.0 (the answer is unchanged there); on 30.0.0 (and likely the
  versions between, not measured) those 26 names stop being UDFs and `hex_encode` becomes one,
  as on 30.17.0.
- **A JOIN with no key pair onto a carded table no longer says the table has no key fact.**
  With `--tables`, a JOIN onto a physical table whose card proves a key, but whose ON clause
  offers no usable key pair (joined by OR, say), stays `unknown` as before; its `reason` now
  reads 「该 JOIN 无可证明的连接键，右侧唯一性无从判定」 instead of 「物理表无主键事实」, which
  the card contradicted. Only the text changes; without a card the reason is unchanged.
- **An output's `expression_resolution` no longer settles a column the column layer left
  ambiguous.** In `WITH c AS (...) SELECT CONCAT('p', v) FROM c JOIN s.b b ...` with no
  metadata for `s.b`, the bare `v` is `AMBIGUOUS` between `cte:c` and `s.b` and the
  end-to-end row is `trace_complete: false`, but sqlglot had already rewritten the text to
  `c.v` and the internal-scope expansion read that text as a binding: the output said
  `expression_resolution.status: resolved` with the CTE's physical field, an expanded
  expression through it, and `consumer_readiness: ready`. Such a reference is no longer
  expanded; the resolution is `unresolved` (or `partially_resolved` beside other resolved
  references) with the reason `ambiguous_unqualified`, readiness is `blocked`, and the
  field mapping chain's `chain_status` is `unresolved` instead of `partially_resolved`.
  Like any other ambiguous output, it is now an `expression_source_unresolved` gap, so a
  task that has one is `analysis_status: partial` (it was `complete`). Metadata that rules the joined table out still resolves it, as does a qualified `c.v`.
- **A bare column a correlated subquery's tables lack resolves to the enclosing query.** In
  `... FROM s.o o WHERE EXISTS (SELECT 1 FROM s.i i WHERE i.k = o.id AND flag = 1)` with
  metadata saying `s.i` has no `flag` and `s.o` does, Spark resolves `flag` as an outer
  reference to `s.o.flag`; the resolver searched only the subquery's own sources, so the
  column was `UNKNOWN` (`column_not_found`) and the INSERT's condition a
  `row_condition_source_unresolved` gap. It now looks in each enclosing query when every
  source of a subquery in an expression is known not to have the column, and binds when
  exactly one source there is known to have it (a query in FROM does not look outward). The
  DELETE / UPDATE / MERGE predicate path had the sharper form of the same blind spot: a bare
  column in a one-table subquery was given to that table without asking the schema, so the
  example's `flag` against `DELETE FROM m.t` was published as `s.i.flag`, a field metadata
  says does not exist; it is now the enclosing query's table or the written table, and
  `UNKNOWN` with the gap when none of them has it. Without metadata both paths keep the
  subquery's table, as before.
- **sqlglot 30.0: a bare column of a correlated subquery is no longer an outer struct field.**
  `qualify` in sqlglot 30.0 rewrote a bare `flag` in a subquery that references the outer
  `o` as `o.i.flag` (a struct field of a column `i` of the outer table), so a field that
  does not exist (`s.o.i`) was published as a source; `MAX(k)` in a correlated scalar
  subquery became `MAX(o.i.k)`. The reference is now put back as later sqlglot versions
  leave it (`i.flag`, still marked unqualified) before columns are resolved. Outputs on
  sqlglot 30.16 / 30.17 do not change.
- **Breaking -- a reference through a PIVOT / UNPIVOT alias is the column `SELECT *` gives.** Two gaps
  were left in the alias form. With the PIVOT written straight on a table
  (`FROM s.sales PIVOT (SUM(amt) FOR quarter IN ('Q1', 'Q2')) p`), `p.dept` was published
  as a physical column `s.sales.p`. sqlglot rewrites the tree as `sales.p.dept` in
  place: 30.16 / 30.17 then raise, and the fallback used the half-rewritten tree, while
  30.0 returns the struct reading. Now the fallback is a copy taken before `qualify`, and
  on 30.0 the author's `p.dept` is put back. Separately, an alias reference resolved to the
  first column a pivot column reads, so `p.q1` kept `amt` but dropped the FOR column
  `quarter`, and an UNPIVOT's `u.val` kept only its first IN column. Both now read
  what `SELECT *` over the same pivot reads. A bare `p.q1` is also the pivot's `AGGREGATE`
  column (expression `q1`, as under `*`) instead of a `DIRECT` copy of `amt`, so its
  `physical_source_fields` gain the FOR column. A pivot column inside a larger
  expression (`p.q1 + 0`) still gets the complete sources, but its resolution stays
  `partially_resolved`, as before. Who is affected: stored lineage of statements that read a PIVOT or UNPIVOT (through `SELECT *` or through its alias): column lists, `expression`, `transform` and physical sources change. What to do: re-run `parse` and rebuild what was derived from it (see the READMEs' migration section).
- **`catalog build --lineage` no longer merges two tables that differ only by an unconfigured
  catalog.** The catalog names tables `db.table` and matched a corpus name by its last two
  segments, so `cat1.ods.t` and `cat2.ods.t` both fed the evidence of `ods.t`, and a key proven
  for one was published as the other's `grain_proof`. When the names matched to one catalog
  table are not spellings of one table, the table now gets the conflict
  `table_identity_ambiguous` (with the `names`) and no lineage evidence, and JOINs touching it
  are not counted for relations. Configure `SCOPE_LINEAGE_CATALOG_PREFIXES` if they are one
  table.
- **`tables --merge` no longer lists a statement on a bare-name card it never wrote or read.**
  Once another corpus made a bare `t` ambiguous, the `t` card listed the producer that wrote
  `ods.t` and the bare-name reader stayed on `ods.t` too. A producer or consumer entry now
  records the spelling its statement used when that differs from the card's table (`as`), and
  the merge gives the ambiguous bare-name card only the entries that used the bare name; the
  qualified card keeps the rest. A `tables.json` written before the field existed is merged as
  before, with those entries on both cards.
- **Breaking (part of the domain-profile change above) -- table families fold period
  suffixes only when `table_name_convention` lists them.** `ontology`'s `families[]`,
  `tables[].family` and the grouping of open items (`open_item_groups[]`,
  `finding_groups[]`, their `group_id`s) stripped a built-in list of period suffixes
  (`_di` / `_df` / `_hi` / `_hf` / `_mi` / `_mf` / `_wi` / `_wf` / `_all`) from every table
  name; they now strip only the suffixes the `domain-profile/1` convention lists (the union
  of its `full` and `incremental`). Without a convention `ods.gadget_di` and `ods.gadget_df`
  are two families and open items are grouped more finely; `_tmp` / `_bak` / `_new` /
  `_old` and numbered steps still fold. A table that merely ended in one of those segments
  (`xiao_mi`) is no longer folded into another family. With the example profile the
  families are what they were. `--review-batches-by family` reads the family
  `ontology.json` published instead of recomputing it. Overrides are unaffected: their keys
  name tables, relations and concepts, never a family. The architecture test's exemption for
  this list is gone. What to do: pass the same `--domain-profile` to `ontology` as to the
  other commands.
- **`SCOPE_LINEAGE_DOMAIN_PROFILE` names the domain profile once for a whole run.** Every
  command that takes `--domain-profile` (`semantic packet`, `semantic validate`, `ontology`)
  reads the file this environment variable names when the flag is not given (a non-empty
  value only); the flag wins when both are given. A command that reads a profile says on
  stderr which file and from where (`domain profile: <file> (from …)`); a file named by the
  variable that cannot be read exits 2 with the variable named. The runbook's
  `init_run.py --domain-profile <file>` writes `DOMAIN_PROFILE` into `env.sh`, and
  `runlib.sh` exports it as the variable (and unsets a leftover one when the run has no
  profile), so the runbook's calls, the subagent templates' included, carry no flag of
  their own; an architecture test keeps every such call on that path. Additive: without the
  variable nothing changes.
- **A MERGE WHEN condition is a branch condition, not a row filter.** The WHEN blocks on a
  MERGE ROOT (`predicate_type: "merge_when"`, above) were read by the derived views as a
  WHERE: `describe` wrote `WHEN MATCHED AND s.op = 'D' THEN DELETE` as 「只保留 op = 'D'
  的记录」, the opposite of what it does, and published it as a `kind: filter` rule. The
  block also carries `merge_when_index` (the clause's `merge_spec.whens[].index`; a WHEN
  with no condition gets no block, so the block number alone did not name the clause).
  The derived views read it as a branch condition: `describe` publishes a rule of kind
  `merge_when` with the clause and its action (`merge_when_index`, `clause`, `action`;
  one rule per WHEN, not per conjunct), its stage action has type `merge_when` and reads
  「匹配到目标行且 s.op = 'D' 时，删除该目标行（…）」, the structural summary counts it as
  「MERGE 分支条件 N 处」 instead of 「过滤 N 处」, `render`'s stage list labels it
  「MERGE 分支条件」, and a material packet lists it as a `merge_when` rule with that
  sentence rather than as a `filter`. Readers of row filters (equality pins, first-row
  filters, not-null constraints, metric-path filters, the packet's business-date filter)
  skip it. Not Breaking: the WHEN blocks are new since 0.13.0.
- **The scope profile reads a MERGE WHEN condition as a branch condition too.** In
  `lineage.json`'s `scope_profile`, a MERGE ROOT counted its `WHEN ... AND <condition>`
  conditions as `filter`: `operations` listed `filter`, `business_summary` said
  「按过滤条件保留记录」 (also printed as mapping.md's 概要) and `logic.filters` listed them.
  They are now the operation `merge_when`, the summary says 「按 WHEN 条件选择写入分支」, and
  `logic` lists them under the new key `merge_when_conditions` (absent when there are
  none); `logic.filters` keeps only row filters. mapping.md reads the new key and still
  recognises the old layout. Not Breaking: the WHEN conditions are new since 0.13.0.
- **`output_shape` names the set operation of a `union_merge`.** `semantic.json` gains the
  optional `output_shape.set_op` (`UNION_ALL`, `UNION`, `EXCEPT`, `INTERSECT`) when the
  shape is `union_merge`, so a reader of the JSON can tell a difference or an intersection
  from a union without reading the text; `shape` stays `union_merge` and the output
  columns' `transform` stays `UNION`. A mixed chain gives its outer operator. The
  semantic.md shape line (差集型 / 交集型 / 合并型, wording unchanged) now reads this key
  instead of matching the stage action's text. A material packet does not carry it, so no
  `packet_digest` changes.

## 0.13.0
- **Breaking for skill paths: the S0-S13 procedure lives in `skills/scope-lineage-ontology/`.**
  The ontology skill used to be one `SKILL.md` that sent the agent to find the other skill's
  directory; it now holds the runbook, `references/steps/`, `references/templates/`, the table
  semantics write / review / fix prompts, the catalog fragment prompt with `catalog-elements.md`,
  `catalog-demo/` and `catalog-fragments/`, the acceptance answer / grade prompts, and the scripts
  `init_run.py`, `runlib.sh`, `fill.py`, `next_step.py`, `catalog_check.py`, `make_corrections.py`
  (67 files, moved with `git mv`; no prompt text changes, the 14 golden prompts still match).
  - The dependency runs one way: `scope-lineage` works on its own and points into none of the
    moved files (a test pins this); `scope-lineage-ontology` uses it in four places -- S1's
    `query.py summary`, `diagnostics.md`, the glossary review prompt and `catalog-questions.md` --
    through the new `LINEAGE_SKILL` variable. `init_run.py` writes it into `env.sh` (the
    `scope-lineage` directory beside the skill, or `--lineage-skill <dir>`) and exits 1 when it is
    not there.
  - `skills/scope-lineage/workflows/table-semantics.md`, `catalog-drafting.md` and
    `acceptance.md` keep their three rules and now send the batch procedure to the ontology skill.
  - **A run directory started with 0.12.x:** its `env.sh` points `SKILL` at `scope-lineage`, where
    `runlib.sh` no longer is. Replace that line with `export SKILL=<scope-lineage-ontology dir>` and
    `export LINEAGE_SKILL=<scope-lineage dir>`; `next_step.py` prints both lines with the absolute
    paths when it sees an `env.sh` without `LINEAGE_SKILL` (`steps/00-before.md` 0.1). A 0.11.2
    or older `env.sh` needs the same edit plus the `runlib.sh` line.

## 0.12.0
- **Breaking: Python 3.9 is no longer supported; the minimum is 3.10.** The CI runner image
  stopped providing 3.9, so it can no longer be verified. `requires-python` is `>=3.10` and the
  test matrix is 3.10-3.12. On 3.9, `pip` keeps resolving to 0.11.2. The skill's standalone
  scripts are unchanged and still standard-library only.
- **The skill is one file per step, per template and per workflow, with index pages.** Nothing a
  subagent is told changes: every template and mode fills to the same prompt as 0.11.2 (pinned by
  14 golden prompts), and each new file is a verbatim slice of the page it came from.
  - `references/runbook.md` (1,523 lines) is now the index: the overview of S0-S13 and which file
    holds each step. The steps are `references/steps/S0.md` ... `S13.md` (`S10a.md` ... `S10g.md`),
    `00-before.md` (0.1-0.4) and `appendix-A.md` ... `appendix-D.md`. `next_step.py` prints the
    path of the current step's file.
  - `references/runbook-templates.md` (905 lines) is now the index of `references/templates/`:
    `T1.md` ... `T9.md`, `checklist.md`, `ledger.md`, `result.md`.
  - `skills/scope-lineage/SKILL.md` (655 lines, 47 KB) is a router (229 lines, 19 KB); each
    workflow is a file under `workflows/`.
  - `env.sh` is written by `scripts/init_run.py` (paths quoted, never overwritten) instead of
    being copied out of the runbook; `sl`, `fill`, `note` and `load_tables` live in
    `scripts/runlib.sh` and `scripts/fill.py`, which the last line of `env.sh` sources.
  - `scope-lineage-ontology/SKILL.md` finds the skill directory instead of the repository root, so
    it also covers a pip-installed tool with the two skills copied side by side.
  - **A run directory started with 0.11.2 or older:** its `env.sh` carries its own `fill`, which
    reads the old one-file templates and now exits 1 with `没有模板 …`. Add one line at the end
    of that `env.sh`: `. "$SKILL/scripts/runlib.sh"`. Prompts already archived under
    `$SCRATCH/prompts/` still point at files that have not moved.

- **Reviewing twice with a single model is now a step, not a sentence.** The driver skill said
  "run the review twice and take the union" and nothing said how; all four sample runs reviewed
  once. `init_run.py --review-passes 2` writes `REVIEW_PASSES=2` into `env.sh` (default 1; an
  `env.sh` without the line means 1). With 2, S6 sends a second, fresh reviewer after every first
  review (new template `T9`, `fill second-review`): it reviews the table on its own before reading
  the first review, then writes the union back to `reviews/<table>.md` under a
  `## 两遍审读合并` section; the first pass is kept as `reviews_prev/<table>.pass1.md`.
  `next_step.py` lists the second review as the table's next action until that section exists.
  The re-review (S8) is still done once.

- **A status column on an event table belongs to the event.** `T5` used to send it to the entity
  the event happens to, which turned "this occurrence ended in X" into "the object is in state X";
  two of four sample runs ignored the rule. `T5` now drafts the state attribute on the concept of
  the table the column is in, and `T6` binds it there and reports a missing `states` only for an
  entity. Nothing in the tool changes: `states` was already entity-only, and `catalog_check.py`
  already asked nothing of an event's state attribute.

- **Fixes from four end-to-end sample runs (two models, the old and the new layout).**
  - `catalog_check.py`: a `code_attribute_without_relation` finding can now be closed. The S10g
    completion test let a finding stay "with a reason in `catalog_changes.md`", but the script read
    no reason for this kind, so its last line never reached `0 finding(s)`. It now reads
    `<db.table.column> code skip: <reason>`, like the three kinds that already had a skip line.
  - The same finding now says what to build. It used to say "build a relation" for every table;
    on an event's table the other concept becomes a participant (participation relations are
    derived, never handwritten), and only otherwise is a relation written. The line is handed to
    the drafters as their rework notice, so it names who does which half.
  - `next_step.py`: S11 no longer shows as skipped once rounds were scored. With two question
    sets `Q` in `env.sh` can name one at most; the script now looks at the `round*/` directories:
    skipped only when `Q` is empty and there is none, done when every one has its `score/`, and
    otherwise current, naming the round that has none.
  - `init_run.py` also starts `ledger.md` from the ledger template (its example row left out); an
    existing ledger is kept. S0 no longer has the orchestrator cut it out of a fenced block.
  - T5 says an object's `notes` is one string, not a list (its plural wording suggested a list).
  - `catalog-fragment-prompt.md` says its example paths are relative to the skill directory; a
    fragment writer handed the prompt by absolute path could not tell where `references/` was.
  - S5 says a subagent's own fixes within one dispatch are not rounds; S10g says why `build`
    counts more relations than `catalog validate` (derived participations).

## 0.11.2
- **Fewer false gaps, and the ones left say where they are.** No format changes number. On a
  private trial corpus almost every task that was `partial` becomes `complete`; the one left
  is reported as incomplete input, which it is. Details below; each item names its PR.
- **A row condition on a constant column is closed, not a gap (#286, #287).** A WHERE / JOIN
  field computed only from literals or system values -- `(SELECT '2026' AS y ...) s JOIN d ON
  s.y = d.y` -- traced to no physical source, one CONSTANT source and nothing incomplete, but
  was published as `row_condition_source_unresolved` (and, in a MERGE condition, as
  `merge_condition_source_unresolved`), which made the task `partial`. It now names nothing
  and is no gap. A gap that remains says which condition read the field:
  `condition_scope_id`, `logic_block_id`, `logic_type`, `expression` (its `scope_id` is the
  relation read, not the scope holding the condition).
- **An unexpanded star is not a constant (#287).** `SELECT * FROM db.unknown` kept a `*`
  output resolved as a CONSTANT whose value is `*`, and that claim stood in for every column
  read through the star the scope did not list. The star output now resolves to its source
  (`` `db.unknown`.`*` ``, physical) and such a column keeps `star_not_expanded`.
- **A GROUP BY name binds to a source column before a SELECT alias (#287).** Spark resolves a
  grouping key against the input's columns and uses an alias only for a name no input column
  has; `SELECT UPPER(a) AS k ... GROUP BY k` over a source with its own `k` grouped by
  `UPPER(a)`. A source whose columns are unknown keeps the alias, as before.
- **Correlated scalar subqueries keep their outer references (#287).** The outer `t.k` of
  `(SELECT MAX(d.name) FROM db.dim d WHERE d.id = t.k)` was never expanded, and the projection
  was marked `partially_resolved`; two SELECTs down, sqlglot read it as the struct field
  `d.t.k`, dropping the real source and inventing a column.
- **An unbound run parameter in a table name is incomplete input (#287).** `cat.${db_name}.t`
  became `cat.db_name.t`, a table that does not exist, and the metadata preflight asked for
  its schema. The id keeps `${db_name}`; `input_incomplete` heads the blocking reasons, a
  `table_name_parameter_unbound` gap names the statement, table and parameters, and
  `metadata_coverage.unbound_parameter_tables` (only when non-empty), `metadata_gaps.json`
  and an `Input incomplete:` line list such tables apart from missing metadata.
- **Check 5 cites `IN (subquery)` filters and merges repeated ones (#286).** The lineage
  renders a subquery after `qualify` added `col AS col` / `tbl AS tbl` inside it, so neither
  quoting the script nor quoting the packet could cite the filter. Those echo aliases no longer
  count. A filter the script repeats in several scopes is one failure listing each packet id
  and scope; a single uncited filter names its id and scope too.
- **Check 9 doubts `snapshot` only over a day-level pull bounded by the batch (#288).** A
  table rebuilt whole each batch may filter its input by a business date -- history from a
  fixed year on, this year against last, the batch's month, one upstream snapshot picked by a
  weekday rule -- and each was a `window`, so writers flipped a correct `snapshot` to
  `incremental`. Date filters now take the shapes `period`, `snapshot_pick` and `cutoff` too,
  an upper bound on a computed day is `upper_bound`, a condition on the input's partition
  column is no date filter, and only a `window` warns. On the trial corpus about two in five
  tables warned under `snapshot`; none does now. The demo's true positive still warns.
- **The runbook runs from a pip install and a nested task tree (#289).** `env.sh` gains `SKILL`
  and `SCHEMAS`, `TOOL` may be empty, and the skill bundles the catalog demo, the fragment
  example and the catalog document's 元素 / 起草 sections; `next_step.py` finds `lineage.json`
  under `artifacts/<sub-directory>/<task>/`; T6 says the same thing about missing `states` in
  its body and its reply; `env.sh` covers forward slashes and a Windows `python3` shim.
- **Who is affected and what to do.** Re-parse every task: lineage changes where a row
  condition, a MERGE condition or a grouping key is affected, and where a star or a
  correlated subquery was. In a table-semantics run, rebuild packets: a document whose packet
  changed becomes `packet_stale` and is rewritten whole (runbook S3 and S4); the others keep
  their status. A reader that switches on these values meets new ones: the blocking reason
  `input_incomplete`, the gap type `table_name_parameter_unbound`, and the date-filter shapes
  `period`, `snapshot_pick` and `cutoff` (each additive; no existing value is renamed). An
  existing `env.sh` keeps working (`SKILL` falls back to
  `$TOOL/skills/scope-lineage`); a run from a pip install sets `SKILL` and leaves `TOOL`
  empty. Runbook S0 and the skill now require >= 0.11.2.

## 0.11.1
- **A `WHERE` column binds to its source, not to a SELECT alias of the same name
  (QUALIFY-002).** No format changes number. Spark evaluates `WHERE` before the projection,
  but sqlglot's `qualify`, called without a schema, expanded alias references into `WHERE`
  too: `SELECT 'ALL' AS biz ... WHERE biz IN ('A')` became `WHERE 'ALL' IN ('A')`, a constant
  predicate in place of the real filter, and `SELECT crm_biz AS biz ... WHERE biz = 'X'`
  filtered on `crm_biz`. The rewritten predicate reached `logic_blocks[].raw_expression`,
  `filter_predicate_detail`, the filter's fields and everything built on them -- profiles and
  material packets included. The parser now hides such columns from the expansion for the
  duration of `qualify`; a column left bare under a SELECT with a single source (a derived
  table) is qualified to it. GROUP BY, HAVING and lateral projection aliases are still
  expanded. Passing the schema to `qualify` was measured and rejected: a join or a column
  the metadata does not list still left the name to the expansion, and a schema changes
  lateral and GROUP BY alias resolution.
- **Who is affected and what to do.** Only statements whose `WHERE` names a bare column that
  is also a SELECT alias in the same block, with an alias expression other than that column.
  Re-parse affected tasks. In a table-semantics run, rebuild packets: a document whose packet
  changed becomes `packet_stale` and is rewritten whole (runbook S3 and S4); the others keep
  their status. Runbook S0 and the skill now require >= 0.11.1.

## 0.11.0
- **A richer ontology model, corrected material packets, and a runbook a weaker model can
  follow, with prompts `@12` / `@11` / `@8`.** Every format keeps its number -- task contract
  2.0, `lineage.json` `schema_version` 1.0, `table-semantics/1`, `table-semantics-packet/1`,
  `table-semantics-status/2`, `catalog-yaml/1`, `catalog-fragment/1`, `catalog-digest/1`,
  `ontology-json/3` -- and every catalog change is additive: a catalog written for 0.10.0
  still validates and builds. Three things move under a run in progress: material packets
  change, so every table-semantics document becomes `packet_stale` and is rewritten whole;
  the writer and review prompts move to `@12` / `@11`; and the catalog's S10g completion test
  checks more. So this is a minor release with breaking changes for orchestrators (listed
  under **Breaking** below, each with who is affected and what to do; the READMEs'
  "Migrating to 0.11.0" gives the steps). **Why:** on a small private sample, a weaker
  drafter dropped every filter and derive rule of the table semantics on the way into the
  catalog, wrote no relation definition and no unit, and nothing noticed; packets misled
  writers in four recurring ways (a column read only in a join's `ON` labelled 「读入未用」,
  `x <> x` from two aliases, a fallback literal not followed, inputs of intermediate
  statements missing). With this release the same drafter carried most of those rules in
  constraints and gave a reason for each of the rest, defined every relation and gave every
  measure a unit; a later small trial drafted the first metrics end to end and fed the fixes
  under **Changed**.

### Breaking
- **Breaking — material packets change, so table-semantics documents are `packet_stale`.**
  Affected: every run directory with table-semantics documents written before 0.11.0, and
  readers of `packet.md` / `packet.json` text. A column read only in a join's extra `ON`
  condition is labelled `join_condition` (no longer 「读入未用」), a column the task never reads
  is labelled 「未读」, the SQL block numbers each write statement (`-- [stmt:NNN] 写 <table>`),
  step cells keep table qualifiers, a task's intermediate statements contribute their inputs
  (`inputs[].via`), and five governance leads are new. The packet text changes, so its
  `packet_digest` changes. What to do: rebuild the packets (runbook S3), then rewrite each
  `drafted packet_stale` document whole with its corrections list (S4); never edit only the
  digest.
- **Breaking — the writer and review prompts are `table-semantics-prompt@12` and
  `table-semantics-review@11`; the fix prompt stays `table-semantics-fix@8`.** Affected:
  orchestrators and private prompts that pin prompt versions. `@12` reads the new labels and
  leads (a `state_column_unfiltered` lead goes to `watch`; a `join_condition` column is not
  "read but unused"); `@11` anchors high / medium / low with examples. What to do: pin the new
  versions for the rewrite above.
- **Breaking — runbook S0 passes only `scope-lineage` >= 0.11.0.** Affected: orchestrators
  running the runbook or the `scope-lineage-ontology` skill with an older install. Prompt
  `@12` reads packet labels and leads, and T5 / T6 write catalog keys, that 0.10.0 does not
  have. What to do: upgrade (`pipx install --force 'scope-lineage[catalog]'`) before S0.
- **Breaking — S10g's omission check takes `--digest` and `--changes`, and reports more.**
  Affected: orchestrators that drive the catalog by the runbook or ship their own copy of S10.
  The command is now `catalog_check.py "$RUN/onto/ontology.json" --digest
  "$RUN/digest/digest.json" --changes "$RUN/catalog_changes.md"`, and besides the three 0.10.0
  findings it reports `unabsorbed_rule`, `state_without_states`, `measure_without_unit`,
  `code_attribute_without_relation` and `metric_incomplete`. A catalog that passed in 0.10.0
  will usually show findings. `catalog_changes.md` lines `db.table#rN skip: <reason>`,
  `<concept id> states skip: <reason>` and `<concept id> empty skip: <reason>` clear the
  matching finding. What to do: redo S10b (the 0.10.0 digest has no rules) and S10c–S10g with
  the new templates, or work the findings through T5 / T6 `REWORK` as runbook S10g says.
- **Breaking — `fill catalog` (T5) needs `DECISIONS=`.** Affected: orchestrators and scripts
  that fill T5 themselves. The owner's decisions reach the drafter through `{DECISIONS}`
  instead of a hand-edited prompt; `fill` exits 1 when `$RUN/owner_decisions.md` exists and
  the value is not `@` that file, or when it does not exist and the value is not 「无」. What to
  do: pass `DECISIONS=@"$RUN/owner_decisions.md"` or `DECISIONS=无` (runbook S10c).

### Changed
#### Ontology catalog
- **A new catalog file kind, `metrics`** (ids `metric:…`): a number read off a concept, with
  its aggregation, measure, filter, constraints, time window, dimensions, additivity and
  unit. A dimension is an attribute, or a concept linked to the metric's `on` (an event's
  participant, or the other end of a relation); `metric_on`, `metric_measure`,
  `metric_dimension` and `metric_constraint` report a wrong reference. Fragments may carry
  metrics. `catalog build` writes them to `ontology.json` (`metrics`, `counts.metrics`);
  concept pages list them under A6 with measure, unit, additivity, dimensions, time window
  and scope (filter and constraints).
- **Constraints may name the table-semantics rules they carry** (`rules: ["db.table#rN"]`)
  and a structured `predicate` (`column` / `op` / `value`); concept pages show the rules a
  constraint carries. Attributes may carry `additivity`; bindings may carry a `time_role`
  (`valid_from`, `valid_to`, `partition`, `event_time`, `record_time`, `business_date`).
- **`catalog digest` hands over each table's rules** and, per column, the derivation, null
  meaning and watch notes of its table-semantics document; with `--tables` (the output of
  `scope-lineage tables`), the column's physical type too.
- **`catalog validate` warns about what a draft left thin:** an entity whose coded state
  attribute has no `states`, a measure with no unit, a zipper table with no `valid_from` /
  `valid_to` binding, a participation with no event at either end, a generalization cycle and
  a relation with no definition. Its counts gain a `density` block (unit, derivation,
  code-value and relation-definition coverage; states, roles, metrics, constraints,
  constraints carrying rules).

#### Material packets
- Literal outputs follow `CASE … ELSE COALESCE(x, '')` into the fallback literal; a comment
  that lists bare labels counts as a suspected value list for `literal_outside_comment_codes`;
  comments that write codes and labels side by side (`1是 0否`, `0否1是`) are read as value
  lists; C0 control characters in comments are dropped.
- New governance leads: `state_column_unfiltered`, `string_compare_on_numeric`,
  `partition_format_mismatch`, `merge_same_key`, and a declared key written as one
  placeholder column.

#### Runbook, templates and scripts
- **T5 works an obligation list and reports it as counts:** a state machine for each
  entity's life-cycle state; each filter / dedup / derive rule carried by a constraint or
  skipped with a reason; unit and additivity for measures, and a metric for each measure of a
  summary (aggregation across rows, the measure attribute built by T5 itself, the
  constraints that scope it, load-window rules left out); a definition for every relation;
  validity columns for zipper tables; an `empty skip` line for a concept with no table of its
  own. T5 reads a table-semantics document only for a digest field that is missing. T6
  follows the same list for what it binds (`time_role`, units, own identifiers).
- **`make_corrections.py --prior-doc`** attaches the previous wording to each correction it
  could not check, and adds section C: points of the previous document whose evidence is
  still in the new packet.

### Added
- **`catalog-metrics` schema** and the matching fragment and `ontology-json/3` entries.
- **`catalog_check.py` findings** `unabsorbed_rule`, `state_without_states`,
  `measure_without_unit`, `code_attribute_without_relation` and `metric_incomplete`, and the
  `--digest` / `--changes` options; code columns naming no concept are listed after the
  findings and not counted.

## 0.10.0
- **A skill that drives the runbook, a progress script, an omission check on the built
  catalog, and prompts `@11` / `@10` / `@8`.** The Python package does not change: the
  `scope-lineage` CLI, every validator and every format -- task contract 2.0, `lineage.json`
  `schema_version` 1.0, `semantic-json/1`, `table-semantics-packet/1`,
  `table-semantics-status/2`, `table-semantics-validation/1`, `tables-json/1`,
  `glossary-json/1`, `catalog-digest/1`, `ontology-json/3` -- behave as in 0.9.0, and nothing
  needs rebuilding. What moves is the material an agent follows: a second skill,
  `skills/scope-lineage-ontology/`, for turning task JSON and table schema into table
  semantics and a business ontology; two standard-library scripts the runbook now runs
  (`next_step.py`, `catalog_check.py`); three drafting rules in templates T5 / T6; the
  writer and fix prompts; and an entry page that routes such requests away from the
  key-fold `ontology`. The runbook's completion tests for S10f and S10g change, so this is a
  minor release with breaking changes for orchestrators (listed under **Breaking** below,
  each with who is affected and what to do; the READMEs' "Migrating to 0.10.0" gives the
  steps). **Why:** agents handed a task directory, a schema directory and `docs/` followed
  the five-minute path in `workflow.md`, stopped at `ontology` and delivered stem-named
  provisional concepts; and a weaker drafter that did follow the runbook left new concepts
  without attributes and events short of participants, with no check noticing. In a
  side-by-side run on a private sample, the same weaker drafter left no omission finding
  once the T5 rules were clear.

### Breaking
- **Breaking — S10g's completion test includes the omission check.** Affected:
  orchestrators that drive the ontology catalog by the runbook, or ship their own copy of
  S10. After build and render, `skills/scope-lineage/scripts/catalog_check.py` reads
  `onto/ontology.json` into `$RUN/catalog_check.txt`; the step is done when its last line
  is `0 finding(s)`, or when every remaining finding has a line in `catalog_changes.md`
  saying why it stays. Findings go back to T5 (attributes, participants) and T6 (bindings)
  through their `REWORK` mode, at most twice. What to do: add the command to your S10g and
  read its output before calling the catalog done.
- **Breaking — S10f's completion test needs `catalog_changes.md`.** Affected: the same
  orchestrators. The file was optional when there was nothing to fix by hand; it now has to
  exist, with one line 「无改动」 when nothing changed, because the progress script reads it
  as the end of S10f. What to do: write the line.
- **Breaking — T5 drafts participants, attributes and owner decisions differently.**
  Affected: orchestrators that compare catalogs across releases, and private copies of the
  T5 / T6 templates. Every foreign identifier of an event table that points at an existing
  concept now makes that concept a participant, unless the event's `notes` say which column
  is left out and why. The name, description or attribute column beside a foreign
  identifier is built on the concept it points at in the same group too (the cross-group
  rule never fired in a one-group sample, so such columns stayed on the table's own
  concept). An owner decision the caller writes into the prompt may be drafted as
  `status: confirmed`, `source: owner`, and is carried through (a column that "is" another
  concept's number makes that concept a participant); the old line "no owner has confirmed
  anything this round" is gone. T6 binds to owner-sourced entries without asking again.
  What to do: a catalog drafted before 0.10.0 stays valid; redraft S10c–S10g to get the
  fuller one, and expect more participants, more derived relations and fewer
  「待 owner 确认」 notes.
- **Breaking — the writer and fix prompts are `table-semantics-prompt@11` and
  `table-semantics-fix@8`; the review prompt stays `table-semantics-review@10`.** Affected:
  orchestrators and private prompts that pin prompt versions. The writer's rule for a daily
  full-snapshot source now reads partition X as "every record in the source when X was
  extracted", which equals "every record up to X" only while the source keeps old records;
  when the material (task header comment, table or column comment, storage design) says the
  source deletes or cleans old records or keeps only recent days, both readings are written
  as conditionals marked inferred, in `how_to_read`, `scope`, `not_for` and `watch` alike.
  @10 stated the cumulative reading as a rule, and a writer that followed it literally drew
  a high finding. The fix prompt makes a reworded item move its `sources` and `confidence`
  with it (`inferred` for an inference, `sql_comment` for a header quote, no `high` on a
  conditional). Both still run on the 0.9.0 validator. What to do: pin the new versions;
  documents written with `@10` / `@7` stay valid and need no rewrite.

### Changed
#### Runbook and skill
- **Runbook 0.6: run the progress script after every step.** 0.4's recovery after an
  interruption now runs it instead of listing files by hand, keeping only the small table
  for the sub-steps of S11.
- **S3 writes `status.json`** (`semantic status … --json "$RUN/status.json"`), so the
  progress script knows each table's stage from the start of S4.
- **S0 records the number of uncommitted files** in `TOOL_VERSION` beside the commit, since
  a run from a working tree with local changes cannot be reproduced from the commit alone.
- **The `scope-lineage` skill points business-semantics requests at the new skill** in a
  "Start here" section, and lists the two new scripts.

#### Documentation
- **An entry page, `docs/{zh-CN,en}/task-to-ontology.md`:** which route gives what, the
  S0–S13 outline, the rules that cannot be skipped, roles and model tiers (including a setup
  with a single model), how to start an agent, and how to tell a run went off course. Both
  READMEs, both docs maps and both `workflow.md` pages send semantics and ontology requests
  there before the five-minute path.
- **`agent-skill.md` describes the two skills:** the Claude Code plugin carries both; a Codex
  install links the second directory too; the `AGENTS.md` fallback gets a second line.

### Added
- **`skills/scope-lineage-ontology/SKILL.md`.** A narrow skill for one request: task JSON
  and table schema in, table semantics and a business ontology out. Its core is a loop --
  run the progress script, read only the runbook section for the current step, paste that
  step's completion test, `note`, repeat -- plus the rules that cannot be skipped, roles and
  model tiers, how to hand work to sub-agents, and what to do after they report. It reaches
  the runbook and scripts through `$TOOL`, the repository root, so the two skills install
  independently.
- **`skills/scope-lineage/scripts/next_step.py`** (standard library only, read-only). Prints
  the S0–S13 checklist (`[x]` done, `[ ]` not yet, `[-]` skipped, `[?]` unknown), the current
  step and why, the runbook section to follow, and -- while table semantics is in progress --
  each table's next action and template from appendix A. It reads `status.json` rather than
  recomputing stages, and says 「刷新状态」 with the refresh command when that file is missing
  or older than `docs/`, `reviews/`, `reviews_prev/`, `packets/` or the table pages. "Done"
  means the step's files exist, not that their content is right.
- **`skills/scope-lineage/scripts/catalog_check.py`** (standard library only, read-only).
  Lists what a built `ontology.json` left undone, which `catalog validate` cannot see:
  `empty_concept` (no attribute), `missing_participant` (an event table's foreign identifier
  whose concept is not a participant) and `attribute_beside_foreign_identifier` (a
  `*_desc` / `*_name` / `*_nm` column bound to the table's own concept while the code column
  with the same stem points at another concept). Exit 1 with findings; each is something
  to look at, not proof of an error.

## 0.9.0
- **A rewrite that keeps what the last fix corrected, a `fill` that refuses a wrong
  template, and prompts `@10` / `@10` / `@7`.** Every format keeps its version -- task
  contract 2.0, `lineage.json` `schema_version` 1.0, `semantic-json/1`,
  `table-semantics-packet/1`, `table-semantics-status/2`, `table-semantics-validation/1`,
  `tables-json/1`, `glossary-json/1`, `catalog-digest/1`, `ontology-json/3` -- and no key is
  added or removed. What moves is wording that validators, prompts and downstream readers
  rely on, and the runbook's file layout and commands, so this is a minor release with
  breaking changes (listed under **Breaking** below, each with who is affected and what to
  do; the READMEs' "Migrating to 0.9.0" gives the steps). **What a consumer will see
  change:** check 10 (`fan_out`) accepts a conditional "X 成立时不放大；不成立时 … 会放大"
  sentence; `packet.md` 4.1 says when a long chain only passes a column through and when
  only a MERGE's not-matched INSERT writes it; a column comment's code table may yield
  more codes (`comment_enum` glossary candidates, `literal_outside_comment_codes` listings),
  and the packets of tables whose comments hold such a code get a new `packet_digest`; the
  MERGE validity-window reason ends on this table's fan-out, and packets carrying it get a
  new `packet_digest` too; the prompts are `table-semantics-prompt@10`,
  `table-semantics-review@10` (fixed output format) and `table-semantics-fix@7` (one finding
  per line, kept as a fix log); and the runbook gives a rewrite a corrections list
  (`skills/scope-lineage/scripts/make_corrections.py`), keeps fix replies in
  `reviews/<db.table>.fixlog.txt`, renames what a rewrite sets aside, and checks every
  `fill`. Also in this release: a partial rewrite's catalog path (T5's incremental mode),
  and question sets that run side by side.

### Breaking
- **Breaking — check 10 (`fan_out`) accepts a conditional no-fan-out sentence.** Affected:
  orchestrators and dashboards that count the warnings of check 10, and documents or private
  prompts written to avoid the conditional form. A sentence calling an unproven LEFT join
  harmless to the row count now passes when it states its condition (「X 成立时 / 满足时 /
  唯一时 / 不重复时」) and says the rows multiply when the condition fails (same sentence or
  the next one, opening 「不成立时 / 不满足时 / 不唯一时 / 重复时」). The check only warns
  less: nothing that passed fails, no `packet_digest` changes, no stage moves; 0.8.0 still
  warns on the same sentence. What to do: validate `@10` documents with 0.9.0 (not 0.8.0);
  re-run `semantic validate` on kept documents and expect fewer warnings; keep naming the
  failing case as a fan-out, since copying the MERGE writer's 「多行匹配，结果取决于引擎」
  still warns.
- **Breaking — `packet.md` 4.1 has two new wordings.** Affected: readers and scripts that
  parse the 4.1 table of `packet.md`. A step cell over the length limit whose steps are all
  direct projections or merges reads 「全部 N 步都是直接投影 / 合并，没有计算步骤（来源见「来源列」；…）」
  instead of 「末层：<last step>」; a column only a MERGE's not-matched INSERT writes carries
  「（仅 not_matched INSERT 写入；matched UPDATE 不改，见 4.3）」 beside its task / statement.
  Markdown only: `packet.json` and `packet_digest` are unchanged. What to do: match these
  forms if you parse 4.1 cells; for the facts, read `packet.json` (the steps, and
  `keys[].merge.insert_only_columns`).
- **Breaking — a column comment's code table yields more codes.** Affected: downstream code
  that compares `glossary.json` candidates or the `literal_outside_comment_codes` finding's
  text, and run directories whose packets read such comments. A long upper-case constant
  code (letters, digits, underscores, at most 32 characters) with a joiner, or glued to its
  meaning after a pair with a joiner, is now read as a code. `glossary.json` may carry more
  `comment_enum` candidates (a value once only a `comment_mention` can become a
  `comment_enum`), the finding's listed codes may grow, and the packets of tables whose
  comments hold such a code get a new `packet_digest`, so their documents read `drafted
  packet_stale`. What to do: rebuild glossary and packets with 0.9.0, expect these
  additions in comparisons, and rewrite the stale documents whole (README "Migrating to
  0.9.0").
- **Breaking — the MERGE validity-window reason text changes.** Affected: downstream code
  that matches `fan_out_risks[]` reasons of `R-VALIDITY-WINDOW` joins, and run directories
  whose packets carry them. The `unknown` reason for a point-in-time JOIN onto a
  MERGE-written validity window now ends 「不成立时（(分区, 开始) 重复）右侧同一 分区 可能多行有效、
  会放大（写入方 MERGE 此时多行匹配，结果取决于引擎）」 instead of on what the MERGE does. The
  verdict, rule and claim are unchanged; packets carrying the reason get a new
  `packet_digest`. What to do: match on the status and rule, not the reason text; rewrite
  the stale documents whole.
- **Breaking — the table-semantics prompts are `table-semantics-prompt@10`,
  `table-semantics-review@10` and `table-semantics-fix@7`, and they need the 0.9.0
  validator.** Affected: orchestrators and private prompts that pin the prompt versions or
  parse the review and fix replies. The writer prompt now teaches the conditional
  validity-window sentence ("<condition> holds: no fan-out; otherwise ... fans out the rows")
  that check 10 accepts from 0.9.0 on (0.8.0 still warns on it), reads the 4.1 "all N steps
  are pass-throughs" and "only the not-matched INSERT writes it" notes, takes a rewrite's
  corrections list (below), and adds two general rules: a black-box function or a column
  suffix does not prove what was done to a value, and a measure the sources never define
  gets candidate columns, not a chosen condition. The review prompt fixes its output format
  (`#### H1.` headings, one line each for 位置 / 文档原话 / 材料包事实 / 应改成, fixed
  section titles for the old-review and previous-round tables) and replaces "the writer
  stays independent" with what the writer now gets. The fix prompt makes the reply one
  finding per line, number first, because that reply becomes the fix log. What to do: run
  these prompts with 0.9.0 (or a 0.9.0 candidate, `references/runbook.md` S0); generators
  read `table-semantics-prompt@10`.
- **Breaking — the runbook's rewrite and fix flow writes new files and expects them.**
  Affected: agents and orchestrators that drive a table-semantics run by the runbook, or
  ship their own copy of its steps, and run directories made before it. A rewrite now
  builds a corrections list with `skills/scope-lineage/scripts/make_corrections.py` (old
  review, first review, fix log, rebuilt packet) and passes it to T1 as `CORRECTIONS`;
  every fix reply is appended to `reviews/<db.table>.fixlog.txt`, one section per review
  opened by its `reviewed_doc_digest`; rewrite preparation renames the review, fix log and
  first-review backup to `.prior.*` (the backup as
  `reviews_prev/<db.table>.prior.round1.md`, outside `reviews/`) and moves an earlier
  rewrite's `.prior.*` files to `reviews_prev/<db.table>.prior-<time>.*` (the old
  `reviews/<db.table>.prior.<time>.md` showed up in `semantic status` as an extra table).
  What to do: follow the runbook's S4 and S7 as written; move any
  `reviews/<db.table>.prior.<time>.md` left by an older run to `reviews_prev/`; for tables
  fixed before 0.9.0 there is no fix log, so the corrections list puts those findings in
  its check-first part (it warns and carries on).
- **Breaking — the runbook's `fill` checks its arguments.** Affected: scripts and agents
  that call the runbook's `fill` function. `fill` exits 1 on a parameter the template does
  not have, a `MODE` the template does not list, or a missing premise (a re-review without
  its backed-up first review, a rewrite without its corrections list, a first review where
  an old review exists). T1 takes `CORRECTIONS` (`无` on a first write, `@<file>` on a
  rewrite), T5 takes `MODE` (新建 / 增量) and `TOUCHED`, T4's mode 普通 is now 首修, and T7 and
  T8 keep their fallback files under `{SCRATCH}/{ROUND_NAME}/` with prompts archived per
  question set. What to do: copy the new `fill` from the runbook and write each call as the
  runbook's command for that step; templates may be named (`write`, `review`, `rereview`,
  `fix`, `catalog`, `fragment`, `answer`, `grade`, or the Chinese names).
- **Breaking — publishing to PyPI waits for a maintainer.** Affected: maintainers and agents
  that run the `Publish to PyPI` workflow. Its publish job runs in the protected `pypi`
  environment and waits for a maintainer's approval; an agent cannot give it. What to do:
  ask a maintainer to approve the waiting run, follow it to the end, and confirm the release
  is no longer a draft (CONTRIBUTING, "Merge and release").

### Changed

#### Table semantics (`table-semantics-validation/1`, `table-semantics-packet/1`, `semantic-json/1`, formats unchanged)
- **Check 10 (`fan_out`) reads "X 成立时 … ；不成立时 …" as a conditional no-effect
  claim.** A sentence calling an unproven LEFT join harmless to the row count passes when it
  is made under a condition and says the rows multiply when the condition fails. The
  condition words now include 「X 成立时 / 满足时 / 唯一时 / 不重复时」 (not after 不 / 未),
  and the failing case may be a next sentence opening with 「不成立时 / 不满足时 / 不唯一时 /
  重复时」 -- the form the writing prompt asks for a validity window. The failing case must
  still say the rows multiply (会 / 可能 + 放大 / 膨胀 / 重复, or 关联出多行 / 多条) and name
  no other join, so a consequence copied from the MERGE writer's reason (多行匹配，结果取决于
  引擎) still warns. The check only warns less; it fails nothing it did not, and every
  packet keeps its `packet_digest`.
- **`packet.md` 4.1: a long chain of pass-throughs says it computes nothing.** A step
  cell over the length limit whose steps are all direct projections or merges used to fall
  back to 「末层：<last step>」, which hid that nothing computes the column. It now says
  「全部 N 步都是直接投影 / 合并，没有计算步骤（来源见「来源列」；…）」. A chain with computing
  steps is cut as before. Markdown only: `packet.json` and `packet_digest` are unchanged.
- **`packet.md` 4.1: a column only a MERGE's not-matched INSERT writes says so.** In a
  MERGE with both a matched and a not-matched branch, the row of a column the matched
  UPDATE leaves alone (`keys[].merge.insert_only_columns`) notes 「（仅 not_matched INSERT
  写入；matched UPDATE 不改，见 4.3）」 beside its task / statement, as the branch-folded rows
  note their branches. Markdown only, from a fact the packet already carries.
- **The validity-window reason says what happens to this table's rows.** A point-in-time
  JOIN onto a MERGE-written validity window (`R-VALIDITY-WINDOW`, `unknown`) now reads
  「…不放大；不成立时（(分区, 开始) 重复）右侧同一 分区 可能多行有效、会放大（写入方 MERGE
  此时多行匹配，结果取决于引擎）」 instead of ending on what the writer's MERGE does, so a
  document can copy the consequence as written: it names this table's fan-out, which is
  what check 10 asks a conditional "不放大" to state. The verdict and its claim are
  unchanged; packets carrying this reason get a new `packet_digest`, and a downstream
  project matching the reason text should update.

#### Runbook and skill
- **Rewrite preparation names.** A rewrite renames the review, fix log and first-review
  backup to `.prior.*` (the backup as `reviews_prev/<db.table>.prior.round1.md`, outside
  `reviews/`, where `semantic status` would read it as a table) and moves the previous
  rewrite's `.prior.*` files to `reviews_prev/<db.table>.prior-<time>.*`; the old
  `reviews/<db.table>.prior.<time>.md` showed up in `semantic status` as an extra table.
- **`fill` refuses a wrong template.** Templates can be named (`write`, `review`,
  `rereview`, `fix`, `catalog`, `fragment`, `answer`, `grade`, or the Chinese names); each
  template's rules sit in a `<!-- fill: … -->` line under its heading, and `fill` exits 1
  on a parameter the template does not have, a mode it does not list, or a premise that
  does not hold (a re-review without its backed-up first review, a rewrite without its
  corrections list, a first review where an old review exists). T4's mode 普通 is now 首修.
  T7 and T8 put their fallback files under `{SCRATCH}/{ROUND_NAME}/`, so two question sets
  can run side by side.
- CONTRIBUTING: the PyPI publish job waits for a maintainer's approval; an agent cannot
  give it.

### Added
- **A rewrite keeps what the last fix corrected.** `skills/scope-lineage/scripts/make_corrections.py`
  (standard library only) reads the old review, the first review behind a re-review, the fix
  log and the rebuilt packet, and writes the corrections list template T1 now takes as
  `{CORRECTIONS}`: fixed high and medium findings the writer must follow once they check
  out, and the rest to check first. It drops findings judged not applicable or not holding
  and those whose quoted packet text is gone, marks those it found nothing to check against
  ("未核"), and prints any finding it cannot read instead of skipping it. The orchestrator
  keeps every fix reply as `reviews/<db.table>.fixlog.txt`, one section per review opened by
  its `reviewed_doc_digest`.
- **Partial rewrites and the catalog.** A sample that rewrote some tables builds pages and
  catalog from those tables alone; when the owner asks to put them back into an existing
  catalog, the runbook strips their old representations, lists the old entries that name
  them, and T5's new incremental mode checks those identifiers and concepts.

### Fixed
- **A column comment's code table may now list more codes.** The shape reading behind
  `comment_enum` glossary candidates and the `literal_outside_comment_codes` finding read a
  code of at most 8 characters and never split a code glued to its meaning, so a table such
  as 「角色；a1-甲,b2-乙,LONG_CODE_X外部」 lost its last item. It now also reads a long
  code in upper-case constant style (letters, digits, underscores, at most 32 characters)
  with a joiner, and glued to its meaning when it follows a pair with a joiner and the
  meaning holds no ASCII letter or digit. Lower-case or short glued words (`id关联`), a
  condition such as `flag_type=on时`, and `Y是N否` are still not read as codes. What a
  consumer will see: `glossary.json` may carry more `comment_enum` candidates (a value the
  SQL compares, once only a `comment_mention`, can now be a `comment_enum`), the finding's
  listed codes may grow, and packets whose comments hold such a code get a new
  `packet_digest` (their documents read `drafted packet_stale` until rewritten). Downstream
  projects that compare glossary candidates or finding text should expect these additions.

## 0.8.0
- **Table semantics judged per UNION branch and per validity window, MERGE lines per
  partition column, and a run that stops on what it used to let through.** Every format keeps
  its version -- task contract 2.0, `lineage.json` `schema_version` 1.0, `semantic-json/1`,
  `table-semantics-packet/1`, `table-semantics-status/2`, `table-semantics-validation/1`,
  `tables-json/1`, `catalog-digest/1`, `ontology-json/3` -- and every new key is optional and
  appears only with content. But several fields now say something different and several
  commands exit or warn differently, so this is a minor release with breaking changes (listed
  under **Breaking** below, each with who is affected and what to do; the READMEs' "Migrating
  to 0.8.0" gives the steps). **What a consumer will see change:** the packets of tables the
  new facts touch get a new `packet_digest`, so their documents read `drafted packet_stale`
  until rewritten whole; `semantic validate` exits 1 when a check fails, and check 8 no
  longer offers to update the digest; `semantic confirm` keeps an accepted table `fixed`
  (new `--reviews`); `semantic render` and `catalog digest` take `--packets` and name
  stale, invalid and packet-less documents on stderr, and `questions sheet --pages` names
  questions without a page; `fields[].nullable_by_join` means "at least one UNION branch",
  with the branches in `nullable_by_join_branches`; `sql_comments` no longer carries a
  computing step's inputs' comments; `right_of` marks partition filters too; a JOIN onto a
  point-in-time read of a LEAD-written table is decided from its `validity_window`; check 5
  reads a quoted whole statement and check 10 warns on a shared alias; and the prompts are
  `table-semantics-prompt@9`, `table-semantics-review@9` and `table-semantics-fix@6`. Also
  in this release: failure numbers and `not_reported` in `semantic validate --json`, MERGE
  pins and writer keys, grain-key target columns, the `literal_outside_comment_codes`
  finding, and a step-by-step runbook for the agent skill
  (`skills/scope-lineage/references/runbook.md`).

### Breaking
- **Breaking — `semantic validate` exits 1 when a check fails.** Affected: scripts and
  orchestrators that run `semantic validate` under `set -e`, or take a non-zero exit as a
  broken run. A failed cross check -- a stale `packet_digest` and a document without a
  packet included -- now exits 1, not only a schema error; warnings alone still exit 0, and
  the report (text or `--json`) is printed all the same. What to do: read exit 1 as "the
  report lists failures" and decide from the report (`summary`, or `--json`'s
  `failures[]`), not from the exit code alone.
- **Breaking — check 8 (`digest`) says rewrite, not update.** Affected: orchestrators and
  prompts that followed its old text "or check and update". The failure now says the packet
  changed and the document is rewritten whole, the old review kept as
  `reviews/<db.table>.prior.md` and the old document as `reviews/<db.table>.prior.json`.
  What to do: never copy a new `packet_digest` into an old document (that made a stale
  document pass); rewrite it, keeping both prior files.
- **Breaking — `semantic confirm` keeps a fixed table fixed, and reads the reviews.**
  Affected: orchestrators that confirm owner answers in place and then act on `semantic
  status`. A changed table whose review accepted the document as it was now has its fix
  record (`fixed_doc_digest`) moved to the confirmed document and stands at `fixed
  render_stale`, instead of falling back to `reviewed fix_unconfirmed` (or `valid
  review_stale`) and being sent to a fixer by `--next fix`. Reviews are read from the new
  `--reviews`, or `reviews/` beside the documents when it exists; `--reviews` with `--out`
  exits 2. A table the review did not accept is left alone. What to do: re-render the
  confirmed tables instead of fixing them; pass `--reviews` when the reviews are not beside
  the documents; never combine it with `--out`.
- **Breaking — `semantic render` and `catalog digest` read packets and warn on stderr.**
  Affected: scripts that treat any stderr output as a failure, and runs that keep their
  packets somewhere other than `packets/` beside the documents. Both commands take a new
  `--packets` (default: `packets/` beside the documents, when it exists) and print one
  `warning:` line per flag naming the tables whose document is `packet_stale`, `invalid` or
  without a packet; without packets `render` reads the flags from its `--validation` report,
  and with neither a line says nothing was checked. They still render or digest those
  tables, and the exit code does not change. What to do: read the `warning:` lines (a
  named table is not fit to publish yet); pass `--packets` when the packets live elsewhere.
- **Breaking — `questions sheet --pages` warns about missing pages.** Affected: the same
  stderr-sensitive scripts. Each question whose table has no `<db.table>.md` under the pages
  is named on stderr (a catalog prefix and case ignored; concept questions not checked),
  and a pages directory that does not exist is warned about. Exit code unchanged. What to
  do: render the missing pages, or accept that those questions will be answered without
  one.
- **Breaking — `fields[].nullable_by_join` means "at least one UNION branch is proven
  nullable".** Affected: readers of `semantic.json` `fields[].nullable_by_join`,
  `metric_spec.null_handling`, the field summary and the metric card. The chain is split at
  its UNION and each branch is judged alone, so a column one branch clears is no longer
  flagged whole, and a column nullable in one branch only is no longer missed. New
  `fields[].nullable_by_join_branches` (and
  `metric_spec.null_handling.nullable_by_join_branches`) lists the nullable branches,
  numbered as `output_shape.merge.union_branches[].branch`, when they are not all of them;
  no key means the whole column. The field summary reads 「（UNION 分支 N 关联未命中时为空）」. A
  chain without a UNION is judged as before. What to do: read `nullable_by_join_branches`
  before taking `nullable_by_join` as "the whole column may be NULL".
- **Breaking — `fields[].sql_comments` holds only the comments of the steps that carry the
  field's own value.** Affected: readers of `sql_comments` in `semantic.json` and in packets.
  The walk climbs from the chain's last step through pass-throughs, UNIONs and cleaning
  IF / CASE / COALESCE steps only; a computing step keeps its own comment, but its input
  columns' comments no longer travel (CAST and TRIM are not cleaning). What to do: expect
  shorter lists on computed fields; for an input's comment, read that input's own field or
  the lineage contract.
- **Breaking — `right_of` covers partition filters.** Affected: readers of packet rules'
  `right_of` and of the rule's 说明 in `packet.md`. A partition filter inside a LEFT JOIN's
  right side is now marked with the joins it sits in, and its 说明 reads 「在 pN 右侧：不丢目标行，
  决定右侧读哪些分区」. It never gets a `right_side_kind`, and validation is unchanged but
  for the digest. What to do: do not read `right_of` as "a row filter"; check the rule's
  `partition_filter`.
- **Breaking — LEAD validity windows on table cards, and the point-in-time JOIN verdicts
  they change.** Affected: readers of `fan_out_risks[]` reasons and statuses, and of
  table cards' `produced_by[]`. A statement that writes the target's end column as `LEAD`
  of its start over every row gets `output_shape.validity_window`, copied to the card as
  `produced_by[].validity_window`. A JOIN onto a `start <= X AND end > X` read of such a
  table, on columns covering the partition, used to end at 「右侧未被证明按连接键唯一」
  (`risk`); it is now `safe` for a whole-table overwrite writer and `unknown` for a MERGE
  writer (rule `R-VALIDITY-WINDOW`, conditional on `validity_rows_unique` for a MERGE),
  with a reason naming the window and its conditions. What to do: accept the new verdicts
  and rule; do not match on the old reason text; the `tables --incremental` cache
  recomputes on its own.
- **Breaking — check 5 cites from a quoted whole statement, check 10 warns on a shared
  alias.** Affected: documents validated with 0.7.0 and orchestrators that count warnings.
  Check 5 (`rules`) reads each conjunct of every WHERE / HAVING / ON in a `rules[].sql` that
  quotes a whole statement, so filters it used to call uncited are now cited (only gains: no
  document that passed fails). Check 10 (`fan_out`) names a join for sure only by its table,
  an alias no other right side carries, or its rule id `pN`; a join named only by a shared
  alias gets a `warn`. No stage moves (a warning changes no stage). What to do: re-run
  `semantic validate`; name each such join by table or `pN`.
- **Breaking — packets change digest, so written documents go stale; `packet.md` reads
  differently.** Affected: every run directory written with 0.7.0, and readers of
  `packet.md`. The new facts (`nullable_by_join_branches`, narrower `sql_comments`,
  `right_of` on partition filters, `lineage.keys[].grain_columns`, MERGE
  `matched_target_pins` / `using_writer_keys` / `update_nullable_by_join_branches` /
  `update_filled_on_miss` and `lineage.partition[].merge_columns`, the
  `literal_outside_comment_codes` finding in `lineage.findings`, cancel and change-type
  columns in `marker_column_unused`, validity-window verdicts) change `packet_digest` for
  the tables they touch; their documents read `drafted packet_stale` and a full `semantic
  validate` fails check 8 for them. In `packet.md`, the 4.3 header reads 「粒度键（目标列）」,
  a long 4.1 cell may start 「计算步骤：」, 4.3 has new MERGE lines, and section 3 names an
  unfixed partition column (`packet.json` unchanged by the layout). What to do: rebuild
  the packets, then rewrite every stale document whole, in batches with `--only`; until
  every table is rewritten, do not build a catalog or pages from the whole `docs`
  directory. Read `packet.md` tables by header.
- **Breaking — prompt versions.** The writing prompt is `table-semantics-prompt@9`, the
  review prompt `table-semantics-review@9`, the fix prompt `table-semantics-fix@6`.
  Affected: orchestrators that pin or ship their own copies. The prompts weigh sibling-table
  evidence below a packet verdict, name non-`safe` joins by table or `pN`, state the batch
  day, follow a MERGE's `when matched` clause, read this release's packet facts, and, before
  a rewrite, keep the old document as `reviews/<db.table>.prior.json` beside
  `reviews/<db.table>.prior.md`; the fix prompt stops after two failed validation rounds
  (the table is blocked and goes to the owner). Documents written with an older prompt are
  not flagged stale for it (`semantic status` never reads `generator.prompt`). What to do:
  use the packaged prompts for the rewrite above.
- **Breaking — the skill's table-semantics, catalog-drafting and acceptance sections point
  to a runbook.** Affected: agents and owners that followed those sections of `SKILL.md`
  step by step. They are now entry points with three non-negotiable rules each; the steps
  (S0–S13, commands, self-checks, known failures, the status-to-next-step table, cost rules)
  live in the new `skills/scope-lineage/references/runbook.md`, with sub-agent prompt
  templates in `references/runbook-templates.md`. What to do: drive a run from the runbook.

### Changed

#### Semantic profile (`semantic-json/1`, format unchanged)
- **Meaning change -- `fields[].nullable_by_join` is decided per UNION branch and means "at
  least one branch is proven nullable".** A chain through a UNION used to be walked as one
  straight line: a COALESCE in one branch did not clear another branch's nullable step, so
  a whole column was flagged, and a column nullable in one branch only was missed when
  the branches read different tables. The chain is now split at its UNION and each branch
  is judged alone. New `fields[].nullable_by_join_branches` lists the nullable branches
  (numbered as `output_shape.merge.union_branches[].branch`) when they are not all of them;
  no key means the whole column. The field summary reads 「（UNION 分支 N 关联未命中时为空）」,
  and `metric_spec.null_handling.nullable_by_join_branches` and the metric card follow.
  **Downstream code that reads `nullable_by_join` as "the whole column may be NULL" must
  also read `nullable_by_join_branches`.** A chain without a UNION is judged as before.
- **Meaning change -- `fields[].sql_comments` holds only the comments of the steps that carry
  the field's own value.** The walk climbs from the chain's last step through pass-throughs,
  UNIONs and cleaning IF / CASE / COALESCE steps only; a computing step keeps its own
  comment, but its inputs' comments (another quantity) no longer travel. CAST and TRIM are
  not cleaning.
- MERGE (`output_shape.merge`), every new key present only with content, in a fixed key
  order: `matched_target_pins` (the value every matched WHEN pins a target column to),
  `using_writer_keys` (a USING side of one table's rows, whose writer keys its batch on
  columns the merge key lacks), `update_nullable_by_join_branches` (matched-UPDATE columns
  only some UNION branches may blank out; `update_nullable_by_join` keeps the columns every
  branch may blank) and `update_filled_on_miss` (a matched-UPDATE column a branch fills with
  a literal right after a LEFT JOIN that may miss).
- New governance finding `literal_outside_comment_codes` (`warn`): a column compared with a
  string literal its comment's code list does not contain, `【…】` annotation blocks removed
  before the codes are read and a literal found in the comment as a substring not reported.
  The table-semantics packet carries it in `lineage.findings`.
- New library function `grain_key_columns(document, grain)`: the target column each logical
  grain key lands on (`exposed`, `merge_on`, `derived` or `unexposed`).
- Packets of affected tables get a new `packet_digest`.

#### Validity windows written by LEAD (`semantic-json/1`, `tables-json/1`, formats unchanged)
- New `output_shape.validity_window` (`{start, end, partition, default?, condition?}`): a
  statement writes the target's end column as `LEAD(start, 1[, default]) OVER (PARTITION BY
  partition ORDER BY start ASC)` over every row of the target itself, by a whole-table
  `INSERT OVERWRITE` or by a MERGE on exactly the partition columns and `start` with only
  unconditional matched UPDATEs. A MERGE carries `condition: "validity_rows_unique"`. A later
  statement of the same task writing `start` or `end` withdraws it. A writer that closes old
  versions by a hash comparison gets no such key.
- Table cards copy it as `produced_by[].validity_window`, present only with content.
- **Meaning change -- a JOIN onto a point-in-time read of such a table is decided from the
  window.** A right side that is one table's rows filtered by `start <= X AND end > X` (one
  literal or `${…}`), joined on columns covering the partition, used to end at 「右侧未被证明
  按连接键唯一」 (`risk`). It is now `safe` for a whole-table overwrite writer and `unknown`
  for a MERGE writer, with a reason that states the window, the condition, the write-key
  columns the window does not partition by, and the ON columns that may find no valid row.
  The claim's rule is the new `R-VALIDITY-WINDOW` (`conditional` on `validity_rows_unique`
  for a MERGE, on the premise `A-WRITERS-CLOSED`). It does not apply when another task's
  producer writes `start` or `end`, when the bounds name two points or a closed upper bound,
  or when start and end are declared different types. **Downstream code that compares
  `fan_out_risks[]` reasons or statuses will see these joins change.** Packets reading such
  a table get a new `packet_digest`.

#### Table-semantics packet (`table-semantics-packet/1`, format unchanged)
- **`right_of` covers partition filters too.** A partition filter inside a LEFT JOIN's right
  side is marked with the joins it sits in, under the same rules as any filter (not on the
  driving rows, not in an anti-join's right side); its 说明 reads 「在 pN 右侧：不丢目标行，
  决定右侧读哪些分区」. It never gets a `right_side_kind`, which only exempts a filter from
  check 5, and check 5 asks for no partition filter: validation is unchanged but for the
  digest. Packets with such a filter get a new `packet_digest`.
- **The 4.3 grain cell names target columns.** `grain_keys` are logical keys of the scope
  that decides the grain, and were shown beside `candidate_keys` (target columns) as if
  they were columns of the table. New `lineage.keys[].grain_columns` (`grain_key_columns`
  of the profile) gives each key's target column, present only when some key does not
  land on a column of its own name. The header reads 「粒度键（目标列）」, and the cell marks
  a derived key, a key tied by a MERGE's ON equality, and a key not written to the target.
- **A MERGE's 4.3 lines read the profile's new merge facts.**
  - 「可能写入空值」 names the UNION branches for a column only some branches may blank out
    (`update_nullable_by_join_branches`), and a new line 「关联未命中时写回填值」 lists the
    columns a branch fills with a literal on a miss (`update_filled_on_miss`).
  - New `lineage.partition[].merge_columns` (`merge_row_values` only): per partition
    column, `update` (`none` / `keeps` / `writes`), `key`, and `pinned` (the value every
    matched WHEN pins it to). 「分区写入」 says per column whether an updated row stays or
    moves, and for a pinned column that no old partition is rewritten, instead of one
    general sentence.
  - Where one merge key may have several USING rows, the consequence follows the
    statement's own WHEN clauses: an INSERT-only MERGE no longer reads 「matched 更新会遇到
    多行匹配」, and `no_dedup` and the UNION line now say what follows. No engine is named.
  - A new line names a USING side read from a table whose writer keys its batch on more
    columns than the merge key (`using_writer_keys`).
- **`marker_column_unused` names cancel and change-type columns too.** Besides the
  logical-delete flags, an unread cancel flag (`is_cancel`, `is_void`, `is_invalid` …) and
  an unread change-type column (`record_type`, `op_type`, `change_type` …) whose comment
  names at least two data-manipulation verbs, a delete among them, join the task's one
  lead, a sentence per kind. The kind is unchanged and no new lead is made where none was;
  a lead that only names delete flags reads as before.
- **`packet.md` layout (`packet.json` and `packet_digest` unchanged).**
  - A 4.1 step chain longer than 300 characters first says 「计算步骤：…」: the chain
    without its direct projections and merges, each step text once, with how many steps
    were left out. Only when that is still too long, or empty, does it fall back to
    「末层：…」. A pass-through is told by the prefix its words begin with, exported from
    `semantic_text` as `PASS_THROUGH_TEXT_PREFIXES` beside `PASS_THROUGH_STEP_TYPES`.
  - 4.1 and 4.2 say once, under the heading, that a one-argument `FROM_UNIXTIME` /
    `UNIX_TIMESTAMP` carries the default format `'yyyy-MM-dd HH:mm:ss'`: SQLGlot leaves out
    a format argument equal to the default, so the SQL text and the lineage differ there
    while the meaning does not.
  - Section 3's 分区读取 names a partition column no condition fixes, with its comment, when
    another partition column is fixed.

#### Validation (`semantic validate`)
- **Check 10 (`fan_out`) warns when a join is named only by an alias another right side
  shares.** An alias is unique within one SELECT, not within a packet, so a sentence about
  one `c` used to count as naming every other join aliased `c`. A right side is now named
  for sure by its table, an alias only it carries, or its join rule's number (`pN`);
  named only by a shared alias it gets a `warn` asking for the table or the `pN`. Nothing
  that passed now fails, and `semantic status` stages do not move (a warning changes no
  stage). The harmless-LEFT-join warning likewise reads a sentence by those names first,
  so a claim about one join no longer labels another that shares its alias.

#### Run guards: an exit code for a failed check, warnings for unfit material (CLI behaviour)
- **Behaviour change -- `semantic validate` exits 1 when any cross check fails**, not only
  on a schema error. A stale `packet_digest` and a document without a packet are failures
  too; warnings alone still exit 0, and the report (text or `--json`) is printed all the
  same. **A script that runs `validate` under `set -e`, or treats a non-zero exit as a
  broken run, must now read exit 1 as "the report lists failures".**
- **Check 8 (`digest`) no longer offers "or check and update".** Its failure says the
  packet changed and the document is rewritten whole, the old review kept as
  `reviews/<db.table>.prior.md` and the old document as `reviews/<db.table>.prior.json`,
  and not to copy the new digest in. Copying the digest in made a stale document pass.
- **Behaviour change -- `semantic confirm` keeps a fixed table fixed.** Confirming in place
  used to drop an accepted table back to `reviewed fix_unconfirmed` (or `valid
  review_stale`), so `--next fix` sent the owner's answers to a fixer. A changed table
  whose review accepted the document as it was now gets its fix record (`fixed_doc_digest`)
  moved to the confirmed document, and stands at `fixed render_stale`. Reviews are read from
  new `--reviews`, or `reviews/` beside the documents when it exists; never with `--out`
  (`--reviews` with `--out` exits 2). A table the review did not accept is left alone.
- `semantic render` and `catalog digest` name on stderr the tables whose document is
  `packet_stale`, `invalid` or without a packet, one `warning:` line per flag; they still
  render or digest them, and the exit code does not change. New `--packets` (default:
  `packets/` beside the documents, when it exists); without packets, `render` reads the
  flags from its `--validation` report, and with neither a line says nothing was checked.
- `questions sheet --pages` names on stderr each question whose table has no
  `<db.table>.md` under the pages (a catalog prefix and case ignored; concept questions
  are not checked), and warns when the pages directory does not exist. Exit code unchanged.

#### Table-semantics prompts, part 1 (`@9` / `@9` / `@6`)
- **Table-semantics prompts `table-semantics-prompt@9`, `table-semantics-review@9` and
  `table-semantics-fix@6`.** No format, packet or digest changes; existing documents do not
  go stale (`semantic status` never reads `generator.prompt`).
  - Evidence found only in a sibling table's material (its production SQL, table card or
    header comment) never overturns a packet verdict. Writer, reviewer and fixer now agree:
    the join stays named, the document writes "packet says <verdict>; inferred from
    <sibling>'s material: <fact> (unproven)" with what happens if the inference is wrong,
    and asks a question. The reviewer no longer asks for "does not multiply rows" on that
    basis, and its closing "verdicts overturned by SQL" section marks such rows as sibling
    evidence.
  - Joins that are not `safe` are named by table or rule id `pN`; an alias alone does not
    count. Validator checks are cited as number and name (check 10 (`fan_out`)).
  - The reviewer gets the batch-day definition and the three cases that are findings; the
    writer states in `how_to_read` which literal is the batch day and how many days it lies
    before the expected date.
  - A MERGE's `how_to_read` follows each statement's `when matched` clause (unconditional,
    pinned to the batch partition, or rewriting the partition column) instead of always
    saying old partitions are rewritten.
  - The reviewer numbers its own findings H/M/L and old ones `oN`, gives a second reason
    for "not applicable" (the current prompt changed the rule, quoted), learns that zero
    high and medium findings means `fixed` (no severity adjustment for that), and defers to
    the writing prompt on writing conventions.
  - **Workflow:** before a rewrite, copy the current document to
    `reviews/<db.table>.prior.json` next to `reviews/<db.table>.prior.md`. `status` does not
    read it; the reviewer uses it, when its digest matches the old review's
    `fixed_doc_digest`, to tell "fixed, then lost in the rewrite" from "never fixed".

#### Table-semantics prompts, part 2 (versions stay `@9` / `@9` / `@6`)
- The writing and review prompts read the facts above, with no second version bump (the
  part-1 prompt change already moved them to `@9` / `@9` / `@6`, and no release lies in
  between). Text only: no format, packet or digest change of its own.
  - A filter marked 「在 pN 右侧」 stays out of `scope`, a partition filter too; a partition
    filter there needs no rule of its own, since section 3 lists it (owner decision).
  - `grain_columns` copies the target column of the 4.3 「粒度键（目标列）」 cell; a key not
    written to the target is left out.
  - MERGE: `null_meaning` is written per UNION branch from 「可能写入空值」, and a
    fill-on-miss column says its literal overwrites the old value; the per-column
    「分区写入」 sentence decides whether old partitions are rewritten (the SQL's
    `when matched` clause only for an older packet with the general sentence); the
    multi-row consequence and the writer-key line go to `summary.row.note` as inferences.
  - 「计算步骤」 cells hold every computing step but not their branch; the default time
    format note makes a one-argument `FROM_UNIXTIME` / `UNIX_TIMESTAMP` the same expression
    as the SQL text's written default; an unfixed partition column is quoted with its
    comment, never called a certain multiplier.
  - `literal_outside_comment_codes` gets a landing place (a `conflict` watch) and is graded
    in review item 5 with the other leads; `marker_column_unused` covers cancel flags and
    change-type columns.
  - A LEAD validity-window `unknown` is a conditional verdict from the packet itself: the
    join stays named with the condition and what follows when it fails; it is not sibling
    evidence.
  - The rewrite section and the SKILL's batch template read `validate --json`'s
    `failures[].number` and `not_reported` (checks that ran with nothing to check).

#### Agent skill: a step-by-step runbook (documentation only)
- New `skills/scope-lineage/references/runbook.md` (Chinese): one variable block and calling
  convention (a shell function, never a command held in a string; `--extra catalog`; success read
  from exit codes and named summary lines only), then steps S0–S13 from parsing to delivery, each
  with purpose, preconditions, copy-ready commands, self-checks, known failures with their original
  messages, a done criterion and the next step; appendices give the `semantic status` → next-step
  table (blocked tables, the one re-review, confirmations), the run directory layout (`.prior.md`,
  `.prior.json`, `reviews_prev/`, one scratch directory per table), an error and exit-code index,
  and the cost rules (at most five sub-agents at a time, model tiers, low findings not fixed, a
  small sample first).
- New `references/runbook-templates.md`: the orchestrator's checklist, fill-in sub-agent prompts
  T1–T8 (draft, review, re-review, fix, catalog drafting step 2 with the grouping plan -- a step
  that had no prompt --, fragment, answer, grade), the run ledger and the delivery report.
- `SKILL.md`'s table-semantics, catalog-drafting and acceptance sections become entry points to the
  runbook with their three non-negotiable rules each; a release candidate printing the previous
  version number is recognised; paths in `SKILL.md` resolve against its own directory.
- Wording fixes that removed contradictions: the fix prompt stops after two failed validation
  rounds instead of looping back (the table is blocked and goes to the owner; the version stays
  `@6`, no release in between); `catalog-questions.md` no longer applies the seven catalog rules
  to answers about table-semantics pages; `docs/*/agent-skill.md` states the per-workflow minimum
  version instead of 0.2.0.
- After two literal-minded trial runs: `env.sh` gains `fill` (fills a template, expands the
  paths, refuses unfilled placeholders), `note` (one ledger line per finished step) and a
  `load_tables` that fails on zero tables; a recovery section for an interrupted orchestrator
  with progress checks through S10 and S11; the orchestrator copies a file a sub-agent could
  not write; explicit metadata beats `defaults.json`; S10a starts from an empty catalog unless
  told otherwise; T5 writes the narrowest proven identifier scope, prefers existing concepts for
  event participants and gives each new concept a reason; owner notes read 「待 owner 确认：」.
- Prompt text, versions unchanged (no release in between): the writing prompt says a
  `window_partition_narrower` value is stored at write time, so filtering at read time cannot
  repair it, and that a column read through an inline dictionary lists the values it stores;
  the fix prompt leaves low findings alone.
- After a second trial run: T5 states the per-kind required and forbidden keys the catalog
  schema enforces (an event needs at least one participant; with no concept to reference, a
  minimal entity for the event's subject, else the table is drafted as an entity); a filled
  prompt may be handed over as a file to read; rework may go to a fresh sub-agent; the latest
  check output wins; S10f leaves a `foreign_attribute` whose target does not exist; the merge
  report's `added` counts versus the catalog totals are explained; a hook asking for another
  run directory goes to the owner. The writing prompt (still @9) separates "the state on day X"
  by refresh mode: a daily full-snapshot partition, a MERGE table that keeps only the latest
  state (no history), a zipper table (validity window).

### Added
- **`semantic validate --json` numbers each failure and lists the checks with nothing to
  check.** Every `failures[]` item carries `number` (1–13, the `[N name]` of the text
  summary), and every table carries `not_reported`: the checks that ran and produced no
  item, by number and name (empty when the cross checks did not run -- a schema error, or
  no packet). The text summary prints them on a `无可查条目` line under the table's line.
  `checks` is unchanged and the format stays `table-semantics-validation/1`; a reader that
  ignores unknown keys sees no difference.

### Fixed
- **Check 5 (`rules`) reads the WHERE of a quoted whole statement.** A `rules[].sql` that
  copies a whole `select … where a and b` (or a FROM-led query, or an INSERT … SELECT)
  was one form equal to no filter, so every filter in its WHERE read as uncited. Each
  conjunct of every WHERE / HAVING / ON in the quote, nested subqueries included, now
  cites the filter it equals; a CASE branch or a MERGE `WHEN` condition still cites
  nothing. Citing only gains: no document that passed fails.

## 0.7.0
- **Table semantics that survive a review loop, MERGE targets read as the batch they
  write, and a catalog that says where its codes live.** One report format moves:
  `semantic status` writes `table-semantics-status/2`. Every other format keeps its
  version -- task contract 2.0, `lineage.json` `schema_version` 1.0, `semantic-json/1`,
  `table-semantics-packet/1`, `tables-json/1`, `catalog-digest/1`, `ontology-json/3` --
  and every new key is optional and appears only with content. But several fields now say
  something different, so this is a minor release with breaking changes (listed under
  **Breaking** below, each with who is affected and what to do; the READMEs' "Migrating to
  0.7.0" gives the steps). **What a consumer will see change:** almost every
  table-semantics packet gets a new `packet_digest`, so the documents of an existing run
  directory read `drafted packet_stale` until rewritten; `semantic.json` expressions carry
  no comments, `sql_comments` belong to one predicate and switched-off SQL moves to
  `rules[].commented_out_sql`; a MERGE statement reports the grain and keys of the batch it
  writes instead of `unknown`, while packet rows for a MERGE are never `proven`;
  `semantic validate` fails some documents it used to pass (checks 3, 5 and 11) and reports
  less on others (checks 2, 9, 10 and 12); the status report ties a fix to its review and its
  packet (`semantic fixed`, new flags); the prompts are `table-semantics-prompt@8`,
  `table-semantics-review@8` and `table-semantics-fix@5`; and the lineage contract gains
  `merge_spec` and per-conjunct comments, keeps `display_expression` as written, reports
  each JOIN's own `right_alias` and keeps every row of a multi-row `VALUES`. Also in this
  release: code-set lookups in a catalog (`lookup`, `code_sets`, `code_sets_by`, `holds`,
  `lang`), lookup facts in `catalog digest --lineage`, `semantic validate --only`,
  `semantic status --json` to standard output, and `catalog merge` without PyYAML for a
  JSON catalog.

### Breaking
- **Breaking — the status report is `table-semantics-status/2`, and a fix needs
  `semantic fixed`.** Affected: scripts and orchestrators that read `semantic status
  --json` or act on its stages. `summary.flags` gains `review_packet_stale`,
  `fix_unconfirmed` and `doc_misfiled`; each table's `review` gains
  `reviewed_packet_digest` and `fixed_doc_digest` (null when absent); `fixed` now means a
  fix record written by `semantic fixed <run> --only <db.table>` names the current
  document, and `review_stale` covers a review that names no packet. What to do: check
  `doc_format` for `table-semantics-status/2`; end every fix with `semantic fixed`; in a
  run reviewed before this release, review again (with `table-semantics-review@5` or
  later) every table that went back to `valid review_stale`. There is no conversion.
- **Breaking — table-semantics packets change digest, so written documents go stale.**
  Affected: every run directory written with 0.6.0. New packet facts (date-filter
  `statement_id` / `shape`, MERGE `merge` blocks and partitions, `window` rule rows that
  renumber the rules after them, per-predicate `sql_comments`, expressions without
  comments, `literal_outputs`, `right_of`, leads and cross-table facts) change
  `packet_digest` for most tables; their documents read `drafted packet_stale` and a full
  `semantic validate` fails check 8 (`digest`) for them. Rule ids `pN` in an old document
  or review may point at another rule. What to do: re-parse the tasks and rebuild the
  packets, rename each old review to `reviews/<db.table>.prior.md`, and rewrite in
  batches with
  `semantic status <run> --next draft --only <db.table> ...`; until every table is
  rewritten, do not rebuild a catalog or the pages from the whole `docs` directory.
- **Breaking — `semantic.json` expressions carry no comments, and `sql_comments` belong
  to one predicate.** Affected: readers of `semantic.json` (and the packet facts copied
  from it). `rules[].expression`, `extra_conditions[]`, `fields[].expression`,
  `derivation[].expression` and `stages[].actions[].expression` are the SQL with its
  comments taken out; a WHERE / HAVING rule's `sql_comments` holds its own conjunct's
  comments plus those written on the WHERE / HAVING itself, not the whole block's; a
  comment that is switched-off SQL (fragments included) leaves `sql_comments` and, on a
  rule, goes to `rules[].commented_out_sql`. What to do: read the verbatim text from the
  lineage contract; read `commented_out_sql` for removed conditions; expect shorter
  comment lists (no comment is lost).
- **Breaking — a MERGE reports the grain of the batch it writes.** Affected: code that
  reads a MERGE statement's `output_shape.grain`, `candidate_keys`, `unexposed_keys`,
  `key_evidence`, `key_confidence` or `key_claim`, fields' `structural_role`, or a table
  card's `produced_by[].grain` / `candidate_keys` / `key_confidence` to decide whether a
  MERGE target has a key. These used to be fixed at `unknown` / `[]` / `none` / `null`;
  they now describe the written batch (`key_claim.subject` stays `write_batch`). What to
  do: never read them as the table's key -- read the card's `key_claim` (a merging
  producer still defeats it) or `output_shape.merge.table_key` (a `hypothesis`). An
  `--incremental` cache of `scope-lineage tables` recomputes once.
- **Breaking — packet rows and values readers branch on.** Affected: readers of
  `packet.json` / `packet.md`. `lineage.keys[].proven` is `false` on every MERGE row;
  `lineage.partition[]` may carry `mode: merge_row_values`; `inputs[].partition_read` may
  be `multi_equality` (it used to read `range`); `lineage.rules[]` may have `kind: window`;
  `packet.md` 4.2 gains a position column after the type column and 4.4 gains a column.
  What to do: accept the new values; read `packet.md` tables by header, not position.
- **Breaking — fan-out verdicts and restated wording change.** Affected: readers of
  `fan_out_risks`, `stages[].actions[]` intents and text. JOINs below a UNION, a LATERAL
  VIEW or a MERGE's USING side now get verdicts; a `row_number() = 1` a layer down, an
  inline `VALUES` dictionary distinct on the join key, and a filtered subquery of one
  carded table can now be `safe`; a dedup ordered by a pinned column has the new intent
  `keep_arbitrary_per_group`; keep-latest text on a string column gains a sort-as-text
  note; a filtered `VALUES` preview counts only the rows the field reads. What to do:
  accept the new intent; do not match on the old text.
- **Breaking — `semantic validate` fails documents it used to pass.** Affected: documents
  validated with 0.6.0. Check 3: an empty or blank code value passes only when a producer
  writes `''`, and a column whose producers write only constants may hold no other code
  value. Check 5: a quote cites a filter only when it, or one of its AND conjuncts, equals
  the filter (a longer quote containing it no longer counts); right-side filters of a
  ranking's first row or an inline `VALUES` list need no citation. Check 11: the literal
  branches of a CASE whose ELSE returns the compared column must be in `code_values`. Fewer
  findings elsewhere: checks 2, 3 (a number code followed by letters in a comment), 9, 10
  and 12. What to do: run `semantic validate` again and fix each
  FAIL as its message says.
- **Breaking — prompt versions.** The writing prompt is `table-semantics-prompt@8`, the
  review prompt `table-semantics-review@8` (its front matter must name
  `reviewed_packet_digest`), the fix prompt `table-semantics-fix@5` (its last step is
  `semantic fixed`). Affected: orchestrators that pin or ship their own copies. Documents
  written with an older prompt are not flagged stale for it, but they name the batch date
  the old way until rewritten. What to do: use the packaged prompts for the rewrite above.
- **Breaking — lineage contract values.** Affected: consumers of `lineage.json` and the
  task document's `statement_lineage`. `display_expression` keeps the SQL as written
  (literal case, comments, whitespace) instead of the lower-cased comparison key;
  `join_relation_detail.right_alias` names each JOIN's own alias when a source is joined
  several times; a chained JOIN over a repeated source keeps its key pair (no longer
  `partial` with `join_keys_not_split`); a multi-row `VALUES` column takes every row's
  value as a source, is `EXPRESSION` when rows differ, reads `(<row 1>, <row 2>, ...)`,
  and its readers publish no `value_domain`. New optional keys: `merge_spec` on a MERGE
  statement and `filter_predicate_detail.conjuncts[].comments`; a MERGE assignment's
  comment reaches `outputs[].comments`. What to do: compare `normalized_expression`, not
  `display_expression`; expect the new keys.
- **Breaking — catalog readings of a self relation.** Affected: readers of catalog pages
  and of `catalog query related` (`reading`) for a self relation with an `inverse_name`:
  it now reads both ways. `catalog build --tables` marks `declared_only` whatever the
  card's column case. Catalogs without these shapes build, render and answer as before.

### Changed
- **Writing and review prompts read the packet's new facts (`table-semantics-prompt@8`,
  `table-semantics-review@8`).** The packets of this release carry facts `@7` never mentions,
  so writers either missed them or read them as something else. The writing prompt now says:
  a MERGE row in 4.3 is the written batch's grain and 「已证明」 is always 「否」 there, the
  table's key is the inferred 「MERGE 后目标表的候选键」 line (`grain_source: inferred`), an
  UPDATE-only statement does not decide the grain, and UNION branches deduplicated one by
  one are not unique together; a JOIN whose 行数放大 cell names an unfiltered ranking (a
  `window` row) may fan out, and one 「位于聚合 X 之下」 / 「在聚合参数路径上」 copies no
  output row but can count an aggregated value twice; 4.3's 「UPDATE 不改的列」 / 「只改」 /
  「可能写入空值」 lines go into `derivation` / `null_meaning`, and a MERGE partition stays
  where the row was first written; `multi_equality` reads several fixed partitions, not a
  range; 4.4's 按哪些列读 column is this packet's own fact; 位置 tells rules with one
  expression apart, and a filter 「在 pN 右侧」 may be quoted alone; 读入未用 columns do not
  affect the table; a 4.1 cell that says only its 末层 sends the writer to `packet.json`
  for the whole chain (the one other file a writer may read); and the producer's 表卡摘要,
  the header's 加列记录 and switched-off SQL are clues, never this task's SQL. Each of the
  four new leads (`window_partition_narrower`, `numeric_compare_on_string`,
  `marker_column_unused`, `declared_key_not_used`) gets a place in the document. The review
  prompt's item 5 now requires every governance lead to land in the document or be refuted
  by this table's SQL, rating a missing landing medium, and high for
  `window_partition_narrower` when it affects how rows are read; a list after item 16 ties
  the same facts to items 1, 2, 6, 13, 15 and 16 (4.4's columns are no sibling material). The
  fix prompt is unchanged (`table-semantics-fix@5`). No tool behaviour, packet, digest or
  format changes; documents written with `@7` are not flagged stale.
- **Meaning change: a MERGE reports the grain of the batch it writes** (reverses #22).
  `output_shape.grain`, `candidate_keys`, `unexposed_keys`, `key_evidence`,
  `key_confidence` and `key_claim` of a MERGE statement used to be fixed at `unknown` /
  `[]` / `none` / `null`. Every USING row updates or inserts at most one target row, so the
  written batch is a one-for-one subset of the USING rows and the walk from ROOT through the
  USING side now reports its grain like an INSERT's. `key_claim`'s subject stays
  `write_batch`: the keys are the batch's, never the table's. A key the write leaves out but
  a matched branch's ON equality ties to a target column (`ON tgt.k = src.sk`, dedup by `sk`)
  is written through that column. `shape` stays `unknown`. Fields may now carry
  `structural_role: candidate_key` on a MERGE, and table cards' `produced_by[].grain`,
  `candidate_keys` and `key_confidence` change with them (a merging producer still defeats
  the card's `key_claim`, so a reader never takes them for the table's key). **Downstream
  code that reads these fields to decide whether a MERGE target has a key changes
  behaviour.** Packets of MERGE targets change their `packet_digest`.
- **Packets: a MERGE row is never `proven`, and MERGE partitions are named.**
  `lineage.keys[].proven` is now `false` on every MERGE row whatever its `key_confidence`:
  the profile proves the batch the MERGE writes, while the row is read as the table. A
  MERGE has no PARTITION clause, so `lineage.partition[]` named no column for it; it now
  takes the target's partition columns from the metadata with the new `mode`
  `merge_row_values`, and `select_values` the constants the INSERT branch writes into them.
  **Readers of `proven` on MERGE rows change behaviour.**
- **Packets: two fixed partitions are no range.** `inputs[].partition_read` gains
  `multi_equality`: every partition filter an equality or a literal `IN` list, more than one
  value in all (`dt IN ('…', '…')`), which used to read `range`. `full_snapshot` stays
  `false`, and `packet.md` names the partitions (and, for a `full` name, that each is a
  snapshot). **Code branching on `partition_read` values should expect the new one.**
- **Packets: rule rows for windows that keep every row, and notes in a fixed order.** A
  window in a stage that does not dedup (a ranking nobody filters to `= 1`, a LEAD) was
  dropped; it is now a `lineage.rules[]` row of `kind` `window`, which renumbers the rules
  after it in its packet. `packet.md`'s 4.2 说明 joins its parts in one order (text, date
  offsets, position, notes, switched-off SQL, unconsumed, findings). `packet.md` 4.3 says
  「USING 粒度未判定」 for an undecided USING grain instead of 「USING 无去重」, and 4.4 gains
  a column.
- **`packet.md` layout: rule positions, merged input conditions, bounded 4.1 rows, date
  offsets in 4.2.** Markdown only: `packet.json` and `packet_digest` do not change, so no
  written document goes stale over it. The 4.2 rules table gains a 位置 column after 类型
  (`stmt:00N / <scope>`, the task first when a packet has several), so rules with one
  expression in two subqueries read apart; section 3 lists each partition filter and date
  filter once with the rules it comes from (`（p2、p5）`) instead of once per rule; an input
  column read in but used by nothing says 「读入未用（select * 等）」 instead of 「是」; a 4.1
  step cell whose chain is longer than 300 characters says its last step and how many steps
  there are and points at `packet.json`, so no row grows without bound; and 4.2's 说明 gives,
  right after the rule's text, the expected-run-date offset of each of its task's date
  literals the rule holds (「日期字面量 '…'（期望日期 −1 天）」, as 2.x does). **Tools that read
  `packet.md` tables by column position see one more column in 4.2.**
- **A dedup ordered by a column its input pins to one value keeps an arbitrary row.**
  `row_number() OVER (PARTITION BY k ORDER BY dt DESC)` over `WHERE dt = '…'` was described
  as keeping the latest row. When every ORDER BY item is a bare column pinned by an equality
  in the window's scope or below, the intent is the new `keep_arbitrary_per_group`
  (「排序列已被过滤固定为单值，排序不起作用：每组保留任意一条」). A range, or a second ORDER BY
  item, still orders.
- **A dedup ordered by a string column says it sorts as text.** Keep-latest / keep-first
  rule text gains 「（排序列 X 为 string，按字典序；与时间先后一致取决于格式统一）」 when the first
  ORDER BY item is a bare column of one physical string column. **Content change** of
  `stages[].actions[].text` and the packet rules copied from it.
- **A JOIN onto a filtered subquery of one table reads that table's card.** With
  `describe --tables` (and in packets), a right side that is one physical table's rows --
  every scope down to it reads one input and only filters, the join columns unchanged --
  is decided from that table's card like the table itself, the WHERE equalities on the way
  counting as pins. A card with no answer leaves the old verdict; a MERGE producer's key
  still gives `unknown`, never `safe`. Verdicts can change where a card has a key.
- **A WHERE / HAVING rule's comments are its own predicate's, not the whole condition's.**
  The semantic profile split a WHERE into one rule per conjunct but handed every rule the
  block's whole comment list, so a note written beside one predicate was published as the
  explanation of its siblings too (and, since the packets copy `sql_comments`, in packet
  section 4.2). A filter / having rule now takes its conjunct's own comments (the new
  contract key below) plus only what was written on the WHERE / HAVING itself
  (`WHERE -- note` above the first predicate), which still goes to every rule. A comment at
  the end of a line belongs to the last predicate on that line (sqlglot's attachment). An
  older contract without the key falls back to the comments inside each conjunct's text.
  **Content change for consumers of `sql_comments`** (`semantic.json` rules and the packet
  facts copied from them): the lists get shorter, no comment is lost. Packets rebuilt from
  such tasks change their `packet_digest`.
- **Switched-off SQL in a comment is recognised when it is a fragment.** The note / code
  classifier (WI-2.8 D9) only called a comment code when its whole body parsed, and a line
  commented out mid-statement rarely does (`,b.x as y -- note`, `and s <> 'D' 20260101 删`,
  `dt = 'x' and`). It now reads the body's code head: cut at an inner `--` and at the first
  non-ASCII character, the leading / trailing comma or AND / OR and a date stamp taken off.
  Prose quoting a predicate (`status = 1 表示有效`) stays a note, and so does a call whose
  name is not ASCII (`示例类别(…)`), which used to be called code. Fields keep dropping code
  comments from `sql_comments`; rules now classify too (see Added). **Content change for
  consumers of `sql_comments`** on fields and rules.
- **An inline VALUES preview shows the rows the field can read.** A derivation step over a
  VALUES column previewed the list's first three literals even when the field reads it
  through `SELECT * FROM codes WHERE code_type = 'B'`, so the preview could show values the
  column never holds. When the field's chain filters the list by equality conjuncts (the
  #21-c pins: an equality inside an OR is ignored, so the preview only stays wider) the step
  reads 「内联 VALUES 的一列（按 code_type = 'B' 过滤后 N 个字面量（全表 M 个），前 k 个：…）」.
  UNION branches that filter the list differently narrow nothing. Changes `derivation[].text`
  and the field `summary` of such fields.
- **`semantic validate` reads the packet's new facts (checks 3, 5 and 10).**
  - Check 3: an empty code value (`""`, or blanks) failed whatever the SQL wrote, and a
    value of blanks passed by matching any blank of the script. Both now pass only when a
    producer of the column writes `''` (`literal_outputs`); `''` only compared in a
    condition still fails. A column whose producers are all `constant_only` holds its
    constants and nothing else: a code value outside them fails, `unconfirmed` or not (a
    value in a switched-off branch used to pass on the script's text).
  - Check 5: a filter inside a LEFT JOIN's right side that keeps a ranking's first row or
    reads an inline VALUES list (`right_side_kind` `rank_first` / `values`) need not be
    cited any more; any other `right_of` filter must still be, by a rule, and the message
    now says to keep it out of `summary.scope`. Both messages ask for that one condition,
    not the whole WHERE.
  - Check 5: a quote cites a filter only when it, or one of its AND conjuncts (comments
    dropped), equals the filter in some form. A longer quote that merely contained the
    filter's text -- a CASE branch, a MERGE condition -- used to cite it, so a filter no rule
    explains could pass; such a document now fails check 5.
  - Check 10: a join off the grain path (`fan_out.path` other than `grain`, below an
    aggregate) is neither asked to be named nor warned about when called harmless to the
    row count; a verdict with no path is on the grain path, as before.

  A packet without `literal_outputs`, `right_of` or `fan_out.path` is checked as before,
  except for blank code values. **Documents that passed may fail checks 3 or 5** where they
  relied on the looser matching.
- **`semantic validate` check 2 accepts a column's lookup key as its source.** A value read off
  an inline dictionary (a constant row set) has no physical source, so the only physical column
  a writer can name is the join key deciding which row is read -- and check 2 warned on it
  (「只在输入表元数据中」). A `source_columns` entry now passes when it is in one of the column's own
  producers' `lookup_keys` (which packets carry since the packet facts change above); another
  column's lookup key still warns. Documents validated before keep their results except those
  warnings.
- **`catalog digest --lineage`: reads by source, the join column, reverse lookups and rows keyed
  by the record.** Four facts the digest flattened or dropped are now said per read
  (`catalog-digest/1` keeps its version; every new key appears only with content):
  - A column written by several sources -- UNION branches, or several statements writing the
    table -- that read separately gains `lookups_by: "source"`, each lookup its `source`, and
    `other_sources` lists the physical columns a source with no lookup stores directly. Before,
    such reads were chained as `A, then B` and another branch's stored code was reported as a
    `fallback`. A UNION splits only when no expression above it combines several inputs, so a
    `COALESCE` over a UNION CTE stays a fallback. **Narrowed meaning:** `fallback` now means a
    true fallback within one source only. The md reads `by source: <s1> reads A; <s2> stores
    t.c directly`, or `every source reads A` when every source reads the same rows.
  - Every read (`lookups` and `key_of`) gains `key`: the code table's physical join columns, in
    key-pair order; absent when the join compares an expression. The md adds `keyed on <col>`.
  - With `--catalog`, a read whose `key` does not include the matching code set's
    `lookup.code_column` -- a stored meaning looked up back to its code -- gets
    `code_set_mismatch: {code_set, code_column}` instead of `code_set` (md:
    `reverse lookup?`). **Narrowed meaning:** `code_set` now also needs the join column to match
    when the key is known.
  - A `key_of` read whose join key is one of the table's grain columns or an `identifier`
    column, and the same read in each column reading it, gains `keyed_by: "row_identifier"`:
    an attribute row of the same record, not a code translation.

  Without `--lineage` the digest is byte for byte unchanged. `SKILL.md` and the catalog
  fragment prompt now tell a drafter how each key changes the bindings it writes.
- **Catalog: a stored name of an attribute with no code set may say `holds: [meaning]`.**
  `binding_holds_code_set` rejected every `holds` with `meaning` or `key` that reached no code
  set, which also blocked a source system's name column stored beside its code when the
  attribute has no code set at all (no dictionary is joined; the codes are unknown): the code
  and name columns then read the same. `holds: [meaning]` (with `lang`) is now accepted when
  the binding names no `code_sets` and the attribute has no code set by rule R1 -- neither its
  own nor any bound column's. Once any column gives the attribute a code set the error stands,
  and `key` always needs one. Catalogs that validated before are unchanged.
- **Writing, review and fix prompts stop turning clues into facts and let the SQL overrule
  a packet verdict (`table-semantics-prompt@6`, `table-semantics-review@6`,
  `table-semantics-fix@4`).** Reviews kept finding the same three claims written as fact:
  that a source record is updated in place (the writing prompt itself stated it as a
  premise; a packet rarely proves it -- an update-time column or an unexplained comment
  marker is a clue), what a downstream known only by its task registration does with the
  table, and that a partition column is the business day when the SQL derives it from a
  create, insert or update time. The writing prompt now words the first as a conditional
  inference, lists task-registration-only downstreams by name without turning the name into
  a purpose, `good_for` or `derivation`, and asks where `dt` comes from before reading a
  partition as an event day (the event-time column filters an event day). Whether the old
  wording caused the partition-day mistake is not established; the rule closes a gap the
  prompt had either way. It also uses the facts packets now carry: a date literal at a
  fixed offset from the expected run date is the batch-date parameter (inferred); a
  producer's header comment, a governance finding and a comment marker are clues to check;
  a 「查码键」 is the key a lookup reads by, not a value source. When the SQL overrules a
  4.2 / 4.3 verdict (a right side deduplicated by `rn = 1` or `GROUP BY` on the join key,
  inline `VALUES` literals distinct on it) the writer and the fixer write per the SQL,
  naming the packet's verdict and quoting the SQL, and keep a check-10 warning that sentence
  draws instead of wording around it. A join marked 「在 pN 右侧内部」 is described through
  pN; one marked 「工具未判定」 is judged from the SQL. The review prompt's item 16 drops
  「不在输出路径上」, which packets no longer print, for that same vocabulary (an older
  packet's 「不在输出路径上」 is read as no verdict); item 13 names the three claims above;
  item 5 asks whether an `= ''` clean-up on a numeric or date column takes effect. The
  review prompt moves to `@6` because these are new checks, not rewording (the convention
  this changelog follows: a version moves when the prompt's rules change). No tool
  behaviour or format changes; the review front matter is unchanged.
- **Writing, review and fix prompts settle what the batch date is and close four gaps a
  sample run reported (`table-semantics-prompt@7`, `table-semantics-review@7`,
  `table-semantics-fix@5`).** `@6` paired the expected-date offsets with names in one
  parenthesis (「期望日期当天」「期望日期 −1 天」 → 「批次日」「批次日前一天」), so most writers
  called the literal the SQL reads with `dt = '…'` the day *before* the batch date, while the
  same prompt, the review prompt and `semantic.md`'s instance date call that literal the
  batch date itself: two pages of one catalog were a day apart. The writing prompt now
  defines the batch date as the fixed-offset literal the SQL reads by equality (the latest
  one when there are several or none is read by equality), names the other literals by
  their distance from it, says the expected run date is never the batch date, and has a page
  without `${…}` parameters say once in `how_to_read` that the script is a run instance
  (inferred) instead of asking about it. Also in the writing prompt: a MERGE (or keyed
  overwrite) target that is not a zipper is `incremental`, and `how_to_read` says which keys
  partition X holds, that later runs rewrite old partitions, and what the run's source
  window can miss; a column's `category` is what the column is, not its role in a composite
  key; `scope` holds the filters that drop target rows -- a filter the packet marks as on a
  join's right side goes in `rules` only; an SQL quote that overrules a packet verdict comes
  from this table's own task SQL, and evidence found only in a sibling's packet is an
  inference. The review prompt says a review's rN and the packet's pN are unrelated, counts
  every finding a prior review names (one marked fixed in a re-review included) and how to
  treat a prior review without `reviewed_packet_digest`, makes the 「工具判定被 SQL 推翻」
  section a list of the tool's errors written even when the document already corrected
  them (or 「无」), and stops asking a composite-key member to become an `identifier`. The
  fix prompt keeps each table's scratch files in its own directory and checks a document's
  `table` before putting it back. `SKILL.md` gains the scratch-file rule, how to run a few
  tables with `--only` after every packet was rebuilt, and that a re-review with only low
  findings is `fixed` and never dispatched again; `table-semantics.md` (both languages)
  states that boundary under "How a review is judged". Documents written with `@6` are not
  flagged stale -- nothing reads `generator.prompt` -- but name their literals the old way
  until rewritten. No tool behaviour, packet, digest or format changes.
- **`semantic.json`: an `expression` is the SQL minus its comments.** The profile lifted every
  `/* … */` note into `sql_comments` and also left it inside `expression`, so the note was
  published twice and read as SQL: `dt = '…' /* and s <> 'x' */` made a packet judge an
  equality partition read a range. `rules[].expression`, a join rule's `extra_conditions[]`,
  `fields[].expression`, `derivation[].expression`, `stages[].actions[].expression` and the
  stage's join sentence (`附加条件 …`) now carry the SQL as written with the comments taken
  out (not re-rendered: quoting and layout are kept); the notes stay in `sql_comments`. A
  reader that wants the verbatim text reads the lineage contract, which is unchanged. No
  format version moves (`semantic-json/1`); `describe` output and table-semantics packets
  built from commented SQL change accordingly.
- **A UDF in a SELECT list is marked a UDF black box; a long VALUES column is summarised.**
  The 「UDF 黑盒」 mark came only from a logic block's `has_udf`, and a plain projection has no
  logic block, so `mask_text(x) AS y` restated as nothing (a packet printed `None`). A
  projection step now asks its own expression against the function catalogue the contract's
  `has_udf` uses (`hash`, `md5`, `split` stay builtins). The constant step of an inline VALUES
  column listed every literal of the dictionary; past three it now reads
  「内联 VALUES 的一列（N 个字面量，前 3 个：…）」, with `expression` unchanged. The catalogue
  module moved from `scope/function_catalog.py` to `function_catalog.py` so the renderer may
  read it.
- **A join on an inline dictionary keeps its physical key in `fields`.** A join rule's
  `fields` (and the stage join action's) were collected only from the cross product of both
  sides' physical columns, so when one side pierced to nothing -- an inline VALUES
  dictionary, a `count(*)` or constant column -- the other side's key was dropped too and
  the rule named no column (a packet showed 「涉及表 —」). That side's physical key is now
  listed on its own; `physical_key_pairs` still pairs only physical columns on both sides.
  Readers of `semantic.json` `fields` see more entries on such one-sided joins.
- **Fan-out verdicts reach UNION branches, and two more right sides are proven unique.** A
  UNION, a LATERAL VIEW or an ambiguous bare column stopped the grain walk, so every JOIN
  below it -- a UNION branch's LEFT JOIN, the subquery a LATERAL VIEW expands, a MERGE's
  USING union -- got no `fan_out_risks` entry at all (a packet rendered it 「不在输出路径上」).
  The walk now continues into the blocked scope's inputs; the grain stays `unknown` and an
  aggregation still ends the walk. A right side whose `row_number() = 1` sits one or more
  layers down (window inside, filter outside) is now `safe` when its partition keys reach
  the join keys as bare columns; so is an inline VALUES dictionary whose literal rows,
  narrowed by equality pins on the way (WHERE, or top-level ON conjuncts on the right side),
  differ on the join key (claim rule `R-VALUES-DISTINCT`). The golden `complex_scope` gains
  the UNION-branch JOIN it used to omit.
- **Packets read a JOIN's ON partition condition, and check 9 doubts a snapshot only over a
  date window.** A partition equality written in a JOIN's ON (`LEFT JOIN t c ON a.k = c.k AND
  c.dt = '…'`) was not seen: the input read as `partition_read: none` and never as a full
  snapshot. It now counts for the right table (the join rule gains `partition_reads`), except
  under a RIGHT or FULL OUTER join, whose ON removes no right row. Every `inputs[].date_filters`
  entry now carries `statement_id` and `shape` (`as_of` for a `beg <= D AND end > D` pair,
  `upper_bound`, `null_check`, `window`); `semantic validate` check 9 (`time`) warns about a
  `snapshot` only over a `window`, and a filter without a shape (an older packet) still counts
  as one. `packet.md` names each filter's shape and says why `全量快照` is not 是. These keys
  are present on every date filter, so every packet with a date filter changes digest and its
  table-semantics document reads as stale until re-stamped; the example document under
  `examples/table-semantics/` has no date filter and keeps its digest. No format version moves
  (`table-semantics-packet/1`).
- **Packets stop repeating MERGE branches, never print `None` or 「不在输出路径上」, and say
  what a DIRECT column's chain computes.** Two branches of one MERGE writing a column with
  the same content (the expressions differing only in quotes, whitespace or case) were two
  4.1 rows; they are now one producer with `branches` (the profile's names of the branches),
  and `packet.md` writes 「（2 支：…）」. A derivation step the profile cannot word (a UDF,
  `MD5(…)`) printed `None`; it now reads 「表达式 …」. A JOIN without a fan-out verdict read
  「不在输出路径上」 although its rows do reach the output: inside the right side of joins with
  a verdict it carries `inside: [p…]` (「在 pN 右侧内部」), below an aggregate
  `below_aggregate: <scope>`, otherwise it reads 「工具未判定」; `fan_out` stays `null` and
  check 10 is unchanged. A column whose last step is DIRECT but whose chain computes gains
  `computed_by` (`aggregate(SUM)`, `expression` …), and 加工 reads 「DIRECT（末层）；链上：…」.
  Every packet with one of these shapes changes digest; the example document under
  `examples/table-semantics/` has a commented projection and a DIRECT column over a function,
  so its `packet_digest` is updated. No format version moves (`table-semantics-packet/1`).
- **Breaking — `semantic status` ties a fix to its review and its packet
  (`table-semantics-status/2`).** A document that changed after a review with high or medium
  findings used to count as `fixed`, whether the fix finished, was interrupted halfway, or
  the document had been rewritten from a rebuilt packet -- in which case it was never
  reviewed again; and a fix that took up a review's low findings sent the table back to
  review. The review front matter now names the packet it read
  (`reviewed_packet_digest`, which `table-semantics-review@5` copies from `packet.md`) and
  carries a fix record (`fixed_doc_digest`) that only the new **`scope-lineage semantic
  fixed <run> --only <db.table> ...`** writes: for a valid document, revised after a review
  of the very packet the document is written against (exit 1 and the review untouched
  otherwise). A valid document with a review is judged in order: the review read this
  document (as before); it read another packet (new flag `review_packet_stale`, back to
  review); the fix record is this document (`fixed`, low findings included); the review
  names no packet (`review_stale`: such a review is never handed to a fix); high or medium
  findings (`reviewed` with the new flag `fix_unconfirmed`, dispatched by `--next fix`
  again); low only (`review_stale`). The status report is now `table-semantics-status/2`:
  `summary.flags` has the two new keys, `review` carries `reviewed_packet_digest` and
  `fixed_doc_digest` (null when absent), and `fixed` / `review_stale` mean what is above.
  A `reviews/<db.table>.prior.md` -- the old review kept across a rewrite -- is no longer
  read as a table. **Migration:** there is no conversion. In a run directory reviewed
  before this release, a table whose document changed after its review goes back to
  `valid review_stale`: review it again with `table-semantics-review@5` or later (or rewrite it, if
  its packet changed), then fix and finish with `semantic fixed`. A table whose review read
  its current document keeps its stage. Readers of the status report check
  `doc_format` for `/2`.
- **Review and fix prompts follow the fix record (`table-semantics-review@5`,
  `table-semantics-fix@3`).** The review front matter must name `reviewed_packet_digest`.
  A new section, 「材料包重建后的重写：带上旧审读」, gives the first review after a full
  rewrite the old review (`reviews/<db.table>.prior.md`): each old finding is judged
  applicable or not under the new packet and, if applicable, avoided or made again by the
  new document, which then counts as a finding of this round. A new item 16 treats the
  packet's row-multiplication, grain and "not on the output path" verdicts as the tool's
  judgement: where the SQL contradicts one the SQL wins, and the review lists each case in
  a closing 「工具判定被 SQL 推翻」 section. The fix prompt's step 5 is now its last step:
  `semantic fixed <run> --only <db.table>`, then `status --only` should read `fixed`.
  `SKILL.md` renames the old review to `.prior.md` before a `packet_stale` rewrite and
  names the new flags; `table-semantics.md` (both languages) documents the judging order,
  the front matter and `semantic fixed`.
- **Catalog drafting wording: code sets only for read rows, shared attributes first, `[key, code]`
  by branch.** `SKILL.md`, the fragment prompt and `ontology-catalog.md` (both languages) now say:
  build a code set only for a `where` combination some column reads (a `key_of` read with an
  empty `read_by` is a dead join or a row filter -- it goes in `notes`); pre-create, in step 2, the
  attributes one group's tables will reference on another group's concept, and when one is
  missing, bind the column to its own concept, say so in `notes` and turn it into a
  `foreign_attribute` after the merge; and a column whose branches store the key in one and the
  raw code in another writes `holds: [key, code]`, where the order is the convention, not a
  fallback order (with an example). No tool behaviour changed.
- **The fix prompt says how to check one table's status.** Step 5 of
  `table-semantics-fix@2` named the digests `semantic status` compares but gave no command, so
  a fix sub-agent could not check its own table. It now gives `semantic status <run> --only
  <db.table>` (the row should read `fixed`), `--json -` for the two digests
  (`tables[0].doc_digest`, `tables[0].review.reviewed_doc_digest`), and `--docs <dir>` for an
  isolated check, always with `--only` (otherwise every other table reads `packet`). The
  prompt's rules are unchanged, so its version stays `@2`; a test pins the documented call.
- **`SKILL.md` says a batch is the orchestration unit, not the call unit.** It used to hand a
  whole `status --next` batch to one sub-agent and ask that sub-agent to keep writing, review and
  revision as separate calls, which a sub-agent that cannot dispatch sub-agents cannot do. Now
  the orchestrator dispatches one sub-agent per table per step, `--batch-size` is how many run at
  once, and `table-semantics.md` (both languages) says each table and step is its own model call.
- **The install text says reading YAML question sets needs the `catalog` extra.** `SKILL.md`
  told the agent to install plain `scope-lineage`, but its acceptance commands read
  `questions.yaml` / `grades.yaml`, which needs PyYAML; on a clean install they exited 2. The
  install line now reads `pipx install 'scope-lineage[catalog]'` (plain `scope-lineage` is
  enough when every file is JSON), the acceptance section repeats it, `questions.md` (both
  languages) gives the command, and the `pyproject.toml` comment names `questions`. PyYAML
  stays optional.
- **Examples in docs, prompts, code comments, tests and this changelog are domain-neutral.**
  The illustrative examples now use generic lending / order strings: the K2c name rescue
  (「2月时段合同欠款」→「合同」), the classifying CASE label (`THEN '线上' ELSE '线下'`), the
  self-describing value (`线下`、`已放款`), the K2d report-shaped table (「机构放款日报」) and the
  business-code filter (`WHERE product_code IN ('01','07')`, `'01'＝消费贷`,
  `产品编码，99 表示无效`). `ontology-doc.md`, `glossary-doc.md`, `semantic-doc.md` (both
  languages), the glossary / concept / semantic-profile prompts and the older entries of
  this changelog follow. Each test exercises the same rule with the new strings; no
  behaviour changed.
- **The table-semantics review prompt says how to review a revised page
  (`table-semantics-review@4`).** `SKILL.md` already asked for a second review after a fix
  that looks only at page consistency, inference vs fact, confirmed facts and sibling
  tables, but the prompt had no section for it, so reviewers improvised. A new
  「修订后再审读」 section names the inputs (the packet, possibly rebuilt; the revised
  document; the previous review, read before it is overwritten) and three checks: each
  previous finding fixed, not fixed or half fixed; items 12–15 redone over the whole page;
  and facts new or changed in a rebuilt packet checked against the document. Severity
  rules are unchanged and the front matter is still required (`reviewed_doc_digest` from
  `scope-lineage semantic digest` of the revised document). `SKILL.md` and
  `table-semantics.md` (both languages) point to it.
- **A packet's `case_outputs` now answers for a CASE whose ELSE is computed.** A CASE / IF
  whose branches return literals but whose ELSE computes its value (`CASE WHEN s = '1'
  THEN 'X' ELSE s END`) used to publish nothing at all. `case_outputs` now reads it the
  way `glossary_values` already reads such a CASE (WI-C): each string branch is listed
  (an open set), a number branch is a computation default and is dropped, and every
  entry carries `else` -- `source` when the ELSE is a column the branch conditions
  compare (as is, `CAST`, or `COALESCE` with a literal), `computed` otherwise. A CASE
  with a computing branch still publishes nothing, and a CASE with no computed ELSE is
  published byte for byte as before (no `else` key). Packets of tables with such a
  column change (`packet_digest` too, so their table-semantics documents read as
  stale), and `semantic validate` check 11 (`derived_codes`) now asks for the literal
  branches of an `else: source` CASE (a recode of the compared column) in the column's
  `code_values`; an `else: computed` entry (a stamp or default beside another column's
  value) is published as information and is not asked for. `table-semantics.md` (both languages) and the
  table-semantics prompt say so.
- **An attribute with no `code_set` of its own takes the code sets its columns name.** One
  rule (`scope_lineage.catalog.index.attribute_code_set_ids`, also `Index` and
  `CatalogView` methods) answers which code sets an attribute's codes are in: its own
  `code_set`; when it has none, the `code_sets` of every column bound to it (`attribute` /
  `foreign_attribute`), each counted once, in the order first seen. Every reader of "this
  attribute's codes" now uses it: the missing-codes gap (A7, `governance.md`, the index
  count) -- which attributes count as coded is unchanged; the A4 「码值」 cell, which lists
  several sets one after another, each after its name, and never says they are per source;
  `catalog query attribute`, which answers `code_sets` (each shaped like `code_set`, plus
  `name`) and one 码值 line per set when the codes come from the columns; and the
  attributes `code_sets.md` and the unconfirmed-codes table list under a code set. An
  attribute that writes a `code_set` keeps exactly that one, and
  `binding_code_sets_miss_attribute` is unchanged. The drafting rule is reversed: an
  attribute split into per-source code sets writes no `code_set`, and each column writes
  its own source's set (`ontology-catalog.md` in both languages, `catalog-fragment-prompt.md`,
  the skill). `render` now imports this one function from `catalog`. No `doc_format`
  change; a catalog with no such attribute renders and answers byte for byte as before.
- **Docs and drafting prompt: an inline SQL dictionary is a code set's `values`, not a `lookup`.**
  `lookup` names a physical code table (`db.table`); a dictionary defined in a task (a `VALUES` CTE,
  a `CASE` mapping, a literal list) is written as `values` with the producing task in `evidence`,
  and a two-step translation through a mapping table stays in the binding's `derivation`. A
  lookup to a table that does not exist would make `catalog query table` answer for it.
  `ontology-catalog.md` (both languages), `catalog-fragment-prompt.md` and the skill's drafting
  section say so. No code change.
- **`scope-lineage ontology` is now called what it is: key-fold candidates.** It folds tables
  into concepts by shared key-column stems, which makes it a quick structural scan and
  cross-evidence while drafting, not the business ontology: a rule of that kind can fold a
  code dictionary into an entity, split one business thing across two stems, and finds no
  events. The skill now routes 「整理这批任务的实体关系 / 本体」 and every other business-
  ontology question to table semantics → the catalog (`semantic *`, then `catalog digest` →
  draft → fragments → `catalog merge` / `build` / `render` / `query`); the old section is
  「键折叠候选（旧 ontology）」 and says what it is for and not for. The `ontology` CLI help,
  both READMEs, `ontology-doc.md`, `workflow.md`, `agent-skill.md`, `ontology-catalog.md`
  and the two review prompts say the same. `ontology.md` gains one quoted line under its
  title saying so and pointing to the catalog workflow. The command, every flag and
  `ontology.json` (`ontology-json/2`) are unchanged, byte for byte.
### Added
- **Semantic profile: what a MERGE writes, in `output_shape.merge`** (`semantic-json/1`
  unchanged; each key present only on a MERGE and only when it has content):
  - `table_key` `{keys, status}`: the key the MERGE suggests for the target *table* -- the
    merge key's target columns plus the dedup keys the merge key lacks (`hypothesis`), or
    `update_only` with no keys when it only updates;
  - `insert_only_columns` / `update_columns`: what a matched UPDATE never changes, or the
    only columns it changes;
  - `update_nullable_by_join`: matched-UPDATE columns whose value comes through a LEFT JOIN
    that may not match, so a miss overwrites the old value with NULL (constant NULLs and
    expressions reading the target's own column are not listed);
  - `union_branches`: a UNION USING side walked branch by branch (`{branch, scope, basis,
    dedup_keys?, coverage?, joins_after_dedup?}`); `coverage` itself stays `unknown`.
- **Semantic profile: two governance findings, both `warn`, both carried into packets.**
  - `numeric_compare_on_string`: a string column compared with an unquoted number in a
    filter, join or CASE rule, one finding per input table; partition filters are left out.
    The text says only that the types disagree.
  - `window_partition_narrower`: a window that is not a dedup groups and orders by fewer
    columns than the key telling its input rows apart -- the input's own dedup in the
    statement, another statement of the task writing the table, or a table card's
    producer. The text states the structure only; `evidence` is the window's logic block.
- **Table cards: `produced_by[].batch_write_keys`.** The target columns a producer's batch
  is deduplicated or grouped on (a MERGE's USING dedup keys, else its candidate keys,
  partition columns left out); present only when non-empty. `tables-json/1` unchanged.
  `scope-lineage tables` now keeps `output_shape.merge` and `partition_columns` in its
  per-task projection, so an `--incremental` cache from before recomputes once.
- **Lineage contract: `filter_predicate_detail.conjuncts[].comments`.** The comments that
  belong to one WHERE / HAVING conjunct: those inside its own expression, led by a comment
  written on its own line above the `AND` that joins it on (or right after that `AND`).
  sqlglot attaches such a comment to the `AND` node, which splitting on AND used to drop, so
  it reached no conjunct. Absent when there are none; `schema_version` is unchanged and the
  schema gains the optional property. The contract goldens are re-recorded for the new key
  alone. **Downstream consumers of the contract should expect the new key.**
- **Semantic profile: `rules[].commented_out_sql`.** A rule's comment that is switched-off
  SQL is published here rather than under `sql_comments`, and kept: beside a condition it
  records a condition somebody removed. Absent when empty; `semantic-json/1` unchanged.
- **Packets: the facts the next checks and the writer need, each only when it has content**
  (`table-semantics-packet/1` unchanged):
  - `lineage.rules[]`: `commented_out_sql` (copied from the profile; 说明 「相邻的注释掉的
    SQL（不生效）」); on a filter inside a LEFT JOIN's right side, `right_of` (those joins)
    and `right_side_kind` (`rank_first` or `values`); on a JOIN, `verdict_aggregate` (the
    aggregate a verdict off the grain path sits under) and `unfiltered_ranking` (`window`
    rows on its right side that rank without filtering);
  - `lineage.columns[].producers[]`: `literal_outputs` (the literals the column's SQL
    writes, `''` and literal `NULL` included) and `constant_only`;
  - `lineage.keys[].merge.union_branches[].joins_after_dedup` as rule ids; 4.3 renders the
    merge block's `table_key`, UPDATE facts and UNION branches;
  - `lineage.findings[]`: the `window_partition_narrower` lead names its window row, and two
    packet-side leads (`warn`): `marker_column_unused` (an input's `is_deleted`-style column
    the task never reads) and `declared_key_not_used` (an input comment's `$` template key
    the task deduplicates or merges by in part);
  - `tasks[].header_facts.added_columns` (a header's `alter table … add columns`),
    `inputs[].producer_columns` (the producer's card summary of the columns read by key),
    `lineage.downstream[].columns` (the columns a consumer joins and filters on).

  Packets of most tables change their `packet_digest`; the demo example is re-stamped.
- **`semantic status` flags a misfiled document (`doc_misfiled`).** Status files each document
  under the `table` it names, so a document written into another table's file left that table
  looking unwritten (`packet`) and two files of one table kept the first silently. A table now
  carries `doc_misfiled` when a document file is named for another table than the one it holds
  (both tables are flagged; a catalog prefix in the file name is ignored) or when two files hold
  it; the summary lists the flagged tables. It is a warning: no stage or `--next` batch changes.
  `table-semantics-status/2` keeps its version and gains the flag, so `summary.flags` has one
  more key; a run whose files all match their tables reads as before.
- **Catalog: an identifier unique per value of a column, and a code's surrogate key.** Two
  optional fields, in the catalog, fragment and `ontology-v3` schemas alike (no format
  version moves; catalogs without them build the same bytes):
  - An identifier's `scope` object takes `by: [{column, table?}]` (the shape of `spellings`):
    unique within each value of these physical columns -- a source system, an environment,
    a discriminator that is no business concept. `per` becomes optional; the object needs at
    least one of the two, and `per` still names concepts. `build` carries it (tables
    lower-cased); pages and `catalog query identifier` read 「按 <列> 的每个取值唯一」.
  - A code set value takes `key` (text or integer): the surrogate key an inline dictionary
    pairs with the code. `holds: [key]` on a code set whose values carry keys no longer warns
    `binding_key_without_key_column`; `build` carries `key` as text; pages and queries print
    「值=含义（代理键 k）」, and `catalog query column` on a key column lists each key with its
    code and meaning. A tool older than this release rejects either field as a schema error.
- **Packets carry more of the semantic profile, each key only when it has content.** A column
  producer gains `sql_alias` (the alias a positional write filed under another column;
  packet.md 「（SQL 别名 x，按位置写入）」), `lookup_keys` (the physical keys choosing the row of
  a constant row set the value is read off), and `sql_comments`; a rule gains `sql_comments`
  and, for a CASE nobody reads, `consumed: false` (「未被消费」). `lineage.findings` lists the
  profile's `alias_position_mismatch`, `duplicate_alias` and `empty_string_on_non_string`
  findings with their task, statement and rule ids; packet.md prints them after 4.3 and in the
  说明 of the rules they name. A MERGE's `lineage.keys[]` entry gains `merge` (the profile's
  `output_shape.merge`), and 4.3 prints its merge key, its WHEN clauses and how the USING
  side's dedup compares with the merge key. Column comments gain `comment_markers` (the
  `【key:value】` markers, listed without meaning; the packet gains `comment_marker_keys`)
  and `comment_refs` (each `[db.table.col]` reference as `in_run`, `metadata_only` or
  `unknown`, an unknown one with tables of near name marked unproven). With `--only`, a
  referenced table outside the packet's tables is read from a `--schema` directory on demand,
  so the references read as in a full run.
- **Packets: more facts for the writer, each only when it has content.** A task entry gains
  `expect_date` (the task meta's), `date_literals` (each whole-date string literal of the SQL
  outside comments, its count and its offset in days from `expect_date` -- no conclusion that
  it is a parameter) and `upstream_unmatched` (registered upstream tasks whose name matches no
  table the task reads). `header_facts` gains `about` when the header names another table the
  same task writes, and check 13 then skips it. An input gains `producer_header`: the primary
  key, storage, partitioning, lifecycle and volume its producing task's SQL header states, shown
  as the author's claim. A dynamic partition the SELECT fills with constants gains
  `select_values` (packet.md: `dynamic（SELECT 写常量：…）`). A join rule whose ON yields no key
  pair now names the tables its conditions touch and its right side (a transitional fallback).
  Packets of the affected tables change digest.
- **`semantic.json`: two new findings, `duplicate_alias` and `empty_string_on_non_string`.**
  One alias naming two different sources inside one SELECT was only a number in
  `warning_counts`; it is now a `warn` finding naming the alias, both sources and the scope.
  A filter, join or CASE rule comparing a column with `''` when the metadata declares that
  column other than a string is a `warn` finding too; its text says only that the types
  disagree and that the result depends on the engine's implicit coercion.
- **A positional write by schema metadata publishes `sql_alias` and `alias_position_mismatch`.**
  Both knew only `target_field_binding.method = ddl_position`; `schema_position` (a schema
  file's column order, no DDL) is a positional write as well.
- **`semantic.json`: `output_shape.merge` restates a MERGE and compares its dedup with its merge
  key.** A MERGE's shape and grain are unknown, so its keys, its WHEN conditions and whether
  its USING side can offer one merge key two rows were nowhere. A MERGE statement's
  `output_shape` now carries `merge`: `on`, `merge_keys`, `other_on_conditions` and `whens`
  from the contract's `merge_spec`; `using_grain` from the grain walk started at the USING
  source; and, when that walk finds a dedup, `dedup_keys` lifted from the scope that defines
  them to the USING output (renames followed, single-source expressions marked `derived`)
  and `coverage` -- `covered`, `dedup_wider` (with `extra_keys`), `no_dedup` or `unknown`
  (with `joins_after_dedup` when an unproven JOIN follows the dedup). The grain walk also
  recognises `row_number() = 1` below ROOT (a scope keeping `rn = 1` of a window on its FROM
  item now has grain `window_partition`), so a deduplicating subquery no longer reads as its
  driving table's rows. Goldens `merge` and `merge_cte_source` gain the block.
- **`semantic.json`: `rules[].consumed: false` marks a CASE / IF nobody reads.** An IF an
  inner query computes while the outer query reads the raw column under the same name
  restated a rule the output never sees. The rule now carries `consumed: false` when that is
  provable (no downstream field, no target, no scope reads the column -- a join key counts --
  and no `*` reader); otherwise the key is absent.
- **`semantic.json`: `fields[].lookup_keys` names the key a dictionary lookup is read by.** A
  value read off an inline VALUES dictionary (or a constant / `count(*)` column) has no
  physical source, so nothing said which physical column picks its row. Such a field now
  lists the physical join keys reached by walking left from the lookup through joins with
  no physical column on either side (two hops such as `a.k = b.src`, `b.dst = c.code`
  included), as `<table>.<column>`. Absent when there is none; `semantic-json/1` unchanged.
- **Lineage contract: `merge_spec` on a MERGE statement.** A MERGE's ON condition and its
  WHEN clauses' conditions are not output columns, and the contract only kept them as one
  flattened column list (`effect.rowset_effect.membership_sources`): no pairing of a
  target column with a source column, no telling ON from WHEN, no literals. A MERGE
  statement document (and its `statement_lineage` entry in the task document) now carries
  `merge_spec`: `on` (the ON condition as written), `key_pairs` (each top-level ON equality
  of one target column with one source column, as `{target, source}`), `other_on_conditions`
  (every other ON conjunct, verbatim) and `whens` (`index`, `clause` --
  `matched` / `not_matched` / `not_matched_by_source` --, the clause's own `condition` or
  null, `action` and `star`). Additive: no other statement kind has the key, and
  `schema_version` stays `1.0`; `lineage.schema.json` and `lineage-json.md` describe it.
- **`semantic validate --only TABLE [TABLE ...]`; `semantic status --json` without a path.**
  Writers checking their own tables in parallel had to copy their documents into a
  directory of their own, because `validate` always checked the whole directory. `--only`
  takes the same form as `semantic packet`'s and `semantic status`'s: the report and its
  summary count the chosen tables only, a file that is not readable JSON or names no
  `table` is passed over rather than reported, and a named table with no document prints
  `--only: no document for …` and exits 1. Without `--only` the output is unchanged. Do not
  redirect an `--only` run into `validation.json` -- it would overwrite the full report.
  `semantic status --json` with no path now prints the report on standard output, as
  `--json -` does; `--json PATH` and `--json -` are unchanged, and `--json` with `--next`
  and no `--out` is still refused (both want standard output). `table-semantics.md` (both
  languages) and `SKILL.md` say so.
- **`catalog digest --lineage [--schema]`: the lookup facts a drafter used to read the SQL for.**
  With a lineage corpus, each listed column of a table some statement writes says which
  joined inputs its value is read through: `lookups` (`{table, where, reads, rule}` in the
  order the expression reads them, so a `COALESCE` fallback keeps its argument order),
  `fallback` (the non-looked-up columns the value falls back to), and, for a column with no
  lookups of its own, `key_of` (`{table, where, rule, read_by}`, the reads it is the join key
  of, ordered the way the columns in `read_by` fall back through them; `key_of_order:
  "unknown"` when two of them disagree). A condition is a single equality with a string
  literal on the joined input -- in its `ON`, in the `WHERE` of a joined subquery / CTE, or in
  `WHERE` on the joined alias; numbers, `${…}` parameters and partition comparisons are not
  (partitions are judged by the packet's rule: `--schema`'s partition columns, else the
  lineage's partitioned flag and the `dt`/`ds`/`pt`/`p_date` names). A JOIN with no such
  condition, and a value read from an inline `VALUES` list, are not listed. The wording is
  neutral ("reads rows of <table> where <column> = '<literal>'"); with `--catalog` a read
  whose table and `where` equal a code set's `lookup` gains `code_set`, and `reads_as:
  meaning | key` when it reads that set's meaning or key column. `digest.md` gives each such
  column one line. A table no statement writes gets nothing and is counted on stdout.
  The projection is `scope_lineage.render.value_lookups` (it reads `input_ref_id` and the
  JOIN's `condition_filters`, never `right_alias` or `display_expression`); the packet's
  partition rule is now public as `semantics.packet_facts.partition_column`. No
  `catalog-digest/1` version change: without `--lineage` the digest is byte-identical, and
  the lineage, packets, table semantics and `catalog build` are unchanged. The skill's
  drafting procedure and `catalog-fragment-prompt.md` pass `--lineage` and read the lookup
  facts from the digest; `ontology-catalog.md` (both languages) documents the keys.
- **A binding says how its `code_sets` list is read: `code_sets_by: lookup | source`.**
  Absent (or `lookup`, which `build` does not write out), the list is a lookup order, as
  before. `source` says each source or branch writing the column -- a UNION branch, or one
  of several statements writing the table -- uses one of the sets, its own: `catalog query
  column`, the A4 table column and `code_sets.md` print 「按来源分别查 A、B」 instead of
  「先查 A，查不到查 B」, and the column JSON carries `code_sets_by` after `code_sets`. New
  error `binding_code_sets_by`: `code_sets_by` without `code_sets`, or `source` with fewer
  than two. `binding_code_sets_miss_attribute`, `holds` and the attribute's code sets read
  the list the same either way. The `code_sets.md` row 「按顺序查它的列」 is now 「查它的列」
  (it lists both kinds of column) -- the only change to pages of a catalog without the key;
  its `ontology.json` and query answers are byte for byte as before. Schemas (mapping,
  fragment, `ontology-json/3`) gain the key additively; no `doc_format` change. The drafting
  rule for a column written by several sources, each with its own code set, is now
  `code_sets_by: source` instead of explaining the branches in `derivation`
  (`ontology-catalog.md` in both languages, `catalog-fragment-prompt.md`, the skill).
- **A catalog can say where a code set's values live and how a column is translated.** A
  code set gains an optional `lookup` (`table`, `code_column`, `meaning_columns`
  `[{column, lang?}]`, optional `key_column`, `filter` `{column: literal}` and a paired
  `valid_from` / `valid_to`): the dictionary table holding its values and the constant
  condition that picks its rows out of a table shared by several. A binding gains an
  optional ordered `code_sets` (look the code up in the first, then the next -- SQL's
  `coalesce(g1.desc, g2.desc)`), beside `code_map`. Validation checks that every entry is a
  code set (`binding_code_set`), no longer reports `empty_code_set` for a code set with a
  lookup, and warns when a binding's `code_sets` leaves out the bound attribute's own
  code set (`binding_code_sets_miss_attribute`). `catalog build` carries both fields
  (lookup table names lower-case; `doc_format` stays `ontology-json/3`, the fields are
  optional, and a catalog without them builds byte-for-byte as before) and, with
  `--tables`, reports lookup columns the table card does not declare
  (`evidence.code_sets`, a `lookup_column_missing` warning). `catalog query table` answers
  for a dictionary table (exit 0) with the code sets it holds, `query column` for its code,
  meaning, key, filter and validity columns, and a bound column lists its code sets in
  order with how each is looked up. `catalog digest --catalog` counts a dictionary table as
  a code-set source (`code_set_sources`) instead of a table without a representation; a
  code set with a lookup is not a missing-codes gap. `catalog render` writes a new
  `code_sets.md` (values or lookup, the attributes coded, the columns consulting it in
  order), links it from `index.md` with the dictionary tables, and shows the lookup and
  「先查 A，查不到查 B」 on concept pages; a dictionary table's `semantic render --ontology`
  page links to it. Expressions on the code side (`substr` before the lookup) and two-step
  translation through a mapping table stay in `derivation`. The fragment schema, the
  drafting prompt and the skill say to write a code table as `lookup`, not as a
  representation.
- **A `foreign_identifier` column can name the relation it realises.** A concept with two
  or more relations to itself (one level apart, two levels apart, ...) had no way to say
  which self-referencing column carries which: appendix A5 listed every such column under
  every self relation, `catalog query column` answered with all of them in
  `self_relations`, and a self-JOIN counted as evidence for each. A binding gains an
  optional `relation: rel:<id>`; validation checks it names a relation whose ends are the
  table's concept (a role view: or its player) and the concept `ref` identifies -- for a
  column naming another instance of its own concept, a relation from that concept to
  itself -- or reports `binding_relation`, and warns `self_reference_relation_unnamed` on a
  self-referencing column naming none while its concept has two or more self relations.
  A column naming a relation is then listed, answered, counted and carried (A5,
  `self_relations`, JOIN evidence, `carried_together`) under that relation only; a column
  naming none goes under every self relation as before. `catalog build` carries the field
  (`doc_format` stays `ontology-json/3`; a catalog without it builds byte for byte as
  before), `catalog merge` compares it, and the catalog, fragment and `ontology-v3`
  schemas accept it on `foreign_identifier` only. `ontology-catalog.md` (bindings, self
  relations, validation, build, evidence, A5, `column` / `related` queries), the skill and
  the fragment prompt say so.
- **`catalog build --lineage` also counts the JOINs a producing task makes to fill a foreign
  key (`evidence.relations[...].source_joins`).** `joins` counts only JOINs between two
  catalog tables, so a corpus made of the tasks that produce those tables -- and no task
  that reads them -- reports 0 for every relation, truthfully. The new key is a second,
  separate count, never added into `joins`: a JOIN inside a statement that writes one end's
  table, where one key column is a lineage source of a column that table binds as
  `foreign_identifier` to an identifier K of the other end, and the other key column holds K
  (bound to it, or a registered spelling of it). An `identifier` binding is never an
  anchor, which table a source "represents" is never guessed from the identifiers it
  spells, a self relation takes only `self_reference` columns, and a binding that names its
  `relation` is attributed to that relation alone. Only the written end needs a table, so a
  relation with an untabled end can carry `source_joins` without `joins` (and is not counted
  in `relations_checked`). Each sample adds `column`, the foreign key filled. Appendix A5
  and the participation table add 「生产任务内连接 N 次（如 …，填 …）」 to the evidence cell,
  `catalog query related` adds `source_joins` (JSON, only when present) and
  「生产任务内连接 N 次」 (text), and the build summary now reads `N of M relation(s) backed by
  a JOIN between catalog tables, K relation(s) by a JOIN inside a producing task`.
  Optional in `ontology-v3` (`doc_format` unchanged); without `--lineage` the document and
  pages are byte for byte as before. In the demo only `rel:repayment.loan` gains one (the
  repayment task joins its source to the loan table on the column that becomes the
  repayment's loan key) and only that cell of `concepts/loan.md` changes; `joins` stays 3
  of 7. `ontology-catalog.md` (evidence, A5, `related`, the build summary) says so.
- **A binding can say what its coded column stores: the code, the meaning or the key
  (`holds`, `lang`).** A column translated in SQL (`coalesce(d.meaning, t.code)`) or holding
  a code table's surrogate key had nowhere to say so, and every page and answer read it as
  storing codes (「查 A」 -- look the value up in A's code column, which finds nothing).
  `holds` is an ordered list of `code` / `meaning` / `key` -- the forms a value can take, in
  order of preference; absent means `[code]`, and `[code]` written out builds the same bytes.
  The forms are of the binding's `code_sets`, or, when it names none, of the bound attribute's
  `code_set`; `code_sets` now reads "the code sets this column's values relate to, in lookup
  order". `lang` (only with `meaning`) names the stored meaning's language. New errors
  `binding_holds_code_set` (a meaning or key of no code set) and `binding_lang`; new warnings
  `binding_key_without_key_column` (no code set can translate the key) and
  `binding_lang_unknown` (no meaning column in that language). `catalog query` (column,
  table, attribute answers) carries `holds` / `lang` and says 「存含义（zh）或码」 after the code
  sets, as 「（码值：查 A；存代理键）」; appendix A4 and `code_sets.md` say the same. Optional in
  all three binding schemas (`doc_format` unchanged); a catalog without `holds` builds,
  renders and answers byte for byte as before. The docs, the fragment prompt and the skill
  add the drafting rule: a code set's `value` is always the code, and a column storing the
  meaning or the key says so with `holds`.

### Fixed
- **`--only` no longer swallows the directory written after it.** `--only` takes one or more
  tables, so `semantic validate --packets P --only A <documents>` (and the same spelling of
  `semantic status`, `semantic fixed` and `catalog digest`) took the directory for a table and
  stopped with `the following arguments are required`. The four commands now share one rule:
  when the directory is missing and the last word after `--only` holds a `/` or names an
  existing directory, with at least one table before it, that word is the directory; any other
  word there is a usage error (exit 2) saying to put the directory before `--only` or end the
  tables with `--`. A table name never holds `/`, so no table is read as the directory.
  Calls with the directory first, or with `--`, are unchanged. `--help` now shows the
  directory in brackets.
- **`semantic validate` check 10 (`fan_out`) no longer warns on a no-effect phrase made under a
  condition with its failing case said.** The warning asks the writer to say when the right side
  has several rows, yet 「若 m 按键唯一，左关联 m 不放大；否则会关联出多行」 -- which does just
  that -- was warned on. A phrase is no claim when a condition word stands before it in the
  sentence and the rows multiplying (会 / 可能 + 放大 …, or 关联出多行) follow it; when the next
  sentence opens with the condition failing (若 … 不成立 / 不唯一 / 不满足) and says the rows
  multiply; or when a condition stands before it and the next sentence opens with 否则 / 不然 /
  反之 and says so. A failing case that names another join, a condition without a failing case,
  an 否则 with no condition before the phrase, and a trailing reservation alone all still warn.
- **A comment on a MERGE assignment reaches `outputs[].comments`.** A SELECT projection's
  comment is published on the output it produces, but a comment written on a MERGE
  `UPDATE SET` item or an `INSERT ... VALUES` value was not: it survived only inside the
  rendered expression text, so everything that reads comments from `outputs[].comments`
  (the semantic profile's `sql_comments` among them) never saw it. Such an output now
  carries the assignment's comments -- the whole `column = value` for `UPDATE SET`, the
  value for `INSERT ... VALUES`. The key already existed; no schema change.
- **`semantic validate` check 10 (`fan_out`) no longer warns on a negated no-effect phrase or
  on a sentence about safe joins only.** The warning for "a LEFT join called harmless to the
  row count" matched 不放大 anywhere in a sentence, so 「左关联 X 不保证不放大」 -- the very
  risk the check asks for -- warned, and writers reworded it to get past the check. A phrase
  right after a negation (不保证, 并不保证, 不一定, 未必, 并非 …) is no longer a claim; any other
  phrase in the same sentence still is. A sentence that names no unproven LEFT join but says
  左关联 used to be read as meaning all of them even when it named a join proven unique
  (`fan_out.status: safe`); it now passes when it names such a join -- by a name no unproven
  join shares -- and the clause holding the phrase makes no claim about every join (都, 均,
  全部, 所有, 一律, 任何, 皆), so 「X 已去重，左关联都不放大」 still warns. Naming an unproven
  LEFT join still warns as before, and the FAIL for an unnamed join is unchanged.
  `table-semantics.md` (both languages) says so.
- **`semantic validate` check 3 (`code_values`) finds a number code that runs into letters in
  a comment.** A comment written 「1普通2VIP回访3退订」 explains code `2`, but the boundary
  treated the following `V` as part of the same word, so the value failed as found nowhere
  and writers dropped it from `code_values`. In the column's comment, its source columns'
  comments and the SQL header, a value ending in a digit may now be followed directly by
  letters; a value ending in a letter keeps the strict boundary (`A` still does not match
  `ABC`), and so does a number inside a longer number. The task SQL keeps the strict
  boundary everywhere -- there a hex string (`'2fe0…'`) or a regex class would match any
  digit. `table-semantics.md` (both languages) says so.
- **`semantic validate` check 12 (`documented_meaning`) no longer reads an aside as a
  pending meaning.** A code value counted as 待确认 whenever its meaning contained the word,
  so 「已实名（是否含历史补录待确认）」 -- a stated meaning with something else left open --
  failed as "marked pending, but the comment explains it", and writers moved the aside out
  of the meaning to pass. A value is now pending when it is marked `unconfirmed`, or when its
  meaning, with parenthetical asides and leading punctuation dropped, starts with 待确认 (the
  form both writing prompts ask for). 「待确认」 and 「待确认（猜测：…）」 without the flag still
  fail when a comment explains the value; a state literally named 待确认 may still say so.
  `table-semantics.md` (both languages) says so.
- **A multi-row `VALUES` keeps every row.** `_resolve_values_scope` read only the first row,
  so an inline dictionary (`SELECT * FROM VALUES (...), (...) AS t(...)`, or a multi-row
  `INSERT ... VALUES`) published each column as the first row's constant: a field reading it
  traced to that one value, two fields reading different rows traced to the same constant,
  and the profile restated it as `常量 '<first row>'`. A column of several rows now takes
  every row's value as a source (deduplicated), the classification its rows share
  (`EXPRESSION` when they differ, so row order cannot change it), and the expression
  `(<row 1>, <row 2>, ...)` -- the values the column can take, listed row by row, not one
  tuple value. The `VALUES` scope keeps its lookup role and gains no function, and a
  single-row `VALUES` is unchanged. A field fed by such a column now publishes no
  `value_domain`, and the glossary drops the false "column = first row" observations, rather
  than publishing every row: a JOIN condition does not yet filter the rows of a constant row
  set (a known gap, pinned by an `xfail` test). `lineage-json.md` (both languages) documents
  the notation. No golden output changes.
- **A chained JOIN over a source joined several times keeps its key when the FROM base is
  another source.** In `FROM t_a a JOIN t_d b ON ... JOIN t_d b1 ON b.p = b1.v`, the
  equality `b.p = b1.v` was refused as a key -- both sides are `t_d`, and the left side
  allowed for it was only the FROM base alias `a` -- so it became a condition filter, the
  JOIN was `partial` with `missing_join_key_pairs`, and a `join_keys_not_split` warning was
  raised. The chained-self-join rule (#115: the left side is every alias of the source joined
  before this hop) now applies whatever the FROM base is, for key matching only;
  `left_input` / `left_alias` still name the FROM base. An equality between two earlier
  aliases stays a filter. Everything derived from the key follows (the semantic profile's
  key pairs, packet `right_aliases`, table-card key counts, and glossary value observations
  that now land on their physical column). No golden output changes.
- **Each JOIN of a source read under several aliases reports its own `right_alias`.**
  `join_relation_detail.right_alias` came from a map keeping one alias per source, so a
  source joined as `b`, `c` and `b1` reported `b1` on all three JOINs while their key pairs
  named `b` and `c`; the JOIN's own alias was only a fallback. It now comes first, as the
  self-join path already did. `target_self_reference`, which locates the target's alias and
  partition predicate through that alias, is corrected with it: a statement reading its own
  target twice (say as `p` and `q`) annotated the first JOIN with `q` and an unproven offset,
  and now gives each JOIN its own alias and day offset. `left_input` / `left_alias` keep
  naming the scope's first FROM source. The four keys are now declared in the statement
  schema and documented in `lineage-json.md` (both languages). No golden output changes.
- **`catalog build --tables` marks `declared_only` whatever case a card spells its columns
  in.** A binding's column was compared with the card's column names as written, so a card
  listing `LOAN_STATUS` as unused left the binding `loan_status` unmarked. Both sides are
  now compared in lower case.
- **A logic block's `display_expression` keeps the SQL as written.** `lineage.json` built it
  from `normalized_expression`, the lower-cased comparison key, so a JOIN / WHERE / CASE block
  displayed `IN ('Abc')` as `in ('abc')` and a format string `'yyyyMMdd'` as `'yyyymmdd'`
  (in Spark, `MM` is the month and `mm` the minute). It is now built from `raw_expression`:
  string literals, comments, case and whitespace stay as written, and only the local FROM
  aliases are rewritten, exactly as on `outputs[]` / `columns[]`. Which blocks carry the key
  is unchanged (present only when alias resolution changes the text). `normalized_expression`
  and `fingerprint` are unchanged. No reader in this package consumed the field, so mapping.md
  and every other derived artifact change only in their `lineage_digest` values. The
  statement schema (`lineage.schema.json`) now declares `display_expression` on `outputs[]`,
  `columns[]` and `logic_blocks[]`, and `lineage-json.md` (both languages) documents it.
- **A column repeating another record's attribute of the same concept can be bound.** A
  table holding another instance of its own concept (a `foreign_identifier` under a self
  relation) often repeats that instance's attributes next to it; `validate` rejected
  `foreign_attribute` of the represented concept's own attribute whatever `via` said
  (`binding_foreign_attribute`), so drafters invented duplicate attributes. It is now
  accepted exactly when the `via` column is bound as `foreign_identifier` to an identifier
  of the concept the attribute belongs to; everything else is rejected as before --
  including a role's attribute via a column holding the player's identifier (the other
  player need not play the role) and a `via` naming this row's own `identifier`. Concept
  pages (A4), `governance.md` and `catalog query` mark such a column 「冗余（同一<概念>的另一条
  记录，经 <列>）」, and the column answer carries `other_instance: true`. `ontology.json` is
  unchanged in form; a catalog without such a binding builds and renders byte for byte as
  before.
- **A self relation reads both ways on the pages and in `catalog query related`.** A
  relation whose `from` and `to` are the same concept always read with its `name`, so its
  `inverse_name` never appeared anywhere. With an `inverse_name`, the concept overview's
  关联的 now reads "<name> / <inverse_name> <concept>", and appendix A5 and
  `catalog query related` (text and the JSON `reading`) read
  "<concept> <name> <concept> / <concept> <inverse_name> <concept>", both words taken from
  the catalog itself. A self relation without an `inverse_name`, and every relation between
  two different concepts, reads exactly as before; in the demo only `concepts/loan.md`'s
  two readings of `rel:loan_renews_loan` change. `ontology-catalog.md` 「关系」, 「一页纸概览」,
  A5 and `related` say so.
- **The catalog docs and the skill show the render order that works, and no longer
  assume YAML.** `catalog render --semantics <dir>` exits 2 when that directory does not
  exist yet, and `semantic render --ontology` needs the built `ontology.json`, so the order
  is `catalog build` → `semantic render --out <pages>/semantics --ontology` →
  `catalog render --semantics <pages>/semantics`; the skill's table-semantics and drafting
  sections, `ontology-catalog.md` 「页面」 and `table-semantics.md` now say so and why. The
  `catalog-fragment/1` table, the mapping section and the fragment prompt name catalog
  files by stem (`mapping/<group>.*`, the `code_sets` file) and say that an existing file
  keeps its form and a new one takes the manifest's. The `ontology-catalog.md` 「关系」
  section and the skill's drafting guidance state that `name` / `inverse_name` are bare verb
  phrases (pages read "<name> <the other concept>"), with a right and a wrong example. The
  skill's drafting section shows a code set with `lookup` and a binding with ordered
  `code_sets`; its two table semantics → catalog headings now say which is the entry point
  and which the drafting procedure; and it says `concept-impact` reads key-fold
  `ontology-json/2` only (a catalog's `ontology-json/3` exits 2), pointing catalog concepts
  to `catalog query carriers` / `related` and then `impact` / `trace`.
- **`catalog merge` no longer needs PyYAML to merge into a JSON catalog.** A file the
  catalog did not have yet (`constraints`, `mapping/<group>`) was always created as `.yaml`,
  so merging into an all-JSON catalog without PyYAML crashed on `import yaml`. New files now
  take the manifest's form (`catalog.json` → `.json`).
- **`semantic validate` check 2 compares source columns case-insensitively.** A
  `source_columns` reference was lower-cased, but the lineage sources and the input
  metadata it was compared with were taken as written, so with upper-case input metadata a
  column present only there was reported `fail` instead of `warn` (and an upper-case
  lineage source never matched). All three are now spelt the same way (`db.table.column`,
  lower case).
- **Checks 3 and 12 find a source column's comment and confirmed values whatever its case.**
  The lookup of the input columns a target column reads compared the input metadata with the
  lineage sources as written, so with upper-case metadata check 3 did not see a code value
  explained in, or confirmed on, a source column, and check 12 missed both the value a source
  comment explains and a source column's qualifier (增值税, 测试 …). Both sides are now
  compared as `bare_column` spells them.
- **The 校验 section of a table page names checks 10–13 in Chinese.** It showed
  `10 fan_out`, `11 derived_codes` …; they are now 关联放大, 派生码值, 注释已写明的含义 and
  头注释事实, in the wording of the check table in `docs/zh-CN/table-semantics.md`.
- **The skill's setup check states the minimum version per workflow.** It asked for
  >= 0.2.0 for everything, but `semantic *`, `questions *`, `catalog *` and
  `concept-impact` need 0.5.0, `semantic packet --glossary` / `--metadata-patch` 0.6.0,
  and `describe` / `tables` / `glossary` / `ontology` 0.3.0.

## 0.6.0
- **Conclusions that hold where they are claimed, and say so.** No schema change: the task
  contract stays 2.0 and every existing field keeps its meaning. A deep review of how
  conclusions travel between objects found six places where one held for a query, a batch
  or a statement and was published for a table or a column (details below); they are fixed,
  and the rules behind every conclusion now live in one registry (`render/claims.py`),
  are checked against data in SQLite, and are published beside the conclusion.
  **What a consumer will see change:** fewer `proven` keys and `safe` joins where the proof
  did not reach (`rank() = 1`; a producer that appends, merges, disagrees on the key or
  writes one partition); ontology author-intent relations at `hypothesis` instead of
  `implied`; glossary closed sets only for the statement that filtered; task-level
  `value_sources` carrying a fourth `source_kind`, `rowset`, for counts; `row_membership_sources`
  filled for ordinary WHERE / JOIN / HAVING conditions; and new optional fields `key_claim`,
  `fan_out_risks[].claim`, `cardinality.validity` and `closed_for`. `task-lineage-v2.md`
  gives a runnable rule for when a row is a complete fact. Also in this release: `catalog
  build` checks its output against `ontology-json/3` before writing, catalog table names
  ignore case in `validate`, `query` and evidence, and `semantic packet` takes
  `--metadata-patch` / `--glossary` to carry the comments and code meanings the owner
  confirmed.

- **`semantic packet` carries the comments and code meanings the owner confirmed.** New
  `--metadata-patch` (repeatable) and `--glossary`, as `describe` takes them. The patch is
  applied to the lineage in memory and laid over the `--schema` metadata, so a confirmed
  comment wins whichever source the packet reads; a table or column whose comment is the
  patch's answer carries `comment_source: "patch"`, and the summary line reports
  `patch_unmatched`. Every target and input column gains `confirmed_values`
  (`[{value, meaning}]`) from the glossary's confirmed `values[]`;
  `packet.md` marks both (「（已确认，元数据补丁）」, an 已确认码值 column). Check 3 accepts a
  value confirmed on the column or a source column, and check 12 fails one such value left
  `unconfirmed` / 待确认. The writing prompt is `table-semantics-prompt@5` (review prompt
  `@3`): write a confirmed meaning as it stands, sourced `confirmed`, never as a question.
  Without the flags a packet is byte for byte what it was. Docs zh/en: `table-semantics.md`.
- **Catalog table names ignore case everywhere.** `merge`, `digest` and the coverage report
  already matched `DEMO_DWD.T` and `demo_dwd.t` as one table; `validate`'s `duplicate_table`,
  `catalog query table|column|identifier` and the evidence merge did not, so a table spelled in
  upper case got no lineage evidence and could be represented twice. `build` now writes every
  table name lower-case (a representation's `table` and `replaced_by`, a spelling's `table`,
  `maps_to[].via`), `duplicate_table` compares ignoring case (naming the first spelling), and
  `catalog query` matches table and column names ignoring case. A catalog written in lower
  case builds byte for byte as before. Docs zh/en: `ontology-catalog.md`.
- **`catalog build` checks its output against `ontology-json/3` before writing.** The
  document it built, with any `--lineage/--tables` evidence, is checked against the packaged
  schema; a mismatch is listed path by path (`[schema] ontology.json concepts[0].kind: ...`),
  nothing is written and the exit code is `1`. A valid catalog builds exactly as before.
  New `ontology_findings(document)` in `scope_lineage.catalog`. Docs zh/en:
  `ontology-catalog.md`.
- **When a row is a complete fact: one published rule (assertion model WP7).** A task document
  says "incomplete" five ways -- `analysis_status`, `trace_complete`, `value_sources_folded`,
  a `session_scoped` edge left unfolded, a `row_condition_source_unresolved` gap -- and
  `trace_complete` alone stays `true` for a row whose row conditions name no physical field.
  `task-lineage-v2.md` (zh/en) now gives the combination as runnable code,
  `usable_as_complete(document, row)`; `tests/core/test_completeness_recipe.py` executes that
  very block against real and hand-built documents, one criterion at a time, and requires
  both languages to carry the same code. No new field (owner decision E).
- **A keyless JOIN onto a one-row aggregate is `safe`.** `... JOIN (SELECT MAX(v) ...) r ON 1 = 1`
  was answered by the "no join key" branch before the right side's grouping was looked at,
  so a JOIN that cannot duplicate a row read `risk`. A right side aggregating with no GROUP
  BY is one row (`R-EMPTY-GROUPING`); the SQLite witness that flagged this case as a
  conservative miss now requires the claim.
- **The documents publish the claims behind their conclusions (assertion model WP6).** New
  optional fields, every existing field unchanged: `semantic.json` `output_shape.key_claim`
  (`null` when no key is claimed) and `fan_out_risks[].claim`; each `tables.json` card's
  `key_claim` (the table-level claim, recomputed on a merge, with `appending_producer` /
  `producer_key_conflict` defeaters); the ontology's `table_relations[].cardinality.validity`
  for a producer-proven relation; and `closed_for` on a closed `value_domain` entry. A
  claim is `{kind, subject: {kind, ref}, content, status, rule, evidence, conditions,
  assumptions, defeaters}`: what the conclusion is about (a write batch, a query's rows, a
  read, a table state), which registered rule gave it, what is still open and which premises
  it rests on. Goldens gain only these fields; no markdown changes. Docs zh/en:
  `semantic-doc.md`, `tables-doc.md`, `ontology-doc.md`, `glossary-doc.md`.
- **One composition module; the fold expands row sets (assertion model WP5).** Source
  identity, deduplication and transform composition now live once in `scope/composition.py`
  and the statement trace, the task rows and `fold_session_scoped` all use it (differential
  harness and the full example chain unchanged). The fold also expands a `rowset` source
  read through a temp view -- `COUNT(*) FROM tv` -- into one entry per physical table the view
  reads, and adds the view's own row conditions to the target row; when those tables cannot
  be found the source stays and the row says `rowset_relation_unresolved`. The last
  metamorphic rewrite marked as a known gap now passes.
- **Premises are named, and a read across partitions is `conditional` (assertion model WP3).**
  `claims.ASSUMPTIONS` registers what SQL cannot prove -- all writers are in the corpus, the
  metadata is authoritative, the run succeeded, no concurrent write, default dialect
  semantics -- and `STANDARD_ASSUMPTIONS` (all five, per the owner's decision) are the only
  ones a `proven` claim may rest on. A partition-overwrite key claim now names the metadata
  premise too. A JOIN onto a carded table gets a `read_view` claim (`R-READ-PIN`): proven
  when the ON clause plus the right table's pinned columns cover the key, `conditional` on
  pinning the partition when only that is missing -- a condition that can only weaken, so a
  candidate key stays a hypothesis. The published verdicts are unchanged.
- **Value sets are claims too (assertion model WP2).** The glossary's closed set is now a
  `Claim` -- `R-CASE-OUTPUT` about the column a statement writes, or `R-IN-FILTER` about the
  rows of the statement that filtered -- and a field is closed only when that subject covers
  the statement being described (the F3 `reader` is now a `Subject`). The ontology's `in_set`
  and `not_null` are claims on the physical column: proven only from an exhaustive CASE,
  otherwise the new heuristic rule `R-FILTER-HINT`. No output changes (examples byte-identical).
- **A row condition read through a temp view names the table behind it.** The query
  conditions added to `row_membership_sources` (F5) named a session relation such as a
  temp view directly, where the field promises a physical table. Such an entry now carries
  `session_scoped` / `source_state` like a value source, and `fold_session_scoped` resolves
  it to the physical columns behind the view plus the view's own row conditions. Found by
  the metamorphic tests below; no example or golden output changes.
- **Claims are checked against data (assertion model WP4).** `tests/core/claim_witness.py`
  runs a statement's SQL in SQLite over seeded three-value corpora; every sound rule's claim
  must hold on every corpus (`test_claim_witnesses.py`), each negative case must be
  withheld *and* broken by some corpus, and the three first-round defects (F1, F2, F3)
  re-introduced by hand are each caught. `test_claim_metamorphic.py` requires the same
  sources, row conditions and key through a temp view, a CTE or a `SELECT *` subquery;
  `test_claim_monotonicity.py` requires that adding an appending producer, a producer with
  another key, or another filtering task never strengthens a conclusion and always weakens
  one. Two known gaps are kept visible: a keyless JOIN onto a one-row aggregate is not yet
  called safe (conservative), and a row set counted through a temp view is not yet folded
  (strict xfail, owed to WP5).
- **Conclusions carry their subject and rule internally (assertion model WP0, WP1).** A new
  `render/claims.py` declares every inference the package makes (`RULES`, each *sound* or
  *heuristic*) and a `Claim` record -- subject (a query's rows, a write batch, a partition, a
  table state, a read, a column), status, rule, evidence, conditions, premises and
  defeaters; a heuristic rule cannot prove, and a claim with a defeater is never `proven`.
  The table-card key proof and the GROUP BY / `row_number()` uniqueness verdicts are now
  built as claims. `tests/architecture/test_claim_producers.py` requires every function
  that decides a strength to name its rules. No output changes: goldens are untouched and a
  full `parse` / `tables` / `glossary` / `ontology` / `describe` run over the examples is
  byte-identical before and after.
- **The ontology's table identity applies the F2 limit too.** `tables[].identity.candidate_keys[]`
  still took a producer's key at its own tier, so an appending producer's per-batch key read
  `proven` there while `unique_per` and the relation already said `hypothesis`. It now drops to
  `hypothesis` under the same conditions (an appending or merging producer, or producers that
  disagree on the key). Found while registering every strength-deciding function (WP0).
- **A written query's row sets and row conditions reach the task-level row** (deep
  assessment F4, F5). `end_to_end_lineage[]` of a task document dropped both: a
  `COUNT(*)` column had no `value_sources` at all, and `row_membership_sources` -- defined
  as the fields that decide whether a target row exists -- was filled only by DELETE and
  MERGE. Now `value_sources[]` gains `source_kind: "rowset"` (`table`, `transform`,
  `expression`, no `column`) for each physical table a count reads, a CTE traced to the
  table behind it; and the physical fields read by WHERE / JOIN / HAVING / QUALIFY on an
  INSERT / INSERT OVERWRITE / CTAS query's relation path (ROOT, CTEs, subqueries in FROM,
  UNION branches -- not a scalar subquery in the SELECT list) enter
  `row_membership_sources`, beside the earlier state's on an append. An unresolvable
  condition field is a `row_condition_source_unresolved` fact gap. Additive within task
  contract 2.0: a consumer that filters on `source_kind == "physical_field"` reads the same
  edges; the two task golden cases gain their conditions, and the derived goldens change
  only by the input digest. Docs zh/en: `task-lineage-v2.md`.
- **A producer's key proves the table only when every write replaces it** (deep assessment
  F2). A table card's key used to decide a JOIN `safe` and an ontology relation
  `many_to_one` / `unique_per` `proven` whatever the write: an `INSERT INTO ... GROUP BY`
  is unique per batch and the table keeps every batch, and a static-partition overwrite is
  unique per partition. Now the card lends its key only when every producer is a CTAS or
  INSERT OVERWRITE and all agree on the key; a partitioned write adds its partition
  columns to the key set, which the JOIN covers by matching them in ON or pinning the right
  table's column to a constant in WHERE. Otherwise the risk is `unknown` with the reason,
  the relation stays `many_to_one_assumed` and `unique_per` is `hypothesis`. The conflict
  the card already reported (`producer_key_conflict`) now takes part in the verdict, and
  the table-semantics packet's fan-out check follows it. Test fixtures that joined a
  one-partition producer across partitions and expected `safe` asserted the flaw.
- **Author intent is a hypothesis** (F2). "A task deduplicated table T by k before joining
  it, so T holds many rows per k" -- `one_to_many` from a GROUP BY / ranking right side and
  `identity.multiplicity[]` -- moves from `implied` to `hypothesis`: the query never saw the
  rows, and the dedup may be defensive. Such relations now appear in the open items for a
  person to confirm. Ontology and export goldens change accordingly and in no other way.
- **An `IN` filter closes a column only for the statement that wrote it** (F3). Applying a
  corpus glossary to a task that reads the same source column without the filter no longer
  marks its values `closed_set`; the ontology's `in_set` is `complete` / `proven` only from
  an exhaustive CASE. Docs zh/en: `ontology-doc.md`, `tables-doc.md`, `glossary-doc.md`.
- **`rank()` / `dense_rank()` = 1 no longer proves a key set** (deep assessment F1). Every
  row tied for first ranks 1 and survives the filter, so only `row_number()` leaves at most
  one row per partition. Such a filter still makes the shape `deduplicated` -- that is
  what the author meant -- but the grain walks on instead of using the partition keys, so
  `key_confidence` is no longer `proven` on its account, and a JOIN onto a right side
  filtered that way is no longer `safe`. The ontology's `implied` one-to-many claim, which
  is about the author's intent, still reads all three functions. The test that pinned
  `rank() = 1` as unique asserted the wrong SQL semantics and now asserts the opposite.
- **`fold_session_scoped` keeps distinct constants and the transform of each hop** (F6).
  Folded sources were deduplicated on `(table, column, source_kind)`, which every constant
  shares, so a view column built from `'A'` and `'B'` folded to `'A'` alone while the row
  still said `value_sources_folded: true`; sources now merge only when identical. A hop's
  own transform was dropped -- `v * 2` over a pass-through view came back `DIRECT` -- and
  is now composed with the upstream one by the statement-level rule (the stronger kind on
  the path). Docs zh/en: `semantic-doc.md`, `task-lineage-v2.md`.

## 0.5.1
- **Public-surface hygiene and boundary fixes.** No schema or contract change. Wording in
  docstrings, docs and earlier changelog entries that carried absolute figures from
  private runs is now qualitative, and the scanner that should have caught it is
  stricter; the corpus cache and `--version` now identify the code, not only the version
  string; the dependency-direction test covers every import form; README and
  CONTRIBUTING describe the three layers that ship. Details below.
- **The public-surface scanner catches measurements worded less plainly, and the ones it had
  missed are gone.** A count now reaches its noun through a hyphen or up to three qualifier
  words ("an N-field job", "N opaque-call marks", "all N+ of their columns"), over nouns for
  what a run reports (fields, rows, marks, warnings, errors, diagnostics, UDFs) as well as
  what it reads; a hyphenated size of one asset is rejected even without a corpus-context
  word (`asset-size`). Docstrings, comments, docs and changelog entries that carried
  absolute figures from private runs now say it qualitatively; the synthetic example's
  figures are unchanged.
- **Dependency direction covers every import form and the command modules.** Plain `import
  scope_lineage.x` statements are governed as well as `from ... import`; `cli.py` and the
  `cli_*` modules are one routing layer whose relative imports now resolve to their real
  targets (they were read as internal edges and never checked), and nothing may import it
  back.
- **The corpus cache is keyed on the code, not only on the version string.** The options
  digest also carries a digest of the package's own files, so a source checkout whose
  install metadata is stale no longer reuses facts derived by older code; the location of
  the package does not enter it, so `--cache-from` still borrows across checkouts. `--version`
  prints the sqlglot version and that source digest beside the package version.
- **README, README.zh-CN and CONTRIBUTING describe the three layers that ship** -- fact
  engine, derived views, knowledge-production support -- instead of calling report and
  semantic work downstream, and the contract section speaks of "a major version" now that
  task documents are 2.0; `tests/architecture/test_product_boundary_docs.py` checks both
  against the code.

## 0.5.0
- **Semantics and ontology as a tool, end to end.** No breaking changes: every schema
  change since 0.4.0 is an addition (fixes are listed below). New in this release: the
  ontology catalog (`catalog-yaml/1` → `ontology-json/3`, with pages and `catalog query`),
  table semantics (`table-semantics/1`: `semantic packet` / `validate` / `confirm` / `render`,
  thirteen checks, resumable batches with `semantic status`), drafting a catalog from table
  semantics (`catalog digest`, `catalog merge`, `catalog-fragment/1`), and page acceptance
  (`questions`: `question-set/1`, `question-grades/1`). The agent skill orchestrates the
  model steps (write, independent review, revision, catalog fragments, answer, grade)
  around these commands. Details below.

- **Skill prompts tightened after a trial on unseen tables; `semantic status` lists every table.** A trial ran four tables the prompts had never seen through the whole workflow; each thing a worker got wrong or had to guess became a rule. Writing (`table-semantics-prompt@4`): a partition of a table driven by a daily full snapshot is everything as of that date, not that day's new records — new on a day filters a creation-time column inside that partition, a range reads the latest or period-end partition, snapshot partitions are never unioned; the grain prefers the source's declared primary key and says when an id's uniqueness across dropped shards is unproven; code-only columns get a category rule and no invented codes; the five watch kinds are defined; a column that shares a name with a confirmed fact but holds something else, and a source comment that disagrees with the target name, are conflicts; facts that do not apply are ignored; regex backslashes in `rules[].sql` are JSON-escaped. Review (`@2`): one error across several fields is one finding, severities are defined by their effect on the reader's numbers, conclusions from unknown comment markers are inference, the reviews directory is created if missing. Fix (`@2`): questions may be added but stay at five (merge, then drop). Review, fix and writing agree on how a table seen only in a sibling packet may be mentioned. Grading (`grade@2`): a 2 may carry a page gap, a hedge copied from the page is the page's fault, only what the question asks costs marks, `set` comes from the grading sheet's template, the file holds only YAML; the answer prompt's catalog checklist is for concept pages only. Catalog drafting: step 2 creates every concept (events with their time attribute), identifier and spelling the fragments need; person-in-role columns, code + description pairs and unconfirmed `code_map` meanings (「待确认：」) have rules. `semantic status` without `--json` now prints one line per table (stage and flags) between the counts and the flag lines. Docs zh/en follow.
- **`semantic status`: batch runs of table semantics that resume.** A run directory keeps `packets/<db.table>/packet.json`, `docs/<db.table>.json`, `reviews/<db.table>.md` and `pages/<db.table>.md` (each movable with `--packets` / `--docs` / `--reviews` / `--pages`). `scope-lineage semantic status <run>` validates every document in-process against its packet and puts each table at one stage of `no_packet → packet → drafted → valid → reviewed → fixed → rendered`, with the flags `packet_stale`, `invalid`, `review_stale`, `review_unparsed` and `render_stale`; it prints the stage counts and the flagged tables, or writes a `table-semantics-status/1` report with `--json`. `--next {draft,review,fix,render} --batch-size N [--out]` writes the tables a step still needs, in batches (`table-semantics-next/1`); tables past the step are skipped, so re-running after an interruption resumes. A review now opens with front matter — `reviewed_doc_digest`, `high`, `medium`, `low` — and a review with high or medium findings counts as fixed once the document's digest has changed and it validates again. `scope-lineage semantic digest <doc.json>` prints the document digest (SHA-256 over canonical JSON, 16 hex digits, the same helper `packet_digest` now uses). The skill orchestrates each round as status → one sub-agent per `--next` batch (sub-agents spawn none) → status again; the review prompt requires the front matter; docs zh/en gain the stage, flag and step tables.
- **Acceptance scoring: `scope-lineage questions`.** Grading generated pages with a question set was all by hand; the deterministic parts are now commands. Two new formats with packaged schemas: `question-set/1` (`subject`, `status`, `scoring`, `questions[]` of `id`, `table` or `concept`, `type`, `text`, `answer_key`, `evidence`, `owner_check`; extra keys kept, so hand-written sets stay valid) and `question-grades/1` (per question `score` 0/1/2, `reason`, `gap`: `page_missing` / `page_wrong` / `page_contradiction` / `answerer` / `key_wrong` / `owner_only` / `none`), YAML or JSON. `questions validate <file>` checks either format, unique ids and non-blank reference answers (exit 1 on errors); `questions sheet <set> [--pages <dir>] --out` writes the answerer's sheet — ids, tables and question text only, a header that says to read only the pages; `questions grading-sheet <set> --answers <md> --out` puts each question's type, reference answer, evidence, owner check and the answer (taken from the answers file by its `## <id>` heading) side by side, with the scoring rules and the grades format to output; `questions score <grades> --set <set> [--previous <grades> ...] --out <dir>` writes `score.md` + `score.json` (`question-score/1`): total and percent, by type, by table, by gap, the lost points with reasons, the reference answers to fix, and earlier rounds as comparison columns; graded ids missing from the set are refused, ungraded questions are listed and left out of the total. `--ids` / `--only-table` select the same sample in every command, so a round can run on a few tables. The skill gains `references/answer-prompt.md` (read only the pages, cite page and section, owner-to-confirm only when the pages cannot decide, no over-hedging) and `references/grade-prompt.md` (2/1/0, owner-only, over-hedging and wrong-key rules, the seven gaps), and an 「验收」 section in `SKILL.md`: sheet → answerer sub-agent → grading sheet → grader sub-agent → score, on a small sample, with a holdout set on tables not used while tuning. Docs zh/en: `questions.md`.
- **Drafting a catalog from table semantics: `catalog digest`, `catalog merge` and `catalog-fragment/1`.**
  `catalog digest <docs> [--catalog <dir>] [--only TABLE ...] --out <dir>` condenses
  `table-semantics/1` documents into drafting material (`digest.md` + `digest.json`,
  `catalog-digest/1`): per table the row, grain, time semantics, scope, identifier / foreign
  identifier / state / time / measure / descriptive columns with their codes, the tables it
  is built from and read by, what to watch and the open questions; with `--catalog`, the
  tables with no representation and the columns with no binding. Deterministic. The new
  `catalog-fragment/1` format (schema `catalog-fragment.schema.json`) holds one group's
  attributes keyed by concept, code sets, identifiers, constraints, terms, representations
  with bindings and notes, every item in exactly the shape of the catalog file it lands in
  (a test keeps the definitions equal). `catalog merge <base> <fragment.json ...> --out
  <dir>` copies the base (refusing an `--out` that is the base without `--in-place`, is
  inside it or is not empty), merges the fragments in order with YAML 1.2 booleans,
  deduplicates by id (terms by term + target, representations by table), reports the same
  key with different content as a conflict and does not apply the later item, reports
  attributes of an unknown concept as an error, rewrites only the files that changed,
  validates the result in-process and prints a coverage report (per fragment table: its
  representation and its columns by binding target). Exit 1 on a fragment or base that
  fails its schemas (nothing written), conflicts, unknown concepts or validation errors; 2
  on unreadable input or a refused `--out`. The skill gains
  `references/catalog-fragment-prompt.md` (one sub-agent per group) and a 「表语义 → 目录」
  workflow in `SKILL.md`; docs zh/en describe both commands; `examples/catalog-fragments/`
  holds a fragment for the demo catalog.
- **Table semantics: independent review and revision.** Validation guarantees form, not meaning, so the agent skill gains two steps after writing: an independent review prompt (`references/table-semantics-review-prompt.md`, a fifteen-item checklist from branch-level grain and derived-code NULLs to page consistency, inference vs fact and sibling tables) and a revision prompt (`references/table-semantics-fix-prompt.md`, apply verified findings, re-read the whole page, validate again). The writing prompt gains a section on the errors review most often finds; `SKILL.md` orchestrates write → validate → review → fix → validate → render; docs zh/en describe the loop.
- **Fixed — a MERGE's JOINs are on the output path again.** A MERGE keeps its grain
  `unknown`, and the grain walk used to stop there with only ROOT visited, so no JOIN
  under the USING source -- however many CTEs or subqueries down -- was given a fan-out
  verdict: `output_shape.fan_out_risks` left them out, packet.md marked every one of them
  不在输出路径上, and `semantic validate` check 10 never asked the document to name an
  undeduplicated lookup that feeds output columns. The walk now runs for a MERGE too, from
  ROOT through its USING source to the driving table, and its JOINs are published with
  `path = grain` exactly as an INSERT's; only the grain it would report stays withheld, so
  `grain`, `candidate_keys` and `key_confidence` are unchanged.
- **`semantic validate` checks meaning, not only form: checks 10-13.** Checks 1-9 prove a
  document covers every column, cites every source and quotes the SQL faithfully; a page
  can pass all of them and still mislead. Four new checks hold what it says to the packet:
  10 `fan_out` fails when the right side of a join the semantic profile did not prove
  unique on its keys (`fan_out_risks`) is named -- by table or alias -- neither in
  `summary.row.note` nor in a `summary.watch` of kind `risk`, and warns when a LEFT join
  is called harmless to the row count; 11 `derived_codes` fails per literal a CASE / IF
  column returns that `code_values` omits, and warns when a success-like value (成功 /
  正常 / 通过 / 有效) gathers several source values without a watch; 12
  `documented_meaning` fails when a value the column's or a source column's comment
  explains (`0-申请 1-成功`, `正常、锁定、删除`) is left `unconfirmed` / 待确认, quoting the
  comment, and warns when a qualifier of the main input or a source column (增值税, 税,
  手续费, 罚息, 冲正, 测试; `QUALIFIER_TERMS`) that the target's comments drop is missing
  from `summary.what` or the affected columns; 13 `header_facts` warns when a lifecycle or
  data volume the SQL header states is not in `how_to_read` or a watch. Each failure's
  message is a rewrite instruction. The packet gains the facts they read: join rules
  carry `right`, `right_aliases`, `right_tables` and the profile's `fan_out` verdict
  (packet.md: a 行数放大 column), column producers carry `case_outputs`, tasks carry
  `header_facts` (packet.md: 头注释). A packet built before them makes checks 10, 11 and
  13 find nothing to check. The writing prompt is `table-semantics-prompt@3`.
- **Table semantics pages: `semantic render`, and concept pages linked to them.**
  `semantic render <dir> --out <dir> [--validation <report.json>] [--ontology
  <ontology.json>]` writes one page per `table-semantics/1` document,
  `<db.table>.md`, in the layout of the hand-made sample: a title line (domain, 「本表是
  <概念> 的 <表现类型>表」, how many items are confirmed), 一页纸 with the nine questions in
  order, 字段 grouped as 标识与关联 / 状态与码值 / 金额 / 时间 / 描述与技术列 (each branch of a
  口径 spelt out), 加工过程, 规则（原文） and 来源说明; items with a `watch` show ⚠,
  confirmed items ✓, unconfirmed code values `值（含义待确认）`. With a
  `table-semantics-validation/1` report the failed items are marked ✗n where they stand and
  listed, with the warnings, in a closing 校验 section. `index.md` lists every table by
  domain and by concept with its one-line `what`, pass rate and open question count. With
  `--ontology` the domain and concept come from the catalog (it wins over the document's own
  `concept`) and link to `../concepts/<slug>.md`; without it the database stands in for the
  domain. `catalog render` gains `--semantics <dir>`: each table a concept page lists (the
  overview's 数据在哪 / 记录在 and appendix A2) links to its table-semantics page; without the
  flag the pages are byte-for-byte unchanged. The skill gains
  `references/table-semantics-prompt.md` (the writing prompt with its rewrite section) and
  an orchestration section in `SKILL.md`: choose tables, packet, write, validate, rewrite
  the failures, render, confirm. Guide: `docs/*/table-semantics.md` (render section) and
  `docs/*/ontology-catalog.md` (`--semantics`).
- **`semantic validate` check 5 compares quotes and lineage filters in one space.** The
  lineage renders predicates through SQLGlot (`nvl` → `COALESCE`, `substr` → `SUBSTRING`,
  `x is not null` → `NOT x IS NULL`, a derived table's column as the expression behind it),
  while `rules[].sql` quotes the script as written, so a correct document failed both "filter
  is cited" and "quoted SQL found". A fragment is now also rendered by SQLGlot in the
  lineage's dialect, and the task SQL's `WHERE` / `HAVING` / `ON` predicates and their
  conjuncts are rendered as written and with subquery and CTE columns resolved; a match in
  the raw or the rendered form passes, and what SQLGlot cannot parse keeps the text match.
- **Table semantics: `semantic packet`, `semantic validate`, `semantic confirm`.** A new
  document, `table-semantics/1` (schema `scope_lineage/schemas/table-semantics.schema.json`),
  says what one target table means for a business reader: a one-page summary (what it is,
  what a row is, how it refreshes and how to read it, which records it keeps, upstream and
  downstream, good for / not for, what to watch, at most five open questions), every
  column in table order with meaning, derivation, source columns and code values, the
  processing steps and the rules with their SQL quoted, each item carrying its sources. A
  model writes it; Core does the deterministic halves. `semantic packet --lineage --tasks
  [--schema --schema-fallback --tables --only] --out` writes `<db.table>/packet.md` and
  `packet.json` per target table: its metadata, each producing task with its SQL, the
  input tables (with how their partitions are read), and the lineage facts the semantic
  profile derives (column sources and steps, filters / joins / dedups / unions, proven
  keys, upstream and downstream), plus a `packet_digest`; owner keys are dropped and every
  email masked, SQL included. `semantic validate <dir> --packets <dir> [--json]` checks a
  document against the schema and nine cross checks (coverage and order of the columns,
  source columns in the lineage, code values in a comment or the SQL, a proven grain
  backed by a proven key, every non-partition filter cited and every quoted SQL found,
  upstream and downstream known, sources present and at most five questions, the digest
  current, and time semantics: `incremental` over full single-partition snapshots fails,
  `snapshot` over a business-date filter warns), reporting a pass rate per table and a
  per-item failure list meant as a rewrite prompt; it exits 1 on a schema error only.
  `semantic confirm <dir> --confirmations <file> [--out]` applies a
  `semantic-confirmations/1` file (answers to questions, a column's meaning or code values,
  the row statement), marks each changed item `confirmed`, logs it, and lists what matched
  nothing. `describe`'s semantic profile becomes an input to the packet. A hand-written
  example document and confirmations for a demo table are in `examples/table-semantics/`;
  the demo corpus's customer task gains two inline code-value comments. Whether a filter
  reads partitions is decided per conjunct in the packet (`partition_basis`): the schema
  metadata's `isPartition` / `PARTITIONED BY` first -- the loaders now keep that flag as
  `SchemaMap.partition_columns` (`partition_columns_for_table`) without changing the
  published column details -- then a constant comparison on `dt` / `ds` / `pt` / `p_date`
  of a table marked partitioned, then the lineage's own flag. With `--only`, only the
  lineage documents naming a requested table are parsed and profiled, and a metadata
  directory is narrowed to the files naming the tables described
  (`load_schema(..., only_tables=...)`); a table's columns are merged in one pass instead
  of once per column. Guide:
  `docs/*/table-semantics.md`.
- **Concept pages open with a one-page overview in plain Chinese.** Every
  `concepts/<slug>.md` now starts with a status line (kind · domain · the page's drafted
  share) and 一页纸概览: 是什么, 怎么认出来 (each identifier by name, when it arises and its
  scope in words -- 全局唯一 / 每个客户×App 一个), 状态 (the values joined by → with the
  moving events on the arrows), 数据在哪 (the core and extension tables with their comment,
  deprecated ones with their replacement, and how many more tables carry the identifiers
  over how many domains), 拥有的, 关联的 (read from this concept's side), 参与的事件 (grouped
  by domain), 扮演的角色 and 要注意 (at most five hard or business rules, confirmed first); an
  event shows 参与者, 发生时间 and 记录在, a role 承担者 and 成立条件. Names only -- no ids, no
  English enum words, no table wider than two columns; confirmed items are marked ✓ and
  empty lines are left out. The seven detailed sections follow unchanged as 附录 A1–A7
  (their sub-headings one level down; A1's table gains a 编号 row with the concept id).
  `catalog query concept` leads its text with the same 是什么 / 怎么认出来 / 数据在哪 lines
  and adds the same fields to the JSON answer as `overview`. Guide:
  `docs/*/ontology-catalog.md`.
- **Catalog pages and query show what the document already knows** (R1). Concept pages
  gain section 3, 带本概念标识的表 (seven sections now): every table, of any concept,
  binding one of the concept's identifiers, with the table's concept, the column, the
  identifier and whether it is a self reference -- so a concept with no table of its own
  still shows where it is joined in; `catalog query carriers <concept>` answers the same and
  `related` lists it. A relation no JOIN backs (0 次, or not counted because an end has no
  table) now shows the tables holding both ends and the relation's own `evidence` instead of
  only 「0 次」; `related` returns them as `carried_together` and `evidence`. The 数据清单
  rows gain a 说明 column (the table card's comment, now filed by `catalog build --tables` as
  `evidence.representations[table].table_comment`, and the representation's `notes`) and
  say how to read the table: 按单个 dt 分区取数 for a snapshot, the validity window for a
  zipper (`usage` in `catalog query table`, which also prints the scope and the rules citing
  the table). A new page `scopes.md` files every `scope` line under a kind of filter by
  keywords (有效记录/记录状态, 删除/注销, 去重/最新, 分区/快照日期, 其他) beside the
  business rules and value domains that cite a table; `catalog query scope <keyword|kind>`
  answers from it. A code value may carry `unconfirmed: true`, or a meaning that is empty or
  starts 待确认; `ontology-json/3` gives every code value an `unconfirmed` boolean, pages and
  queries print it as 值（含义待确认：guess）, and `governance.md` lists the code sets holding
  one. The demo catalog gains an example of each. Guide: `docs/*/ontology-catalog.md`.
- **Fixed — a JOIN key is no longer attributed to a column its expression only reads**
  (E1). `ontology.join_key_pairs` took a key's physical columns from the contract's pierce,
  which lists every column the key's expression reads: a key computed as
  `IF(a.id = '' AND b.phone IS NOT NULL, b.id, a.id)` and joined to a customer table became
  three key pairs, one of them `customer.id = contact.phone`, and `catalog build --lineage`
  published it as a sample of the customer–contact relation. The key is now walked down
  from the scope the ON clause names: a projection or UNION branch carries its source, a
  computed step carries its one physical column (`TRIM`, `CAST`, `COALESCE(x, '')`), and a
  key computed from several columns is none of them — it stands under its ON-clause name
  on the table of the scope that reference names (before, the table of the JOIN's own
  side input, which differs when an ON clause names an earlier alias). The ontology's
  `table_relations` share the fix. Relation evidence also records a JOIN only when **both**
  key columns are bound, as `identifier` or `foreign_identifier`, to the same identifier of
  one of the relation's two concepts (before, one bound side was enough). The demo
  catalog's relation evidence is unchanged. Guide: `docs/*/ontology-catalog.md`.
- **Denormalised and self-referencing columns in the catalog** (S6). A new binding
  `to: foreign_attribute` with `ref` (another concept's attribute) and `via` (the column of
  the same table bound as `foreign_identifier` to that concept's identifier) binds a wide
  table's repeated attributes instead of leaving them `unmapped`; new errors
  `binding_foreign_attribute` and `binding_foreign_attribute_via`. A `foreign_identifier`
  may now name the table's own concept (another instance, e.g. the loan a renewal renews)
  when a relation has that concept at both ends; otherwise `self_reference_without_relation`
  (`binding_foreign_identifier` now means only "not an identifier"). `ontology-json/3`
  carries `via` and marks such columns `self_reference: true`; a self relation's JOIN
  evidence counts only JOINs on a self-referencing column. Concept pages list repeated
  columns under the owning attribute as 冗余（经 via 列）and a self relation's far end as
  本概念 with its columns, `governance.md` counts denormalised columns per table
  (informational, not a gap), and `catalog query table` prints
  `→ 冗余属性 <attr> of <concept>（经 <via>）`. The demo catalog and corpus gain one of
  each. Guide: `docs/*/ontology-catalog.md`.
- **The catalog meets its evidence, and gets pages and a query** (S5).
  `scope-lineage catalog build <dir> --out <dir> [--lineage <artifacts>] [--tables
  <tables.json>]` reads a lineage corpus and its table cards with the existing readers and
  files what they show in one top-level `evidence` block of `ontology.json`, keyed by the
  catalog's own names (tables match on their last two segments, so a catalog prefix does not
  matter): per representation the producing tasks, their schedule, one hop of table lineage,
  the grain the SQL proves and `conflicts` where it disagrees with the declared grain, and the
  declared/used column counts; per binding the physical sources and final expression (only
  where no derivation is hand-written) and `declared_only`; per relation the JOINs linking
  the two concepts' tables on an identifying column. No catalog object changes, and without
  either flag the document is byte-identical. `scope-lineage catalog render <ontology.json>
  --out <dir>` writes `index.md`, `identifiers.md`, `governance.md` and one six-section page
  per concept (定义与身份, 数据清单, 属性, 关系, 约束, 治理缺口) from the built document alone.
  `scope-lineage catalog query <ontology.json> concept|table|column|identifier|attribute|related
  <term> [--json]` answers one question in a few lines or as `{query, matches[]}` for an
  agent, exiting 1 when nothing matches. The skill learns to answer business questions from
  the catalog (query first, pages as the fallback). A synthetic eight-task corpus for the demo
  lives in `examples/catalog-demo-corpus/`. Guide: `docs/*/ontology-catalog.md`.
- **The ontology catalog: a concept-first source of truth** (S1). A new directory format,
  `catalog-yaml/1`, that a person maintains: domains, identifiers (with their uniqueness
  scope, the condition they arise under and their physical spellings), code sets, concepts
  (entities with states and transitions, events with participants, roles with a player and
  a context, each with its attributes), relations, constraints, terms, and a mapping layer
  of table representations and column bindings. Any file may be YAML (optional extra
  `scope-lineage[catalog]`, PyYAML) or JSON. `scope-lineage catalog validate <dir>
  [--json]` checks every file against its packaged schema, then every reference (one named
  rule each), then prints warnings (drafted share, missing definitions and verbs, empty code
  sets, unmapped columns, unrecognised files); it exits 1 on errors.
  `scope-lineage catalog build <dir> --out <dir>` refuses an invalid catalog and otherwise
  writes `ontology.json` as `ontology-json/3`: the catalog normalised (defaults filled,
  stable key and list order, independent of file layout) plus one `participation` relation
  per event participant, with its own packaged schema. The existing `ontology` command and
  `ontology-json/2` stay for one more release. Guide: `docs/*/ontology-catalog.md`; a full
  synthetic example: `examples/catalog-demo/`.
- **The six things a batched concept review could not say** (N8b). An agent reviewer worked
  three `--review-batches` worksheets end to end on a wide corpus and hit the same six walls
  every batch. Each one is a tool refusing a judgement the reviewer had already made, or
  hiding the fact that judgement rests on.
  - **`add_tables` on a table the concept merely referenced is an upgrade, not
    `already_a_member`.** `reference` says no more than "the corpus watched a JOIN travel on
    this key", so a reviewed role answers the question it left open: the membership moves in
    place to the reviewed role and basis at `role_tier: "confirmed"`, the stamp lands on the
    row, the `key_columns` stay, N9a's rule reverses so the table's columns start counting
    towards `attributes[]`, and the table's provisional concept dissolves. Reported as
    `concept_overrides_applied.roles_upgraded`, apart from `tables_added` — the concept
    already pointed at the table. A table holding any other role, or asked for as a
    `reference` again, is still refused.
  - **`merge_into` may carry `merge_role`**: a role string applied to every folded member, or
    a `{table: role}` map. It outranks the provisional re-roling rule and the membership the
    folded side carried, publishing `membership_basis: "override"` at `role_tier:
    "confirmed"`; a table both sides hold still keeps the stronger role. Without it nothing
    changes. Previously this half of an answer had nowhere to go, because `roles` addresses
    the concept the merge has just removed.
  - **A provisional concept answered standalone leaves the pile.** A `name` or a `kind` on it
    is M1's third way out ("it really is its own thing"), and now takes its `tier` off
    `provisional` — to `implied` when the kind is settled, `hypothesis` when it is not, never
    `confirmed`. The id does not move and its member stops calling itself unplaced, so the
    edges still resolve. `provisional_count`, the appendix list, the next `--review-batches`
    queue and N6's `concept_terms[]` all key on that tier and follow with no rule of their own.
  - **`leave: "<reason>"`**: "not now, because". A no-op on the concept — it stays in the
    provisional pile and `concepts` does not count it — that records the reason in
    `concept_overrides_applied.left[] = {id, reason}` and as `concepts[].review_note`, which
    the next worksheet prints in the concept's own row. Deleting an unanswerable entry used to
    take the reason with it.
  - **The worksheet prints two more facts**: the resulting `kind_tier` beside the kind's
    evidence (which is what the rules read to allow a self-answered kind), and 上轮留待, the
    `review_note` a previous round left.
  - **Name-token containment is a merge candidate** (`SCORE_NAME_ROOT = 2`): a concept whose
    `identity.stem` is a whole `_`-delimited token of one of the batch's table names scores,
    is reported as `name_root`, and gets its own 表名词根 column. A table nothing keyed and
    nothing joined used to produce an empty candidate section, which is the M1 case itself.
- **The value dictionary hangs its terms on concepts** (N6). `terms[]` merges comments by
  bare column NAME, which is all a dictionary alone can key on — and one name short of the
  question a reviewer actually asks. Three tables spelling `pay_status` are the same
  *attribute of one concept* only if something says those tables are three representations
  of one thing; `ontology.json` says it. So `glossary --ontology <ontology.json>` (new,
  optional) adds a concept layer over the same facts, reading nothing out of the ontology
  but `concepts[].attributes[].sources[]`.
  - `glossary.json` gains `concept_terms[]`: one entry per (concept, attribute), sorted by
    (concept id, attribute), carrying `{concept, name, attribute, columns[], comments[],
    conflict, values[]}` — the same comment merge `terms[]` does, taken over the
    attribute's own (table, column) pairs, plus **the dictionary's own value entries for
    those columns, referenced as they are**, so a confirmation applied later reads through
    here too. `terms[]` entries gain `concepts[]`, the `{concept, attribute}` back-link;
    a column name belonging to no concept stays in `terms[]` alone.
  - **A third overrides key, between the two that existed**: `values` now accepts
    `concept:<id>.<attribute>=<value>`, which answers every source column of that
    attribute that observed the value. Resolution order is **exact table key > concept key
    > family key**, and that order is the argument: a key naming a table is a statement
    about that table, a concept key rests on somebody's assertion that these columns are
    one thing, and `*.<column>` rests on a coincidence of spelling. Reported in
    `overrides_applied.concept_expansions[] = {key, applied_to}`; a key naming a concept
    or an attribute the ontology does not have lands in
    `overrides_applied.concept_unmatched[] = {key, reason}` (`unknown_concept` /
    `unknown_attribute`) and still in `unmatched`, which keeps its plain-string shape.
  - **The form asks one concept section instead of one row per table.** A value askable on
    2 or more representation tables of one concept attribute collapses into
    ``## `concept:<id>.<attribute>`（<name>·<attribute>，出现在 N 张表）`` under the concept
    key, placed before every family and per-table section, and the values it covers leave
    those sections — so each value is asked exactly once, under the strongest key that
    covers it. Two tables are enough where a family needs three, because the ontology has
    already ruled out the coincidence. A concept row's 注释线索 / 候选来源 are the union
    over the attribute's columns, with the same `（来自 <表>）` note, so a concept key can
    be closed on evidence.
  - `glossary.md` gains a 「按概念」 section between the summary and the column sections:
    one row per concept attribute with its concept, columns, merged term (`⚠` on a
    conflict) and its values as "confirmed / total". `confidence.metadata_coverage.glossary`
    gains `concept_attributes_total` / `concept_attributes_with_confirmed_values`, counted
    over the column names **this task** touches; absent, not zero, without a concept layer.
  - `skills/scope-lineage/scripts/confirmations.py` documents
    `值域:concept:<id>.<属性>=<值>` as a write-back target, and
    `references/glossary-review-prompt.md` says to answer at the concept-attribute level
    when the attribute is the same thing across representations.
  - **Without `--ontology` nothing changes**: no `concept_terms`, no `concepts` back-link,
    no concept report, no markdown section, no coverage keys — the artifacts are byte for
    byte what they were.
  - **The concept layer is built over the concepts somebody could place** (N6b, found on a
    wide corpus where the first cut published 9863 attributes over 448 concepts and most
    of them mirrored the column layer). A **provisional** concept — the one the ontology
    gives every table no key could place — stands for exactly one table, so its attributes
    are that table's columns under longer names and `terms[]` already said them; they are
    now left out of `concept_terms[]`, out of the `terms[].concepts[]` back-links, out of
    the form's concept sections and out of 「按概念」. A concept that *was* placed keeps
    **every** attribute, single-table ones included, and each one now publishes
    `representation_count`: `1` is an attribute whose concept key saves nothing yet, `2` or
    more is the question a concept key actually collapses. `glossary.json` also gains
    `concept_terms_summary: {concepts, attributes, attributes_spanning_multiple_tables}`,
    printed in the run summary and in the 「按概念」 header, so a reader can tell whether
    the layer is worth reading without counting its rows.
- **A task profile can name the business objects it is about: `describe --ontology`**
  (N5). The concept layer answers what one statement never can — 「这张表代表什么业务
  对象」 — and until now a task profile could only name tables. `describe` takes the
  corpus `ontology.json` as a third optional input (**`ontology-json/2` only**; an older
  document is refused with both `doc_format`s named, because `/1`'s `relations[]` meant
  the table-level evidence and reading it as `/2` would take that for the concept
  relations), and adds five keys, all matched on the normalized table name:
  - `task.concepts[]`: one entry per concept this statement reads or writes —
    `{concept, name, kind, role, membership_basis, table, direction}` — **deduplicated
    by concept**, a concept both read and written published once as the **write** (the
    read is still visible on its own input), each keeping the place its first mention
    earned. `task.output_concept` says which concept the target represents and as what,
    or `null`.
  - `inputs[].concept`: the input's **identity** concept — what it *is*, never a concept
    it merely points at, so a `reference` membership is never read as one. `null` when
    the ontology does not model the table.
  - `fields[].concept_attribute`: where the output column's physical source sits in the
    concept layer, plus `is_concept_key: true` where that column is the concept's
    identity key. A column with no physical source (`count(1)`, a constant) carries
    neither.
  - `output_shape.grain.concept_text`: the grain as 「一行 = 一个客户 × 日期」, published
    where the layer placed **at least half** the grain keys — one key of four is not
    another way of saying the grain, it is a quarter of one. Each business term is named
    **once** and the list is capped at 6 (a warehouse keying three tables by the same id
    otherwise produced 「… × 投放单元id × 投放单元id × 投放单元id」), and a concept counts
    as one term together with its own id column, so 「一个投放单元 × 投放单元id」 folds to
    the concept. Whenever the sentence does not name every grain key — unplaced, folded
    or capped — it ends in 「等 N 列」 with N the real key count; the full list stays in
    `grain.keys[]`. An attribute is named by its own comment, else by its folded stem,
    never by a word this view invented.
  - A **provisional** concept (M1) carries `provisional: true` wherever it appears: a
    table published as a concept because nothing else placed it is a question put to the
    review round, not an assertion about the business.
  - `semantic.md` gains 「- 涉及概念：…」 in section 1, uses `concept_text` on section 2's
    grain line, and gains a 「所属概念」 column in section 5's 完整字段清单 wherever at
    least one column was placed. The profile prompt and the profile template read the
    same keys: the 语义卡 opening names the concept the output represents, 「一行代表
    什么」 copies `concept_text` rather than rewriting it, 「数据从哪来」 names each
    input's concept, and the field dictionary's 「一句含义」 may lead with the attribute.
  - Without `--ontology` none of this appears: `semantic.json` and `semantic.md` are
    byte-identical to what they were before the concept layer existed. The flag is part
    of `describe`'s `--incremental` options digest, so adding or changing an ontology
    invalidates the index rather than reusing documents that never saw it.
- **The open list folds once more, at the level the answer is true** (N3). A concept with
  five representation tables carrying the same candidate key produced five 「这张表按这组列
  唯一吗」 questions, and a reviewer answered the same thing five times. Identity is a
  property of the concept, not of the copy.
  - `ontology.json` publishes `concept_open_items[]`: `open_items[]` folded by (concept,
    question shape) — candidate keys by the **key stems** their columns reduce to (the
    same `key_stem` K1 seeds a concept on, so `cust_no` and `cust_id` are one question),
    relations by (near concept, far concept, far stems), findings by the finding `kind`.
    Ids are `open:concept:<concept id>:key=<stems>` /
    `open:concept:<near>:rel=<far>:<stems>` / `open:concept:<concept id>:finding=<kind>`,
    derived from the content so they survive the next round. Each entry carries
    `question` (one sentence about the concept), `tables[]`, `items[]` (the table-level
    ids), `write_back[]` (one table-level key per representation the answer expands to),
    `concept_write_back` (the one string a reviewer copies), `impact` (the sum over the
    members, undeduplicated) and `tier` (the weakest member's). `open_items[]` and
    `open_item_groups[]` are untouched — the fold is a view, and every group gained a
    `concept_open_item` back-link to the question it belongs to.
  - `ontology.overrides.json` gains a `concepts` section: `{"<concept id>": {"keys":
    [{"columns": […], "scope_columns"?: […], …}], "relations": {"<far concept id>":
    {"cardinality": …, …}}}}`. A key answer expands to **every representation whose
    candidate key reduces to the same stems**, each confirmed in that table's own column
    names; a relation answer expands to every table-level edge folded into that concept
    relation, and the concept relation is then re-read off the confirmed evidence.
    Expansions are reported in `overrides_applied.concept_expansions[]`
    (`{key, applied_to}`, `key` being exactly `concept_write_back`) and counted in
    `overrides_applied.keys` / `relations` as before; an unknown concept id, stems no
    representation carries or a concept relation the corpus never read are reported in
    `overrides_applied.unmatched` as `unknown_concept: <id>` /
    `unmatched_stems: <stems>` / `unknown_concept_relation: <id>` rather than dropped.
  - A concept file's 待人工判定 section now asks the concept-level questions — the
    question, what it folded, the impact and tier, the representation tables it covers,
    the concept write-back key and the table-level keys it expands to — with the
    table-level ids kept as an evidence line. `ontology.md` carries
    `concept_open_item_count` in its front matter and beside the item and group counts in
    the overview sentence, and `ontology-review-prompt.md` now says to answer at the
    concept level whenever the question is about a concept's identity or a concept
    relation, and at the table level only when representations genuinely differ.
- **The review report reaches the summary line, and the exports carry what the review
  still owes** (N4). A reviewed round already knew two things it never said, and the two
  exports already had two facts they never published.
  - The `ontology` summary line's review part gains `warnings N` and `dissolved N` beside
    `conflict(s)`, printed at zero like every other count there: `warnings[]` is what the
    round **applied** and is still worth a second look (`merge_kept_two_primaries`), and
    `dissolved[]` is how many provisional concepts it took off the board — a number that
    only ever happens as a side effect of an `add_tables` or a `new_concepts` entry, so
    nobody would have gone looking for it in the JSON.
  - A run given `--review-batches` now ends its summary line with
    `review batches: <dir> (<n> batch(es))`. The queue is cut **before** anything is
    printed, so the count on the summary is the count on disk; the second line, which
    says how the batches were cut, is unchanged.
  - `--export linkml` writes two more schema-level annotations: `provisional_count`
    (always, zero included — a schema silent about it reads as a model with no open
    questions) and, when the corpus has any, `retired_stems` as a list of
    `"<stem>: <n> tables"`. `--export shacl` puts the same on the `sl:Ontology` node:
    `sl:provisionalCount`, and one `sl:retiredStem` block per stem carrying `sl:stem` and
    `sl:tableCount`.
  - Every concept class gains `impact` / `sl:impact` (`"<r> relation(s), <t> task(s)"`),
    read off the shared `concept_impact` helper the review worksheets (N1b) and the index
    (N2) already rank by — so a consumer sorting an export's concepts is handed the same
    first question a reviewer was.
  - A concept relation whose **either** end is provisional is marked `provisional: true` /
    `sl:provisional true` on its slot, the same flag the concept class already carried: an
    edge onto a table standing in for a concept says *some table takes part*, not that the
    business has that relation.
  - Both export goldens are re-recorded; the diff is additive only.
- **Concept-level impact analysis in the skill's query script** (N7). `impact` and
  `trace` answer at the table/column level — the level the artifacts record, not the
  level anyone asks at. `skills/scope-lineage/scripts/query.py` gains a fifth
  subcommand, `concept-impact <concept id | name> --ontology <ontology.json> --lineage
  <corpus> [--depth N] [--attribute NAME] [--json]`, that joins the ontology to the
  corpus: it resolves the concept by id, exact name or unique name prefix (an ambiguous
  prefix lists the candidates and exits 2 instead of guessing), prints its
  **representation tables** with their roles and its **concept relations** in and out
  with type, cardinality and tier, then reuses the same corpus downstream walk as
  `trace` to name the **downstream tasks** of every representation table — deduplicated
  per task, each naming the table it read and the hop it was found at (`--depth`,
  default 1). `--attribute NAME` narrows the walk to that attribute's `sources[]`
  columns and the relations to those whose table-level JOIN evidence uses one of them.
  `--json` emits the same answer as `{concept, tables[], relations[], downstream[],
  attribute?}`. A missing or pre-`ontology-json/2` ontology, an unknown concept and an
  unknown attribute are each one sentence on stderr and exit 2. Stdlib only, as before.
- **One markdown file per concept, and `ontology.md` becomes an index** (N2). M3 gave
  every concept a section inside `ontology.md` and kept the whole table layer behind
  them, capped at 40 sections. On a wide corpus that is the entire model in one file and
  the tail is hidden anyway — a document nobody scrolls answers nothing.
  - `ontology --out <dir>` now writes `<dir>/concepts/<file>.md`, one per **folded**
    concept (`doc_format: "concept-md/1"`): front matter (`id`, `name`, `kind`, `tier`,
    `name_tier`, `table_count`, `relation_count`), then 表现 (tables with role, basis,
    grain, each linked to its card), 属性 (**every** attribute with its comment and the
    columns it was folded from — no cap), 约束, 关系 (in and out, with the table-level
    JOINs each was read off printed beneath as evidence rows), 待人工判定, 命名与类别依据
    (`name_candidates[]` with their sources, `kind_evidence[]`'s votes) and 评审回写键
    (the exact `concepts.overrides.json` key). The filename is the concept id with
    `concept:` stripped, `:` written `-` and everything else escaped `~<hex>~`, so
    `concept:cust` is `cust.md`, `concept:table:ods_orders` is `table-ods_orders.md`,
    and no two ids can ever reach one file. A **provisional** concept gets no file: it
    is a question, and it stays one row of the index's 「临时概念」 table (M1).
  - `<dir>/appendix.md` (`ontology-appendix-md/1`) holds everything table-level — the
    table-level ER, the tables, the table relations, the constraints, the families, the
    retired key stems, the findings and the folded open list — unchanged, just moved.
  - `ontology.md` keeps 本体总览 (the counts, the legend, the concept ER, the concept
    table whose names now **link to each concept's file**, the relation table), the
    provisional summary, and a new 「附录索引」: one line per appendix section with its
    count and a link, the two folded lists also naming their top 3 groups. The `CONCEPT_SECTIONS_SHOWN` cap is gone and with it
    「另有 N 个概念未展开」: the index now grows by a row per folded concept and a row per
    relation and by nothing else, which is a bound rather than a cap.
  - **The provisional pile left the index too.** One row per table no key could place
    *was* the index on a wide corpus. `ontology.md` now keeps a paragraph (how many,
    the three ways out, where the whole list is, and a link to the `--review-batches`
    queue when the run cut one) plus the top `PROVISIONAL_SHOWN` (20) ranked by impact —
    the concept relations the concept carries, which is the same order `--review-batches`
    queues them in, now shared through `concept_relations.concept_impact` so the two
    cannot drift. The full one-row-per-concept table moved to `appendix.md` under
    `### 临时概念（每表一个，待归并）`, in that same order, and both tables gained an
    影响 column. The index's size bound is therefore
    `~200 + 2·folded concepts + relations + 20` for any corpus.
  - Section 7 of each table card links the concept file it names. The summary line
    reports `concept files N`, and `--incremental` records `concepts/*.md` and
    `appendix.md` in the cache index's `written[]` like the cards.
- **Concept review at scale: several overrides files, and `ontology --review-batches`**
  (N1). A wide corpus publishes far more provisional concepts than one review round can
  answer — the round is capped at eight human questions and, until now, one overrides
  file — so the round is split into one file per batch.
  - `ontology --concept-overrides` is **repeatable**. The files are folded in the order
    given and applied as one. Entries that do not collide accumulate; a target key two
    files both name (concept id + field, with `roles` / `add_tables` down to each table,
    `new_concepts` down to each created id, and `merge_into` under its own concept id)
    is won by the **later** file, and the pair is published in
    `concept_overrides_applied.conflicts[] = {key, field, earlier, later}` for a person
    to settle rather than resolved in silence. `concept_overrides_applied.sources[] =
    {file, applied}` says how many leaf entries each file won. A confirmation stamp
    (`confirmed_by` / `date` / `basis` / `note`) is not a target key and travels with
    the answer that won; an empty value (the skeleton's unfilled `merge_into`) claims no
    target key, so it neither conflicts nor overwrites an answer another file gave; the
    same file given twice is the same as once, byte for byte.
    `concept_overrides_applied` gains exactly those two keys (`conflicts`, `sources`),
    and nothing else about the document moves.
  - `ontology --review-batches <dir>` cuts the provisional concepts into batches under
    `<dir>/batches/`: one `batch-NN.md` worksheet (the batch's concepts, the folded
    concepts they most relate to as candidate merge targets ranked by relations and
    shared key stems, the table and key-column comments a decision rests on, and the
    batch's open item groups), one `batch-NN.overrides.json` skeleton (an empty
    `merge_into` per concept, which applies as a no-op until it is filled, plus the open
    item groups as `comments` lines) and one `index.md` giving the order to work them.
    `--review-batches-by family|domain|size` groups by table family (never split),
    by `naming_hints.domain`/`project`, or not at all; `--review-batch-size` (default 30)
    caps a batch. Everything is ranked by impact — the concept relations a concept
    carries — and is deterministic. It runs after the build, over the ontology the same
    run published, so it costs no second walk of the corpus.
  - The concept review prompt gains a 「分批工作」 section: one batch at a time, one
    overrides file per batch, never edit another batch's file, at most eight human
    questions **per batch**, and conflicts are a person's call.
- **The six gaps a batched review exposed** (N1b). A reviewer worked the batches and
  came back with six places where the worksheet, or the merge behind it, asked for a
  judgement it had already made impossible.
  - The worksheet's concept table gains 「已是成员」: every folded concept that already
    claims the table, with its role and membership basis, read off `tables[].concepts[]`.
    A `merge_into` onto one of them collides with that membership (what `add_tables`
    reports as `already_a_member`) and the **stronger** of the two roles survives — which
    the reviewer could not see before without leaving the batch.
  - **Folding a provisional concept no longer warns about two primaries.** A provisional
    concept is one table, primary of itself by M1's construction, so every single answer
    raised `merge_kept_two_primaries`. Its member is now **re-roled** as it joins:
    `snapshot` / `summary` / `intermediate` / `detail` by its own table suffix and
    producing grain when the survivor already has a primary, `primary` when it has none,
    published as `membership_basis: "override"` at `role_tier: "confirmed"`. A merge
    between two concepts that each grew their own primary copy still warns.
  - The concept table also gains 「类别依据」 (every `kind_evidence` vote compacted, e.g.
    `event: key_event_column×2 / entity: word_hint×1`) and 「疑似重复」
    (`possible_duplicate_of[]`).
  - The evidence block prints 「属性线索」 — the first 8 columns that carry a comment —
    for a table with neither a comment nor a candidate key, which is M1 at its barest and
    used to render as two empty cells.
  - **Two table names that differ only in case keep two concept ids.** `table_concept_id`
    appends a six-hex-character digest of the name as written when it is not already
    lowercase, so neither table loses the slot it is answered in; an all-lowercase table
    name keeps the id every earlier round wrote.
  - **Candidate merge targets are ranked by the name first**: a weighted score of 3 per
    shared CJK name word (over the concepts' `name_candidates[]`), 2 per shared
    non-generic key stem and 1 per relation, with `GENERIC_STEMS` counting for nothing and
    a target scoring 0 not listed at all. Each row prints the breakdown. Relations used to
    rank above both, which put "some task joined them" ahead of "they are called the same
    thing".
- **Fixed — a `reference` member no longer lends a concept its attributes** (K4d). A
  reference carries the concept's key and is not described by it, which the seed path
  already read that way and every reviewed path did not: `add_tables`, `new_concepts`
  and a `merge_into` folded the table's columns into `concepts[].attributes[]` anyway,
  so a concept listed the columns of tables that merely point at it and a stem's
  `sources[]` named them beside the members that really carry it. `attributes[]` is now
  *derived* from the members' current roles rather than accumulated edit by edit, so the
  one rule holds on every path — and a merge that lifts a table out of `reference` into
  a stronger role makes its columns count from that moment. The 概念 markdown says so in
  one line under 「属性」.

## 0.4.0
- **Breaking — the ontology is concept-first.** `ontology.json` is `ontology-json/2`: the
  ontology is `concepts[]` (实体 / 事件 / 汇总, every table has one) and `relations[]`
  between them; tables are representations (`tables[]`, the former `entities[]`, with
  `concepts[]` back-links) and table-to-table joins are evidence (`table_relations[]`,
  the former `relations[]`, each naming the concept relation it fed). `entities`,
  `concept_relations`, `concept_representation_links` and `unassigned_tables` are gone;
  `ontology --legacy-keys` writes the old keys as aliases for this one release.
  `ontology.md`, the table cards and the LinkML/SHACL exports follow the same shape. The
  lineage contracts 1.0 / 2.0 and every other artifact are unchanged. Migration: the
  READMEs' migration section and the ontology guide's 「从 ontology-json/1 迁移」 table.
- **Breaking — the ontology is concept-first (`ontology-json/2`)** (M2/M3). The owner's
  reading is now the document's own vocabulary: 实体/事件/汇总 are **concepts**,
  `relations[]` hold **between concepts**, a table is a **representation** of a concept,
  and a table-to-table JOIN is the **evidence** a concept relation was read off. The key
  mapping from `ontology-json/1`:

  | `ontology-json/1` | `ontology-json/2` | note |
  | --- | --- | --- |
  | `entities[]` | `tables[]` | same shape, plus a `concepts[]` back-link (`id` / `role` / `membership_basis`; a table carries one identity plus any references) |
  | `relations[]` | `table_relations[]` | same shape, plus `concept_relation` (the `crel:NNN` it folded into, or `null`) |
  | `concept_relations[]` | `relations[]` | same shape, plus `id` (`crel:NNN`) |
  | `concept_representation_links[]` | `representation_links[]` | same shape |
  | `unassigned_tables[]` | — | dropped; empty by construction since M1 |

  `constraints[]`, `findings[]`, `open_items[]` and `open_item_groups[]` each gain
  `concept`, the concept their subject table represents, so the document can be read
  concept-first without a join. Every other key is unchanged. **The one rename no alias
  can soften**: `relations[]` still exists and now means something else, so a consumer
  that keeps reading it gets the concept layer and must move to `table_relations[]` —
  that is why this is breaking. `ontology --legacy-keys` (deprecated, off by default,
  removed next release) additionally writes the four old spellings as aliases.
  `ontology.md` (`ontology-index-md/2`) and the table cards (`ontology-md/2`) follow:
  the index runs 「本体总览」 (counts by kind, the concept ER, the concept table, the
  relation table) → 「概念」, **one section per concept** (表现表 / 属性摘要 / 约束 /
  关系 / 待人工判定, capped at `CONCEPT_SECTIONS_SHOWN = 40` with the rest summarised,
  and the provisional concepts collapsed into one table at the end) → 「附录：表与证据」,
  which holds the former table-level ER (marked 「表级关系（证据）」), the table table,
  the table-relation table (one column more: which concept relation each edge folded
  into), the constraints (one column more: the concept), `families[]`, the retired key
  stems, the findings and the whole folded open list. A card's section 7 opens with the
  concept sentence, then 「概念中的其他表现」 (the sibling tables and their roles), then
  the table's own identity; section 8 shows 「概念关系」 with 「表级 JOIN（证据）」
  beneath; sections 9-11 are unchanged but name the concept. The LinkML and SHACL exports
  follow the same rename, and each table relation slot names the concept relation it is
  evidence for (`evidence_for` / `sl:evidenceFor`).
- **Every table gets a concept, so every edge can be lifted** (M1). A concept was seeded
  by a business key, and a table keyed only by a surrogate — or by nothing at all —
  reached none: it went to `unassigned_tables[]` with the reason, and every edge that
  started there was dropped as `from_table_unplaced`. That is an honest answer about the
  table and a hole in the concept layer, and it took out exactly the edges a warehouse
  writes most of. Such a table is now published as its **own** concept, marked
  `tier: "provisional"` / `origin: "provisional"`, with the id `concept:table:<table key>`
  and one member at `membership_basis: "provisional"`. Everything else about it is read
  by the rules that were already there: the name off its table comment with the same
  trim, suffix and junk rules (no comment → the short table name with its storage
  suffixes off, at `name_tier: "stem_only"`), the kind off its signals with a tie landing
  on `entity` at `hypothesis`, the role off the role cascade. A generic stem does not
  block it — a provisional concept is the table, not a key family — so `retired_stems[]`
  is unchanged. With every table placed, `from_table_unplaced` and `to_table_unplaced` are
  0 for a corpus-built document (the keys stay in `by_reason`, and a review that puts one
  table on two concepts can still reach them); `reference_only_edge` is untouched. The
  provisional concept is deliberately the **last** thing either end of an edge reaches
  for, after the far table's real identity and after the join columns' stem, so no fold
  that already worked changed. New beside the old keys: `provisional_count` beside
  `concepts[]`, `provisional_relations` beside the concept relations, and
  `concept_overrides_applied.dissolved[]`. `unassigned_tables[]` became empty by
  construction here and is dropped by M2 in the same release.
  A review answers a provisional concept three ways: `merge_into` a real concept (the
  expected first action — the folded member is republished as an `override` membership at
  `confirmed`, because a person placed it), `new_concepts` gathering several of them into
  one thing, or a rename and a confirmation when it really is its own thing. `add_tables`
  naming a provisional table does the same as a merge; both dissolve the provisional
  concept and report it in `dissolved[]`. A reviewed `reference` add is the exception and
  leaves it standing, for the reason `reference` is the exception everywhere: it never
  says what a table is. `ontology.md` keeps the provisional concepts out of the concept
  diagram (「另有 N 个临时概念未画」) and lists them in a second concept table, 「临时概念
  （每表一个，待归并）」, with the write-back key; the concept-relation table marks a row
  touching one with `（临时）`; a card's section 7 reads 「本表暂自成概念「…」（provisional），
  待评审归并」. Both exports annotate them (`provisional: true` / `sl:provisional true`) so
  a consumer can filter. The concept review prompt's **first** step is now 「临时概念归并」,
  and the 8-question cap applies to whatever survives it.
- **A fold read twice, and a validity window that is not an event** (K2d). Two members
  whose comments differ only in their tail fold to a longest common prefix, and a longest
  common prefix stops wherever two strings happen to diverge: 「UBS流量日志表-客户端日志」
  and 「UBS流量日志表-服务端日志」 agreed on 「UBS流量日志表-」, dash and storage suffix and
  all, and that was published as the name. The fold now goes back through the same trim
  and the same suffix rules a single comment does (`UBS流量日志`), and a fold left holding
  fewer than two Chinese characters -- two comments agreeing on a latin prefix and nothing
  else -- is discarded, so each comment becomes its own candidate again.
  Two kind fixes travel together, from a concept keyed by 机构 whose members are daily
  disbursement reports and which came out `event/hypothesis`. A **validity window** is no
  longer an event time: a column whose segments say start / end / begin / eff / effective
  / valid / expire / expiry alongside dt / date / time says when a row *is true*, which is
  how a warehouse keeps a slowly-changing dimension, so `end_dt`, `eff_date`, `valid_from`
  and `…_start_dt` cast no `key_event_column` vote and no longer make their member a
  `detail`. And a **summary word** — 汇总 / 日报 / 统计 / `report` / `agg` — now decides the
  member's `role`, not the concept's kind: 「机构放款日报」 says what that *table* is, never
  what it is a report of. A concept is a `summary` only when every keyed member is in the
  `summary` role **and** its own key carries a period column (`dt`, `date`, `month`, never
  a validity window), which is what a summary's grain actually means; otherwise it is an
  `entity` unless structural event evidence remains. The 机构 case now publishes `entity`
  with all three members in role `summary`.
- **Three residuals the wide corpus kept after K2b** (K2c). A storage suffix hiding behind
  a latin tail: a `-` now marks a segment as surely as a `_` does, for the declared words
  `df` / `di` / `hf` / `hi` / `id` / `no` / `code` / `cd`, so 「…日志表-DF」 reaches its 表
  the way 「…日志表_df」 always did, while a tail nobody declared (「客户信息表-v2」) stays
  put; the punctuation comes off either end before *and* after every suffix, whatever
  latin prefix the comment carries. A dimension whose only word about itself is latin:
  `word_hint` now reads latin as **whole words**, case-insensitively, over table names and
  comments alike, so `catalogue` is no longer a `log` — and the latin lists were widened
  (agent, org, organization, dept, department, staff, user, customer, product, channel,
  dim, dimension, info, master for `entity`; log, event, hist, history, record, txn,
  transaction, send, sent, recv, click, expo, exposure, resp, response for `event`),
  because a corpus whose comments are all latin matched no dimension word at all and so
  never satisfied `all_members_full_snapshot`, leaving a change-log rebuild to carry the
  kind. And a stem published as if it were a name: when the first candidate's source is
  `key_stem`, every junk candidate is read again with its period head, filter words and
  measure tail off, and the shortest result still holding two Chinese characters goes to
  the head of the candidates — 「2月时段合同欠款」 was about 合同 all along, and the comment
  it came out of keeps its place with its `junk_reason`. When nothing can be recovered the
  stem stands, but `name_tier` is the new **`stem_only`** rather than `hypothesis`: "we
  guess it is called 客户" and "nothing ever named this" are different answers, and the
  review prompt's question rules now read that tier to pick the concepts to ask about.
- **The names and the kinds a wide corpus argued with** (K2b). Run over a much wider
  corpus, K2's ranking led with four things that are not names. A key comment that only
  *marks* the column: the trailing-marker set now also takes off 名称 / 名 / 键 and a bare
  latin `ID` (any case, no `_` needed), so 客户ID is 客户 and 机构名称 is 机构, and the
  catalog's own punctuation (`_`, `-`, `—`, `:`, `：`, `/`, commas) comes off either end
  afterwards — which is also what had left a table comment as 「…日志表-」, with the dash
  hiding 表 from every suffix rule. A comment whose "this is a key" word sits in the
  middle: the Chinese stoplist matches as a **substring** now, in two strengths — 主键 /
  唯一 / 去重键 are read on the comment as written and nothing survives them (逻辑主键,
  原始表主键, 唯一去重键 say *which kind of key* this is), while 标识 / 编号 / 编码 / 代码 /
  序号 / 流水号 are read on the name that is left, so 交易流水号 stays 交易流水 and 客户标识
  stays 客户 while 业务标识码 yields nothing. A table comment that names a *facet* rather
  than the concept: a candidate that opens with a period (`2月时段合同`), ends in a measure
  (`合同欠款`, `合同分数据`) or carries a filter (`已到期合同欠款`, `未到期合同首期欠款`) now
  publishes a `junk_reason` and ranks below every clean candidate, so three tables sharing
  one filtered comment no longer outvote the single key column comment on `count`. It is
  still published, because it is genuinely evidence about those members. And one kind: a
  new `all_members_full_snapshot` signal votes `entity` when every non-`reference` member
  is a full snapshot, no key holds a time or event column, nothing says "event" and at
  least one member calls itself 信息 / 维 / `dim`; under that shape
  `driving_rows_over_log_source` no longer votes, because a 机构-shaped snapshot rebuilt
  one row per row of a change log says how it is built, not what it holds. A table that
  says nothing about itself has claimed nothing, so the log evidence still stands for it.
- **The concept layer, rendered and reviewable** (K4). K1--K3 published the concept layer
  into `ontology.json` and nowhere else, which made it a layer only a program could read.
  `ontology.md` now **opens** on 「概念层」, above the table-level ER: a Mermaid `flowchart
  LR` with one box per concept labelled `<name>（<kind>）` and filled per kind (`classDef
  entity` / `event` / `summary` — the ER diagram has no `classDef`, and the kind is half of
  what there is to see here), edges from `concept_relations[]` labelled 「type:
  cardinality」 with `?` on an assumed cardinality and a `participation`'s roles in
  brackets, and `concept_representation_links[]` deliberately not drawn because a snapshot
  joined onto its own primary is a seam in K1's fold rather than a relation the business
  has. Past 40 concepts (`CONCEPT_MERMAID_LIMIT`) it keeps the 40 with the most relations
  and says how many it left out. Under it, a concept table (name, kind with its tier, how
  many tables represent it counted per role rather than listed, the first three name
  candidates, whatever `possible_duplicate_of` points at), a concept-relation table (type,
  both ends, roles, cardinality with its tier, evidence count) and one line for the tables
  no key could place, with the three most common reasons and a pointer at
  `unassigned_tables[]`. Each table card's section 7 gains an opening line saying which
  copy of which concept the table is and what put it there — 「本表是「客户」
  (`concept:cust`，实体) 的主表视图（`key:proven`）。」 — or 「未归入任何概念
  (`no_candidate_key`)。」, because "we could not tell" is an answer.
- **`ontology --concept-overrides`** (K4b), a second review round over the same corpus. The
  first asks about *tables* (is this one unique on these columns, how many rows does this
  edge imply); this one asks about *concepts* (what kind of thing is this, what is it
  called, are these two the same one), and the two answers live in two files that never
  overwrite each other. A reviewed `concepts.overrides.json` (`doc_format:
  "concept-overrides/1"`) carries `concepts: {"concept:<stem>": {name, kind, merge_into,
  roles, confirmed_by, date, basis, note}}` and `splits: [{from, into: [{name, tables}]}]`.
  A confirmed name, kind or member role is published at tier `confirmed` (`name_tier` /
  `kind_tier` / that member's `role_tier`) with who said so, when and why in the concept's
  `confirmation` (`basis` published as `confirmed_basis`, because `membership_basis` beside
  it is a machine token). `merge_into` folds one concept's tables, attributes and key stem
  into another and keeps the folded id in `merged_from[]`; `splits[]` publishes
  `concept:<stem>-<n>` per named group, leaving unclaimed tables on the original. The pass
  runs **before** K3 folds the concept relations, so a merge carries that concept's edges
  with it rather than leaving them on an id nothing publishes any more. Anything naming
  something the corpus does not contain is reported in the new
  **`concept_overrides_applied`** — `{concepts, tables_added, merges, splits, unmatched[],
  ignored_fields[]}`, with `unknown_concept` / `unknown_concept: <id>` / `unknown_table:
  <t>` / `unknown_kind: <k>` / `unknown_role: <r>` / `already_a_member: <t>` /
  `merge_into_self` — mirroring `overrides_applied`, because a typo in a reviewed file is
  exactly what its author cannot see.
- **`skills/scope-lineage/references/concept-review-prompt.md`**: the review round itself,
  in a fixed order — kind first (with the votes in `kind_evidence[]`), then the name (a
  candidate whose only source is `key_stem` is an English abbreviation nobody asked for),
  then merges (`possible_duplicate_of` and two other evidence-backed signals), splits, and
  role corrections. The same evidence discipline as the ontology round: four kinds of
  evidence may close an item, every self-answer carries a `basis` and an `agent:<name>`,
  at most 8 questions go to a person and evidence-backed confirmations are unlimited, and a
  split may never be self-answered. Output is `concepts.overrides.json` plus
  `open-questions.md`. Linked from `SKILL.md` and from `ontology-review-prompt.md`.
- **Five gaps a real concept-review round exposed** (K4b). Running the round over one
  corpus found five things it could not say, each closed here.
  **(1) `add_tables`.** `roles` could move a member the corpus had already found, but a
  reviewer who recognised a table the corpus read as nothing had no way to put it on its
  concept. A concept entry now takes `add_tables: {"<table>": "<role>"}`: the table has to
  be one of `entities[]` (otherwise `unknown_table: <t>`) and the role one of K1's six
  (otherwise `unknown_role: <r>`), the membership is published as `membership_basis:
  "override"` with `role_tier: "confirmed"`, its columns join the concept's `attributes[]`,
  it leaves `unassigned_tables[]`, and it counts in `concept_overrides_applied.tables_added`.
  It lands before K3 folds the relations, so the JOINs that start at that table fold onto
  the concept the reviewer named. One table may be added to several concepts, but identity
  stays single: a table its own key already placed keeps that concept, and the added
  membership only lends it the key — a table nothing identified takes the one a reviewer
  named, which is the whole point.
  **(2) Log ids never seed a concept.** Three unrelated tables sharing only a `rowkey`
  grew one "concept" out of their row ids. The generic stems now carry the log and tracing
  identifiers (`rowkey` / `rowid` / `logid` / `log` / `traceid` / `trace` / `reqid` /
  `requestid` / `request` / `req` / `msgid` / `md5` / `hash` / `guid` / `snowflake` /
  `random` / `rand`), and a key column whose *comment* says 日志id / 日志编号 / 日志主键 /
  md5 / hash / 哈希 / 随机 / 雪花 / snowflake is set aside exactly as an event column is —
  it stays in the member's `key_columns`, because it may well be what identifies one row
  *inside* a concept some other key seeded. `uuid` / `guid` as a comment deliberately do
  not count: they are already `NAME_STOPLIST` words saying the comment named nothing, and
  a `cust_no` whose values are uuids is still 客户's key.
  **(3) The name's tier is visible.** The 概念 table printed 「合同」 for an author's guess
  and for a name a review round had answered alike; it now prints 「授信合同
  (`confirmed`)」 / 「合同 (`hypothesis`)」, as the kind cell already did. A confirmed name
  also leads `name_candidates[]` with `source: override` — a candidate the corpus proposed
  under the same text keeps its `name_evidence` and only changes hands — so the published
  name never contradicts every candidate under it.
  **(4) The `to` end prefers what the table is.** It read the join columns' stem even when
  the corpus had already placed that table on a concept of its own, so 申请 joined onto 合同
  on `cust_no` published an edge to 客户 — a concept neither end is. The `to` table's own
  identity now answers first; the stem answers for a table nothing identified, and its
  mirror of rule 1 (columns naming the very concept the `from` table *is*) now falls back
  to the one membership a JOIN lent that table. Columns that name nothing still leave the
  edge unmapped rather than folding it onto a `reference` membership.
  **(5) The prompt's own rule collision.** §1 called a word-hint-only kind worth asking a
  person while 不问的事 forbade asking about an `implied` kind. A kind whose only evidence
  is word hints is now *confirmable* when the hints agree and the tier is `implied` (a
  fifth self-answer row, `basis` 「仅词汇线索一致」), and a question only when the hints
  disagree or the tier is `hypothesis`; the self-check gained a row for it, and
  `add_tables` is documented beside `roles` and in the write-back checks.
- **Five more gaps a second concept-review round exposed** (K4c).
  **(1) `new_concepts`.** `add_tables` needs a concept to add to; a thing whose every
  table is keyed by a surrogate has none, so a reviewer who recognised it had nothing to
  write. `concept-overrides/1` now takes a top-level `new_concepts: [{id, name, kind,
  tables: {"<table>": "<role>"}, key_columns?, confirmed_by, date, basis, note}]`. The id
  must be unused and slug-shaped `^concept:[a-z0-9_-]+$` (otherwise `already_a_concept:
  <id>` / `invalid_concept_id: <id>`), each table must be one of `entities[]`, and a table
  another concept already holds **by identity** may only take the `reference` role
  (otherwise `already_a_member: <t>`). The concept is published `confirmed` throughout
  with `origin: "override"`, `identity.stem` from the id, `identity.columns_seen` from
  `key_columns` or the key columns its tables share, attributes from its members, and
  those members leave `unassigned_tables[]`. It lands before the merges, the splits and
  the relation fold, and is reported in `concept_overrides_applied.created[]`.
  **(2) A retired stem stays addressable.** When a generic-key judgement changes, a stem
  that seeded a concept last run seeds nothing this run and every answer written about
  `concept:<stem>` becomes an `unknown_concept` — a decision a person made, dropped by a
  rule change. `ontology.json` now publishes **`retired_stems[]`**: the stems the closed
  generic list, the log-id rules or the comment rule refused although the corpus really
  keys tables by them, each with those tables, the roles they carry and their key columns.
  A `concepts` entry addressed to `concept:<retired stem>` is applied as an implicit
  `new_concepts` entry over exactly those tables and reported under `created[]` with
  `revived: true`. `ontology.md` says so in 「概念层」 when a corpus has any.
  **(3) A reference member contributes no self-join.** An edge that never travelled on the
  concept's key folded into a relation the business does not have: a table joined to
  itself on a hierarchy column, or a table that merely *carries* a concept's key joined to
  one of that concept's copies on a third column. Both are now left out of
  `concept_relations[]` and counted under the new
  `concept_relations_unmapped.by_reason.reference_only_edge`. A genuine self-join on the
  key — 上级客户 → 客户 on `cust_no` — names the stem and stays a `self_reference`.
  **(4) The prompt can read a role off a table comment.** A table comment naming the
  concept *and* the grain (「客户日快照」 a snapshot of 客户, 「客户还款明细」 a detail) is
  exactly what a `role` or an `add_tables` membership is read off, and the self-answer
  table had no row for it. It gains one (evidence 6, `basis` 「表注释命名了概念与粒度」),
  confirming a role or a membership and nothing else; self-check 7 counts six kinds of
  evidence, and the prompt documents `new_concepts` and the revival of a retired stem.
  **(5) Unmapped reasons read against a fixed denominator.**
  `concept_relations_unmapped` gains `edges_total` (every table-level relation the fold
  read) and `mapped`, because `by_reason` shifts as tables get placed — an edge counted
  `from_table_unplaced` becomes a folded one the moment a reviewer places its table — and
  two runs of one corpus were not comparable without the denominator. The `ontology`
  summary line prints `created N` and `tables_added M` beside the concept counts.
- **Six gaps a third concept-review round exposed** (K4d).
  **(1) A reference add lends no identity.** `add_tables` published every reviewed
  membership as `override`, so a table a reviewer added with the role `reference` — the
  one role that *means* "this table merely carries the key" — started answering what that
  table is. A reviewed `reference` add now publishes `membership_basis: "reference"`, with
  the reviewer's stamp (`confirmed_by` / `date` / `confirmed_basis` / `note`) kept on the
  member row because the basis can no longer say a person put it there; every other role
  still publishes `override`. `new_concepts[]` members read the same rule. A table whose
  identity is in 客户 and which a reviewer adds as a reference to 渠道 still folds its
  edges from 客户.
  **(2) The `to` end prefers the identity membership.** Asked about a table several
  concepts hold, the far end now takes the identity one when there is exactly one, however
  many `reference` memberships sit beside it. Only several identity memberships — or none
  at all with several references — leave the tie to the stem rule, because that is the
  case where there really was nothing to choose between.
  **(3) A merge keeps the stronger role, and says when it kept two primaries.** Folding
  one concept into another deduped a shared table into the survivor's row, silently
  dropping what the folded side had read off it; the row now survives in the **stronger**
  of the two roles (`primary` > `snapshot` > `detail` > `summary` > `intermediate` >
  `reference`). When each side has its own, different, `primary` copy, both rows stay —
  which one is *the* copy is the business's answer — and the new
  `concept_overrides_applied.warnings[]` publishes `{key, warning:
  "merge_kept_two_primaries: <t1>, <t2>"}`. The review prompt now says which way to merge:
  the side with fewer primaries goes into the other.
  **(4) A created concept's `key_columns` reach the stem index.** `concept:slot` spells
  `slot` in its id while the warehouse writes `ad_slot_code`, so an edge written on the
  very column the reviewer named could not find the concept it was named for. The stems a
  created (or revived) concept's `key_columns` reduce to now join `identity.merged_stems[]`
  — the index K3 already reads — unless they are generic or already the id's own stem.
  **(5) A revived stem stops being a retired one.** A stem a `concepts` entry revived
  stayed in `retired_stems[]` for the rest of the run, so one document both published the
  concept and went on saying the stem had been refused. It now leaves the list in the same
  run, the 概念层 line stops naming it, and it is reported once, in `created[]`, with
  `revived: true`.
  **(6) A participation role is never a raw column name.** `roles[]` fell back to the
  column identifier when no comment named the role, publishing `collection_unit_id` as a
  word the business uses. The fallback now reads the column *name* as words: the key
  markers come off the segments the corpus itself marked with `_` — the rule `key_stem`
  uses, and only those — and whatever survives is split into words at its camelCase
  humps, so `collection_unit_id` is 「collection unit」, `trace_node_code` is 「trace
  node」, and `openId` is 「open id」 rather than 「open」, because a hump is not a segment
  anybody declared and `openId` is one word the warehouse wrote. A CJK name is used as it
  stands. The comment route now falls through to it on the widest reading of "says
  nothing": an empty comment, a bare key marker (「ID」), and a comment that is the column
  identifier over again — a catalog that fills every comment with the column name made
  the first route hand back exactly the string the fallback exists to rewrite.
- **The concept layer reaches the LinkML and SHACL exports** (K5). `--export` published
  the table layer only, so a downstream graph that loaded it got the warehouse back and
  not the business. It now also carries the fold: three abstract base classes
  `Entity` / `Event` / `Summary` (annotated `continuant` / `occurrent` / `aggregate`, and
  written only when the corpus actually folded a concept), one class per concept under
  its kind's base -- `title` the business name, the description listing the name
  candidates and the kind tier, annotations for `kind_tier`, `name_tier`, the member
  tables with their roles and `possible_duplicate_of` -- concept attributes as slots
  carrying the columns they were lifted from, and concept relations as slots on the
  `from` class whose `range` is the `to` class, with `relation_type`, `roles`, tier and
  evidence count. A table class now says which concept it represents and in which role,
  a representation link lands on both of its table classes, and `unassigned_tables[]`
  becomes a schema-level annotation so a table no concept claimed is a published fact
  rather than a silence. SHACL mirrors all of it: `sl:Entity` / `sl:Event` / `sl:Summary`
  under `rdfs:subClassOf sl:Concept`, an `sh:NodeShape` per concept, property shapes for
  attributes and relations (`sh:class` the target concept, `sh:maxCount 1` for a
  many-to-one claim), `sl:represents` on the table shapes, and `sl:tier` on every
  concept-derived triple group -- an export with no tier reads as a validated fact, and
  the fold is not one.
- **Vocabulary: `entities[]` are table entities, `concepts[]` are business concepts.**
  `entities[]` has meant "one table" since the first version of this document, which
  reads as "business entity" to everybody who opens it for the first time. The guides
  and both READMEs now say which is which, and **0.4.0 will rename `entities` to
  `tables`** (`concepts[]` is unchanged). Consumers should read both keys from now on --
  `tables` first, falling back to `entities`.
- **Concept-level relations** (K3). `relations[]` say which two *tables* a task joined;
  a business asks whether 「消息发送」 involves 「客户」, in which role, and whether
  「客户日汇总」 aggregates the event or the entity. `ontology.json` gains
  **`concept_relations[]`**: each table-level edge is folded onto two concepts and
  grouped by `(from concept, to concept)`. **The two ends answer two different
  questions.** The `from` end answers *what this table is* -- the concept its own
  candidate key or declared hint placed it on, never the columns this edge joined on and
  never a `reference` membership a JOIN lent it, because an event table joins 客户
  precisely *on* `cust_no` and is a `reference` member of 客户 for that reason, so reading
  its columns there answers 客户 → 客户 for nearly every edge. The `to` end answers *what
  it points at* -- the concept named by the stem its columns reduce to (the same
  `key_stem` K1 seeds with, folded across the corpus's O5 synonyms), falling back to that
  table's own identity, with one mirror of the same idea: columns naming the very concept
  the `from` table already *is* say nothing new, so a `to` table the corpus placed on
  something else wins over them and 客户 joined onto 消息发送 on `cust_no` publishes as a
  participation written the other way round rather than 客户 → 客户 (a self-join, or a
  snapshot of the same concept, has nothing else to reach for and keeps the stem's
  answer). An end that answers neither leaves the edge out, counted in
  **`concept_relations_unmapped`** as `{total, by_reason}` over `from_table_unplaced` /
  `to_table_unplaced` (the `from` end is asked first, so an edge failing both is counted
  once), because a wrong fold is worse than a missing one. The `type` is read off the two
  endpoints' kinds and never off a word: `association` (entity/entity), `participation`
  (event/entity, publishing the `roles[]` the entity has in the event -- taken from the
  `from` side's column comment stripped as a key comment is, 发送方编号 → 发送方, or from
  the column's own name), `aggregation` (a summary meeting either), `derivation`
  (event/event, summary/summary), and `self_reference` when one concept is at both ends of
  a relation the business really has (上级客户 → 客户). When both ends land on one concept
  because the two *tables* are two representations of it -- a snapshot joined onto its own
  primary -- that is a seam in K1's fold rather than a relation, and it is published apart
  in **`concept_representation_links[]`** (the concept, the two tables, the edge ids).
  `cardinality` is the strongest member claim -- tier first (`proven` outranks `confirmed`
  here: what the corpus proved outranks what a reviewer confirmed for a single pair of
  tables, because the fold is about the corpus), then a definite claim over `unknown` --
  with `basis[]` naming the edges that carried it, `evidence[]` listing every member edge
  and `task_count` counting the tasks that wrote them. A concept carrying
  `possible_duplicate_of` is **not** merged: its relations stay on its own id, because
  whether two stems are one thing is still the review round's question. The order is
  fixed: type, then the two concept ids. Additive: `entities[]`, `relations[]`,
  `concepts[]`, the markdown and the LinkML / SHACL exports are unchanged.
- **A concept layer above the table-level ontology** (K1/K2). `entities[]` answer "what is
  this *table*"; a business asks about 「客户」, which the warehouse spells as four tables,
  and about 「消息发送」, which is not a thing but something that happened. `ontology.json`
  gains **`concepts[]`**: the tables whose proven candidate keys reduce to one non-generic
  *key stem* (`cust_no` / `cust_id` → `cust`, folded across the corpus's own O5 synonyms)
  are collected into one concept, each member carrying its `role` (`primary` / `snapshot` /
  `detail` / `summary` / `intermediate` / `reference`) and its `membership_basis`, and the
  concept carrying a `kind` -- `entity`, `event` or `summary`, siblings rather than a
  hierarchy. Three things place a table: a candidate key at **any** tier (a warehouse
  rarely proves its own keys, and reading only the proven ones leaves nearly every table
  unplaced), a `declared_hints[]` primary-key comment, and O1's JOINs -- an entity whose
  relation points at a concept's key joins it as a `reference`, because an event table is
  never unique by 客户, it merely carries the customer number, and that is how it takes
  part. A `reference` membership is the weakest one: it casts no kind vote and lends no
  attribute, and a concept seeded only by assumed keys, hints or JOINs stays a
  `hypothesis`. Every kind publishes
  `kind_evidence[]`, one vote per signal: signals that agree earn `implied`, signals that
  disagree earn `hypothesis` and the reviewer sees which two disagreed. K2 adds a ranked
  `name_candidates[]` (key column comment → table comment → the stem itself, each with the
  table and column that supplied it) and a `name` that is always a `hypothesis`, because a
  comment is metadata and metadata goes stale. Naming reads the comments that describe the
  *concept*: annotation blocks the catalog stamped in (`【updt:n】`, `[PII]`) and trailing
  asides come out of every comment first, a stoplist drops what only says "this is a key"
  (the Chinese words by prefix, so 唯一键 / 唯一主键 / 主键id all go; the latin ones whole),
  at most one trailing key marker comes off and only when a name is left (合同号 → 合同,
  交易流水号 → 交易流水, while 编号 yields nothing and 贷款账号 keeps its 账号), pipeline
  words (中间过程, 临时, `backup`, `tmp`) come out before the storage suffix, table comments
  are taken from the most representative members first (`primary` / `snapshot`, then
  `detail` / `summary`, then `intermediate` / `reference`), and a candidate that still
  reads as a table name sinks below the stem instead of being dropped. Two concepts whose
  first candidate is the same word are **not** merged -- each publishes
  **`possible_duplicate_of[]`** pointing at the other, because whether that is one thing
  spelled twice is not a question this layer can answer. Tables nothing could place are
  published in
  **`unassigned_tables[]`** with the reason (`no_candidate_key` /
  `generic_key_only` / `key_spans_several_stems`) -- "we could not tell" is an answer. The
  new normalisation is public as `scope_lineage.render.concepts.key_stem`. Additive:
  `entities[]`, the markdown and the LinkML / SHACL exports are unchanged.

## 0.3.2
- **Breaking** (two additive-in-spirit shape changes; the lineage contracts' modelled
  facts are unchanged): statements that never had a target binding to make (CTAS, MERGE,
  a `directory:` write, no write target) now publish
  `target_field_binding: {"status": "not_applicable", "reason"}` instead of omitting the
  block and setting `target_binding_absent_reason`; and `glossary.json`'s
  `enumerable_total` uses the same askable rule as the fill-in form, so it can only
  shrink. See the READMEs' migration section. Everything else below is additive.
- **Borrowing a large card set now costs the corpus, not the card set** (Q6). P7 let
  `ontology --tables` reach for another batch's table cards, and merged every one of them
  first: a corpus of five tables against a warehouse-wide batch merged, held and rescanned
  thousands of cards to consult five. `merge_table_cards` takes a new keyword
  **`needed`** -- the table names the borrowing corpus wrote -- and folds in only the cards
  in those names' `table_key` buckets (`table_key` is the last dotted segment, and the new
  public helper says why: `same_table` holds only between names ending in the same segment,
  so the merge's grouping never crosses a bucket). Taking whole buckets is what makes this
  a narrowing and not a different answer: the groups published for them are the groups the
  full merge would have published, `ambiguous_bare_name` included. `ontology --tables`
  passes the corpus's own names (read off the contract documents by the new
  `render.ontology.corpus_table_names`, before any profile is built), so the merged card
  list and the ontology's name index are the size of the corpus. Synthetically: a 5-table
  corpus against a 2000-card batch merges 5 cards instead of 2005, and the `ontology.json`
  is byte-identical to the full-merge one.
- `corpus.external_evidence_tables` is **unchanged in meaning**: it still counts the tables
  that were on offer, because a card that was never merged was never read rather than
  decided against. The narrowed document carries a top-level `cards_narrowed`
  (`tables_considered` / `tables_merged`) for it, and the new
  `render.table_cards.considered_table_count` reads the number whichever way the merge ran.
- `merge_table_cards()` with no `needed` is unchanged and byte-identical, and `tables
  --merge` never narrows: a merged `tables.json` is published for readers with no corpus in
  hand and has to stay complete. `ontology` now walks its `--lineage` corpus before it
  loads `--tables`, since the narrowing needs the corpus's table names first.
- **`describe` and `ontology` are substantially faster on a corpus, byte for byte the
  same** (Q5). Profiling showed both commands spending most of their time re-doing work
  they had already done: one expression text was handed to sqlglot once per *question*
  the profile asked of it rather than once per expression, the restated form of a parsed
  node was re-rendered from a fresh deep copy each time it was needed, one lineage
  document was re-serialised in full for every digest of it, a table's column comment was
  found by re-scanning the whole column list, and a scope's output-name index was rebuilt
  at each of its five call sites. Each of those is now computed once and remembered for
  as long as the thing it describes is in hand, which cuts both commands to well under
  half their previous wall time (`ontology` more than `describe`, because it profiles
  every task twice). Nothing about the outputs changes: the same corpus produces the same
  `semantic.json`, `semantic.md`, `ontology.json`, `ontology.md` and table cards, to the
  byte, and the golden corpus was re-run rather than re-recorded to prove it. Memory is
  bounded — every cache holds a fixed number of entries, so a large corpus costs no more
  than a small one.
- **One corpus can borrow another corpus's per-task cache** (Q7). `--incremental` only
  ever looked under its own `--out`, so the same tasks parsed into a second directory --
  a re-parse, or a larger corpus that contains them -- recomputed every profile although
  the bytes were identical. The four corpus commands (`glossary`, `tables`, `ontology`,
  `describe`) now take **`--cache-from <dir>`**, repeatable: further fact caches (another
  run's `--out`, or the `.cache` directory inside it), tried in the order given and after
  this run's own cache. A file is borrowed only when its `command`, `payload_version`,
  options digest and recorded `lineage.json` / `diagnostics.json` fingerprints all equal
  this task's -- two corpora may hold different tasks under one name, and the name is not
  what decides. The borrowed file is copied into this run's own cache, so the next run
  over that corpus finds it locally and the lending directory can go away. The summary
  line reads `reused=N (borrowed=B), recomputed=M, removed=K`. `--cache-from` implies
  `--incremental`; `--no-cache` still wins.
- The corpus path is **no longer part of the options digest**: the same task derives the
  same facts wherever it was parsed, which is what makes one corpus's cache usable by
  another. A run that only changed `--lineage` now keeps its index instead of discarding
  it.
- Fact files are `corpus-cache/3`: they carry the options digest and the input
  fingerprints they were derived under, so a file from another corpus can be judged on
  its own rather than through the index beside it. A `corpus-cache/2` file is ignored and
  recomputed, as a file of any other version is. `describe` now caches the documents it
  wrote -- it has no corpus-level merge, so the documents *are* its facts, and they are
  what another corpus borrows; its `.cache` grows by that much.
- **Four more ways the fill-in form read cleaner than the evidence behind it** (Q1b). A
  third review round closed rows it should not have, and each time the 候选来源 column
  was the reason. (1) *A label may hold only under a condition*: one CASE maps
  `col = 'v'` to one label under `WHEN col = 'v' AND report_dt >= '…'` and to another
  under a later plain `WHEN col = 'v'`. The compound branch labels the combination and
  produces no observation, so the plain one printed as a clean 1:1 translation. Every
  candidate that CASE gives `v` now carries `conditional: true` with the extra predicate
  in `condition`, its text is prefixed 「有条件：」, the form reads
  `case_label(有条件)`, and it is not evidence. (2) *The comment and the CASE may
  disagree*: a value carrying both a `comment_enum` candidate and a one-to-one
  `case_label` whose texts differ (trimmed and case-folded; a label contained in the
  comment's half agrees) now reads `⚠ 矛盾` at the head of its 候选来源 cell and is not
  confirmable -- the prompt's "contradicting evidence closes nothing" rule, decided by
  the form instead of by hand across two columns. (3) *An ELSE may be a class rather than
  a default*: `CASE WHEN col = 'X' THEN '线上' ELSE '线下' END` sorts the column into two
  classes, so a CASE whose ELSE is a scalar label (not `NULL`, not a column) makes its
  THEN labels `single_branch: true` -- unless it gives every observed value of the column
  its own THEN branch, which is an exhaustive mapping and stays confirmable. (4) *A
  family section inherits its members' evidence*: in a ``*.<column>`` section a value's
  注释线索 and 候选来源 are the union over the member tables, with `（来自 <表>）` naming
  the member that supplied the strongest kind, and the family row is confirmable whenever
  any member row is -- so a code table written down on one table of a family can now
  close the family key. `family_expansions` and the per-table entries are unchanged.
- **A binding that fell back now says why, and a statement with no binding to make says
  so** (Q4). `binding_fallbacks=N` in the run summary was a number nobody could act on:
  a target whose metadata is missing, a projection that disagrees with the DDL and a
  `SELECT *` nobody expanded are the same number and three different pieces of work. Every
  `target_field_binding.status: "fallback"` now carries **`fallback_reason`**, one token
  from a documented set (`no_target_metadata`, `projection_target_count_mismatch`,
  `target_column_names_not_unique`, `star_projection_unexpanded`,
  `insert_column_list_unknown_column`, `unsupported_statement_kind`, `other`), derived from
  the same record's `issues[]` — which is unchanged and stays the place the particulars
  live. The summary prints the breakdown, commonest first:
  `binding_fallbacks=3 (no_target_metadata:2,star_projection_unexpanded:1)`.
- **Breaking** (`lineage.json`, and the statement entries a task document embeds): the
  statements that never had a binding to make — a CTAS, a MERGE, a write to a
  `directory:` path, a statement with no write target — no longer omit the block and no
  longer publish `target_binding_absent_reason`. They publish
  `target_field_binding: {"status": "not_applicable", "reason": "<token>"}` with
  `ctas_defines_columns` / `merge_target` / `directory_target` / `no_write_target`, whether
  or not target metadata was supplied. `target_binding_absent_reason` keeps the two cases
  that *are* a metadata gap (`metadata_not_provided`, `target_table_not_found`) — the ones
  where Spark still writes positionally into columns nobody bound. Consumers matching
  `statement_defines_its_own_columns` / `binding_not_applicable_for_statement` /
  `target_is_not_a_table` should read `target_field_binding.reason`. The run summary counts
  them separately as `binding_not_applicable=N`, printed only when there are any, and the
  quality gates ignore them.
- An `INSERT` whose column list names a column the target metadata does not declare now
  falls back (`insert_column_list_unknown_column`) instead of binding to the list as
  written: either the DDL is stale or the statement names a column that is not there, and
  neither makes the binding authoritative.
- `describe`'s `target_binding` finding names the reason a binding fell back (「按 SQL 投影
  绑定：目标表无元数据」 and so on). A statement with no binding to make produces no
  finding at all — nobody acts on a CTAS defining its own columns — and semantic.md's
  target-binding line reports it as 「不适用（…）」 from the new
  `confidence.target_binding_not_applicable`, instead of the 「契约未给出绑定事实」 it would
  otherwise fall through to.
- **The ontology's open list is folded by table family** (Q3). A warehouse writes one
  logical table many times -- `_di` the daily increment, `_df` the full snapshot, `_tmp`
  and `_mid01` the steps that built it -- and the ontology asked every copy the same
  question, so on a large corpus 「待人工判定清单」 was a flat ranked list long enough that
  a review round spent its whole budget re-reading one decision. `ontology.json` now
  publishes `entities[].family` and `families[]` (the family key is the lowercased name
  with trailing period suffixes `_di` / `_df` / `_hi` / `_hf` / `_mi` / `_mf` / `_wi` /
  `_wf` / `_all`, stage suffixes `_tmp` / `_mid<n>` / `_step<n>` / `_stage<n>` / `_bak` /
  `_new` / `_old` / `_v<n>` and numeric tails stripped segment by segment -- whole
  segments only, so `_dim` is not `_di`, and never the last segment), plus
  `open_item_groups[]` and `finding_groups[]`: the open items folded by (kind, table
  family, question shape), each group carrying a content-derived `open:group:` id, its
  `items[]`, a `representative`, a `count`, an `impact` and a `write_back_pattern` --
  the group's write-back key with the table it generalises over left as `<table>` (and a
  relation's near side as `<from_table>` / `<from_columns>` when the members disagree on
  it), so a reviewer answers once and copies the pattern per table. **A relation groups
  by its far side alone**: the question an edge leaves open is "is that table unique on
  these columns", which neither the producer nor the name it gives its own column
  changes, so every task joining one dimension folds into one question and the family
  fold only merges the copies of the far table. **`impact` is what the answer
  unblocks** -- for a relation the tables joining the far side plus the tasks that do,
  for a key the assumed edges confirming it would prove, for a finding the items it
  holds -- and groups rank by it, then by size, then by the representative's rank in the
  flat list: a folded list ranked by size still reads "most repeated" rather than "most
  worth answering". `ontology.md` prints one row per group in both 「待人工判定」 and
  「待人工判定清单」 (the first `OPEN_ITEM_GROUPS_SHOWN = 50`, the rest summarised as
  「另有 K 组 M 条」, the open list carrying the `影响` column it is ranked on), its
  headline counts 「N 条 / G 组」, its front matter carries
  `open_item_group_count`, and a card's section 11 cites the group beside the item id.
  The fold is a view, not a merge: `open_items[]` still holds every question and an
  override still binds one concrete table, so answering part of a family shrinks the
  group rather than closing it. The review prompt says how to answer a group -- verify
  the family in `families[]`, ask once, then file one override per table, and never write
  `<table>` into `ontology.overrides.json`.
- **A CASE label is only a translation inside its own labelling system** (Q1). Two review
  rounds rejected most of the one-to-one `case_label` rows the form offered them, for two
  reasons the 候选来源 column had no way to say. First, one column can carry two CASEs at
  once -- one sorting its values into ownership classes, another into stage classes -- so
  a value that happened to be alone in a branch of one of them read as a 1:1 translation
  of the code. A column whose CASEs disagree now publishes `values[].label_systems: N` on
  every one of its values and `meaning_candidates[].label_system` on every candidate
  (systems are identified by `<task>/<statement>/<rule id>`, because a rule id alone
  repeats in every statement); the form's column heading gains `⚠ N 套标签体系` and the
  cell reads `case_label(体系 k/N)`. A `fan_out: 1` label whose own CASE buckets the
  column's *other* values carries `single_branch: true` and reads
  `case_label(单值分支)` -- that CASE is sorting, not translating. Second, a "label" may
  itself be a code: `CU_OS_S1_1_1 → S1_1_1` translates one coding system into another and
  defines neither, so it is published under a new
  `meaning_candidates[].source: "code_alias"` with the text 「同义码：<label>」 and reads
  `code_alias`. A capitalised word with neither underscore nor digit (`ONLINE`, `Paid`)
  stays a label. None of the three new readings is evidence anybody may answer from, and
  `references/glossary-review-prompt.md` now says so in its own table.
- **One code table copied into many tables is asked once** (Q1). `glossary.overrides.json`
  accepts a **family key**, `*.<column>='VALUE'`, which answers that value on every table
  whose same-named physical column observed it; a key that names a table still wins on
  that table, and `overrides_applied.family_expansions` reports `{key, applied_to}` so a
  reviewer can see how far one answer travelled. A family key matching nothing still goes
  to `unmatched`. The fill-in form prints such a pair once, in a
  ``## `*.<column>`（出现在 N 张表）`` section under the family key, once three or more
  tables share it, and `scripts/confirmations.py apply` takes `值域:*.<列>=<值>` as a
  write-back target. Two tables are not a family: the same column name on two tables may
  legitimately mean two things, which is the cross-table conflict the prompt asks about.
- **Ranking and the coverage denominator now say what the form says** (Q1). A column only
  ranks ahead of the others when one of its values carries evidence somebody can answer
  *from* -- the review prompt's own three routes: `comment_enum`, a `case_label` that is
  1:1 and neither a lone branch of a bucketing CASE nor a `code_alias`, or
  `same_name_confirmed`; a column whose only clue is a mention, a bucket, a lone branch or
  a synonym ranks with the ones that carry nothing. And `enumerable_code` -- the denominator of
  `metadata_coverage.glossary.enumerable_confirmed / enumerable_total` -- now applies the
  *same* askable rule the form does (`glossary_values.askable_value`, written once and
  referenced from both). A switch, a bare number, a date-shaped literal and a CJK-prose
  value are unaskable unless the column's own comment enumerates them, so
  `WHERE level IN (0, 1)` no longer contributes two "unexplained codes" to a ratio printed
  beside a form that never asks about them. **Breaking for consumers reading that pair**:
  `enumerable_total` can only shrink, never grow.
- **An expansion that ran out of room no longer blocks the task** (Q2). The budget stops
  inlining upstream expression text at `max_chars` / `max_substitutions` — right, and
  unchanged. What was wrong was the verdict: the statement then carried an
  `expression_expansion_bounded` lineage fact gap, so `analysis_status` went `partial`,
  the field's `field_mapping_chains[].trace_status` read `incomplete` and its
  `end_to_end_lineage` entry `trace_complete: false` — although the walk had named every
  physical column behind the reference and only the concatenated *string* was too big to
  publish. Where the sources are resolved, a tripped guard is now a statement-level
  **warning** (`type: "expansion_truncated"`): `root_source_fields`, `end_to_end_lineage`
  and `trace_status` stay exactly as the walk resolved them, `analysis_status` stays
  `complete`, and the expression is published truncated at the limit ending in
  `/* expansion truncated at <guard>=<limit> */`, with optional `expansion_truncated: true`
  and `expansion_limit: {guard, limit}` on the output and on its mapping chain. A guard
  that fires where the output's own sources did *not* resolve still yields the
  `expression_expansion_bounded` / `capacity_guard` gap it always did. The run summary
  keeps `capacity_guard=N`, now counting either shape — the cue to re-run with a larger
  `--expansion-limit` does not depend on which one it was.

## 0.3.1
- **Breaking** (glossary.json only; the lineage contracts are unchanged): a value's
  `meaning_candidates[].source` no longer says `column_comment`; it names the route the
  candidate came from -- `comment_enum` (the column comment enumerates the value),
  `comment_mention` (the value is merely mentioned in prose, trimmed to its clause) or
  `case_label` (with `fan_out`). The comment's origin stays readable from `evidence`.
  Consumers that matched on `column_comment` should match on `comment_enum`.
- **An end-to-end usage guide** (`docs/zh-CN/workflow.md`, `docs/en/workflow.md`). Every
  artifact had its own document and nobody wrote down the order they run in, so a new user
  who finished `getting-started.md` was left at `parse` with four more commands and three
  write-back files to discover on their own. The new page is the missing map: one Mermaid
  flowchart of the whole pipeline (`parse` → `tables` / `glossary` → `describe` →
  `ontology`, with the agent loops drawn as the dashed edges they are), a five-minute pass
  that runs as written over `examples/` — including a second `--incremental` run and one
  `--overrides` round trip that turns `'HIGH'（待确认）` into a confirmed meaning — a table
  saying what each step needs, writes and who reads it, the three agent workflows with the
  prompt file and the write-back target for each, the safeguards worth knowing before the
  first mistake (redaction on by default, `unmatched` / `rejected` / `ignored_fields`, the
  five tiers, `severity`, `partial_tasks`), and the flags that only matter later. It links
  to the per-artifact documents for field-level detail instead of restating them, and it is
  now item 2 of both documentation maps, the first of `getting-started.md`'s next steps, a
  pointer in both quick starts, and a reference in the agent skill.
- **The evidence the form advertises is now evidence somebody can act on** (P5b). A review
  round over a large corpus closed 23 of 1972 askable values, and every shortfall was in
  the 候选来源 column. `meaning_candidates[].source` no longer names the comment a
  candidate came from (`evidence` already does): it names the ROUTE, and the routes are
  not worth the same. A comment that ENUMERATES the value is `comment_enum` and may be
  answered from; a comment that merely CONTAINS it is `comment_mention`, published trimmed
  to the clause the value sits in (cut at `，,。;；`, windowed to 40 characters with a `…`
  at the cut) and treated as a lead for a human. A `case_label` candidate carries
  `fan_out`: `1` is the corpus translating one code, and more than one is a bucket, whose
  text becomes `分类桶：<标签>（同桶 N 个值）` and whose 候选来源 reads `case_label(桶 N)` —
  `WHEN s IN ('AA','BB','CC') THEN '进行中'` says three codes share a bucket, never what one
  of them means. Brackets now separate code-table pairs, so
  `余额类别(Int-利息，…，IntFee-息费)` yields its first and last pair instead of gluing the
  prose onto `Int` and a stray `)` onto `息费`. A switch or a bare number the column's own
  comment enumerates is no longer dropped as trivial — that is the cheapest row in the
  form — while a value that is already Chinese prose (two or more CJK characters, nothing
  code-shaped in it) is published in the dictionary and left out of the form, counted in
  `> 排除了 N 个开关/数字/日期/中文自述型取值…`. `glossary-review-prompt.md` says which two
  of the five sources are not evidence, adds the per-column check that a column carrying
  two labelling systems is not confirmable value by value, and lets one question bind a
  whole code table by listing every key on its own `回写目标` line (`=*` is not a key).
- **Table cards reuse across corpora** (P7). A corpus can only prove what its own tasks
  wrote: the statement that proved a table unique by its key is often in another batch
  entirely, and until now everything downstream of that boundary had to settle for "this
  JOIN may fan out". `merge_table_cards(*documents)` folds several `tables-json/1`
  documents into one -- the same dotted-suffix table rule, `aliases` unioned,
  `produced_by[]` / `consumed_by[]` unioned and deduplicated by
  `(task, statement_id, corpus)`, `columns[]` unioned in the first declaring document's
  order with `used_in_corpus` OR-ed, `consumer_usage_counts` summed and `samples` unioned
  up to the widest top-N any document published. `coverage` is recomputed and `findings`
  are re-derived over the merged evidence, so a table nobody read in one corpus stops
  being `never_consumed_in_corpus` once another corpus's reader is on the same card, while
  producers that disagree across corpora still raise `producer_key_conflict`. Every
  producer and consumer entry gains a `corpus`, the document gains a `merged_from[]`
  naming each source and its task count, and `corpus.lineage_digests` is keyed by
  `<corpus>/<task>` because two corpora may hold a task of the same name at two revisions.
  Merging one document is the identity -- an unmerged document is byte-identical to what
  `tables` always wrote, and the `tables` / `ontology` goldens do not move.
  `scope-lineage tables --merge a.json --merge b.json --out <dir>` writes the merged cards
  (with `--lineage` the walked corpus is folded in as well, files first), and
  `scope-lineage ontology --tables a.json --tables b.json` now repeats and merges before
  building. A relation whose right side a foreign card proved reads `tier: proven` with the
  foreign task in its `evidence[]` and `evidence[].corpus` set; `relations[].task_count`
  still counts only the tasks that wrote the JOIN, because a borrowed proof is evidence and
  not another author. Sections 4 and 5 of a merged card's markdown gain a corpus column; an
  unmerged card renders exactly as before.
- **Evidence is not scope**: the ontology models an entity only for a table its
  `--lineage` corpus read or wrote (P7). Merging a large card set into a small corpus used
  to publish an entity, an ER box, constraints, findings and a card file for every table of
  the foreign set, drowning the corpus's own model in tables it never touches. A
  merged-in table now lends its proven keys, producers and consumers to the verdicts and
  nothing else, unless a relation of this corpus references it -- both ends of a relation
  must be entities, or the diagram would be missing a box. How many were left out is
  published as `corpus.external_evidence_tables` and stated in `ontology.md` as 「另有 N
  张表仅作为外部证据参与，未建实体」, and `ontology` writes one `tables/<db.table>.md` per
  entity. An ontology whose cards are its own corpus's is unchanged, byte for byte.
- The value dictionary gets the **evidence-based confirmation mode** the ontology review
  already had (P5). A `values` / `terms` entry of `glossary.overrides.json` may now carry
  `basis` (what closed the question) and `note`, published beside `confirmed_by` / `date`
  as `meaning.confirmed_basis` / `meaning.note` and printed by `glossary.md` as
  「（依据：…）」; a field this release does not read is reported under
  `overrides_applied.ignored_fields[]` instead of being dropped. A confirmation signed
  `confirmed_by: "agent:<name>"` **must** carry a `basis`: without one the whole entry is
  refused and listed in the new `overrides_applied.rejected[]` with
  `reason: "missing_basis"` -- an Agent's answer is read off the corpus, and one that
  cannot say what it was read from is an inference written down as a fact. `unmatched`
  keeps its bare-string shape (a refused key is not a typo, so it is not one of those),
  and `rejected` sits beside it. `skills/scope-lineage/references/glossary-review-prompt.md`
  is the prompt for the pass: the three kinds of evidence an Agent may answer from, the
  mandatory `basis` wording for each, the rule that it never overwrites a human
  confirmation, uncapped evidence answers and at most 8 questions for a person.
- `meaning_candidates[]` gains a third route: a **CASE label** (`case_label`). The
  warehouse translates its own codes in exactly one place -- `WHEN status = 'AA' THEN
  '有效'` -- and the dictionary used to file the label against the column the CASE
  *produces* while leaving `'AA'` with nothing. The label is now offered as a candidate of
  the value its branch tests, after the comment candidates. Only a branch whose THEN is a
  string literal counts, and a label equal to the value or shorter than two characters
  (`THEN 'X'` re-codes it) is refused; an `IN`-list branch labels each value it lists, and
  a compound condition labels neither of its columns.
- `glossary --template` says which values already have evidence: a **候选来源** column
  (`comment` / `case_label` / `same_name_confirmed` / `—`) beside 注释线索, and columns
  carrying any evidence are asked first, with the existing ranking deciding everything
  else. `same_name_confirmed` counts a HUMAN confirmation of the same value on the same
  column name only -- an Agent's own answer spreading along same-named columns would be an
  inference proving itself.
- The **LinkML and SHACL exports carry everything `ontology.json` carries** (P6), and
  `render_export` / `render_linkml` / `render_shacl` join the public Python API. The two
  exports used to drop eight slots on the floor -- the `domain` / `project` / `owner`
  naming hints, the declared key hints and relation hints, an entity's multiplicity
  claims, an attribute's synonyms, and both governance lists -- so a downstream tool that
  consumed only the export saw a smaller corpus than the one that was published, and, in
  the case of `findings` and `open_items`, a corpus that appeared to have no open
  questions at all. Each now lands as a class or node-shape annotation carrying its tier,
  and the two governance lists land on the schema itself: `sl:finding_NNN` /
  `sl:open_item_<id>` annotations in LinkML, an `sl:finding` / `sl:openItem` block on an
  `sl:Ontology` node in SHACL. A declared or relation hint is the one thing published
  without a tier, because `ontology.json` gives it none -- it carries its `column_comment`
  evidence and a note saying it is a catalog hint. `evidence` is the one list still
  summarized rather than exported whole: every assertion gains `evidence_count` and the
  first task id (`sl:evidenceCount` / `sl:evidenceTask`), and the statements stay in the
  JSON. Both exports stay byte-deterministic, and the change is additive -- nothing that
  was exported before moved or changed spelling.
- A column comment that points at another table's column is read as a **declared relation
  hint** (O9, P4). The warehouse never declared its foreign keys, but its catalog writers
  wrote them down in prose -- 「关联 <表>.<列>」, 「外键 …」,
  `references <table>.<column>`, `-> <table>.<column>` and their kin, case-insensitive --
  and the ontology used to read past all of it. Each pointer is resolved against the
  corpus's own entities (the table cards' dotted-suffix rule, case-folded; a bare name only
  when one entity could be it) and published as `entities[].relation_hints[]`; one that
  resolves to nothing carries `unresolved` and acts on nothing. A resolved hint does one of
  three things: it raises a relation some task merely assumed from `hypothesis` to
  `implied` with a `column_comment` evidence item (comment and JOIN are two independent
  sources), it publishes a `kind: "hinted"` relation for a column pair no task ever joined
  -- `task_count` 0, straight into `open_items[]` with a write-back key, drawn in the
  Mermaid ER with the `?` every hypothesis carries -- or, where a `proven` relation out of
  the same column lands on another table, it reports a `relation_hint_conflict` finding. A
  table whose comments point at nothing publishes exactly what it did before: no
  `relation_hints` key and no 「注释线索」 sub-block in section 8 of its card.
- The driving path answers for **every output shape** (P3). `task.driving_tables[]` used
  to be empty whenever ROOT aggregated or deduplicated, and for every MERGE, which on a
  real corpus left most statements with nothing to say about where their rows came from.
  An aggregated one's `structural_summary` opened with whatever table happened to be read
  first -- usually the lookup joined onto the real source. A GROUP BY still has a row
  source, so the same walk now descends from the aggregating or deduplicating scope's
  left-most FROM item, and from a MERGE's USING relation, and names the physical
  table(s) it ends at. Roles are untouched -- those inputs keep `aggregate_source` /
  `dedup_source` / `merge_source`, which is the more specific thing to call them -- and
  the path fact is published beside the role as `inputs[].driving: true`, present only
  on the tables the path reaches. `structural_summary` now opens by shape: 「按 <粒度键>
  汇总，行来自 <表>（经 …）；补充 …」 for an aggregate, 「全表汇总，行来自 …」 for an empty grouping set, 「按 <键>
  去重，行来自 …」 for a dedup; a projection keeps its 「行来源 …」 sentence. A row-shape hypothesis
  (B3's `grain.candidate`) is still offered only where the rows are counted from a
  table, so a MERGE gains a row source without gaining a guess at its row count.
- `DROP TABLE [IF EXISTS] t` and `DROP VIEW v` are modelled table-state events instead of
  an unmodeled data change. On a real corpus every task left `partial` with
  `blocking_reasons: ["unsupported_data_change"]` was the recreate pattern
  `DROP TABLE IF EXISTS t; CREATE TABLE t AS SELECT ...` -- the CTAS half was always
  modelled, and the DROP downgraded the whole task even though dropping a relation is a
  state this document can state exactly. Such a statement now carries `stmt_kind: DROP`,
  the new `category: relation_mutation` and `model_status: modeled`, with
  `effect.rowset_effect.operation: DROP_RELATION`, and it produces a state transition
  (`effect: DROP`) whose node is marked `known_dropped: true` -- a new optional node field,
  present only when true, that says the relation is gone rather than merely emptied
  (`known_empty`). The dropped state carries no columns, so it contributes no
  `end_to_end_lineage` rows and a statement writing the same name afterwards inherits no
  `prior_table_state` passthrough from it; the drop stays in the `table_state_graph`
  history while the later statement's state becomes the final one, exactly the way
  TRUNCATE-then-INSERT already composes. A DROP of a table nothing else touches ends
  `known_dropped`, which consumers must exclude when reconciling `final_table_states`
  against a catalogue. No warning is raised for a modelled DROP.
  `DROP DATABASE`, `DROP FUNCTION` and `ALTER` stay `unsupported_data_change`: their
  extent is not something the document can describe.
- A comment written back through `--metadata-patch` is redacted like every other comment.
  The patch is applied after `parse_task_lineage` has already masked the SQL author's
  comments and the ones loaded from `--schema` / `--target-ddl-metadata`, so a reviewed
  answer was the one comment reaching the artifact verbatim -- and a reviewed file is
  precisely where somebody writes a colleague's address down. The masking now happens
  where the patch is read, so every surface it writes to agrees: `column_details[]`,
  `declared_columns[]`, the `field_usage` copy, and `table_metadata.table_name_cn` /
  `table_desc`. `parse --no-redact-comments` publishes them verbatim with the rest; the
  patch's keys are untouched either way, so `unmatched` is unchanged.
- `parse --input-dir` is repeatable. A second directory used to replace the first
  silently, so a corpus spread across two trees was parsed by half and reported success.
  Every directory is now walked, in the order given, with `--include-glob` /
  `--exclude-glob` applied to each; a file named by more than one of them (a parent and
  its own subdirectory, or one tree spelled two ways) is parsed once, under the first
  directory that named it. Each file's relative parent -- and its
  `task_dependencies[].source_file` -- is taken against its own `--input-dir`.
- `parse --expansion-limit N` raises the expression-expansion substitution guard, and the
  gap that guard produces now names the number it stopped at. A task that hits the guard
  ends `partial` with an `expression_expansion_bounded` / `capacity_guard` gap, which used
  to say only which guard had fired: the reader could not tell what the limit was, nor
  that anything could be done about it. `needed_fact` now reads "the max_substitutions
  guard stopped at N, raise it with `parse --expansion-limit N`" and
  `evidence_summary.expansion_limit` carries `{guard, limit, raised_by}`. The flag
  defaults to today's constant, so an artifact produced without it is unchanged, and the
  limit applies to one call only (`parse_task_lineage(expansion_limit=...)`). The run's
  summary gains `capacity_guard=N`, the number of tasks that hit it, when any did.
- The `parse` summary says why its partial tasks are partial. Beside `partial_tasks=N` it
  now prints `partial_reasons=lineage_fact_gap:2,unsupported_statement:1`, counted from
  each task's own `analysis_status.blocking_reasons` -- one count per task per reason,
  commonest first, ties broken by name. Omitted when no task came back partial.
- The incremental fact cache stores a **projection** of each task's semantic profile
  instead of the whole thing (`corpus-cache/2`, P2). A profile is mostly the reader-facing
  half of the view -- `stages`, `confidence`, every field's step-by-step `derivation` --
  and no corpus-level merge reads any of it. Each builder now publishes the keys its merge
  does read as a `PROFILE_FIELDS_READ` list beside the code that reads them
  (`render/glossary.py`, `render/table_cards.py`, `render/ontology.py`), and `glossary`,
  `tables` and `ontology` hand their merge exactly what they cached, reused or recomputed
  alike. The artifacts are byte-identical to before, which is what the guard test proves:
  it builds each merge over the golden corpora from the full profiles and from the
  projected ones and compares. The list is part of the options digest, so editing one
  invalidates every index written under the old one; the stored facts additionally carry a
  `payload_version`, and a cache file or index of another version is recomputed rather than
  read.

## 0.3.0
- **Breaking** (derived artifacts only; the lineage contracts 1.0 / 2.0 are unchanged):
  `ontology.json` `overrides_applied.unmatched[]` entries are objects `{"key", "reason"}`
  instead of bare strings; a table card's `coverage.column_comment_ratio` is measured
  over every column the card lists (declared and used) instead of the used subset; and
  the scope `role` vocabulary gains `window`, with `dedup` narrowed to a ranking window
  whose rank column is pinned to a small constant. See the READMEs' migration section.
- Incremental corpus derivations: `--incremental` / `--no-cache` on `describe`, `tables`,
  `glossary` and `ontology` (A5). All four walk the whole corpus and re-derive every task
  on every run, however little changed since the last one -- and the expensive half of
  that work, the semantic profile built *per document*, depends on nothing but that
  document and its `diagnostics.json`. `--incremental` fingerprints exactly those bytes
  (sha256) into `<out>/.scope-lineage-corpus-index.json` and caches what each task
  contributed under `<out>/.cache/<task>.json` (`corpus-index/1`, `corpus-cache/1`), so a
  later run re-derives only the tasks whose digests moved, loads the rest from the cache,
  and drops the ones that left the corpus. What is deliberately *not* cached is the
  corpus-level merge: it always runs over every task, reused and recomputed alike, which
  is why an incremental run publishes the same bytes as a full one -- the guard test runs
  a command in full, changes one task, runs it incrementally, and compares against a fresh
  full run. Everything outside the corpus lands in one `options_sha256` and invalidates
  the whole index when it moves: the *content* of an overrides file, the `glossary.json` /
  `tables.json` read back, the format and template flags, the package version. An index or
  fact file written by another subcommand is ignored on its `command` / `doc_format`.
  `describe` has no corpus-level merge, so an unchanged task is skipped whole -- its own
  `semantic.json` / `semantic.md` are part of its fingerprint, and a deleted or edited
  output is described again; with `--metadata-patch` nothing is skipped, because
  `patch_unmatched` only means "matched nothing in the whole corpus" when every task was
  actually described. Both flags are off by default: a run that asks for nothing reads and
  writes no index, no cache, and prints no extra counter. The summary line of an
  incremental run gains `reused=N, recomputed=M, removed=K`. `ontology` also stops
  building its in-memory value dictionary from a second set of profiles: the CLI builds it
  from the cached ones instead, byte for byte the dictionary the builder built for itself.
- A table card can show what a column's values look like, from a file somebody exported
  (A6). `scope-lineage tables --samples <file-or-dir>` reads a `table,column,value[,count]`
  CSV, a directory of such CSVs, or a `samples/1` JSON, and hangs the values on the card:
  `columns[].samples[]`, `coverage.columns_sampled`, and a 样例值 column in section 3 of
  `tables/<db.table>.md`, rendered `` `'US'`、`'JP'` `` the way every other supplied value
  is. The ontology carries them across as `entities[].attributes[].samples[]`. Core still
  never connects to a database: this is a side input, exactly like `--schema` and
  `--metadata-patch`, and the doc says so where it used to say a card has no sample-value
  slot. Each column publishes at most `--samples-top` distinct values (default 5), ordered
  by `count` where the file gave counts and by file order where it did not. Every value is
  trimmed, passed through the contact-shape redaction SQL comments already get
  (`<email>` / `<phone>` / `<id>`) and cut at 64 characters with `…` -- a samples file is
  the most PII-prone input the tool ever reads, so the masking is unconditional and there
  is no flag that disables it. Table and column names are matched the way the cards
  normalize them (last two dotted segments, case ignored), so `spark_catalog.MART.t` in
  the export is the `mart.t` on the card; a key nothing answers to is published in
  `samples_applied.unmatched[]` and printed as `samples_unmatched=N` with the keys, rather
  than dropped, because a typo in a hand-made export is what its author cannot see. A
  malformed file exits 2 with one sentence. Without `--samples` every artifact is
  byte-identical to what it was before: the three keys and the markdown column appear only
  when a file was supplied. The contact-shape redaction itself moved from
  `scope.sql_comments` to the new package-root `scope_lineage.redaction` (re-exported under
  its old name, so every caller and import keeps working): the samples loader lives in
  `scope_lineage.metadata`, which by the repository's dependency direction may not import
  `scope`, and a masking rule over free text was never a SQL rule.
- `scope-lineage ontology --export linkml,shacl` writes the candidate out for an RDF
  toolchain (A4). The slot correspondence with LinkML and SHACL was already specified in
  the ontology guide and already shaped `ontology.json`; it had no exporter behind it, so
  loading a corpus into a graph meant writing one. `--export` (repeatable, or one comma
  list; nothing by default, independent of `--format`) now writes
  `<out>/ontology.linkml.yaml` -- a class per entity, a slot per attribute with its range
  mapped from the SQL type, an `identifier` for a single-column proven key and
  `unique_keys` for every other, a relation as a slot on the source class, an enum for a
  closed value set -- and `<out>/ontology.shacl.ttl`, one `sh:NodeShape` per entity with
  an `sh:property` per assertion. No tier is lost on the way out: every derived element
  carries `annotations.tier` or `sl:tier`, and an entity or attribute carries `proven`
  because the corpus read its name rather than inferring it. Two things are deliberately
  not stretched to fit and say so in the file: SHACL core has no composite uniqueness
  constraint, so `unique_per` and candidate keys are published as annotation blocks whose
  `rdfs:comment` states the limitation, and a value set the SQL never proved closed gets
  an annotation rather than an enum. The base IRI is a placeholder. Both formats are
  emitted by a small deterministic writer in `scope_lineage/render/ontology_export.py`,
  so the distribution gains **no new runtime dependency**, and
  `tests/core/fixtures/ontology/` pins one golden per format.
- A JOIN upstream of the grouping no longer costs the statement its key (B12).
  `key_confidence` dropped to `none` as soon as any grain-path fan-out risk was not
  `safe`, whatever the grain's basis -- which reads the risk against the wrong question
  for a proven basis. A GROUP BY (equally a DISTINCT, or a ranking window filtered to
  `= 1`) makes its grouping set unique *in the output* however many rows a JOIN handed
  it: the duplication inflates the aggregated values, which the metric-path risks
  already report, and adds no row to the output. The same reasoning B10 already applied
  to `single_row` now covers every proven basis: only a risk in a scope **strictly
  downstream of the grain-deciding scope** -- ROOT, or an intermediate scope between
  ROOT and the grouping, as `grain.via_scopes` orders them -- can duplicate what the
  grouping made unique. `driving_table_rows` and `unknown` are unchanged: no operation
  of theirs makes anything unique, so a fan-out anywhere on the path still costs them
  the key. The decision is published rather than silent: a non-`safe` risk ignored on
  these grounds adds 「`<scope>` 的关联放大发生在分组之前，不影响输出键唯一性」 to
  `output_shape.key_evidence[]`, and the risk itself is published exactly as before.
  Metric-path card levels still cap the result. semantic.md renders the note under the
  key line of section 2 as 「- 说明：<scope> 的关联放大发生在分组之前，不影响输出键唯一性」
  -- the reader meets 「键：目标表列 …」 and 「JOIN …：⚠ 有放大风险」 three lines apart, and
  without the sentence the second reads as a refutation of the first. The sentence itself
  lives in `semantic_text` so the builder and the renderer cannot spell it differently,
  and only that note renders there: `key_evidence` also carries notes about keys that
  never reached the target. The profile prompt says the note belongs in 使用注意 only
  where the reader would otherwise mistrust the key, and then as an explanation -- it is
  never a warning. Two golden cases gain their proven key (and with it two
  `candidate_key` field roles), and the table-card / ontology corpus follows:
  `mart.channel_summary` now carries a proven key set and its `unique_per` constraint.
- One ontology constraint per claim, not per producer statement. `unique_per` is read off
  each producer in turn, so a table two tasks write with the same key set published that
  constraint twice -- identical but for its single `evidence[]` entry, and counted twice
  in 「共 N 条约束」. Constraints sharing a (target entity, target column, kind, columns,
  values) are now merged into one, keeping the strongest `tier` among them and the union
  of their evidence in corpus order: the same merge `identity.candidate_keys` already
  performed on the very same producer facts. Two key sets are still two claims. The
  golden corpus drops from 7 constraints to 6.
- An `ontology.overrides.json` key is checked against the entity's columns before it is
  published (H1). `_apply_key_overrides` verified the entity id and nothing else, so a
  mistyped column arrived as a `confirmed` candidate key -- a typo published at the one
  tier the corpus can never produce and a reviewer can never doubt. Every column named by
  a key override (including its `scope_columns`) must now be an attribute of that entity,
  declared or used, and a relation override's columns must be on the two entities.
  `overrides_applied.unmatched` entries grew from bare strings to `{"key", "reason"}`,
  where `reason` is `unknown_entity: X` / `unknown_column: X` / `missing_columns` /
  `unknown_relation` / `unparsable_key` -- the reviewer is told which half of the string
  was wrong instead of being handed the string back.
- A confirmation can say "unique within one `dt`", and why it is believed (H2). A snapshot
  table is unique per partition and duplicated across them, which the overrides format had
  no way to express: the honest answer was "not unique", which is true and useless. A key
  override may now carry `scope_columns`, published on the confirmed candidate key and
  rendered 「在 `dt` 内唯一」. A key or relation override may carry free-text `basis` and
  `note`, published beside `confirmed_by` / `date` (`basis` as `confirmed_basis`, because
  `basis` on a cardinality is a machine token), and the card prints the three of them on
  the confirmed line. A field this release does not understand is listed in
  `overrides_applied.ignored_fields[]` instead of being dropped without a word.
- The column comments that name a key are read as evidence (H3). The catalog had already
  answered part of the identity question, in prose, and the ontology walked past it.
  A comment holding 主键 / 唯一键 / 唯一编号 / 主键id / primary key / unique
  (case-insensitive, `KEY_HINT_PHRASES`) now publishes
  `entities[].identity.declared_hints[]` and appears in section 7 of the card. Where a hint
  agrees with a candidate key, the key moves from `hypothesis` to `implied` -- a comment
  and a JOIN are two independent sources pointing at one column. Where the candidate keys
  are all hypotheses and none of them holds the hinted column, the disagreement is a
  `key_hint_conflict` finding rather than a silent choice between the two.
- Two competing identity hypotheses are a finding, not a list (H4). One entity carrying
  `[id]` and `[id, dt]`, or two disjoint key sets, published both side by side with nothing
  saying that at most one of them is the identity, and `findings` stayed empty. A strict
  subset or a disjoint pair of `hypothesis` candidate keys now produces
  `competing_candidate_keys`, carrying both key sets with their evidence, in 待人工判定 and
  in section 11 of the card.
- `ontology.json` gains `open_items[]`, and `ontology.md` a 「待人工判定清单（N 条）」 (H5).
  The open questions lived one card at a time, so a second review round could not tell what
  the first one bought. There is now one entry per hypothesis key, hypothesis relation and
  finding -- a relation once, not once per side -- each with a content-derived `open:` id
  that survives into the next round, the entity it concerns, its tier and the write-back
  key its answer is filed under, ranked findings first, then relations by task count, then
  keys. The index headline reads 「待人工判定 N 条（已确认 M 条）」 and section 11 of each
  card cites the list id. `overrides_applied` and the golden fixtures move with them.
- The ontology review prompt gets an evidence-first pass, and the skill follows it (H6).
  An Agent reviewer may now close a hypothesis itself from three named kinds of corpus
  evidence -- a producing task's proven grain, a column comment naming the key, two tasks
  joining on the same key set -- each recorded with its `basis`; everything else stays in
  the open list unchanged, and at most 8 items per round are turned into questions for a
  person. Evidence-based confirmations are uncapped. The prompt says where the task
  profiles are (`semantic.md` beside `lineage.json`) and to run `describe` first when they
  are absent. `SKILL.md` and `docs/{zh-CN,en}/ontology-doc.md` follow in parity.
- The scheduler's upstream and downstream task lists reach `task_meta` (B4). A task JSON
  registers what runs before and after this task in `meta.upstream_tasks` /
  `meta.downstream_tasks`, and contract 2.0 dropped both on the floor: `TASK_META_FIELDS`
  copies single values, and a list stringified into `"[{'task_id': ...}]"` would have been
  worse than nothing. They are now published as arrays of task names -- deduplicated, the
  exporter's order kept, a record entry read by its `task_name` and falling back to its
  `task_id` -- and an empty list publishes no key at all, because `[]` is what an exporter
  writes for "nothing registered". `owner_email` stays excluded. `describe` copies them
  with the rest of `task_meta` into `task.meta`, semantic.md's 任务元信息 line appends
  「上游任务 N 个」「下游任务 N 个」 (counts, not names), and the profile prompt now names
  both downstream sources apart: `task.meta.downstream_tasks` is scheduling registration
  and `task.downstream_consumers` is what the corpus proves. One golden case gains the two
  keys.
- Positional writing has a home in the profile's risk table (B5). 附录 C of
  `business-profile-template.md` gains a fixed row 「写入方式 | target_binding | 按位置 /
  按名 | 按位置写入时 DDL 列序变更会整体错位」, and the prompt says the `target_binding`
  finding is reported there -- and in 使用注意 only when the same statement also carries
  `alias_position_mismatch`. Templates and prompt only; no code.
- How an input is read is carried by the wording of its sentence (B7). The profile's
  「数据从哪来、到哪去」 rule now fixes it: 「直接读取」 where `inputs[].read_by_scopes`
  holds ROOT and 「经 <scope> 读取」 otherwise. The distinction 直接读物理表 vs
  上游可追溯 therefore lives in the sentence the reader reads, and self-check item 9
  checks that wording instead of asking for a slot nothing filled. Prompt and check
  template only; no code.
- A filter value's meaning can come from its own column's comment (B6).
  `meaning_candidates` only matched a comment that *contains* the value, and a value
  shorter than two characters never matched at all -- so `WHERE eff_status = '1'` against a
  column commented `0-未生效，1-生效` reached the fill-in form with no clue in it, although
  the answer was written next to the column. A column comment written as a code table is
  now read as one: the shapes `0-未生效，1-生效`, `0:未生效;1:生效`, `0=未生效,1=生效`,
  `Y 是 N 否` and `1 生效 0 未生效` (separators `，,;；|/、` and a space; a code joined to
  its meaning by `-`, `:`, `=`, `：` or a space), in every observation context (`filter_eq`,
  `filter_in`, `case_condition`, `case_then`, `constant_projection`, `union_constant`) and
  only off the observed column's own comment, source or target. The candidate's `text` is
  the half that belongs to this value, its `source` is `column_comment`, and the template
  shows it in the 注释线索 column. A space-joined pair needs a second pair to count as a
  table, so `产品编码，99 表示无效` stays one sentence. A candidate is still not a
  confirmation: `glossary --template` asks about the value exactly as before.
- Three findings stop warning about the shop's own house style (B11). On a wide corpus
  `target_binding` warned on nearly every statement (positional INSERT being the norm),
  every `metadata_conflicts` warning read 「元数据来源冲突，处理方式 kept_authoritative」
  (a fact about the metadata load, not about the task), and `nondeterministic_function`
  warned about audit columns such as `insert_time = current_timestamp()` -- a section the
  reader learns to skip. `severity` is now decided per finding rather than looked up from
  its kind: `target_binding` is `info` unless the same statement also has
  `alias_position_mismatch`; a `metadata_conflicts` resolved as `kept_authoritative` is
  `info` and every other resolution stays `warn`; `nondeterministic_function` is `info`
  when every affected field is an audit column (a constant projection whose expression is
  only the run-time call, so the value enters no filter, join, group or metric), with the
  reason published in the text as 「仅用于审计列 …」. Every text is unchanged otherwise, and
  the findings stay in `semantic.json`. Only `severity` moves in the goldens.
- Comments loaded from metadata are masked like SQL comments (E1). `redact` covered the
  SQL comments and `task_meta.description`, while the column and table comments read from
  `--schema` / `--target-ddl-metadata` -- free text a person wrote, published in the same
  artifacts -- went out verbatim. They now go through the same masking where
  `related_metadata` is assembled: `column_details[].comment`, `declared_columns[].comment`,
  `table_metadata.table_desc` / `table_name_cn`, and the copy of the same text the scope
  field usage carries (`scopes[].inputs[].used_columns[].comment`, `source_metadata`).
  `--no-redact-comments` turns both kinds off together, and the other `table_metadata` keys
  (domain, project, owner, layer, source file) are left alone -- rewriting an identifier
  corrupts a fact rather than protecting anybody.
- A SQL keyword in front of a parenthesis is no longer read as a function call (C2
  follow-up). `expression_features.functions` was collected by a regex over the
  expression's text -- `\b(name)\s*\(` -- which cannot tell `upper(a)` from `kind IN
  ('a', 'b')` or `NOT (a AND b)`, so `in` and `not` were published as functions, the
  catalog could not place them, and an ordinary `SUM(CASE WHEN k IN (...) THEN ... END)`
  came back `has_udf: true`. The scanner now skips the 38 SQL keywords that may precede a
  parenthesis (`cast` / `case` / `if` / `over` were the four it already skipped) and strips
  string literals before scanning, so a quoted value can no longer look like a call. Names
  that are both a keyword and a Spark function -- `filter`, `exists`, `transform`, `left`,
  `right`, `any`, `some` -- are still collected. Over the whole corpus only
  `expression_features.functions` (a keyword leaving the list) and `has_udf` (true to
  false, 60 of them) move; no golden fixture changes.
- A scope that only computes window functions is no longer called a `dedup` (C1). The role
  inferrer labelled every window-bearing scope `dedup`, so a CTE whose whole job is
  `SUM(total) OVER (PARTITION BY band)` was published as a deduplicating stage in
  `scopes.<id>.role`, in `scope_profile.steps[].role`, in the stage's `pattern_signature`
  and in the 「角色」 of mapping.md section 6 and semantic.md section 3. `dedup` now needs
  both halves of the pattern it was named after: a **ranking** window (`ROW_NUMBER` /
  `RANK` / `DENSE_RANK` / `NTILE`) whose output column an `=` / `<=` / `<` predicate pins
  to a small constant (<= 10), written either in that scope or in the scope that reads it
  -- a WHERE, a HAVING, or a JOIN ON clause (`LEFT JOIN d ON x.k = d.k AND d.rn = 1` is
  the same dedup, written in ON). Every other window scope gets the new role `window`. The
  grain walk, `output_shape` and the window intents (R6) are unchanged: they never read
  `role`. Two corpus scopes move, both correctly (`SUM(...) OVER` and a `LAG`).
- The function catalog knows the Spark builtins, so `expression_features.has_udf` means UDF
  (C2). The catalog was a hand-written list of ~40 names, so `HOUR`, `LAG`, `RANK`,
  `EXPLODE` and `GET_JSON_OBJECT` were all reported as UDF black boxes -- an ordinary task
  could carry such a mark on most of its fields without a single UDF in it. It is now derived from sqlglot's
  own Spark / Spark2 / Hive function registries plus every `exp.Func` class's `sql_names()`
  (~700 names), with a curated list of the Hive/Spark builtins sqlglot registers under no
  name of their own (`percentile_approx`, `json_tuple`, `from_json`, `bround`, `pmod`,
  `hash`, `crc32`, `format_number`, `reflect`, `java_method`, `stack`, `now`, …). Names
  compare case-insensitively. A name nobody can place is still `has_udf: true`, and
  `expression_type` still reads `udf_expression` for it. Only `has_udf` moves, always from
  true to false; the render side's own builtin whitelist already hid most of these from
  semantic.md, so no 「UDF 黑盒」 line changes in the golden corpus.
- The driving table is walked on its own instead of being read off the grain. R3's grain
  walk stops at a `LATERAL VIEW`, a `UNION` or an unprovable FROM item, and the `driving`
  role and the summary sentence were read off that same stop -- so a statement whose FROM
  item was a subquery chain that exploded an event log twice published *every* input as
  `enrich` and opened with 「ROOT 直接读取 <dimension>」, pointing a profile writer at a
  lookup table. `task.driving_tables[]` now publishes the physical table every output row
  comes from, each `{table, via_scopes[], lateral_view_scopes[]}`: from ROOT down the FROM
  item only (a JOIN's right side is never one; a RIGHT JOIN swaps sides, a FULL JOIN takes
  both, a UNION takes all branches), unstopped by a LATERAL VIEW, because an explode
  multiplies the driving table's rows rather than replacing the driving table. Row *count*
  stays undecidable there; row *source* was never in doubt. `structural_summary` opens with
  「行来源 <表>（经 <scope> → <scope> 两次 LATERAL VIEW 展开）；补充 <其余表>」, `inputs[]` takes
  its `driving` from that path (a RIGHT JOIN's left side falls back to `enrich`), and a new
  role `filter_partner` names the other side of an INNER / SEMI / ANTI JOIN on the path --
  it adds columns *and* drops the driving rows it cannot match, which `enrich` denied. An
  aggregated or deduplicated shape and a MERGE publish `driving_tables: []`: there the rows
  are counted by a key set, not by a table. Contract version unchanged.
- An undecided grain offers a candidate instead of only a refusal. Where the walk ends
  `unknown` because the driving path explodes, and the grain one layer *below* the
  expansion is itself decided, `output_shape.grain.candidate` publishes the row shape that
  follows -- `{keys[], row_source, basis: "candidate", confidence: "hypothesis", reason,
  evidence[]}`, the pre-expansion keys plus each exploded column, with `row_source` naming
  the table when the pre-expansion basis is `driving_table_rows` and no keys exist to list.
  `grain.basis` stays `unknown` and `candidate_keys` / `key_confidence` are untouched: this
  is a shape the structure suggests, not one it proves. `semantic.md` reads 「未能判定…；
  候选：一行 = `<表>` 的一行 × `<展开列>`（<原因>）[推断]」, and the profile prompt and template
  tell the writer to copy that line with its `[推断]` rather than invent a grain, which is
  what the corpus measurement caught them doing. Nothing is offered for a decided grain, for
  several driving tables (a UNION's rows are a sum, not a product) or for an upstream grain
  that is itself `unknown`.
- A column an equality filter pins to one value is a constant inside its scope, and no
  longer counts as part of a unique key set. A scope whose WHERE carries a top-level AND
  conjunct `col = <scalar literal | ${…}>` -- or which passes that column through
  unchanged from a scope on the driving path that does -- is unique by the rest of its
  GROUP BY list, so `SELECT k, dt … WHERE dt = '20260815' GROUP BY k, dt` joined on `k`
  alone is `safe` rather than a fan-out `risk` -- by some margin the commonest wrong
  verdict the old reading produced. `<>`, `IN (a, b)`, `BETWEEN`, `LIKE`, a comparison
  with another column and an equality nested in an OR all still leave the column free, and
  so does a key that merely reads the pinned column inside an expression. The dropped
  columns are published as `fan_out_risks[].pinned_keys[]` (`{scope_id, column, value}`)
  and named in the reason; emptying the key set makes the right side a single row, which
  is `safe` too. `output_shape.grain.keys[]` *keeps* the pinned key, marked
  `pinned: {"value": "'20260815'"}` so the reader still sees the day the row covers, while
  `candidate_keys` / `key_confidence` read past it -- a constant is neither a key nor, when
  it is not written to the target, a `proven_unexposed` finding.
- An aggregate over an empty grouping set is one row, not an undecided grain.
  `SELECT COUNT(1) … FROM t` with no GROUP BY now publishes `grain.basis = "single_row"`
  with `grain.keys: []` and `key_confidence: "proven"` (an empty key set is trivially
  unique) instead of `group_by` / `none`, and `semantic.md` writes 「一行 = 全表汇总」 on the
  grain line with 「输出只有一行，无需键即可唯一标识」 on the key line; a table card's
  「一行代表什么」 reads 「整张输出一行（全表汇总）」. A UNION ALL of several such aggregates is
  not one row and keeps its `unknown` grain. Contract version unchanged.
- The script's header comment block reaches the artifacts. A task script usually opens with
  the lines that say what the job does, written above a `SET` preamble -- so sqlglot
  attached them to a statement nothing models, and `statement_comments` came back empty
  while `sql_comment_counts.header` read 0. The comments on every statement before the
  first modelled write are now published on that write's `statement_comments` (in source
  order, ahead of its own header block, a repeat published once) and, for the task
  document, once more as a new top-level `script_comments[]` -- always present, `[]` when
  the script opens with no such block. A comment written *between* two writes is not moved:
  it stays on the write it was written above. Redaction and `--strip-comments` behave
  exactly as they do for every other comment.
- An entity's attributes cover the whole declared table, not only the columns the corpus
  read. `related_metadata.input_tables[<table>]` and `output_tables[<table>]` gain
  `declared_columns[]` -- every column the metadata declares, in DDL order, each
  `{name, type, comment, used}` -- beside the unchanged used-subset `column_details[]`;
  the key is absent, never empty, when no metadata described the table. A table card's
  `columns[]` is now that union, each column carrying `used_in_corpus`, with
  `coverage.columns_used` / `coverage.columns_declared` (the second `null` when nothing
  declared the table); section 1 adds 「本语料用到 n/N 个字段」 and section 3 moves a tail of
  more than twenty untouched columns below the used ones. An ontology entity therefore has one
  attribute per declared column, an untouched one carrying the empty `observed_roles` the
  document always promised plus `used_in_corpus: false`, and both `ontology.md`'s entity
  table and section 7 of each card show 「属性 N（语料用到 n）」. `column_comment_ratio` is
  now over the card's whole column list, so a wide card can no longer claim the
  coverage of the few columns the corpus happened to read; contract version unchanged.
- The task profile is two files. `business_profile.md` keeps the three body sections and a
  reader's appendix of exactly three tables (`附录 A 已确认项`, `附录 B 备查项与待填取值`,
  `附录 C 风险边界`), capped at one third of the body; the writer's own record -- input-file
  check, source-label table, inferred-item counts, self-consistency check and the 14-item
  self-check, numbering unchanged -- moves to `business_profile.check.md` from the new
  `business-profile-check-template.md`. On a real profile the appendix went from 101% of
  the body to 30%. `confirmations.py apply` is unaffected.
- The instance date is worded as the instance's, not the SQL's. Section 1's line now reads
  「本实例取数日：20260814（每次运行按实例日期替换，不是 SQL 固定日期）」, and the profile
  prompt and template say the same and forbid 「都按这一天取」 -- a reader took the old
  「取数日 20260814」 as the statement's fixed day.
- A positionally bound projection no longer borrows another column's logic block. When an
  INSERT has no column list, `target_field_binding` renames every ROOT output to the DDL
  column at that position and keeps the alias in `parsed_name`; `_populate_scope_outputs`
  then looked the alias up in an index keyed by the *bound* names, so under a real
  alias/position mismatch a DIRECT projection could carry the CASE block of a different
  position and a CASE output could carry two. Binding always runs before the blocks are
  built, so the fallback matched nothing but a different column -- removed.
- The alias the SQL wrote is now shown beside a positionally bound column. `semantic.json`
  `fields[]` gains `sql_alias` (positional binding, alias differs, name not generated);
  the field dictionary and field sections of `semantic.md`, the `glossary.md` column
  headings and the fill-in form append `（SQL 别名 `x`，按 DDL 位置写入）`, so a reader
  can tell which of a mismatched task's rows describes the expression they wrote.
- A numeric branch of a mixed CASE is a computation default, not a code. `CASE WHEN gap > 0
  THEN 0 ELSE gap END` caps a number; the glossary no longer files `0` as a candidate value
  of that column (a string branch of such a CASE is still recorded, with no closed set),
  and the `in_set` hypotheses the ontology derived from them are gone with it.
- `glossary --template-top 0` means no cap: the form asks about every askable value,
  including columns with a single one.

- The ontology lands where people read it. `ontology --out <dir>` now writes
  `<dir>/tables/<db.table>.md` -- the same card `tables` writes, under the same filename
  rule, with five sections appended (`ontology-md/1`): 身份 (candidate keys, multiplicity
  and partition columns side by side, each with a Chinese tier and its evidence ids),
  关系 (one table for outgoing and one for incoming edges, with the basis token
  translated into a sentence), 约束, 属性同义, and 待人工判定, which collects the
  table's findings *and* every `hypothesis` assertion about it and prints the write-back
  key each answer is filed under. A reader with a question about a table opens one file.
  `ontology.md` opens with a Mermaid `erDiagram` -- entities as boxes carrying their
  candidate-key columns, cardinality claims as ER symbols, `?` on an edge nobody proved
  and `!` on one two tasks disagree about -- followed by the entity, relation, constraint
  and open-item tables. Warehouse names are flattened into Mermaid identifiers, and two
  that flatten to one name keep two boxes rather than silently merging. Past 60 entities
  the diagram keeps the best-connected 60 and says how many it left out.
- A fifth tier, `confirmed`, and the round trip that produces it. `ontology --overrides
  ontology.overrides.json` merges the answers a person gave to the hypotheses the
  document asked about: a relation's cardinality, or a table's identity key -- including
  a key the corpus never guessed. A confirmed assertion carries `tier: "confirmed"`,
  `basis: "human_confirmation"` and who confirmed it when; `confirmed` is the one tier
  the corpus can never reach on its own. An override matching nothing is reported in the
  new `overrides_applied.unmatched` rather than dropped, because a typo in a reviewed
  file is exactly what its reviewer cannot see. The skill's new
  `references/ontology-review-prompt.md` is the other half: how to turn the 待人工判定
  items into a question list a business owner answers in five minutes, and the two
  write-back key forms (`关系:` / `键:`) the answers are filed under.
- `test_ontology_properties.py` states what no single rule case can: every entity,
  relation endpoint, constraint target and synonym counterpart -- table *and* column --
  appears in some `lineage.json`; every assertion carries a known tier and non-empty
  evidence whose task, statement and logic block dereference; the document is a function
  of the corpus, not of the order its files were walked in; and every table/column
  reference in a card's ontology sections resolves. The golden now pins the ER-bearing
  `ontology.md` and three merged cards beside `ontology.json`.
- The distribution boundary line in both READMEs now reads "parser + versioned contracts
  + contract-derived artifacts (including the corpus-level derivations: glossary /
  tables / ontology)". The corpus artifacts merge facts across tasks, which the old
  wording ("contract-derived renderers") did not cover, and every merged assertion still
  carries its source and its evidence.
- `scope-lineage ontology` turns a corpus into an **ontology candidate**
  (`ontology-json/1`). The table cards say what each table is; the ontology says how the
  tables relate, and it says it with the honesty the rest of the layer is built on: every
  assertion carries one of four tiers (`proven` written in the SQL, `implied` provable
  from what the SQL does, `hypothesis` assumed by an author and never proven, `conflict`
  two tasks disagreeing) plus the task, statement and logic block it was read from.
  Entities carry candidate keys (what a producer proved and what a consumer assumed, side
  by side and never merged into a "primary key"), multiplicity evidence, partition
  columns, attributes with their observed roles and synonyms. Relations come from JOIN key
  pairs -- grouped by table pair so a key pair written over a UNION does not become a
  dozen invented keys, and a CTE side pierced to its physical table with the path
  recorded -- and from UNION branch alignment. Cardinality reads a dedup before a JOIN as
  proof that the table under it holds many rows per key, a direct JOIN onto a physical
  table as the author's assumption, and another task's proven write key as the one fact a
  single statement can never reach. Constraints publish not-null (as a hypothesis, with
  the note that the task discarded the NULLs), value sets (`complete` only for a closed
  `IN` list or an exhaustive CASE), partitions and unique-per-key. `--tables` /
  `--glossary` reuse documents you already built; without them both are built in memory
  over the same corpus, byte for byte the same. No business name, no class hierarchy, no
  OWL/SHACL file: `build_ontology` and `render_ontology_index_markdown` join the public
  API, and the [guide](docs/en/ontology-doc.md) has the slots.
- A fan-out under a metric's own aggregation is no longer invisible. Once a metric anchors
  to its aggregating scope, the grain path starts there and follows driving inputs only --
  so a lookup that scope joins in, and every JOIN inside it, was judged by nobody although
  duplicating those rows inflates every number the anchor aggregates.
  `fan_out_risks[].path` gains `anchor` for exactly that subtree, judged by the same
  three-state verdict, listed in `semantic.md` under 影响指标取值的关联 beside the
  argument path, and (like the argument path) never allowed to cost the statement its
  keys: it changes a value, not a row's identity.
- `metadata_coverage.glossary` gains `enumerable_total` / `enumerable_confirmed`, and the
  A2 coverage ratio is taken over them. `values_total` counts every constant a column was
  compared against, which is the right denominator for "how much did we observe" and the
  wrong one for "how much is still unexplained": a batch date, a row limit and a `= 0`
  guard are not business vocabulary and no owner will ever confirm them, so a real corpus
  read as permanent failure. An enumerable code is a physical column's literal, seen in a
  `filter_eq` / `filter_in` / `case_then` / `union_constant` / `constant_projection`
  context, not shaped like a date, and -- when it is a bare number -- written as an `IN`
  member, a CASE label or a projected constant rather than only pinned by `=`.
- A confirmed code now reaches the line it is written on. A warehouse keeps most of its
  business codes in `WHERE product_code IN ('01','07')`, in a join's extra condition and in
  a CASE's condition, while `fields[].value_domain` hangs off an output column -- so a
  corpus could confirm seventeen codes and the task's document would explain four fields.
  `describe --glossary` now also fills `rules[].value_meanings[]`: every code a rule pins
  a column to, attributed exactly as the dictionary attributes it (a table name only where
  one rule field carries it, a scope-level reference otherwise, and a scope-level
  reference only against entries this very task observed), `meaning` null while nobody has
  answered. `semantic.md` gains a 取值含义 column in the rule table, and a restated filter
  or join ends in `（取值：'01'＝消费贷）`. A human-confirmed term travels too:
  `inputs[].used_columns[].term_meaning` beside the column's own comment, and
  `fields[].term_meaning` only where the field has no target comment -- with its own
  `- 术语：` line, because a term is not a comment and never fills that slot.
  `metadata_coverage.glossary` now counts both halves and their deduped union
  (`values_total` / `rule_values_total` / `field_values_total`), and
  `confirmations.rule_values_confirmed` counts the rule layer apart from the field layer.
- A constant the SQL projects into one column is no longer published as a value of a
  column that merely reads it. A metric's chain legitimately contains the UNION branch
  step that writes `'contract' AS data_source` -- it is how the `SUM(CASE WHEN
  data_source = ...)` gets its flag -- and attributing every `constant` step to the
  chain's target column published those codes as values of a `decimal` amount. Each
  constant step is filed under its own `output_field`, promoted to the target column only
  while every downstream step carries it through unchanged (`DIRECT` / `UNION`). The
  describe-side declared-type guard (`'Y'` is not a value of a `decimal(15,2)`) now also
  runs where the dictionary is collected, so a corpus cannot publish the wrong fact in
  the first place.
- `glossary --template` asks about code columns instead of switches. The old ranking put
  closed sets first and then counted observations, which filled a real corpus's first
  page with `Y` / `N`, `1` / `0` and scope-level columns. The form now takes physical
  columns only, drops switches, bare numbers and date-shaped literals, skips any column
  left with fewer than two values, and ranks what is left by column -- distinct values,
  task counts, whether an `IN` list or a `CASE` puts the column in enumerated position,
  and whether its comment reads like a code column's (a ranking clue, never a meaning).
  The markdown says how much it stepped over: `排除了 N 个开关/数字/日期型取值与 M 个
  scope 级列`. `--out` stays required, and the refusal now names the reason.
- One unreadable `lineage.json` no longer ends a whole corpus run. `describe`, `render`,
  `glossary` and `tables` share one input walk, and a truncated or half-written document
  used to raise out of `main` -- hiding every other task in the tree behind the one input
  the reader cannot fix. A directory now skips that file, names it on stderr and counts it
  as `skipped_unreadable=N` in the run summary; a file the user named by name is one error
  line and exit code 2. The same guard covers each document's sibling `diagnostics.json`,
  and `--metadata-patch` reports a `tables` / `columns` section written as a list instead
  of raising an `AttributeError`.
- A value domain no longer travels between two tables that share a column name. The output
  route of `fields[].value_domain` was indexed by the bare column name, so every CASE label
  any task ever wrote into a `status` was published as a value of every other task's
  `status`. It is keyed by target table (normalized by the dotted-suffix rule) and column
  now; a CASE inside a CTE, which names no table, still speaks to the column it produces in
  its own statement.
- A fan-out on a metric's **argument** path no longer costs a statement its keys. It
  duplicates the rows a `SUM` reads -- a wrong value -- without duplicating a row of the
  output, so `candidate_keys` / `key_confidence` are decided from the `path: "grain"` risks
  alone. The argument risk is still published; a `GROUP BY` whose own path is clean now
  reads `proven` instead of `none`.
- A projection the author did not alias is no longer reported as an alias/DDL column
  mismatch. `SELECT a, 0, current_date()` bound positionally leaves sqlglot's `_col_N`
  placeholder in `parsed_column`, and comparing that string to the DDL name accused every
  statement writing a constant of putting data in the wrong columns. The contract's
  `name_is_generated` decides where it is published, the placeholder shape where it is not.
- `describe --glossary` validates the document it was given: a missing or unreadable file
  exits 2, one that does not declare `doc_format: "glossary-json/1"` exits 1. Handing it
  `glossary.overrides.json` -- the neighbouring line in every runbook -- used to be accepted
  silently and produce a profile with no value domains, which reads like a corpus that
  observed nothing.
- Table-name suffix merging stops at the bare name. `ods.t` and `dwd.t` are two tables, and
  one script that wrote an unqualified `t` used to merge every `<db>.t` in the corpus into a
  single card -- publishing one table's producer as another's. A bare name now joins a card
  only when exactly one qualified table matches it; when several do it gets its own card
  carrying the new `ambiguous_bare_name` finding.
- `related_metadata.output_tables[].metadata_complete` answers about the columns rather than
  about the lookup. A target description that knows the table but agrees with none of the
  written column names leaves `column_details[]` empty, and empty was published as
  `metadata_complete: true`. It is `false` now, `metadata_source` still names which side
  answered, and the additive `metadata_note: "no_output_column_matched"` separates "the DDL
  was read and matched nothing" from "nobody supplied metadata".
- Comment redaction stops masking 15- and 18-digit serial numbers as ID numbers. Length was
  never the shape: an ID number carries a six-digit region code that does not start with a
  zero followed by a real birth date, and a run whose middle digits are not a legal date is
  left as the author wrote it.
- `describe --tables` decides a JOIN's fan-out in one place. The table-card proof used to be
  applied after the profile was finished, so there were two implementations of "is this JOIN
  safe" and everything the build derives from the shape -- a field's `candidate_key` role,
  the `inferred_items` counts -- still saw the answer from before the card.
  `build_semantic_profile(..., table_cards=...)` is now the only path, and
  `apply_table_cards` folds in the narrative only.
- Stop calling a task instance's own date a governance problem. `confidence.findings[]`
  now carries a `severity`: `warn` for the leads somebody has to act on, `info` for the
  facts that need no action -- `hardcoded_date_literal`, `partition_literal_mismatch` and
  `table_comment_missing`. Section 6 lists only the `warn` ones and counts the rest in a
  single 「信息项：N」 line, so the one lead that matters is no longer buried among five
  that need nothing. A metric's date filter pinned to a day-shaped literal reads
  `kind: "instance_date"` and renders as 「实例日期 20260814」, the two sides of a metric
  disagreeing now state which way round they go (「另一侧取前 1 日」) instead of being
  scored as a defect, and section 1 publishes the days themselves as
  `task.instance_dates[]` and a 取数日 line.
- `scope-lineage glossary --template <path.md>` writes the 取值含义 fill-in form the
  profile's open-questions list used to ask one code at a time: the markdown a person
  fills in plus the same-named `.json` that `--overrides` reads straight back. It ranks
  proven closed sets first, then by how much of the corpus rests on the value, and leaves
  out match patterns, day literals, bare numbers with no enumerated context and anything
  already confirmed; `--template-top` (default 20) caps how many values it asks about. An
  overrides key whose meaning is still an empty string is now counted under
  `overrides_applied.blank` and skipped, rather than written in as a confirmed empty
  meaning.
- Profile prompt: the open-questions list drops from 15 items to **5**, and asks only what
  can change a number or a meaning -- column-position mismatches, a comment that contradicts
  the derivation chain, an unproven key under a fan-out risk (asked once for all of them),
  and misnamed fields. Whether a hardcoded date is substituted by the scheduler, what a code
  means, and whether a key is unique in business terms are no longer asked at all; the
  overflow candidates and every value still missing a meaning go to a new appendix A2b that
  points at `glossary.overrides.template.md`.
- Stop the value dictionary from lending a column somebody else's values. A target column's
  `value_domain` now holds only what that column itself outputs -- a CASE's THEN / ELSE
  labels, a UNION or plain constant projection -- plus the `=` / `IN` observations of a
  source column the value reaches it from unchanged at *every* step (the field's own
  transform and that source's, both `DIRECT` / `UNION`). A CASE **condition**'s constant
  belongs to the column being tested, so `WHEN flag = 'N' THEN amount` no longer publishes
  `'N'` as a value of the amount column, and a numeric or temporal target column admits
  same-typed literals only. `closed_set` became the **column's** verdict rather than each
  value's, so one field can no longer read "this value is proven closed, that one is not"
  out of a single exhaustive CASE; it is `true` only where that column's own last-step CASE
  is exhaustive or a pass-through source carries a closed `IN` list. Values are stored in
  one spelling -- `value` with the SQL quotes stripped, the author's literal beside it in
  the new `sql_literal`, which is what the markdown and the overrides examples show, while
  an overrides key may still be written either way.
- Let a table card decide a fan-out. One statement can never prove a physical table unique
  by its join keys, so a JOIN onto one stopped at `unknown` even where the same document's
  `inputs[].card` already carried another task's proof that the table is written one row
  per exactly those columns. `describe --tables` now re-decides such a risk from the card
  (`status: "safe"`, a reason naming the producing task, and `basis: "table_card"`) and
  recomputes `candidate_keys`, `unexposed_keys`, `key_evidence` and `key_confidence` with
  it; a card offering only candidate keys says so in the reason and caps the whole claim at
  `candidate`. Without `--tables` nothing changes, byte for byte. An input card whose
  producer could not decide its own grain now says so by name instead of opening with
  「未知」, which read as a missing value beside 「本语料内无生产任务」.
- Keep commented-out SQL out of a field's meaning. A `--` comment whose body parses into a
  SQL shape and carries an ASCII SQL word (`cast(null as string) as x`) records what the
  code used to do, not what the column means, so it no longer reaches
  `fields[].sql_comments` or the `；注释：` tail of the field's sentence; the verbatim text
  stays in the contract's own `comments`. Anything the test cannot prove is SQL stays a
  note.
- Profile prompt: the semantic card's length cap scales with the number of input tables
  (`600 + 40 × max(0, inputs − 3)`, capped at 900) so the mandatory coverage and the word
  limit stop contradicting each other on a multi-input task; warning counts are stated to
  be the union of `statement_diagnostics[].warnings` and the top-level list, because an
  empty top-level array is not "no warnings"; and the `- 证据：` line of an open question is
  exempted from the "no structural words in the body" rule, since it is a pointer for the
  reviewer rather than a sentence for the business owner.
- Close the loop on the open-questions list: an answer now comes back as a fact instead of
  being asked again. New `metadata-patch/1` file -- `{"tables": {"db.t": {…}}, "columns":
  {"db.t.col": {"comment": …}}}`, the same vocabulary rich JSON metadata uses -- carries the
  comments a human confirmed, without writing to anybody's catalog. `parse --metadata-patch`
  (repeatable) applies it to each statement document on its way to disk and
  `describe --metadata-patch` applies it in memory to a `lineage.json` already written, so an
  answer lands without re-parsing a corpus; both go through one function, so the two paths
  produce a byte-identical `semantic.json`, `lineage_digest` included, and the artifact on
  disk is never rewritten by a derived view. Every patched entry says so -- `comment_source:
  "patch"` on a column (in `related_metadata` and in the `field_usage` mirror),
  `table_metadata.patch_applied: true` on a table -- and a key that matches no table or column
  is reported as `unmatched`, never dropped. The semantic view sources every comment it
  publishes (`fields[].target_comment_source`, `inputs[].comment_source`, each absent when
  there is no comment to source) and counts what has been answered in
  `confidence.confirmations` (`values_confirmed` / `terms_confirmed` / `columns_patched` /
  `tables_patched`, always present) and `confidence.metadata_coverage.patch`. The skill gains
  `scripts/confirmations.py apply <business_profile.md> --by <name>`, which reads the answers
  the business owner wrote on each item's new `- 答案：` line and routes them by the item's own
  回写目标 line -- `术语` / `值域` into `glossary.overrides.json`, `字段注释` / `表注释` into
  `metadata-patch.json` -- merging without ever overwriting an entry somebody already
  confirmed, skipping and counting unanswered items, and writing nothing under `--dry-run`.
  The profile prompt must no longer generate a `Q` for an item the skeleton already shows as
  confirmed; those move to appendix A2a, and the field dictionary's confidence column reads
  `事实（已确认）`.
- Say what a table *is*, not only what columns it has. Rich JSON metadata carries table-level
  facts -- a readable/Chinese name, a description, the business domain and its path, the
  project and its code, the owner, the storage layer, the physical type and whether the table
  is partitioned -- and the loader dropped every one of them, so `related_metadata` never
  published a table-level fact and table cards had no table comment to show. They now travel end to end: one vocabulary-neutral
  normalizer reads them from a rich JSON document, a rich JSON directory, the aggregate
  `{"tables": […]}` shape, the `{"db.table": {…}}` shorthand and the target table's own
  DDL/Schema export (`TargetTableMetadata.table_detail`), into `SchemaMap.table_details` and on
  into `related_metadata.input_tables[*].table_metadata` / `output_tables[*].table_metadata`
  (an open, additive object -- see `lineage.json` §12.2). `--schema-fallback` fills facts the
  authoritative source lacks *per fact*, never overriding one it has. The semantic view reads
  the comment as `table_name_cn` → `table_desc` → `comment` → `table_comment`, `inputs[]` gains
  `domain` / `project` / `owner` / `layer` (always present, `null` when the metadata is silent),
  `task` gains `target_table_domain` / `target_table_project` / `target_table_owner`, section 1
  names the target's business placement, and a field summary's source note can finally fall back
  to the table's comment. Table cards gain the same four facts, a real `coverage.table_comment`,
  a 业务域 column in `tables.md` and a 业务归属 line in each card's section 1. Privacy is part of
  the rule, not an aside: any value containing `@` is refused wherever it appears (the export's
  `tbl_pic` contact address among them), and timestamps and quality rates are not table facts.
- Answer "what does `'PAID'` mean" with evidence instead of a guess. New
  `scope-lineage glossary --lineage <corpus> --out <dir>` aggregates a corpus into
  `glossary.json` (`glossary-json/1`) and `glossary.md`: `terms[]` merges column comments
  across tables by column name, keeping two different readings of one name side by side as
  a `conflict` rather than deciding for the authors; `values[]` collects every constant the
  SQL compares a column against -- `filter_eq` / `filter_neq` / `filter_in` / `filter_rlike`,
  a CASE's `case_condition` and `case_then`, `union_constant` / `constant_projection`
  projections and a JOIN's `join_condition` -- with the tasks and evidence ids behind each;
  `parameters[]` keeps `${bizdate}` and `date_sub(current_date(), 1)` out of the value list,
  because a substitution is not a value. `closed_set` is claimed only for an `IN` list or a
  CASE whose THEN and ELSE are all constants, and only when the corpus's claims agree -- an
  observed set is a floor, not a ceiling. A regex pattern stays whole rather than being split
  on `|`, and a value is attributed to a physical table only when exactly one of the rule's
  fields carries that name, otherwise it is published as a `logical` scope-level reference.
  `meaning` has exactly two sources: a reviewed `--overrides` file (`{column: …}` and
  `{column='VALUE': …}`, qualified or bare, with unmatched keys reported under
  `overrides_applied.unmatched` rather than dropped) and `meaning_candidates`, which are
  comments that *literally* contain the value (never a value shorter than two characters).
  `describe` consumes it: `fields[].value_domain[]` carries `{value, kind, seen_in,
  closed_set, meaning}`, `semantic.md` section 5 gains a `- 取值：` line, and
  `confidence.metadata_coverage.glossary` counts `{values_total, confirmed, candidate}`.
  Without `--glossary` the value domain still appears, holding only what that one statement
  proves with every meaning `null`; only a *confirmed* meaning is ever appended to a field's
  one-sentence summary. Public API: `build_glossary`, `render_glossary_markdown`. Documented
  in `docs/{zh-CN,en}/glossary-doc.md`.
- Publish what a *corpus* knows about a table, which no single task can say. New
  `scope-lineage tables --lineage <corpus> --out <dir>` builds one semantic profile per
  task and merges the producing and consuming sides of the same table into
  `tables.json` (`tables-json/1`), a `tables.md` index, and one `tables/<db.table>.md`
  card per table: what the table is, what one row represents (the producing statement's
  own grain, keys and key confidence), its columns (the union of written fields and read
  columns, with per-usage consumer counts), who writes it with what partition and
  cadence, who reads it and how, and four governance findings -- `multiple_producers`,
  `producer_key_conflict`, `never_consumed_in_corpus`, `never_produced_in_corpus`. Names
  differing only in catalog qualification are one table (the dotted-suffix rule the query
  helper uses), with the most qualified spelling as the primary name and the rest under
  `aliases`; session-scoped relations and `directory:` writes never become a table.
  `describe --tables <tables.json>` then lets a task profile cite the corpus:
  `inputs[].card` carries the upstream task's grain sentence, candidate keys, key
  confidence and cadence, `task.downstream_consumers` names who reads the target table,
  and `confidence.metadata_coverage.table_cards` counts how much of the input side a card
  could answer. Without `--tables` those three keys do not appear and `semantic.json` /
  `semantic.md` are byte-identical to before. Public API:
  `build_table_cards`, `render_table_index_markdown`, `render_table_card_markdown`,
  `apply_table_cards`, `table_card_filename`. Documented in
  `docs/{zh-CN,en}/tables-doc.md`.
- Carry the SQL author's own words into the contract. The statement document gains
  `statement_comments[]` (the header block, always present so an empty list can mean "this
  statement has none"), and `scopes[].outputs[].comments[]` /
  `scopes[].logic_blocks[].comments[]` appear where the author wrote one. Quoted strings
  and backticked identifiers are not scanned, so `WHERE note = '-- not a comment'` stays
  data. Task metadata is carried too: a task JSON's `meta` becomes the 2.0 top-level
  `task_meta` under neutral key names, every value a string or `null`, unknown keys
  ignored -- and **`owner_email` excluded by name**, since a person's contact address
  explains nothing about the data and artifacts travel between systems. `parse
  --strip-comments` drops the comments entirely, including the inline copies inside
  rendered expressions, for the cases where a comment must not leave the machine; the
  public `parse_task_lineage(..., task_meta=, strip_comments=)` exposes both.
  `describe` consumes all of it: `task.header_comments` and `task.meta`,
  `fields[].sql_comments` collected along the derivation chain,
  `rules[].sql_comments` and `stages[].actions[].sql_comments`, a
  `metric_spec.refresh` finally filled from the task's schedule instead of published as
  `null`, and `confidence.metadata_coverage.sql_comment_counts`. In `semantic.md` a
  comment is quoted with its own `SQL注释` label -- section 1 as a blockquote under the
  task-metadata line, section 3 at the end of an action line, section 4 as its own column,
  section 5 as a `- 注释：` line -- and never inside a code span, because a code span in
  that document means verbatim SQL. Documented in `docs/{zh-CN,en}/lineage-json.md` §18,
  `task-lineage-v2.md`, `input-formats.md` and `semantic-doc.md`. Since a comment is
  where a person writes down how to reach another person, contact details inside one are
  **masked by default**: an email becomes `<email>`, a mainland-China or international
  phone number `<phone>`, an 18- or 15-digit ID number `<id>`, in the collected
  `comments` keys, in the inline copy inside a rendered `raw_expression`, and in
  `task_meta.description` -- the rest of the sentence is kept, and the SQL expression
  itself is never rewritten. No key is added for it. It is shape matching, so it is
  neither exhaustive nor certain; `parse --no-redact-comments` publishes the text
  verbatim, and `--strip-comments` remains the complete switch.
- Close six determinable gaps an Agent hit while writing a business profile from the
  skeleton. `metric_spec.unit.hint` now reads a date difference's own unit -- `DATEDIFF`
  is `天`, `MONTHS_BETWEEN` is `月`, `UNIX_TIMESTAMP(a) - UNIX_TIMESTAMP(b)` is `秒` --
  recursively through a MAX / MIN / AVG / SUM wrapper. A new `nondeterministic_function`
  finding names the fields and rules whose value follows `CURRENT_TIMESTAMP` /
  `CURRENT_DATE` / `NOW()` / a bare `UNIX_TIMESTAMP()` / `RAND` / `UUID` instead of the
  data date, so a backfill of an old day does not reproduce it; the metrics among them
  carry `metric_spec.time_dependent` and say so on the card's 时间范围 line. A column
  pinned to two different literals across the grain and argument paths marks both
  `time_range[]` entries `mismatch`, the markdown states the gap in days when both are
  written as plain days, and the `partition_literal_mismatch` finding's `evidence[]` now
  points at the affected metrics' mapping chains. R7's `driving` role reaches below ROOT:
  a physical table that is a non-ROOT scope's own FROM item is driving when that scope
  sits on ROOT's driving path or supplies ROOT's GROUP BY keys, so a table every grouping
  key comes from is no longer labelled `enrich`. `fan_out_risks[]` gains a `path` and now
  also judges the JOINs on a metric's argument path -- they leave the row count alone and
  inflate the number instead -- which `semantic.md` section 2 lists under its own
  「影响指标取值的关联」 heading. Section 6 points at the `warnings.md` that
  `scope-lineage render` writes, since `describe` does not write one. Documented in
  `docs/{zh-CN,en}/semantic-doc.md`.
- Give every metric field a definition card. `fields[].metric_spec` publishes the seven
  slots a reader asks a number for -- what is counted (`subject`), over which dates
  (`time_range[]`), under which conditions (`inclusion[]`), aggregated how
  (`aggregation`, with each GROUP BY key's target column), in what unit (`unit`), what a
  missing value becomes (`null_handling`), and how often it refreshes (`refresh`, always
  `null` until the contract carries task metadata) -- plus `post_aggregation[]` and the
  evidence ids each slot was read from. It appears on `measure` / `event_time` fields and
  on any field whose chain crosses an aggregate step. Every slot is read along the
  *aggregation path*: the aggregating scope and the scopes its FROM item descends into, so
  a filter sitting on a bypass JOIN's right side narrows that lookup and never the metric,
  and a slot the path cannot prove is published empty or `null` rather than filled with a
  plausible sentence. `semantic.md` section 5 renders the card as a fixed seven-line block
  under each metric field's one-sentence meaning, and the full field list gains a `口径`
  column compressing the call and the time range. Documented in
  `docs/{zh-CN,en}/semantic-doc.md`.
- Add `scope-lineage describe`: a deterministic task-semantic skeleton derived from the
  contract, written as `semantic.json` (`semantic-json/1`) and its rendering `semantic.md`
  (`semantic-md/1`) beside each `lineage.json`, the same input handling as `render`
  (one file or a tree, `--out` mirroring, sibling `diagnostics.json`, statement and task
  documents), plus `--format json,md` and `--sections` (the seven fixed sections, with
  `fields_table` keeping section 5's table without the per-field subsections). It answers
  "what does this task do, what does one output row represent, what does each field mean":
  output shape and grain with per-JOIN fan-out risk, the stage-by-stage processing chain,
  a recursive grain walk that pierces window, projection and JOIN layers down to the scope
  that sets the row count (`grain.basis` adds `distinct`, `grain.via_scopes` records the
  whole path, `grain.keys[]` holds one *logical* key per GROUP BY / PARTITION BY item with
  the physical columns it pierces to, `candidate_keys[]` names the **target columns** those
  keys are written to, and `output_shape.key_confidence` says whether the key set is
  `proven`, `proven_unexposed` (proven keys the target never receives, so its columns
  cannot identify a row), a `candidate`, or nothing the structure proves),
  a flat rule list, and per-field semantics carrying the target column's own comment. Every
  line is tagged `SQL事实` / `元数据事实` / `结构推断` with an evidence id back into the
  contract; business entity naming, business table types, and column-name guessing stay out
  of Core by design (an Agent generates the business profile from
  `skills/scope-lineage/references/semantic-profile-prompt.md`). Documented in
  `docs/{zh-CN,en}/semantic-doc.md`.
- Make the semantic skeleton say what the SQL wrote, not what it pierces to. A GROUP BY
  item and a JOIN key are now named logically: an aggregate reads "按 segment 分组聚合"
  rather than naming the four physical columns one key fans out to across a UNION, and a
  join states its key once (`rules[].key_pairs[]` is the scope-level short form
  mapping.md's section 6 already uses, with the pierced cross product beside it under the
  new `physical_key_pairs[]`); the physical fact stays in `actions[].fields[]`, and the
  fan-out proof still compares physical key sets. Adds the `derive` action for the plain
  expression derivations (`a - b AS delta`) that are not logic blocks and were therefore
  invisible in `stages[]`, the governance finding `alias_position_mismatch` (a positional
  write whose SQL aliases disagree with the DDL columns at those positions — Core counted
  them, nothing said so), `derivation[].branch` for the steps that happen inside a UNION
  branch, and a `fields[].summary` that groups those branches as the alternatives they are
  instead of chaining them with "再". Restatements now recurse into a call's argument
  (`MAX(DATEDIFF(a, b))` reads as a maximum *of a date difference*), builtins that
  `scope/function_catalog.py` does not list (`HOUR`, `RANK`, `LAG`, …) are no longer
  reported as "UDF 黑盒" — sqlglot's own grammar is the whitelist — and `generated_sources`
  render as `常量 'F_00'` instead of a Python repr. `confidence.inferred_items` is now
  counted by path pattern. In `semantic.md`, folded stage groups carry every member's
  topological number, a scope's derivations fold past eight, same-shaped rule families
  (identical once numeric literals become `N`) fold into one templated row, runs of
  value-carrying derivation steps fold into one line, and a source-boundary line that
  repeats the stage's own inputs or the previous stage's is dropped. `semantic.json` still
  folds nothing.
- Export `build_semantic_profile` and `render_semantic_markdown` from the public API, next
  to the mapping renderers.
- Carry the target table's own column comments and types into `lineage.json`. When
  `--schema` does not know the target, `related_metadata.output_tables[*].column_details[]`
  now falls back to the DDL/Schema export supplied through `--target-ddl-metadata`
  (restricted, as on the schema path, to the columns the statement actually writes), and
  the entry reports `metadata_complete: true` instead of describing a fully supplied run
  as metadata-free. Table-level `full_table_name`/`source_file`/`structure_source` travel
  in `table_metadata`. The additive key `metadata_source` (`schema` | `target_ddl`, absent
  when neither side described the table) names which input answered, so a null comment and
  an authoritative empty one are no longer the same document. `--schema` stays
  authoritative when it knows the target: the two descriptions are never interleaved.

## 0.2.6
- List, under the mapping.md section 2 table, the predicates applied to each source
  table: the contract's AND-split WHERE conjuncts and the non-key part of JOIN ON,
  regrouped by physical table, each line naming where it occurred
  (`WHERE @ <scope>` / `JOIN ON @ <scope>`; the same predicate repeated across scopes,
  as in every branch of a UNION, is one line listing up to three occurrences or
  `等 N 处`). A predicate on an intermediate result's
  column is attributed to a table only through a DIRECT single-source pass-through
  (annotated `经 <scope>.<column> 直传`); window, aggregate, UNION and expression
  columns are never guessed and are listed separately, subquery-internal references
  stay with the subquery's own WHERE, cross-table predicates appear under every table
  they touch, and HAVING stays in section 6. Renderer only — `lineage.json` is unchanged.

## 0.2.5
- Stop reading `COUNT(*)` as "uses every column". Source-free row-count/row-position
  expressions (`COUNT(*)`, `COUNT(1)`, `ROW_NUMBER()`…) now emit source refs marked
  `rowset: true` — a row-set dependency that reads no columns — instead of star refs
  indistinguishable from the unexpandable-`SELECT *` fallback. A task reading a handful
  of fields from a wide table no longer reports every column as used, end-to-end lineage publishes
  `rowset_sources` instead of fabricated `column='*'` physical reads (matching the
  expression-resolution layer it used to contradict, `mixed` when combined with real
  columns), and literal aggregates such as `SUM(1)`/`MAX('x')` fall through to their
  established generated classification instead of gaining row-set stars.
- Split mapping.md section 2 into honest columns: `表列数（元数据）` (the table's full
  schema width, from the new additive `related_metadata` key `table_column_count`) and
  `使用列数` (the used subset — previously the only number shown, under a header that
  claimed to be the table width). Tables referenced only through row-set dependencies
  keep their metadata entry with zero used columns.
- Report the exact difference count in the differential comparison harness: the
  tree walk was capped at 40 and a run silently presented an 88-difference change as
  "41 differences", dropping whole categories from the report.
- Add a `trace` subcommand to the bundled lineage query helper: join tasks by table
  name across an artifact corpus and walk N hops upstream and/or downstream, each edge
  citing the task and artifact that proves it. First run writes an incremental routing
  index at the corpus root (refreshed by file fingerprint; a disposable cache — the
  artifacts stay the single source of truth). Hive-style and catalog-qualified names
  for the same table are joined by dotted-suffix equivalence at every hop, `chain` and
  `impact` gain the same under-qualified fallback, and cycles (MERGE self-references,
  mutually fed tables) are reported once per direction.

## 0.2.4
- Add a pre-parse metadata coverage gate: `scope-lineage parse --metadata-preflight`
  reports every referenced table missing from the supplied schema (with the tasks
  referencing it), writes a deterministic `metadata_gaps.json` manifest into `--out`,
  produces no lineage artifacts, and returns non-zero when gaps exist — so chaining
  `preflight && parse` stops for a decision before parsing with incomplete metadata.
  A normal batch parse that finds gaps writes the same manifest next to its artifacts
  and prints a pointer. Coverage aggregates the per-task
  `diagnostics.metadata_coverage` fact; nothing derives it a second way. Motivated by
  two investigations in a row where an incomplete schema produced AMBIGUOUS
  attributions that were first mistaken for parser or SQL defects.
- Cover unbound anonymous projections in field mapping chains. `end_to_end_lineage`
  emits an entry for every output the statement writes, but the chain layer skipped
  outputs whose name is not a reliable target column (a generated `_col_N`, a purely
  numeric alias), so mapping.md showed a section-4 row with no section-5 steps. Chains
  now cover exactly the population end-to-end covers, with `final_output_fields` left
  empty rather than fabricating a target column; section-5 titles render such fields as
  `（匿名投影，未绑定目标列）` / `（未绑定目标列）` instead of composing a physical
  field id the target table never declared. A new additive contract key
  `name_is_generated: true` (on end-to-end entries and chains, present only when true)
  says the published name is a parser-generated placeholder — a fact that previously
  never left the parser, so consumers could not tell `_col_6` from a real column of
  that name. Documents containing such outputs renumber later `mc:NNN` ids.
- Add contract invariant validation: `validate_contract_invariants` checks that
  independently derived layers of one document agree with each other — chain-layer vs
  end-to-end trace completeness, physical sources vs `source_tables` containment,
  sentinel-value semantics (every rule measured over the full corpus, and the sweep
  demonstrably reports the pre-fix AMBIGUOUS defect and nothing else). A new
  `scope-lineage validate --lineage <file|dir>` command audits existing artifacts with
  schema + cross-reference + invariant checks in one pass, and an architecture test
  keeps the whole example/golden corpus at zero violations so the next cross-layer
  contradiction fails a test the day it is introduced.
- Mark field mapping chains rooted in an `AMBIGUOUS` ref as `trace_status: "incomplete"`
  (with an `ambiguous_unqualified:<column>` missing reason), matching the end-to-end layer
  that already reported `trace_complete: false` for the same field. Previously a chain whose
  expression expansion resolved through sqlglot's guessed qualification claimed completeness
  for a field whose root attribution was never proven — the two layers of one document
  contradicted each other. mapping.md now also explains the sentinel instead of rendering it
  like a table: the section 6 input list labels it `AMBIGUOUS（⚠ 裸列多源歧义）`, and the
  section 7 diagram styles the node amber with a matching legend entry.
- Annotate joins that read the statement's own target table with
  `join_relation_detail.target_self_reference`. When both the target partition and the
  reference's partition predicate are literal dates the day offset is stated and proven
  (`partition_offset_days`, a negative offset being the classic carry-forward shape);
  otherwise the reference stays `offset_proven: false` rather than guessed. mapping.md
  section 6 renders the annotation under the join.
- Add a `lineage_digest` key to the mapping.md front matter: a 16-hex content digest of the
  source lineage document. Same input still renders byte-identically; a consumer recomputes
  the digest (`lineage_document_digest`) to confirm which `lineage.json` a document came from.
- Use Chinese list punctuation consistently in scope profile summaries (`、` between table
  names, spaced `等 N 张物理表`), matching the rest of the rendered documents.

## 0.2.3
- Split join equality keys at every hop of a chained self-join. The left side of each hop now
  matches any alias already joined ahead of it, not only the first FROM alias, so multi-level
  hierarchy joins keep per-hop key pairs instead of degrading to unsplit verbatim conditions.
  Joins whose keys genuinely cannot be split (expression-level conditions, `ON TRUE`) now emit
  a `join_keys_not_split` warning instead of leaving the gap silent.
- State the grain on every mapping.md transformation step as `粒度=changed/preserved/unknown`.
  A provably preserved grain and an unknown one were both rendered as no label; the three
  contract values now stay distinguishable, within the existing step-line grammar.
- Count parse warnings per type in mapping.md section 9 instead of one undifferentiated
  "advisory" total, and mark section 8 as declared scheduler dependencies — with a fixed note
  pointing at sections 2/4 for actual lineage consumption and one task per line.
- Keep the scope-graph mermaid diagram readable in dark themes by pinning explicit text colors
  with the light node fills, and add a legend line. Render partition specs as JSON instead of a
  Python dict repr, merge the section 6 input line when all inputs are physical tables, and
  label the binding summary count as corrected columns.
- Keep lineage uncertainty consistent across diagnostics, mapping chains, statement-level
  end-to-end lineage, and task-level end-to-end lineage. A root-impact fact gap now marks only
  the target fields it can actually affect, rather than leaving statement views complete or
  making every field in the task incomplete.
- Complete several evidence-backed expression-resolution paths involving repeated aliases,
  lateral-view outputs, window arithmetic, and consumers revisited after a late expansion. When
  an expansion is declined by the capacity guard, diagnostics now report that precise bounded
  condition instead of a generic unresolved alias.
- Treat a parenthesized wildcard projection such as `DISTINCT(*)` as the same column set as
  `DISTINCT *`. It now expands through physical schemas, subqueries, and UNION branches instead
  of becoming a source-free expression or an unexpanded downstream wildcard.
- Distinguish unsupported statements from unsupported data changes in task analysis blockers.
  Read-only SELECT/UNION statements remain partial but report `unsupported_statement`; mutating
  DDL and unsupported row changes continue to report `unsupported_data_change`.
- Add repeatable `--include-glob` and `--exclude-glob` filters for directory parsing. The default
  remains fail-visible recursive JSON discovery, while callers with mixed export directories can
  declare the task-file boundary explicitly.
- Make the bundled lineage query helper read task diagnostic summaries accurately, stream the
  fields needed by `summary`, process corpus files one at a time, and bound chain expression
  previews by default. `--expanded` retains access to the full expression evidence.

## 0.2.2
- Reject task identifiers that could escape the requested output directory, normalize output
  collision checks, and keep task dependency source labels free of machine-local paths.
- Publish each task's `lineage.json` and `diagnostics.json` as one directory generation. A failed
  or interrupted replacement now leaves the previous complete pair available instead of exposing
  files from different parses.
- Validate cross-references inside every embedded statement document, including statement identity,
  index, scope graph, and column-source references, before writing either task artifact.
- Add privacy gates for repository text, commit messages, pull-request and release descriptions,
  and built distributions. Releases now start from a reviewed draft, require the private terms
  list, and publish only after the tag, archive, and public text checks succeed.
- Clarify the updated path, validation, and paired-write behavior in both documentation trees.

## 0.2.1
- `scope-lineage --version` reports the installed package version. Agent integrations
  (and any script) can now probe the version deterministically instead of inferring it
  from flag behavior.
- The repository ships an agent-neutral skill under `skills/scope-lineage/` -- metadata
  wiring rules, artifact reading paths, honesty rules, and a targeted extraction script
  (`query.py summary/chain/impact`) -- with a Claude Code plugin shell and native-install
  routes for Codex and other Agent Skills hosts. Delivered via git, deliberately NOT via
  this package: `skills/` and `.claude-plugin/` are excluded from the distribution and
  the boundary test enforces it. See the README's "AI agent integration" section.
- Docs caught up with 0.2.0 across the Chinese guides: contract selection is reframed as
  statement-level vs task-level reading, the contract references introduce themselves as
  the embedded statement shapes, and stale `write_lineage` / per-write output-directory
  examples are gone.

## 0.2.0
- **Breaking**: the task contract (2.0) is now the only output mode, and the standalone
  contract-1.0 artifact is removed in the same release -- the planned deprecation window
  collapsed when the sole downstream consumer confirmed its own retirement.
  `write_lineage` is gone from the API; the CLI accepts `--contract-version 2.0` only
  (the flag stays one release so a `1.0` request fails with a clear choices error). The
  statement-document SHAPE is not retired: every `statement_lineage` entry keeps it,
  `lineage.schema.json` / `diagnostics.schema.json` remain as its schemas, the converters
  (`to_lineage_dict` / `to_lineage_json` / `to_dict` / `to_json`) stay public, and the
  golden statement corpus now validates every embedded entry against that schema.
- **Breaking**: removed four facade exports with no remaining consumer
  (`build_end_to_end_lineage`, `build_scope_profile`, `materialize_schema`,
  `table_details_for_table`) after the downstream consumer's retirement was confirmed.
  Their implementations stay internal to the packages that own them.
- `render` / `render_mapping_markdown` accept contract-2.0 task documents and render one
  mapping section per statement, in `statement_sequence` order; a single statement
  document still renders as before. Unknown schema versions are rejected.
- **Breaking**: removed the v1-era result types `Column`, `ColumnRef`, `JoinKey`,
  `LineageResult`, and `Unresolved` from the public API. Nothing inside the package, the test
  suite, or the approved consumer surface referenced them; they predate `ScopeLineageResult`
  and had no producer. Consumers of the current parser entry points are unaffected.
- Fixed the internal-resolution pass rewriting settled outputs: a completed expansion
  (resolved, physical fields present) is no longer mistaken for a damaged one, so the
  fine-grained `scope_output_trace` provenance chain can never be collapsed by an extra
  resolution round. Golden artifacts are byte-identical.
- Internal restructuring, no artifact changes: the `_shared.py` grab-bag split into ten
  themed modules; the fact pipeline expressed as four named phases with convergence loops
  and a wiring guard test; a package dependency-direction architecture test now runs in CI;
  the `expression_resolution` payload is typed (`fact_protocols.py`) with a non-blocking
  pyright job. Deep imports of `scope_lineage.scope._shared`, `scope.types`, or
  `scope.sqlglot_config` (now `scope_lineage.sqlglot_config`) no longer resolve -- the
  supported surface remains the package facade.
- The task contract no longer strips column types and comments while handing its schema to
  per-statement parsing. `SchemaMap` carries them on an attribute, and a `dict()` copy kept
  the keys while silently dropping it, so every nested statement in a v2 artifact reported
  null type/comment for columns the v1 artifact of the same statement documented fully.
- **Contract:** v1 documents now carry the script-position join key to v2: an optional
  top-level `statement_id` (`stmt:NNN`, matching v2's `statement_sequence[].statement_id`
  for the same statement) and `statement_index`. `task_id` cannot serve as the key -- v1
  suffixes it by write ordinal, v2 by script position, so the same `demo#1` names different
  statements in the two contracts and matches silently. Absent when parsing starts from a
  caller-supplied tree, where the script position is unknown.
- `parse_scope_lineage` (the single-statement entry) no longer applies its
  "first write only" boundary silently. Writes beyond the first are recorded in
  `skipped_statements` with `category: additional_write_statement` (plus their
  `target_table`), an `additional_write_statements_not_modeled` warning names the targets,
  and the script's non-write statements are recorded the same way the plural entry always
  did. Previously a two-write script came back as the first write's document with nothing
  recorded -- undeclared data loss on a public API symbol.
- **Behavior change (CI exit codes):** an unexpanded `SELECT *` on ROOT is now a
  root-impact `projection_wildcard_unexpanded` fact gap in the statement document -- the
  same gap type the task level always emitted for the same condition. Pipelines gating on
  `--fail-on-root-gap` or `--quality-policy strict` that previously passed such artifacts
  now fail them; that is what those flags are for. The permissive default still exits zero.
- Self-joins keep their two sides apart in `join_relation_detail`: `left_alias` and
  `right_alias` no longer collapse onto the later alias, and equality conjuncts whose two
  refs resolve to the same table become `join_key_pairs` oriented by qualifier instead of
  falling into `condition_filters` as an apparent tautology.
- `write_task_lineage` now validates every nested v1 document in `statement_lineage`
  against the v1 schema before publishing; the v2 schema types them as bare objects, so
  the envelope validation never looked inside.
- A `directory:` target in a v2 task raises a `directory_targets_present` task-level
  warning: the entry lands in `final_table_states` like a table, and v1 already documents
  the exclusion rule on `target_table` while v2 said nothing.
- A trailing comment (`INSERT ...; -- done`) is recorded as `stmt_kind: COMMENT` instead
  of `SEMICOLON`, in both contracts; the category stays `empty_statement`.
- Docs: designated `statement_id` as the only cross-contract statement key; marked
  `metadata_coverage`/`analysis_status` guidance as contract-2.0-only (v1 diagnostics
  never carried those keys); stated that top-level v2 `end_to_end_lineage` is a
  final-state merged view not equivalent to v1's per-statement arrays (the nested
  documents are the equivalent surface); documented the `directory:` phantom-table
  exclusion in v2; and stated the consequence of writing both contracts into one
  directory (same file names, silent overwrite).

## 0.1.16
- MERGE assignment values now resolve in the scope their WHEN branch can actually see. Spark
  picks the name-resolution scope from the clause -- a MATCHED action sees target and source
  both, `WHEN NOT MATCHED` only the source, `WHEN NOT MATCHED BY SOURCE` only the target --
  while Core resolved every branch against the USING relation and took the branch label from
  the THEN action's type rather than from the clause. With two branch kinds those dimensions
  coincide; Spark has three. A `WHEN NOT MATCHED BY SOURCE` update published an edge to the
  *source* table, marked `trace_complete`, for a branch in which Spark cannot see the source at
  all. The same missing candidate set produced two further wrong answers under plain MATCHED,
  with no BY SOURCE anywhere: an unqualified name both relations expose was silently
  attributed to the source, though this project already publishes a rule against picking an
  arbitrary source, and a name only the *target* exposes was attributed to the source as well,
  so a column the source does not have appeared as its output with no diagnostic -- and writing
  the same statement with a subquery `USING` gave a different answer again. Unqualified names
  now go through the resolver the rest of the product uses, so ambiguity lands in the existing
  `ambiguous_unqualified` / `AMBIGUOUS` + candidates representation, an unknowable side in
  `unresolved_unqualified_no_schema`, and a source-qualified reference under BY SOURCE in
  `dangling_column_ref_dropped`. No new vocabulary was introduced. WHEN conditions get the same
  branch discipline.
- **Contract:** Spark has three WHEN clause kinds and the `merge_branch` enum names two. Rather
  than publish one of the two for a clause that is neither -- `not_matched` means "absent from
  the target, inserted from the source", the opposite of what a BY SOURCE clause writes --
  `merge_branch` is now omitted there and a new optional `merge_branch_qualifier` carries the
  kind, on every surface that already published `merge_branch`. A consumer keying on
  `merge_branch` drops such a write rather than misplacing it: missing beats wrong, but it is a
  silent omission, so a `merge_branch_not_representable` warning states why the label is
  absent, and `merge_when_index` is still emitted. Two surfaces published `merge_branch`
  without declaring it in the schema; both are declared now.
- `SELECT * EXCEPT (...)` no longer publishes the columns it excludes. The excluded column used
  to appear as a proven output field on every surface -- including `related_metadata`'s entry
  for the *target* table, where it invented a column the target does not have -- with no
  diagnostic. The exclusion is applied in one pass over the resolved scopes rather than at each
  expansion site, because a star is materialized in more than one place and which one runs
  depends on how the query was written rather than on what it means. Relatedly, a passthrough
  SELECT over a UNION is no longer unwrapped when its star carries an EXCEPT: such a star is
  not a passthrough, it drops columns, and unwrapping lost the exclusion the same way the
  surrounding code already warns other clauses are lost. Because this changes the projection
  count, positional target-DDL binding moves in both directions, and both are corrections:
  where the counts now match, binding applies where it previously bailed out; where they no
  longer match, the statement falls back instead of authoritatively binding a column the
  projection never produced. Spark's grammar allows exactly one star modifier; `REPLACE`,
  `RENAME` and `ILIKE` belong to other engines and are reported through
  `star_modifier_not_supported` rather than modelled, and `star_except_column_not_found` marks
  an exclusion naming a column the star does not produce.
- A deployment can declare the partition overwrite mode its clusters run with, via
  `--partition-overwrite-mode static|dynamic` (contract 2.0 only). `INSERT OVERWRITE TABLE t
  PARTITION(dt)` -- a partition spec with no value -- deletes either the whole table or only
  the partitions the write produces, and `spark.sql.sources.partitionOverwriteMode` decides
  which; the SQL cannot see it. Scripts rarely `SET` it, so v2 fell back to Spark's documented
  default of `static`. For a deployment whose clusters run `dynamic` that answer is not
  conservative but backwards: every daily overwrite of a partitioned table was reported as
  wiping the table's history, dropping the "came from this table's own prior state" edges such
  an overwrite in fact preserves. A `SET` inside the script still wins. **Contract:**
  `partition_overwrite_mode_source: "assumed_default"` used to imply "static was used"; it now
  means only "the script did not set it", and a new `partition_overwrite_mode_declared` carries
  the value actually applied, its *absence* meaning Spark's default. Consumers that only filter
  on the enum are unaffected. Separately, the rolling `SET` tracker no longer treats an
  unrecognised value as `static`, which had quietly converted the neighbouring Hive key's
  `nonstrict` into a real answer.
- The empty statement a `;;` leaves behind is recorded. sqlglot models the two empty shapes
  differently -- a bare `;` after a comment parses to a semicolon node, `;;` yields nothing --
  and v1 recorded the first while dropping the second. Statement indices count every position,
  so dropping the record left holes that no published field explained, in exactly the field the
  documentation points readers to for "what was ignored". The two shapes keep separate kinds,
  matching what the task document has published for both all along. Note that
  `skipped_statements` is a conditional key: a script with no skipped statements gains the key,
  while one that already had an entry gains an array element, so a consumer that counts entries
  sees a different number with no schema change to signal it.
- A MERGE `INSERT *` branch expands over the target's columns, not the source's, matching how
  Spark resolves a star action.
- A statement with no target binding says why, once, in both documents, so an absent binding is
  distinguishable from a binding that was never attempted.
- The session setting for quoted regex column selections is honoured: with it disabled, a
  backtick-quoted pattern is the literal column name it is in Spark, not an expansion over the
  columns it would have matched. The overwrite documentation was corrected in the same change.

- New `scope-lineage render` subcommand and `render_mapping_markdown` public API: render one
  statement's `lineage.json` (+ sibling `diagnostics.json`) into a `mapping.md` field-mapping
  document readable by people and parseable by machines. The document is a derived view of the
  contract, never a second source of truth: a flat front matter block, fixed line grammars
  (versioned as `mapping-md/1`) whose expressions always sit last on the line inside code
  spans -- so SQL literals containing separators cannot break parsing -- and contract ids
  (`mapping_chain_id`, `logic_block_id`, scope ids) as join keys back into `lineage.json`.
  Uncertainty stays explicit: incomplete traces, un-split self-join conditions, and a missing
  diagnostics file are all marked instead of being rendered as facts. Directory mode skips
  contract-2.0 documents with a count instead of failing. The `parse` subcommand still writes
  exactly the two contract files. Four golden cases were added alongside the existing baseline
  (directory target, self join, a non-empty lineage fact gap, separator-heavy literals); the
  rendered `mapping.md` for every case is byte-locked the same way the JSON contracts are.
  Parse-process warnings do not enter `mapping.md`: a statement that has any renders a sibling
  `warnings.md` (grouped by type, each type carrying a one-line gloss), and the mapping
  document keeps a counted pointer plus only the facts that change how much a reader may trust
  the lineage. The relations overview answers "how do the source TABLES relate": join keys
  are pierced to physical fields and aggregated per table pair with short key names and an
  occurrence count, identical patterns repeated across scopes merge into one counted row, and
  CTE-to-CTE joins whose pierced keys add nothing (both sides reading the same table used to
  render as repeated self-pair rows with `t.c = t.c` keys) stay out of the overview entirely
  -- the scope-level detail below remains the complete list, where pierced pairs appear only
  when informative and the verbatim ON survives only where the key/filter split is
  incomplete. The constant-source column of the mapping table appears only when some field is
  actually constant-fed. The overview consumes `target_binding_absent_reason`: a statement
  without a binding states the actual reason in Chinese, and only `target_table_not_found`
  -- the one absence that risks positionally misplaced columns -- carries the warning
  marker. The four golden cases added with the renderer are regenerated against the current
  contract output.

## 0.1.15
- A UNION branch projecting a row-count aggregate or a bare window function no longer reports a
  root-impact lineage gap for an expression nothing was missing from. The branch mappings are
  built one pass before expression resolutions are normalized, and it is normalization that
  synthesizes `rowset_sources` for a resolution already classified `rowset`; the mapping copied
  three empty source lists and the gap detector re-derived `unresolved` from them. `COUNT(1)`
  and a bare `OVER ()` in a union branch therefore failed the strict quality gate, which was the
  largest single source of root-impact gaps a run could report. A windowed function that
  references a column was never affected -- it picks that column up as a physical source. No
  contract change: `rowset_sources` is an existing field.
- A generator over a literal -- `LATERAL VIEW EXPLODE(ARRAY(...))`,
  `INLINE(ARRAY(STRUCT(...)))` -- now records the constant it reads. Its argument has no column
  references, so the output columns were minted with an empty source list, making the column a
  dead end that reported itself as fully traced: `end_to_end_lineage` rendered
  `source_kind: "unresolved"` while `trace_complete` stayed true, the one pair a consumer must
  never have to tell apart, while `field_mapping_chains` already answered `generated` for the
  same field. The VALUES / table-valued-function path already routed a source-free leaf
  correctly; this is its missing twin. Fixing it in the resolver rather than while rendering the
  trace also clears the dead end out of the scope document, which the chains and the MERGE
  condition path read directly. A column that branches on the generator's value now reports
  `mixed` rather than `physical` -- it genuinely depends on the literal array, so the previous
  answer was an omission.
- A quoted regex column selection that was expanded no longer keeps a warning saying the column
  does not exist. Column-reference resolution runs first and cannot know the name is a pattern,
  so it warns -- `column_not_found` bare, `column_not_in_table_schema` qualified -- and the
  expansion pass then replaces the pattern with the columns it matched. The retraction is gated
  on the match having happened, not on the name looking like a regex: that predicate is only a
  metacharacter test, so it is equally true of a genuinely missing column called `amount$usd`,
  of a pattern matching nothing, and of a pattern in a WHERE clause that is never expanded.
  Suppressing on it would trade a false alarm for a false silence.
- A `CREATE TABLE ... <query>` that omits the optional `AS` is now parsed when its query begins
  with `WITH`. Spark allows the omission and the parser accepts it before `SELECT` but not
  before a CTE, where the statement degraded to an opaque command and contributed no lineage at
  all. The repair works on the token stream, per statement: a text-level match cannot see
  comments, and a commented-out `create table` line above a live `WITH ... AS (` is a common
  shape whose rewrite would swallow the *following* statement's CTE while still parsing. Each
  statement is judged alone -- it must currently be a command and must become a create carrying
  a query -- and the rewrite is disclosed as `ctas_as_inserted_for_parse` rather than left
  silent. `syntax_status` is deliberately unchanged: it is script-scoped, and downgrading it
  would degrade every other statement in the same script.
- A statement the tool ignores by design is no longer called unsupported. The category function
  already separated a config statement and an empty one from the kinds genuinely not modelled,
  and the task document acted on that split; the statement document imported the same function
  and never used it, so config and empty statements were the largest source of warnings in a run
  while the name asserted something false about both. Dropping the warning alone would have
  traded a misleading signal for no signal -- this document's skip record carried no SQL, and
  `skipped_statements` is written to `lineage.json` only -- so the record now carries
  `normalized_sql`, matching the task document's. Warnings for row mutations and genuinely
  unmodelled kinds are unchanged, and the records themselves are untouched.
- Documented what `target_table` holds when the write goes to a path. `INSERT OVERWRITE
  DIRECTORY` is modelled like any other write but its destination is a filesystem path, reported
  as `directory:<path>`; the contract doc described the field as a table name only, so a consumer
  registering warehouse tables from it had nothing telling it to skip these. No behaviour change
  -- the regression tests the shape never had are added, including that it emits no diagnostic of
  its own, since the result is correct and the target is self-describing.

## 0.1.14
- Narrowed the `source_state_columns_unknown` gap to the one shape it exists for. It was keyed
  on `state.columns_known`, which is false for *any* missing reason, so relations whose columns
  were named in the producing projection and listed column by column in the document were
  reported as undescribed. It now asks whether the relation's own projection stayed a wildcard
  -- the case where its single row is keyed on `*` and no named column can ever be found in it,
  which is what leaves a consumer with nothing to fold. `COUNT(*)` is excluded: its star is the
  row, not an unknown column list.
- Added `fold_session_scoped(document)` to the public API: one implementation of resolving hops
  through relations that do not outlive the session, so consumers do not each write their own.
  It returns a copy, drops the rows and `final_table_states` entries for those relations, and
  where a hop cannot be resolved it keeps the original source and says why via
  `value_sources_folded` / `fold_incomplete_reasons` rather than returning a shorter answer. The
  four unresolvable cases are all real: a read of a state that was later replaced, a relation
  whose own columns were never resolved, a column with no sources, and a cycle. Constants
  survive the fold -- they name no relation to resolve.
- `value_sources[]` entries that read a session-scoped relation now carry `session_scoped: true`.
  The same fact was already on the producing statement, but the edges a consumer acts on are
  here, so acting on it meant collecting relation names from `statement_sequence` and
  intersecting them against every source. This is a new optional key beside `source_kind`, not a
  value of it: a filter that does not know the key keeps exactly the behaviour it had. Because
  Core marks the relation it resolved, the edge is marked even where a consumer matching by name
  could not -- a global temporary view is declared bare and read qualified.
- A `CREATE GLOBAL TEMPORARY VIEW` is recorded as `global_temp.<name>`, the name it can be read
  by. Spark puts these views in the `global_temp` database and the declared bare name does not
  resolve, so recording the bare name meant the statement reading it matched nothing: the read
  looked like an ordinary physical table, a consumer excluding session-scoped relations kept it,
  and metadata was reported missing for a table that does not exist. This is the identity half
  of the judgement whose persistence half was fixed alongside temporary tables.
- Incompleteness now crosses a script-local hop. A column read out of a relation whose own
  columns were never resolved -- a temporary relation built from an unexpanded `SELECT *`, which
  has a single row keyed on `*` -- reported `trace_complete: true`, resting on a relation nobody
  could describe. Such columns now report `false` with a `source_state_columns_unknown` reason
  and a matching `lineage_fact_gaps` entry. Incompleteness already propagated from the previous
  state of the table being written; this is the same question asked of the relations being read.
  **This moves rows out of "complete"**: consumers gating on `trace_complete` will see fewer
  complete rows, and the ones they lose were making a claim the document could not support. No
  row moves the other way.
- `value_sources[]` entries now carry `source_state` when the source table was written by a
  statement in the same script, naming which state of it the read saw. A table can hold more
  than one state in a script, so a source that named only the table left two reads of a
  redefined relation indistinguishable, and a consumer resolving that hop by name folded both
  to whichever definition was recorded last. `end_to_end_lineage` is a final-state view, so an
  intermediate state has no row and cannot have one without changing what the field means --
  naming the state is what makes that detectable instead of wrong: the consumer looks for the
  state, finds no row, and keeps the original edge. Absent for a table the script never wrote,
  where there is no second candidate.
- A relation re-created during a script now gets a new `state_id` instead of reusing the first
  one. A CTAS is deliberately given no previous state -- it replaces the relation, so its value
  sources must carry no prior-state passthrough -- but the state's ordinal was derived from that
  same "previous", so every CTAS was numbered 1. A script that redefined a temporary view
  produced two `table_state_graph` nodes both called `state:v:001` with different producing
  statements, and every `edges` / `final_table_states` / `input_states` reference to that id
  became ambiguous rather than invalid, which is why no check caught it. The ordinal now counts
  the states a table has had; inheritance is unchanged. Validation now rejects a duplicate node
  id outright.
- `CREATE TEMPORARY TABLE ... AS SELECT` is now marked `is_session_scoped_relation` like the
  other session-scoped forms. sqlglot reports it with the same `TemporaryProperty` but
  `kind=TABLE`, and the predicate required `kind=VIEW`, so it was silently missed -- the
  "which keyword produced it" mistake the predicate's own comment warns against. The
  judgement is now the property alone.

## 0.1.13
- Added a `session_scoped_relations_present` warning naming every relation in a script that
  only lives for the session. `is_session_scoped_relation` alone was not enough in the task
  document: the flag sits on `statement_sequence[]` while the entry that misleads is in
  `final_table_states`, and `analysis_status` stays `complete`, so a consumer who does not
  know to cross-reference the two reads a confident artifact naming tables that were never
  written to storage.

## 0.1.12
- Kept a statement's lineage when one of its columns is named after a SQL keyword. Spark
  accepts `not`, `like`, `out` and `using` as column names when quoted, and authors routinely
  leave them unquoted; the parser stopped at the first one and the whole projection list was
  discarded, costing a statement the sources for nearly every column it writes. The
  repair carries no reserved-word list -- the parser names the token it stopped on, that token
  is quoted, and the statement is parsed again, with the rewrite kept only if it makes the
  statement parse. Rewrites are reported as an `identifiers_quoted_for_parse` warning rather
  than applied silently. Clause keywords are never quoted: a malformed statement may parse
  once its `WHERE` is quoted, yielding an AST in which WHERE is a column name, and staying
  `recovered` is the honest answer for SQL that is simply broken. Verification shows fewer
  statements degrade to `recovered`, and none lose a traced column.
- Added `is_session_scoped_relation`, marking relations that never reach storage -- `TEMP VIEW`,
  `GLOBAL TEMP VIEW` and `CACHE [LAZY] TABLE`. `CREATE TABLE db.r AS SELECT` and
  `CREATE OR REPLACE TEMP VIEW r AS SELECT` previously produced byte-identical lineage: the AST
  holds the distinction and Core dropped it, so `final_table_states` gained an entry for every
  temp view and consumers reconciling it against the catalogue reported tables that do not
  exist. One predicate covers every spelling, decided on AST facts rather
  than naming patterns; a non-temporary `CREATE VIEW` is registered in the catalogue and
  outlives the session, so it is not marked. Purely additive: `source_kind` and `source_type`
  keep their value distributions, and `is_cached_relation` keeps its meaning as the
  CACHE-shaped subset of this field.
- Stopped a statement sqlglot can parse but not print from taking the caller down with it. An
  identifier its tokenizer claims as a keyword — for example a keyword-colliding column inside
  `CAST` — parses into a Cast whose target type is None, and the Spark generator
  dereferences it. `parse_scope_lineage` had no error boundary, so the AttributeError escaped
  the public API; the batch entry point has had one since 0.1.0, which is why only the
  single-statement path was affected. Guarding the boundary rather than each of the 55 render
  sites: rendering is not the only thing that can fail on a repaired tree — `output_name`
  derives its answer by rendering too — and a statement that cannot be printed still has usable
  lineage. `ValueError` and `NoSupportedWriteStatementError` still reach the caller unchanged:
  this package raises those deliberately to mean "refuse to emit lineage rather than emit
  something wrong". The degradation itself is unchanged — that statement is still `recovered` —
  and the verification outputs are byte-identical

## 0.1.11 - 2026-08-20

- Named the columns a window grouped or ordered by, in a new optional
  `window_context_sources` beside the existing sources. `transform` cannot carry this: it
  records the strongest expression kind on a source's path, and `_trace_column` passes that down
  every branch, so a partition key and the value the window computes arrive labelled `WINDOW`
  alike. Nothing was wrong with the lineage — `value_sources` was complete — but a wide window
  was filed as a P0 "the lineage was smeared across the whole table" against a right answer.
  The keys sit in their own array the way
  `row_membership_sources` and `value_condition_sources` have since 0.1.0, and `value_sources` is
  unchanged to the edge: it stays the complete dependency set change-impact analysis needs. A
  column that both orders a window and feeds the computed value appears in both, which is why
  subtracting one from the other is not the recipe for "what computes this" — when a column has
  both roles, subtraction answers "nothing". Optional, omitted when empty, declared in both
  documents' schemas; verification confirms the
  `value_sources` edges are unchanged and the context entries are additive

- Stopped reporting a `duplicate_table_in_union` for a table a branch only reads inside a filter
  subquery. The warning exists to catch a copy-pasted UNION branch whose source was never changed,
  and it read that off `depends_on` -- everything the scope reaches. Once a filter subquery's
  physical tables were restored to `depends_on`, the anti-join shape (`SELECT ... FROM a` UNION
  `SELECT ... FROM b WHERE NOT EXISTS (SELECT 1 FROM a ...)`) started warning on every occurrence,
  which is deliberate SQL and extremely common: the old rule produced false warnings and demoted
  statements that had nothing wrong with them. `ScopeInputEdge` already carries the fact the
  detector wants -- "a direct input edge from a FROM/JOIN source into a scope" -- so it now reads
  `input_edges`, counting each branch once because one branch can hold several edges to the same
  table. A table the branch pulls in by JOIN still counts; a branch whose FROM is a derived table
  over the shared table is still missed, as it was before, and widening that reach is a separate
  change (DUP-UNION-001)

- Limited an unreadable metadata file to that file, on the two paths where 0.1.6's rule had never
  actually taken effect. Source schema had the per-file guard but caught only `MetadataFileError`,
  while the JSON reader let a raw `JSONDecodeError` out — so the commonest kind of bad file walked
  straight past it. Target DDL metadata raised on the first unreadable file and abandoned the rest
  of the directory, the rule having never been applied there at all. Worse, a file-level rejection
  is recorded with no table name, and the serializer kept only conflicts whose table was among the
  referenced ones — so every one of them was recorded and then dropped, leaving an artifact that
  said nothing at all about the file it could not read. Unreadable files are now isolated while
  healthy tables still load, with each rejected file and its reason in `metadata_conflicts`.
  A load that produced no table still raises, and still names every file it
  refused

- Stopped deciding which warehouse layers require a cross-task trace. Core stamped
  `expression_resolution.cross_task_trace_required` from a vocabulary written into it -- `app`,
  `app_*`, `dm*`, `ads*`, matched against the database segment alone. Warehouse layer naming is a
  deployment convention, which this project's own conventions place downstream, and a deployment
  naming its upper layers anything else got the flag on nothing at all with no way to find out.
  Core still publishes what the judgement rests on: `physical_source_fields`, the physical columns
  an expression resolved to. **The field was never declared in the JSON Schema and appears in no
  document, but it did reach the artifact and it did have a consumer** -- so its removal is a
  behaviour change even though it breaks no contract. Verification confirms every other signal is
  unchanged. A consumer that wants it back computes it
  from `physical_source_fields` with its own layer policy

- Dropped seven re-exports from `scope_builder` that existed only so a consuming repository could
  import Core internals through it. They were never in `PUBLIC_CORE_API`, so this changes no
  contract -- but anyone who had reached for `scope_lineage.scope.scope_builder._populate_lineage_fact_gaps`
  and friends will now get an ImportError instead of a symbol Core was free to move anyway. The
  functions themselves are unchanged, in the modules that define them. The consumer that needed
  them stopped: the tests that were reaching through now live here, where the behaviour does

## 0.1.10 - 2026-08-19

- Published `Diagnostics` and `DiagnosticWarning` on the public facade. A consumer already
  receives both through `ScopeLineageResult.diagnostics`, which is itself published, and their
  siblings `ScopeColumn`, `ScopeData`, `ScopeOutputField` and `SourceRef` were public — these two
  alone were not, so anyone naming the type they had just been handed had to import it from
  `scope_lineage.scope.scope_types`, a path Core is free to move. Reaching a type through a
  private module in order to describe a published one is a hole in the facade, not a use of it

- Documented that `value_sources[]` lists participation paths rather than a set of columns. The
  dedup key is `(table, column, transform)` and includes the transform deliberately, so one
  physical column appears once per way it participates — a derived column can carry duplicate
  entries that dedupe to the same physical columns as a sibling field. Read as a column set, that
  looks like the lineage was smeared across the whole table. The document now gives the dedupe recipe
  and warns off the filter that suggests itself — keeping only `DIRECT`/`EXPRESSION`/
  `CONDITIONAL` empties the lineage of every aggregate and window metric, because their value
  arguments carry `AGGREGATE` and `WINDOW` too

## 0.1.9 - 2026-08-19

- Stopped reporting a table qualified by its own name as an unexpanded alias. `qualify` names
  an unaliased table after itself, so `FROM ods.pay` yields references written `pay.uid` while
  the physical id stays `ods.pay`; the exemption for "the alias *is* the physical source"
  compared the two directly and never matched. A fully resolved direct physical source was
  therefore reported as `expanded_expression_contains_unexpanded_alias`, demoting the output to
  partially_resolved and the statement to `partial`. It needed the same table read both in the
  enclosing `FROM` and inside a projection subquery to surface, which is why it hid: the `FROM`
  registers the binding and the subquery puts that same qualifier into the expression text,
  which the textual check cannot tell apart. A genuine local alias is still reported — `s` in
  `FROM ods.source s` is neither the id nor its table name. An affected statement goes from several gaps and
  `partial` to none and `complete`, with its physical sources unchanged

- Recovered the physical sources of a scalar subquery used as a projection. Column references
  inside a nested query are skipped when the enclosing expression is resolved, and rightly so:
  they belong to the subquery's sources, and resolving them outward binds them to whatever the
  outer scope exposes under the same alias. But nothing picked them up afterwards — a scalar
  subquery is not a FROM-clause source, so it never became an input of the outer scope, and the
  projection fell through to the constant fallback with the whole `(SELECT …)` recorded as a
  CONSTANT value and its tables nowhere in the lineage. In the plain shape this was silent: no
  gap, `analysis_status` complete. They now resolve against the subquery's own scope, which
  sqlglot already builds, and a correlated reference still binds outward because alias lookup
  walks parent scopes. Across the statements that use the shape, physical source edges come
  back and affected subqueries stop being reported as constants

- Stopped a dynamic-partition `INSERT OVERWRITE` from claiming the target's previous values
  survived it. The write effect was chosen from `target_partition_mode != "none"`, so
  `PARTITION(dt='20260101')` and `PARTITION(dt)` were treated alike and both carried the
  target's previous `value_sources` forward. Only the first deserves that: a valued spec
  replaces the partitions it names and the rest of the table stands, while a bare
  `PARTITION(dt)` depends on `spark.sql.sources.partitionOverwriteMode`, whose default is
  STATIC — every existing partition is dropped before the new data lands. Every column of such
  a target therefore came back with a `prior_table_state` edge from a state the overwrite had
  destroyed, which is what a consumer folding state-evolution edges reads as "this column was
  left alone". The setting is now read from the script when present and applies to the
  statements after it. A dynamic-partition overwrite now agrees with the unpartitioned one it
  has always resembled: a column the write does not supply gets no row rather than a false
  one. Affected statements lose those edges; gap counts, statuses and syntax results are
  unchanged

- Documented that a window field's sources carry three different roles under one
  `transform: "WINDOW"`: the aggregate's value argument, the `PARTITION BY` keys and the
  `ORDER BY` keys. A window partitioned by many columns therefore lists all of them as
  sources, which reads as "the whole table was smeared onto one field" if the roles are not
  separated — a reading that has already produced a false pollution report. The roles are on
  the column that *defines* the window (`columns[].window.partition_by` / `order_by`), not on
  the downstream field, and `end_to_end_lineage` flattens the chain without a back-pointer,
  so both documents now say where to look and how to tell a value source from grouping
  context. No behaviour change

## 0.1.8 - 2026-08-19

- Normalized schema column names the way table names already were. sqlglot's `qualify`
  lower-cases unquoted identifiers, so every column reference the resolver sees is
  lower-case; `normalize_table_name` lower-cases for exactly that reason and says so in its
  docstring, but column names were passed through verbatim. A metadata export that spells
  its columns in upper case therefore matched nothing. Nothing failed loudly: `SELECT *`
  expansion copies schema names into a scope's column list, so an inner scope advertised
  `V1` while the outer scope asked for `v1`, source chains broke to `scope:"UNKNOWN"`, and
  explicitly referenced columns were re-added as case-variant duplicates — while
  `metadata_coverage` still reported every table covered, because coverage only checks table
  names. A multi-branch MERGE went from many lineage fact gaps and `partial` to none
  and `complete`; the same schema differing only in case is now the same lineage

- Stopped a MERGE's USING alias from being captured by an inner table of the same name.
  `USING (SELECT record_id AS biz_no, 'prod' AS etl_source FROM ods.src t1) t1` resolved
  every `t1.<col>` against the subquery's *internal* sources, where the inner table won — so
  a renamed projection was published as `ods.src.biz_no`, a column that table does not have,
  and the literal became `ods.src.etl_source`, a physical field. With `trace_complete` true
  and no warning: a confident wrong answer, and precisely what this project's README
  criticises other tools for. A column the subquery passes straight through still binds
  directly to the table, which is the lexical source an earlier fix preserves; only a
  derived column is redirected. The fabricated columns in an affected statement go to none

- Gave `syntax_errors[]` an order that holds across processes. sqlglot builds one message
  per entry of `Expression.required_args`, which is a `set`, and CPython randomises string
  hashing per process — so a statement missing two required keywords wrote the same entries
  in an order that changed between runs. `syntax_errors` is a required field of
  `lineage.json`, and this project treats byte-for-byte determinism as a contract invariant,
  so anyone diffing artifacts across runs saw a phantom change. Sorted by position first, so
  errors genuinely ordered by where they occur keep that order and the description only
  breaks ties

## 0.1.7 - 2026-08-19

- Said where the reader looks when a source table's columns were never supplied. The fact
  was already in `metadata_coverage`, but `analysis_status` said `partial` for
  `lineage_fact_gap` and the document carried many records — every one of those
  words meaning "the parser could not handle this SQL". `blocking_reasons` now names
  `metadata_incomplete` ahead of `lineage_fact_gap`, and a warning lists the source tables
  that were missing. Sources only: a target without a schema entry is an ordinary shape and
  is never why a source-side reference failed

- Resolved `col.field` on a struct column written without a table alias. `alias.col.field`
  carries three parts and was handled; the two-part form had its first part looked up as a
  table alias, found nothing, and reported the column as an unbound alias. Whether the alias
  is there is not the author's choice alone — qualify adds it when it knows the column set
  and cannot when the input is a `SELECT *` — so the same SQL resolved or did not depending
  on how deep it sat. A name more than one input exposes stays unresolved

- Modelled a PIVOT's output columns. `PIVOT (max(amt) FOR k IN ('A', 'B'))` turns the values
  of `k` into columns named A and B whose values come from the aggregate, and neither the
  names nor that lineage existed: a `SELECT *` over a pivoted relation saw the pivoted
  subquery's own columns instead, so every downstream reference to a pivoted name was a gap —
  many in an affected statement. The pivot's alias now becomes an input edge when it has one, and a
  star over a pivoted source expands to the IN list. A non-literal IN list still reports a
  gap rather than guessing names

- Stopped qualifying every statement twice. `qualify` mutates the tree it is given and
  returns that same object, so the `qualified is src_expr` comparison that guarded the "did
  qualify fail?" branch was true either way, and the branch re-ran qualify on every
  statement to learn what the first call already knew. `_qualify_ast` now reports success
  directly. Cost only — no output changes, both baselines untouched

- Stopped reading an unexpanded `a.*` as a regex pattern. A qualified star cannot always be
  expanded when its projection is first read — a CTE backed by a UNION only gets its columns
  in a later pass — so it is parked as a placeholder for the fixpoint expansion to finish.
  Spark's regex column selection, added in 0.1.6, then matched that placeholder as a pattern,
  and `a.*` is a valid one: a 63-column star collapsed into the single column whose name
  began with "a", and the placeholder was gone before the pass that would have expanded it
  properly ever ran. The affected statements go from many gaps to none

- Let a bare column bind through a regex column selection. Spark's `` `(rk)?+.+` `` names
  the columns a source exposes by pattern, and the match runs after column resolution — but
  a scope projecting one was read as already materialized, with a single concrete column
  literally called `(rk)?+.+`. Every other name was then judged absent from it, so a bare
  reference with two inputs lost the only input that could supply it. A pattern means "not
  yet knowable", which the resolver already models and already keeps in play. Affected
  tasks either improve or remain unchanged

- Marked the fact gaps that a repaired parse produces, with a new optional
  `derived_from_recovered_syntax` on each. When sqlglot cannot place a token it drops the
  rest, and a statement that said `FROM` becomes one with no source at all — so the gaps
  that follow describe the truncation, not the query. They sat in the same list as gaps
  about genuinely missing metadata, and counting the two together turned one syntax problem
  into many apparent capability gaps. `syntax_status` already said the
  parse was repaired; the marker means a consumer no longer has to correlate two documents
  to know which gaps to exclude. Statement lineage needed its own answer, since a truncation
  is invisible once the tree is rendered back out

- Backquoted reserved-word column names in a table's DDL before parsing it. sqlglot's Spark
  dialect does not terminate on `CREATE TABLE db.t (a DOUBLE, not DOUBLE)` across the supported
  SQLGlot versions, so a table whose export happened to
  name a column `not` did not make a task's answer worse, it made the task never finish, and
  no caller could put a timeout around it. Other tables were being rejected outright by
  the milder version of the same problem, losing their columns wholesale. Quoting is an
  equivalent rewrite, and nearly every DDL it touches yields facts identical to before

## 0.1.6 - 2026-08-18

- Roughly halved lineage resolution time on wide statements by remembering answers that
  depend only on their inputs: compiled patterns built from identifier names, the field
  references of an expression, and whether an expression reaches into a struct. A large
  task that previously timed out and returned `partial` now completes with no gaps
- Expanded Spark's quoted regex column selection. `` `(dt)?+.+` `` selects every column
  whose name matches the pattern — its possessive quantifier making it the idiom for "every
  column except dt" — and reading it as a literal name produced a column no table has, which
  took every downstream reference to that scope down with it
- Resolved a reference to a LATERAL VIEW's output column when the qualifier is the column
  rather than the view's alias, so `arr.field` binds to the view that exposes `arr`. Two
  views exposing the same name stay a gap rather than being resolved by writing order
- Modelled Spark's `CACHE [LAZY] TABLE ... AS SELECT` as the relation-from-a-SELECT it is.
  It was skipped as an unsupported statement, so the relation it builds was read back as an
  external table nobody has metadata for and every reference to it became a gap — many from a
  single missed relation. It reports `stmt_kind: "CTAS"` with a new optional `is_cached_relation`
  flag, since the relation lives only for the session
- Made a table's DDL authoritative over its exported column array rather than validating one
  against the other. A partition column declared only in `PARTITIONED BY` is an ordinary
  export shape, not a contradiction, and rejecting it discarded usable metadata
- Limited an unusable metadata file to the table it describes. The loader raised, so a
  malformed file left every table without columns; rejected tables are now
  reported through `metadata_conflicts` and only a load that produced no table at all raises

## 0.1.4 - 2026-08-17

- Declared a MERGE's target relation as a ROOT input carrying its alias, so `target.x` can
  be mapped back to the relation it names, while holding it out of `alias_source_bindings`
  so the correlated reference a MERGE action preserves is not read as a failed expansion

## 0.1.3 - 2026-08-17

- Stopped re-parsing each statement from generated SQL during task-level modelling. sqlglot
  does not round-trip a WITH carried by an individual UNION branch, so the clauses merged,
  same-named CTEs shadowed each other, and the whole statement degraded to an unqualified
  parse; the AST parsed from the original script is now used directly
- Report `normalized_sql_not_equivalent` when the rendered statement loses a CTE to
  shadowing, so a consumer is not handed SQL that looks runnable and is not
- Stopped reading `COUNT(*)`'s dependency on the whole row as an unexpanded projection
  wildcard; only a source that is actually an unexpanded `SELECT *` reports one now
- Declared the USING relation as an input of a MERGE's ROOT scope. That scope is synthetic,
  so the pass that walks SQLGlot scopes never reached it and the scope reported no inputs at
  all, leaving `source` unbindable for expressions that resolve a qualifier by alias
- Expanded physical-table references in expressions that also reference a query block; the
  alias-expansion helper skipped physical sources entirely, so the alias stayed in the text
  and its field never reached the physical source list
- Report `column_not_in_table_schema` when a qualifier names a table whose schema proves
  the column does not exist; the qualified path previously took a qualifier as proof and
  published the reference as a physical field
- Resolve statements against tables the same script creates, so a `CREATE ... AS SELECT`
  feeding a later statement no longer leaves that statement's columns unexpandable and no
  longer reports the script-local table as missing warehouse metadata
- Finish expression expansion when substitution reintroduces a qualifier belonging to the
  consuming scope, recovering the physical field behind a LATERAL VIEW over a query block
- Fixed MERGE lineage corruption when the statement is preceded by a CTE: qualify
  reorders the column traversal, so pairing pre- and post-qualify columns by position
  pasted a MERGE action's target references onto unrelated CTE projections and
  neighbouring UPDATE assignments. Correlated target references are now protected across
  qualify by identity, and an unrestorable reference fails the statement instead of
  publishing a positional guess
- Resolved MERGE `row_membership_sources` through the built USING scope, so a CTE- or
  subquery-backed USING reports its physical root fields instead of the query block's
  name, a UNION reports every branch instead of the literal `UNKNOWN`, and a condition
  the USING relation does not expose reports a new `merge_condition_source_unresolved`
  fact gap instead of a fabricated column

## 0.1.2 - 2026-08-16

- Documentation and packaging only; no library changes

## 0.1.1 - 2026-08-15

- Added opt-in task-level `schema_version: "2.0"` output with ordered statements and
  table-state transitions for write and mutation operations
- Made rich JSON table schema metadata authoritative over CSV fallbacks, preserving column order,
  DDL, and other structured metadata while reporting conflicts
- Added installation, CLI usage, input-format, schema-precedence, and release documentation

## 0.1.0 - 2026-08-14

Initial public release preparation:

- Added opt-in task-level `schema_version: "2.0"` contracts that preserve statement order and
  model table-state transitions across INSERT, overwrite, CTAS, MERGE, DELETE, UPDATE, and
  TRUNCATE, including partition-scoped replacement/reset behavior
- Separated final-field value provenance, value-condition provenance, and row-membership
  provenance so DELETE predicates are not misrepresented as field value sources
- Added schema fallback merging with conflict reporting, metadata coverage diagnostics, target
  binding reason codes, compact JSON output, and configurable CLI quality gates
- Added a SQLGlot compatibility CI matrix for the oldest, previous, and latest supported releases
- Adapted MERGE scope handling for SQLGlot 30.17 and constrained the verified range to
  `sqlglot>=30,<30.18`; MERGE now uses an explicit USING scope instead of SQLGlot's removed
  root Subquery wrapper
- Fixed MERGE action scalar-subquery lineage so nested predicates are not emitted as target
  assignments, correlated target references remain physical self-sources, and scalar outputs bind
  through their own scopes instead of the USING scope
- Resolve CTE references lexically when collecting physical inputs, preserving an unqualified
  physical table that shares a name with a CTE in a different query block
- Versioned `lineage.json` and `diagnostics.json` 1.0 contracts with mandatory validation
- Pure Core writer API for emitting only Lineage and Diagnostics artifacts
- `scope-lineage parse` CLI for SQL files, exported task JSON, and recursive task directories;
  it still emits only Core artifacts
- Explicit `--catalog-prefixes` / `SCOPE_LINEAGE_CATALOG_PREFIXES` normalization policy; full
  catalog-qualified table identities are preserved by default
- Explicit `PUBLIC_CORE_API` facade for downstream Python consumers
- Wheel and source-distribution manifests contain only Lineage Core
- CI verifies Python 3.9–3.12, archive contents, and a repository-external installation
- Scope-aware column lineage parser for Spark/Hive SQL
- schema metadata loading for `SELECT *` expansion
- target DDL/Schema metadata loading for positional INSERT binding
- production-shaped synthetic examples for task wrappers, task dependencies, complex Spark SQL,
  Schema CSV/JSON, and target-table DDL metadata
- public documentation centered on AI-ready SQL task knowledge bases
- field-level documentation for every major Lineage and Diagnostics object, including scope values,
  logic blocks, mapping chains, end-to-end trace semantics, fact gaps, and safe AI consumption
