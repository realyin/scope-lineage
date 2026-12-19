// The words for a catalog data check's figures (catalog probes record -> ontology.json
// observations). The answers carry the figures as ``observed`` (one list per kind); these say
// them exactly as the catalog pages and the context pack do (scope_lineage.catalog.observed):
// tests/core/fixtures/observed/wording.json holds the cases both sides are tested on.
// Facts and where they were read only, never what to write. Pure: no DOM, no import.

/** ``part/whole`` as a share with one decimal, rounded down: short of the whole never reads
 * 100%, and more than none never reads 0.0%. */
export function rateText(part, whole) {
  if (whole <= 0) return "—";
  if (part >= whole) return "100%";
  const tenths = Math.floor((part * 1000) / whole);
  if (part > 0 && tenths === 0) return "不到 0.1%";
  return `${Math.floor(tenths / 10)}.${tenths % 10}%`;
}

/** 「dt=20240131，2024-02-01 执行」, with the partition columns read whole. */
export function checkWhenText(s) {
  let text = `${s.partitions.length ? s.partitions.join("、") : "不分区"}，${s.on} 执行`;
  if (s.read_whole && s.read_whole.length) text += `，整读 ${s.read_whole.join("、")}`;
  return text;
}

function keysWord(s) {
  const along = (s.per && s.per.length ? [`父列 ${s.per.join("、")}`] : []).concat(s.by || []);
  if (!along.length) return "个键";
  return `个键（连同${s.per && s.per.length ? "" : " "}${along.join("、")} 一起比）`;
}

/** How many keys and rows of a column were found in the reference tables (taken together
 * when several); none found says what ``observed_no_match`` says. */
export function referenceCheckText(s) {
  const where = s.found_in.length === 1 ? `在 ${s.found_in[0]} 里` : `在 ${s.found_in.join("、")}（合起来）里`;
  if (s.keys === 0) return `读到的 ${s.rows} 行这一列都为空，没有键可比`;
  if (s.matched_keys === 0) {
    return `读到的 ${s.rows} 行、${s.keys} ${keysWord(s)}${where}一个都找不到：` +
      "这一列可能不是这个标识（catalog validate 报 observed_no_match）";
  }
  let text = `${s.matched_keys}/${s.keys} ${keysWord(s)}${where}找得到（${rateText(s.matched_keys, s.keys)}）`;
  if (s.unmatched_rows) {
    text += `；读到的 ${s.rows} 行里 ${s.unmatched_rows} 行找不到`;
    if (s.null_rows) text += `（其中键为空 ${s.null_rows} 行）`;
  } else {
    text += `；读到的 ${s.rows} 行全部找得到（只说明读到的分区）`;
  }
  return text;
}

/** How many keys more than one holder holds; ``holder`` names the holder's concept. */
export function fanoutCheckText(s, holder) {
  const columns = s.holder.join("、");
  const who = holder ? `${holder}（按 ${columns} 计）` : columns ? ` ${columns} ` : "持有方";
  if (s.shared_keys) return `${s.shared_keys}/${s.keys} ${keysWord(s)}被不止一个${who}持有`;
  return `${s.keys} ${keysWord(s)}各只被一个${who}持有（只说明读到的分区）`;
}

/** Whether the grain columns repeat inside one partition, only across the values of a
 * partition column read whole, or not at all in what was read -- the same words on any table. */
export function grainCheckText(s) {
  const columns = s.columns.join("、");
  const inside = s.partition_duplicate_keys;
  const across = s.duplicate_keys - inside;
  let text;
  if (inside) {
    text = `按（${columns}）有 ${inside}/${s.keys} 个键在读到的一个分区里不止一行`;
    if (across > 0) text += `，另 ${across} 个只在整读的分区之间重复`;
  } else if (across > 0) {
    const whole = (s.read_whole || []).filter((c) => !s.columns.includes(c)).join("、");
    const place = whole ? `整读的 ${whole} 的不止一个取值下` : "整读的不止一个分区里";
    text = `按（${columns}）有 ${across}/${s.keys} 个键出现在${place}，读到的一个分区里不重复`;
  } else {
    text = `按（${columns}）${s.keys} 个键在读到的分区里都只有一行（只说明读到的分区）`;
  }
  if (s.null_key_rows) text += `；键为空 ${s.null_key_rows} 行`;
  return text;
}

/** The values read with their rows, 「清单没有」 after each in ``s.unlisted``. */
export function valuesCheckText(s) {
  const marks = new Set(s.unlisted || []);
  const parts = s.values.map((v) => `${v.value}（${v.cnt} 行${marks.has(v.value) ? "，清单没有" : ""}）`);
  if (s.nulls) parts.push(`空值（${s.nulls} 行）`);
  let text = parts.length ? parts.join("、") : "（没有取值）";
  if (!s.complete) text += `；只读了行数最多的 ${s.limit} 个取值`;
  return text;
}

/** One line a check of a foreign-key column (``{reference?: [...], fanout?: [...], holder?}``),
 * each with where it read; ``holder`` defaults to the one the answer carries. */
export function joinCheckLines(observed, holder) {
  if (!observed) return [];
  const who = holder || observed.holder;
  const lines = [];
  for (const s of observed.reference || []) lines.push(`${referenceCheckText(s)}（${checkWhenText(s)}）`);
  for (const s of observed.fanout || []) lines.push(`${fanoutCheckText(s, who)}（${checkWhenText(s)}）`);
  return lines;
}
