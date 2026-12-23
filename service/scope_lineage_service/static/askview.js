// The ask panel's pure functions: no DOM, no fetch, so node can test them. A run's events
// (what /api/ask/events returns) become one view model; the 待确认 placeholders are read
// from SQL the way check-sql reads them (comments outside strings); the brief the walk
// asks for is split into its labelled lines.

export const STATUS_TEXT = {
  running: "进行中", done: "完成", refused: "模型拒答", max_tokens: "输出被截断",
  cap_reached: "到达上限", cancelled: "已停止", error: "出错", interrupted: "中断（服务重启）",
};
export const REASON_TEXT = {
  turns: "模型轮数到上限", tool_calls: "工具调用次数到上限", output_tokens: "输出 token 到上限",
  seconds: "用时到上限", credentials: "模型提供方拒绝了凭据", not_found: "模型不存在",
  rate_limited: "被限流", bad_request: "请求被拒", api_error: "模型服务出错",
  connection: "连不上模型服务", sdk_error: "SDK 出错", invalid_tool_input: "工具参数不是合法 JSON",
  internal: "服务内部错误", refusal: "模型拒答", max_tokens: "单轮输出被截断",
  bad_response: "模型服务返回的格式不对", empty_reply: "模型没有给出回答", stop_reason: "模型中途停止",
};
export const SEVERITY_TEXT = { error: "错误", warning: "警告", info: "提示" };
export const TOOL_TEXT = {
  search_catalog: "检索", query_catalog: "查询", catalog_context: "取数包",
  check_sql: "SQL 检查",
};

// The server's limit when /api/ask/status does not say (an older server).
export const DEFAULT_MAX_QUESTION_CHARS = 20000;

/**
 * How long a question is against the server's limit, counted as the server counts it
 * (characters of the trimmed text): {chars, limit, over, text}. Over the limit the page does
 * not send it and asks for the paste in parts.
 */
export function questionLength(question, limit) {
  const max = Number.isInteger(limit) && limit > 0 ? limit : DEFAULT_MAX_QUESTION_CHARS;
  const chars = [...String(question || "").trim()].length;
  const over = chars > max;
  // The limit itself is in the box's placeholder; the note under the box speaks only near it.
  const text = over
    ? `问题有 ${chars} 字，超过上限 ${max} 字：请分段贴，先贴一段问完，再在追问里贴下一段。`
    : chars >= max * 0.8 ? `已 ${chars} 字，最多 ${max} 字。` : "";
  return { chars, limit: max, over, text };
}

/**
 * The POST /api/pending body for one placeholder the asker chose to record: the definition
 * is optional (one click records the gap alone), and unless_recorded makes the server report
 * an item the pending file already names instead of appending it again.
 */
export function pendingPayload(hole, question, proposed) {
  const payload = { question: String(question || ""), missing: hole.text || "（占位没写缺什么）",
    unless_recorded: true };
  const definition = String(proposed || "").trim();
  if (definition) payload.proposed = definition;
  if (hole.table) payload.tables = [hole.table];
  if (hole.table && hole.column) payload.columns = [`${hole.table}.${hole.column}`];
  return payload;
}

/**
 * The POST /api/pending body that records an asker's word as another name of a catalog
 * object (gap_type term): the owner decides whether it goes into the catalog's terms.
 */
export function termPayload(phrase, object, question) {
  const name = object.name ? `「${object.name}」（${object.id}）` : object.id;
  return { question: String(question || ""), missing: `「${phrase}」是不是${name}`, term: String(phrase),
    proposed: `${phrase} = ${object.id}`, gap_type: "term", unless_recorded: true };
}

/**
 * What the page says after POST /api/pending: {done, text}; done false means the button
 * stays usable (text is null: show the server's error message).
 */
export function pendingResult(status, body) {
  if (status === 201) return { done: true, text: "已记入待确认文件。" };
  if (status === 200 && body && body.recorded) {
    const item = body.recorded;
    const parts = [`已有人记过（${item.hits || 1} 次`];
    if (item.dates && item.dates.last) parts.push(`，最近 ${item.dates.last}`);
    parts.push("），没有重复记。");
    if (item.status && item.status !== "open") parts.push(`负责人的回复：${item.status}。`);
    if (item.proposed && item.proposed.length) parts.push(`已有的提议：${item.proposed.join("；")}`);
    return { done: true, text: parts.join("") };
  }
  return { done: false, text: null };
}

// The walk's brief (the increment block): the keys the page draws and the ones it only
// recognises, so a line of one never runs on into the line before it.
const BRIEF_KEYS = ["话题", "问题", "结论", "SQL角色", "SQL", "表", "关联", "条件", "假设", "说法", "提议缺口",
  "待确认", "check-sql", "撤销说法", "名字映射", "偏好", "未决问题", "提醒答复"];
const BRIEF_LINE = new RegExp(`^(${BRIEF_KEYS.join("|")})[：:](.*)$`);

/**
 * The 待确认 placeholders in SQL: block or line comments, outside quoted text, whose body
 * starts with 待确认 and a colon (full or half width). [{text, offset}], in order.
 */
export function extractPlaceholders(sql) {
  const found = [];
  const source = String(sql || "");
  const n = source.length;
  const take = (body, offset) => {
    const match = /^\s*待确认\s*[：:]\s*([\s\S]*?)\s*$/.exec(body);
    if (match) found.push({ text: match[1], offset });
  };
  let i = 0;
  while (i < n) {
    const c = source[i];
    const next = source[i + 1];
    if (c === "'" || c === '"' || c === "`") {
      i += 1;
      while (i < n) {
        if (source[i] === "\\" && c !== "`") { i += 2; continue; }
        if (source[i] === c) {
          if (source[i + 1] === c) { i += 2; continue; }
          i += 1;
          break;
        }
        i += 1;
      }
    } else if (c === "-" && next === "-") {
      const end = source.indexOf("\n", i);
      take(source.slice(i + 2, end < 0 ? n : end), i);
      i = end < 0 ? n : end + 1;
    } else if (c === "/" && next === "*") {
      const end = source.indexOf("*/", i + 2);
      take(source.slice(i + 2, end < 0 ? n : end), i);
      i = end < 0 ? n : end + 2;
    } else {
      i += 1;
    }
  }
  return found;
}

function splitBasis(value) {
  const at = value.indexOf(" — ");
  return at < 0 ? { text: value.trim(), basis: "" }
    : { text: value.slice(0, at).trim(), basis: value.slice(at + 3).trim() };
}

function present(value) {
  const trimmed = String(value || "").trim();
  return trimmed && trimmed !== "无" ? trimmed : null;
}

/** The brief's labelled lines; a line without a label continues the one before it. */
export function parseBrief(brief) {
  const fields = [];
  for (const line of String(brief || "").split(/\r?\n/)) {
    const match = BRIEF_LINE.exec(line.trim());
    if (match) fields.push([match[1], match[2].trim()]);
    else if (fields.length) fields[fields.length - 1][1] += "\n" + line;
  }
  const all = (key) => fields.filter(([name]) => name === key).map(([, value]) => value.trim());
  const one = (key) => { const values = all(key); return values.length ? values[0] : null; };
  return {
    question: one("问题"),
    conclusion: present(one("结论")),
    sql: present(one("SQL")),
    // "表：<库.表> — 一行是 <粒度>": the grain without its lead-in
    tables: all("表").filter(present).map(splitBasis)
      .map((item) => ({ text: item.text, basis: item.basis.replace(/^一行是\s*/, "") })),
    joins: all("关联").filter(present),
    conditions: all("条件").filter(present).map(splitBasis),
    assumptions: all("假设").filter(present),
    pending: all("待确认").filter(present),
    checkSql: present(one("check-sql")),
  };
}

/**
 * The model the picker starts on: the remembered id when that model can answer, else the
 * default when it can, else the first that can; null when none can.
 */
export function pickModel(models, remembered) {
  const usable = (models || []).filter((model) => model.available);
  const byId = (id) => usable.find((model) => model.id === id);
  const fallback = usable.find((model) => model.default) || usable[0];
  return (remembered && byId(remembered) ? byId(remembered) : fallback || { id: null }).id;
}

/** An option of the picker: the label, and why the model cannot answer when it cannot. */
export function modelOptionText(model) {
  return model.available ? String(model.label) : `${model.label}（不可用：${model.reason || "原因不明"}）`;
}

/** "输入 1200 · 缓存读 5000 · …" for a usage total (null: nothing yet). */
export function usageText(usage) {
  if (!usage) return "";
  const n = (value) => Number(value || 0).toLocaleString("en-US");
  const parts = [
    `输入 ${n(usage.input_tokens)}`, `缓存读 ${n(usage.cache_read_input_tokens)}`,
    `缓存写 ${n(usage.cache_creation_input_tokens)}`, `输出 ${n(usage.output_tokens)}`,
  ];
  if (usage.turns !== undefined) parts.push(`${usage.turns} 轮`);
  if (usage.tool_calls !== undefined) parts.push(`${usage.tool_calls} 次工具调用`);
  // an endpoint that reported no usage: the counts are estimated from text lengths
  return parts.join(" · ") + (usage.estimated ? "（估算）" : "");
}

/**
 * One run's events -> what the panel draws: the question, the steps in order (model notes,
 * tool calls with their results, fallbacks), what the searches found, what the context
 * packs took, each check-sql round, the answer with its placeholders and parsed brief,
 * and the end (status, reason, usage).
 */
export function viewModel(events) {
  const vm = {
    question: null, followUp: false, model: null, modelId: null, modelLabel: null, status: "running", reason: null,
    detail: null, usage: null, storeProblem: null, elapsed: 0, steps: [], answer: null,
    candidates: [], taken: { tables: [], columns: [] }, checks: [],
  };
  const calls = new Map();
  for (const event of events || []) {
    vm.elapsed = Math.max(vm.elapsed, Number(event.t || 0));
    if (event.type === "started") {
      vm.question = event.question;
      vm.followUp = Boolean(event.follow_up);
      vm.model = event.model || null;
      vm.modelId = event.model_id || null;
      vm.modelLabel = event.model_label || null;
    } else if (event.type === "turn") {
      if (String(event.text || "").trim()) vm.steps.push({ kind: "note", text: event.text, turn: event.turn });
    } else if (event.type === "fallback") {
      vm.steps.push({ kind: "fallback", from: event.from, to: event.to });
    } else if (event.type === "retry") {
      vm.steps.push({ kind: "retry", reason: event.reason });
    } else if (event.type === "tool_call") {
      const step = { kind: "tool", id: event.id, name: event.name, input: event.input || {}, done: false };
      if (event.name === "check_sql") step.round = vm.checks.length + 1;
      if (event.name === "check_sql") vm.checks.push(step);
      vm.steps.push(step);
      calls.set(event.id, step);
    } else if (event.type === "tool_result") {
      const step = calls.get(event.id);
      if (!step) continue;
      Object.assign(step, { done: true, ok: Boolean(event.ok), error: event.error || null,
        exitCode: event.exit_code, data: event.data || {} });
      if (step.ok && step.name === "search_catalog") vm.candidates.push(...(step.data.hits || []));
      if (step.ok && step.name === "catalog_context") {
        for (const name of step.data.tables || []) if (!vm.taken.tables.includes(name)) vm.taken.tables.push(name);
        for (const name of step.data.columns || []) if (!vm.taken.columns.includes(name)) vm.taken.columns.push(name);
      }
    } else if (event.type === "answer") {
      const last = vm.steps[vm.steps.length - 1];
      if (last && last.kind === "note" && last.text === event.text) vm.steps.pop();
      vm.answer = answerView(event, event.text);
    } else if (event.type === "finished") {
      vm.status = event.status;
      vm.reason = event.reason || null;
      vm.detail = event.detail === undefined ? null : event.detail;
      vm.usage = event.usage || null;
      vm.storeProblem = event.store_problem || null;
    }
  }
  return vm;
}

// The answer part of the view model, from an answer event or a stored turn's view (the same
// keys): the server's placeholder list when it gave one, else the ones read from the SQL.
function answerView(source, text) {
  const fromServer = !source.placeholder_check_error && Array.isArray(source.placeholders);
  return {
    text: text || "", sql: source.sql || null, brief: source.brief || "",
    briefMissing: Boolean(source.brief_missing),
    placeholders: fromServer ? source.placeholders
      : extractPlaceholders(source.sql).map((p) => ({ text: p.text, table: null, column: null })),
    parsed: parseBrief(source.brief),
    memory: memoryView(source.memory),
    process: source.process || null,
  };
}

/**
 * A turn read back from the server's record (a conversation reopened after a restart) as
 * the same view model a live run makes, so the page draws it with the same parts: the
 * answer from the turn's ``view`` (what the record kept of the answer event), no steps
 * (the tool results were not recorded), the usage when it was kept.
 */
export function storedViewModel(turn) {
  const view = turn.view || null;
  return {
    question: turn.question, followUp: Number(turn.turn) > 1, model: null, modelId: null, modelLabel: null,
    status: turn.status, reason: null, detail: null, usage: view ? view.usage || null : null,
    storeProblem: null, elapsed: 0, steps: [], answer: view && turn.answer ? answerView(view, turn.answer) : null,
    candidates: [], taken: { tables: [], columns: [] }, checks: [],
  };
}

/**
 * What the page shows of a turn's memory (the answer event's memory, read from the state
 * card): {tag, notices, statements, assumptions, problem}. tag names the topic and the SQL
 * version of this answer; notices are the lines the server added to the answer (guard,
 * archive, budget); asks are the other asks of the same message, each with its own topic,
 * version, SQL and placeholders; statements and assumptions are what is in effect after the turn; problem
 * says when the model's increment block was missing or did not check out. null without
 * memory (an older server).
 */
export function memoryView(memory) {
  if (!memory) return null;
  const view = memory.view || {};
  const tagOf = (item) => [
    item.topic ? `话题 #${item.topic}${item.topic_name ? ` ${item.topic_name}` : ""}` : null,
    item.version ? `SQL v${item.version}${item.new_version ? "（新版）" : ""}` : null,
  ].filter(Boolean).join(" · ") || null;
  const statements = (view.statements || []).map((item) =>
    `${item.pending ? "待定 " : ""}第 ${item.turn} 轮「${item.text}」`);
  const assumptions = [...(view.params || []), ...(view.conditions || [])];
  let problem = null;
  if (memory.block === "missing") problem = "模型没有交回增量块：状态卡里由模型给的字段沿用上一版。";
  else if (memory.block === "invalid") {
    problem = `增量块没通过校验（${(memory.problems || []).join("；")}）：状态卡里由模型给的字段沿用上一版。`;
  } else if (memory.sql_missing) problem = "答案里的 SQL 没标哪一段是当前版：当前 SQL 没有更新。";
  return {
    tag: tagOf(memory), notices: memory.notices || [], statements, assumptions, problem,
    asks: (memory.asks || []).map((item) => ({ tag: tagOf(item), note: item.note || null, sql: item.sql,
      check: item.check || null, placeholders: item.placeholders || [] })),
  };
}

// One line under a conversation's title in the history list: how many questions, when it was
// last updated (today: the time; this year: month-day and time; else the date), and whether it
// is answering now or an older record that can only be read. ``now`` and ``offset`` are for
// tests; the page passes neither and gets the browser's clock and time zone.
export function historyMeta(row, now, offset) {
  const parts = [`${Number(row.turns) || 0} 问`];
  const when = row.updated ? localParts(row.updated, offset) : null;
  if (when) {
    const today = localParts(now || new Date().toISOString(), offset);
    if (when.date === today.date) parts.push(`今天 ${when.time}`);
    else if (when.date.slice(0, 4) === today.date.slice(0, 4)) parts.push(`${when.date.slice(5)} ${when.time}`);
    else parts.push(when.date);
  }
  if (row.confirmed) parts.push(`已确认 ${row.confirmed}`);
  if (row.helpful) parts.push(`有用 ${row.helpful}`);
  if (row.via === "mcp") parts.push("Agent 经 MCP 问的");
  if (row.running) parts.push("回答中");
  if (row.read_only) parts.push("旧格式，只读");
  return parts.join(" · ");
}

function localParts(iso, offset) {
  const moment = new Date(iso);
  if (Number.isNaN(moment.getTime())) return null;
  let shifted = moment;
  if (offset) {
    const sign = offset.startsWith("-") ? -1 : 1;
    const [hours, minutes] = offset.slice(1).split(":").map(Number);
    shifted = new Date(moment.getTime() + sign * (hours * 60 + minutes) * 60000);
  } else {
    shifted = new Date(moment.getTime() - moment.getTimezoneOffset() * 60000);
  }
  const text = shifted.toISOString();
  return { date: text.slice(0, 10), time: text.slice(11, 16) };
}

// What a mark on an answer says: the level as the page names it, the date and the note.
export function markText(mark) {
  if (!mark || !mark.level) return null;
  const level = mark.level === "confirmed" ? "已确认为标准答案" : "标为有用（未确认）";
  const day = typeof mark.at === "string" ? mark.at.slice(0, 10) : "";
  return [level, day, mark.note ? `依据：${mark.note}` : ""].filter(Boolean).join(" · ");
}

/**
 * The keys that send the question, as the page says them: both, on every system (the page
 * sends on Ctrl + Enter and on ⌘ + Enter alike), so the hint never names a key the asker's
 * keyboard lacks.
 */
export const SEND_KEYS = "Ctrl + Enter 或 ⌘ + Enter 发送";

// ------------------------------------------------------------------ the reasoning view (W3)
// The wording table: every fixed sentence the reasoning view shows. The server computes the
// rows (templated sentences, sources, unconfirmed items); this turns them into what the page
// says, so the words are checked in one place (lengths, the forbidden words).

export const REASONING_TEXT = {
  heading: "怎么得出这个答案的",
  cats: {
    you: "你说的", cat: "答案写了同样的条件", tent: "答案说这是暂定的",
    maybe: "答案没写明", none: "答案没写依据",
  },
  chips: {
    cat: "答案写了同样的条件（见详情）", tent: "答案说这是暂定的（见详情）",
    maybe: "答案没写明（可能有关的说明见详情）", none: "答案没写依据",
  },
  use: {
    stop: "先别用：查询里还有没定的取值，或还有问题等你回答。",
    go: (n) => `可以先用，但有 ${n} 处待确认；确认前别直接对外报。`,
    none: "没有发现待确认的地方；目录仍在草拟，结果仅供参考。",
  },
  legend: "左边实线 = 答案里写了同样的条件，虚线 = 答案没写同样的条件（可能写法不同，见详情） · 「目录」= 这批数据的说明书",
  noBlock: "这轮模型没交结构化说明",
  step5: "和目录不冲突（不代表口径一定对）",
  steps: ["理解你的问题", "在目录里找", "选表", "定做法", "写查询并检查", "结论与待确认"],
  stepAsk: "需要你确认",
  basisStrong: "答案里的说明（模型写的）：",
  basisWeak: "可能有关的说明（答案没写明是这一条，按列名对上的）：",
  premises: "模型写下的前提：",
  listed: "结果里列出：",
  unmatched: "答案说了、但查询里没找到对应写法的",
  unmatchedNone: "这一轮没有。",
  checkTitle: (n, k) => `请帮忙核对：目录里还没写清楚的地方（上面 ${n} 处，共 ${k} 条）`,
  checkHelp: "对「一行是什么」：没问题 = 你认为目录这样写符合业务。对目录里的问题：知道答案就点「我来回答」。拿不准都点「不清楚」。回答会记在这次问答里，待确认问题页会汇总给目录负责人。",
  fallback: "这一步的写法还不能自动翻成中文（原文见详情）",
  verdicts: {
    grain: [["ok", "没问题"], ["doubt", "有疑问"], ["unsure", "不清楚"]],
    question: [["answer", "我来回答"], ["unsure", "不清楚"]],
    tentative: [["keep", "就这样算"], ["change", "要改"], ["unsure", "不清楚"]],
  },
  verdictDone: { ok: "已记：没问题", doubt: "已记：有疑问", unsure: "已记：不清楚", answer: "已记：你的回答",
    keep: "已记：就这样算", change: "已记：要改" },
};

// Words the main layer never shows (D): the reader sees plain words, not the rules' terms.
export const REASONING_FORBIDDEN = ["强", "弱", "片段", "绑定", "增量块", "概念", "分区"];

/**
 * The reasoning view as the page draws it: the unconfirmed items grouped by name (the one
 * number the main layer uses), the use sentence, the six steps' one-liners, each row's
 * source chip and its 「待确认」 tag (first occurrence in a part only), and whether rows fold.
 */
export function reasoningModel(view) {
  const T = REASONING_TEXT;
  const unconfirmed = view.unconfirmed || [];
  const groups = [];
  for (const u of unconfirmed) {
    const g = groups.find((x) => x.name === u.name && x.kind === u.kind);
    if (g) g.items.push(u); else groups.push({ name: u.name, kind: u.kind, items: [u] });
  }
  const n = groups.length;
  const rows = (view.blocks || []).flatMap((b) => b.rows);
  const cats = { you: 0, cat: 0, tent: 0, maybe: 0, none: 0 };
  for (const r of rows) cats[r.cat] = (cats[r.cat] || 0) + 1;
  const summary = `${rows.length} 项做法：` + Object.entries(cats).filter(([, v]) => v)
    .map(([k, v]) => `${T.cats[k]} ${v} 项`).join("，");
  const use = view.tier === "go" ? T.use.go(n) : T.use[view.tier] || T.use.none;
  const tools = view.tools || [];
  const hasBlock = view.has_block !== false;
  const step1 = (view.prev ? "接着上一个问题；" : "")
    + (view.statements ? `你这轮说了 ${view.statements} 句口径` : "按你的问题理解要算什么");
  const steps = [
    { n: 1, title: T.steps[0], line: hasBlock ? step1 : T.noBlock },
    ...(view.open_question ? [{ n: "1′", title: T.stepAsk, line: "这轮有一个问题等你回答", ask: true }] : []),
    { n: 2, title: T.steps[1], line: `搜了 ${tools.filter((t) => t === "search_catalog").length} 次，查了 ${tools.filter((t) => t === "query_catalog").length} 张表的说明` },
    { n: 3, title: T.steps[2], line: hasBlock ? `用 ${(view.tables || []).length} 张表` : T.noBlock },
    { n: 4, title: T.steps[3], line: hasBlock ? summary : T.noBlock },
    { n: 5, title: T.steps[4], line: T.step5 },
    { n: 6, title: T.steps[5], line: hasBlock ? `${n} 处待确认` : T.noBlock },
  ];
  const questionNames = new Set(unconfirmed.filter((u) => u.kind === "question").map((u) => u.name).filter(Boolean));
  const fold = rows.length > 8;
  const keep = (r) => ["you", "tent"].includes(r.cat) || r.kind === "fallback"
    || [...questionNames].some((nm) => r.s.includes(`「${nm}」`));
  const blocks = (view.blocks || []).filter((b) => b.rows.length || b.listed.length).map((b) => {
    const seen = new Set();
    const decorate = (r) => {
      const hit = [...questionNames].filter((nm) => r.s.includes(`「${nm}」`) && !seen.has(nm));
      hit.forEach((nm) => seen.add(nm));
      return { ...r, solid: r.strength === "strong" && r.cat !== "tent", warn: hit,
        chip: r.cat === "you" ? null : T.chips[r.cat] || T.chips.none,
        where: r.tables && r.tables.length ? r.tables.join("、") : (b.uses || []).join("、") };
    };
    const shown = (fold ? b.rows.filter(keep) : b.rows).map(decorate);
    const rest = fold ? b.rows.filter((r) => !keep(r)).map(decorate) : [];
    return { title: b.title, listed: b.listed, shown, rest };
  });
  return { n, groups, cats, summary, use, steps, blocks, fold, total: unconfirmed.length };
}

/** A group's line in the step-6 panel. */
export function groupLine(group) {
  if (group.kind === "question") {
    return group.items.length > 1 ? `：目录里还有 ${group.items.length} 个没答的问题` : "：目录里还有没答的问题";
  }
  return "：" + (group.items[0].what || "");
}

// ------------------------------------------------------------------ W2: against the turn before

/** What the comparison strip says, line by line (pure: the page draws it, node tests it). */
export function compareModel(cmp) {
  const changed = cmp.sql.lines.filter(([op]) => op !== " ").length;
  const sqlLine = (cmp.sql.changed ? `SQL：改了 ${changed} 行（展开看）` : "SQL：无变化")
    + (cmp.sql.normalised ? "" : "（有一方未能规范化：按原文比较，排版不同也会显示为改动）");
  const p = cmp.placeholders;
  const placeLine = !p ? null
    : !p.added.length && !p.removed.length ? (p.same.length ? `占位：不变（${p.same.length} 处）` : null)
      : "占位：" + [p.added.length ? `新增 ${p.added.join("、")}` : null, p.removed.length ? `去掉 ${p.removed.join("、")}` : null,
        p.same.length ? `不变 ${p.same.length} 处` : null].filter(Boolean).join(" / ");
  return {
    title: cmp.title + (cmp.unchanged ? "：无变化" : ""),
    lines: [cmp.role_note ? `模型说明：${cmp.role_note}` : null, cmp.table_switch, sqlLine, placeLine].filter(Boolean),
    back: `回到第 ${cmp.against} 轮的 SQL`,
  };
}

// ------------------------------------------------------------------ W1: the question card, changing a step

/** The question card of a turn's 未决问题 (``card`` from the reasoning view's ``open_card``).
 * Clickable only on the latest turn; each option sends its whole text, never its number. A
 * default that is not one of the options is its own line. */
export function questionCard(card, turn, latest, answeredBy) {
  if (!card) return null;
  const prefix = `（回答第 ${turn} 轮的问题）`;
  const marked = card.options.includes(card.default);
  return {
    text: card.text,
    clickable: Boolean(latest),
    options: card.options.map((option) => ({ label: option, send: prefix + option,
      isDefault: marked && option === card.default })),
    defaultLine: card.default && !marked ? `暂按此计算：${card.default}` : null,
    other: (said) => prefix + said.trim(),
    answered: latest ? null : (answeredBy ? `后来第 ${turn + 1} 轮问的是：「${answeredBy}」` : "后来没有再问"),
  };
}

/** Rows a reader may change by a follow-up (W1): 暂定, 答案没写明, 答案没写依据. Each change
 * names the text it replaces -- the answer's condition rows when there are any (the reader
 * picks one when several), else the query fragment. */
export function changeChoices(row) {
  if (!["tent", "maybe", "none"].includes(row.cat) || row.kind === "fallback") return null;
  const said = (row.basis || []).filter(Boolean);
  return said.length ? said : (row.sql || []).slice(0, 1);
}

export function changeText(original, wanted) {
  return `把『${original}』改为：${wanted.trim()}`;
}
