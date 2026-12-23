// The ask panel (#/ask, #/ask/<conversation>): a question goes to the server, a model there
// answers it through the catalog tools, and this view polls the run's events and draws
// them as they arrive. The page never runs SQL and never changes the catalog: the only
// write is a 待确认 gap the reader chooses to record -- one click on 「记入待确认」 beside a
// placeholder, with a definition when the reader types one -- sent to the pending file
// through POST /api/pending when the server has one (the model has no tool that writes it;
// a gap someone already recorded is reported, not appended again). Model text and catalog text are untrusted:
// they only ever become text nodes. When the server lists several models, a picker lets
// the reader choose the one that answers each question; the last choice is remembered in
// this browser (localStorage, when the browser allows it). Beside the panel, the history
// lists every conversation the server keeps (GET /api/ask/conversations), newest first:
// opening one goes to #/ask/<id>, and each can be renamed or deleted (its record moves to the
// server's trash folder).

import { api, append, badge, code, failureText, fold, grid, h, joined, text } from "./dom.js";
import {
  REASON_TEXT, REASONING_TEXT, SEVERITY_TEXT, STATUS_TEXT, TOOL_TEXT, groupLine, modelOptionText, pendingPayload,
  changeChoices, changeText, compareModel, pendingResult, questionCard, reasoningModel,
  historyMeta, markText, pickModel, questionLength, SEND_KEYS, storedViewModel, termPayload, usageText, viewModel,
} from "./askview.js";

const MODEL_KEY = "scope-lineage-service.ask.model";

function remembered() {
  try {
    return window.localStorage.getItem(MODEL_KEY);
  } catch (error) {
    return null;
  }
}

function remember(id) {
  try {
    window.localStorage.setItem(MODEL_KEY, id);
  } catch (error) {
    // private window or blocked storage: the picker just starts on the default next time
  }
}

const KIND_TEXT = { concept: "概念", metric: "指标", attribute: "属性", identifier: "标识", code_set: "码值集", table: "表" };

async function postJson(path, payload) {
  let response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload),
      credentials: "same-origin",
    });
  } catch (error) {
    // nothing answered: shown like a server error, so the control is usable again
    return { status: 0, body: { error: { kind: "unreachable", message: failureText(error) } } };
  }
  let body = null;
  try {
    body = await response.json();
  } catch (error) {
    body = null;
  }
  return { status: response.status, body };
}

function message(body, status) {
  return body && body.error ? body.error.message : `请求失败（HTTP ${status}）`;
}

function setHash(conversation) {
  const target = conversation ? `#/ask/${encodeURIComponent(conversation)}` : "#/ask";
  if (window.location.hash !== target) window.history.replaceState(null, "", target);
}

// ------------------------------------------------------------------ the view

export async function ask(id, params) {
  const { status, body } = await api("/api/ask/status");
  if (status === 404) return notConfigured(body);
  if (status !== 200) throw new Error(message(body, status));
  if (!body.available) return unavailable(body);
  const panel = new Panel(body);
  if (id) await panel.resume(id);
  panel.loadHistory();
  // a catalog page's 「问关于 X 的数」 begins the question; the reader finishes it
  const begun = !id && params ? (params.get("q") || "").slice(0, 200) : "";
  if (begun && !panel.question.value) {
    panel.question.value = begun;
    window.setTimeout(() => {
      panel.question.focus();
      panel.question.setSelectionRange(begun.length, begun.length);
    }, 0);
  }
  return [panel.layout];
}

function notConfigured(body) {
  return [
    h("h1", {}, "问数"),
    h("p", { class: "error" }, "问数面板没有启用。"),
    h("p", {}, "启动服务时加 ", code("--ask"), " 才会启用：每个问题都会在服务器上调用模型，产生费用，",
      "并把问题和工具返回的目录文字发给模型提供方；凭据从服务器的环境里取，不经过浏览器。"),
    h("p", {}, "没有密钥时，可以加 ", code("--ask-dev-fake-model"), " 预览这个页面：假模型按脚本调用目录工具，",
      "不调用任何模型，答案不能当真。"),
    body && body.error ? h("p", { class: "muted" }, body.error.message) : null,
  ];
}

function unavailable(info) {
  return [
    h("h1", {}, "问数"),
    h("p", { class: "error" }, "问数面板现在用不了：", text(info.reason)),
    h("p", { class: "muted" }, "浏览目录不受影响。补上原因里说的东西后重启服务。"),
  ];
}

class Panel {
  constructor(info) {
    this.info = info;
    this.conversation = null;
    this.running = null;
    this.runs = h("div", { class: "ask-runs" });
    // No maxlength: the browser would cut a long paste silently; the length note says when
    // it is over the server's limit and send() refuses it.
    this.maxChars = info.max_question_chars;
    this.question = h("textarea", { id: "ask-question", rows: "3",
      placeholder: `问一个数据问题，比如：上个月新增了多少客户？也可以贴一段 SQL 让它审查或解释（最多 ${questionLength("", this.maxChars).limit} 字）。`,
      "aria-label": "数据问题" });
    this.length = h("p", { class: "muted ask-length", "aria-live": "polite" },
      questionLength("", this.maxChars).text);
    this.question.addEventListener("input", () => this.showLength());
    // The send key and the stop key take the same place (one shows at a time); 新对话 sits above
    // the history, away from them, so a miss does not drop the conversation's context.
    this.submit = h("button", { type: "submit", class: "primary" }, "提问");
    this.stop = h("button", { type: "button", onclick: () => this.cancel() }, "停止");
    this.fresh = h("button", { type: "button", class: "ask-new", onclick: () => this.restart(),
    }, "＋ 新对话");
    this.status = h("p", { class: "muted", role: "status" });
    this.stop.disabled = true;
    this.stop.hidden = true;
    this.models = info.models || [];
    this.picker = this.models.length > 1 ? modelPicker(this.models) : null;
    const form = h("form", { class: "ask-form", onsubmit: (event) => { event.preventDefault(); this.send(); } },
      this.question, this.length, h("div", { class: "ask-buttons" },
        this.picker ? h("label", { class: "ask-model" }, "模型 ", this.picker) : null,
        this.submit, this.stop, h("span", { class: "muted ask-keys" }, SEND_KEYS), this.status));
    this.question.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) { event.preventDefault(); this.send(); }
    });
    this.root = h("div", { class: "ask" },
      h("h1", {}, "问数", info.fake ? badge("假模型", "warn") : null),
      info.fake ? h("div", { class: "fake-banner", role: "alert" },
        h("strong", {}, "开发用假模型。"),
        "服务以 --ask-dev-fake-model 启动：没有调用任何模型，下面的过程和答案是脚本按目录拼出来的，不是答案。")
        : this.picker ? h("p", { class: "ask-notice" },
          "每个问题都会在服务器上调用所选的模型，产生费用，",
          "并把问题、工具返回的目录文字和写出的 SQL 发给那个模型的提供方。不同模型的回答质量不同。")
        : h("p", { class: "ask-notice" },
          `每个问题都会在服务器上调用模型（${text(info.model)}，effort ${text(info.effort)}），产生费用，`,
          "并把问题、工具返回的目录文字和写出的 SQL 发给模型提供方。"),
      h("p", { class: "muted" },
        "模型按目录工具（检索、取数包、查询、SQL 检查）写 SQL；不执行 SQL，也不改目录。",
        info.pending ? "模型不会替你记待确认：要记就在答案的「待确认」下点「记入待确认」。" : "",
        "追问带对话状态卡（话题、当前 SQL 及版本、你给过的说法），模型可以按轮号取回更早的回答；每题开头告诉模型今天的日期。",
        info.conversations.stored
          ? "对话的完整记录（含你的问题和贴进来的 SQL）存在服务器磁盘上，服务重启后还能接着问。"
          : `对话只存在服务内存里：服务重启或闲置超过 ${Math.round(info.conversations.max_idle_seconds / 60)} 分钟就没了。`,
        `每题上限：${info.limits.max_turns} 轮、${info.limits.max_tool_calls} 次工具调用、`,
        `${info.limits.max_output_tokens} 个输出 token、${info.limits.max_seconds} 秒。`),
      form, this.runs);
    // a setting, not part of asking: it sits under the history in the side column
    this.manage = h("div", { class: "ask-manage" });
    drawModelManager(this.manage, (view) => this.modelsChanged(view));
    this.historyList = h("ul", { class: "ask-history-list" });
    this.historyNote = h("p", { class: "muted ask-history-note" });
    const wide = typeof window.matchMedia === "function" && window.matchMedia("(min-width: 60rem)").matches;
    this.marks = new Map();     // run id -> its mark, as the conversation's record has it
    this.markBars = new Map();  // run id -> the mark bar drawn under its answer
    this.reasonings = new Map();  // run id -> its reasoning view box (fetched once)
    this.searchQuery = "";
    this.searchInput = h("input", { type: "search", maxlength: "200", placeholder: "搜历史：问题、SQL、答案",
      "aria-label": "搜历史对话" });
    this.searchInput.addEventListener("search", () => { if (!this.searchInput.value.trim()) this.runSearch(); });
    this.searchCases = h("input", { type: "checkbox" });
    const searchForm = h("form", { class: "ask-history-search", role: "search",
      onsubmit: (event) => { event.preventDefault(); this.runSearch(); } },
    this.searchInput, h("button", { type: "submit" }, "搜"),
    h("label", { class: "muted" }, this.searchCases, " 只看已标记的回答"));
    this.history = h("details", { class: "ask-history", open: wide },
      h("summary", {}, "历史对话"), searchForm, this.historyNote, this.historyList);
    // 新对话 sits above the history (outside its fold, so it shows on a narrow screen too).
    this.side = h("div", { class: "ask-side" }, this.fresh, this.history, this.manage);
    this.layout = h("div", { class: "ask-layout" }, this.side, this.root);
  }

  /** After the manager changed the models: the picker shows the new list and default. */
  modelsChanged(view) {
    const models = (view.models || []).filter((m) => !m.stale).map((m) => ({
      id: m.id, label: m.label, available: m.available, reason: m.reason, default: m.default,
    }));
    this.models = models;
    if (this.picker) {
      const fresh = modelPicker(models);
      this.picker.replaceWith(fresh);
      this.picker = fresh;
    } else if (models.length > 1) {
      this.picker = modelPicker(models);
      this.submit.before(h("label", { class: "ask-model" }, "模型 ", this.picker));
    }
  }

  // ------------------------------------------------------------------ the history

  runSearch() {
    this.searchQuery = this.searchInput.value.trim();
    this.loadHistory();
  }

  async loadHistory() {
    if (this.searchQuery) return this.loadSearch();
    const { status, body } = await api("/api/ask/conversations", { limit: 100 });
    if (status !== 200) {
      this.historyList.replaceChildren();
      this.historyNote.textContent = status === 403
        ? "这个服务能被别的机器访问，对话列表默认不开放（启动时加 --ask-allow-remote 才显示）。"
        : message(body, status);
      return;
    }
    this.drawHistory(body);
  }

  drawHistory(body) {
    const rows = body.conversations || [];
    this.history.querySelector("summary").textContent = `历史对话（${body.total ?? rows.length}）`;
    this.historyNote.textContent = rows.length ? (body.stored ? "" : "只存在服务内存里：重启就没了。")
      : "还没有对话。";
    this.historyList.replaceChildren(...rows.map((row) => this.historyRow(row)));
  }

  async loadSearch() {
    const query = this.searchQuery;
    const { status, body } = await api("/api/ask/search",
      { q: query, cases: this.searchCases.checked ? "1" : null, limit: 30 });
    if (query !== this.searchQuery) return; // a newer search went out meanwhile
    this.history.querySelector("summary").textContent = "历史对话：搜索结果";
    if (status !== 200) {
      this.historyList.replaceChildren();
      this.historyNote.textContent = status === 403
        ? "这个服务能被别的机器访问，历史搜索默认不开放（启动时加 --ask-allow-remote 才能用）。"
        : message(body, status);
      return;
    }
    const back = h("button", { type: "button", class: "link-button",
      onclick: () => { this.searchInput.value = ""; this.runSearch(); } }, "回到对话列表");
    this.historyNote.replaceChildren(
      body.hits.length ? `「${query}」：${body.total} 处` + (body.total > body.hits.length ? `，显示前 ${body.hits.length} 处` : "")
        : `「${query}」：没有找到。`, " ", back);
    this.historyList.replaceChildren(...body.hits.map((hit) => {
      const current = hit.conversation === this.conversation;
      return h("li", { class: current ? "ask-history-item current" : "ask-history-item" },
        h("a", { href: `#/ask/${encodeURIComponent(hit.conversation)}`, class: "ask-history-title" },
          text(hit.question)),
        h("div", { class: "muted ask-history-meta" }, `${text(hit.title)} · 第 ${hit.turn} 轮`,
          hit.mark ? [" ", badge(hit.mark.level === "confirmed" ? "已确认" : "有用", hit.mark.level === "confirmed" ? "ok" : null)] : null),
        hit.snippet ? h("div", { class: "ask-history-snippet" }, text(hit.snippet)) : null);
    }));
  }

  // The bar under a finished answer: mark it 有用 (one click) or 确认为标准答案 (an optional
  // note), or clear the mark. Marked answers are what the model's search_cases tool finds,
  // in other conversations, as leads. Kept per run, so redrawing the run keeps its state.
  /** The reasoning view of a finished answer, fetched once per run and kept (W3). */
  reasoningBox(runId, readOnly) {
    if (this.reasonings.has(runId)) return this.reasonings.get(runId);
    const box = h("section", { class: "reasoning", "aria-label": REASONING_TEXT.heading, hidden: true });
    this.reasonings.set(runId, box);
    const conversation = this.conversation;
    const load = async (tries) => {
      const { status, body } = await api("/api/ask/reasoning", { conversation, run: runId }).catch(() => ({ status: 0 }));
      if (status !== 200 || !body) return;
      if (body.pending && tries > 0) { setTimeout(() => load(tries - 1), 700); return; }
      // the other asks' comparisons have no 「回到第 N 轮」 button: it names no ask
      const compared = [
        body.compare ? drawCompare(body.compare, {
          readOnly: readOnly || body.read_only,
          ask: (question) => { this.question.value = question; this.showLength(); this.send(); },
        }) : null,
        ...(body.compare_asks || []).map((cmp) => drawCompare(cmp, { readOnly: true })),
      ].filter(Boolean);
      const compare = compared.length ? h("div", {}, compared) : null;
      if (body.steps) {
        drawSteps(box, body.steps, {
          compare,
          card: questionCard((body.reasoning || {}).open_card, body.turn,
            body.latest && !(readOnly || body.read_only), body.answered_by),
          ask: readOnly || body.read_only || !body.latest ? null
            : (question) => { this.question.value = question; this.showLength(); this.send(); },
          // an item found only approximately: the asker may record their word for the object
          recordTerm: readOnly || body.read_only || !this.info.pending ? null
            : (phrase, object) => postJson("/api/pending", termPayload(phrase, object, body.question)),
        });
        return;
      }
      if (!body.reasoning) {
        if (compare) { box.replaceChildren(compare); box.hidden = false; }
        return;
      }
      const ask = readOnly || body.read_only || !body.latest ? null
        : (question) => { this.question.value = question; this.showLength(); this.send(); };
      drawReasoning(box, body.reasoning, body.verdicts || {}, {
        compare, topicLabel: body.topic_label, ask,
        card: questionCard(body.reasoning.open_card, body.turn, body.latest && !(readOnly || body.read_only), body.answered_by),
        readOnly: readOnly || body.read_only,
        save: (ref, verdict, note) => postJson("/api/ask/verdict", { conversation, run: runId, ref, verdict, note }),
        showSql: () => { const sql = box.parentNode && box.parentNode.querySelector(".ask-answer pre, .ask-answer code, pre"); if (sql) sql.scrollIntoView({ block: "center" }); },
      });
    };
    load(6);
    return box;
  }

  markBar(runId, readOnly) {
    if (this.markBars.has(runId)) return this.markBars.get(runId);
    const conversation = this.conversation;
    const bar = h("div", { class: "ask-mark" });
    const draw = (mark, problem) => {
      const state = h("span", { class: "muted" }, markText(mark)
        || "标了的回答，之后别的对话问到相近的问题时，模型会拿它当参考线索（仍要重新核对）。");
      if (readOnly) { bar.replaceChildren(state); return; }
      const post = async (level, extra) => {
        const { status, body } = await postJson("/api/ask/mark", { conversation, run: runId, level, ...extra });
        if (status !== 200) { draw(mark, message(body, status)); return; }
        this.marks.set(runId, body.mark);
        draw(body.mark);
        this.loadHistory();
      };
      const confirmForm = () => {
        const input = h("input", { type: "text", maxlength: "200", value: (mark && mark.note) || "",
          placeholder: "（可不填）依据，比如：和月报核对过", "aria-label": "确认的依据（可不填）" });
        bar.replaceChildren(h("form", { class: "ask-mark-confirm", onsubmit: (event) => {
          event.preventDefault();
          const note = input.value.trim();
          post("confirmed", note ? { note } : {});
        } }, h("strong", {}, "确认为标准答案"), " ", input, h("button", { type: "submit" }, "确认"),
        h("button", { type: "button", onclick: () => draw(mark) }, "取消")));
        input.focus();
      };
      bar.replaceChildren(); // append, not replaceChildren: it skips the nulls
      append(bar, [h("strong", {}, "标记："), " ",
        h("button", { type: "button", disabled: Boolean(mark && mark.level === "helpful"),
          onclick: () => post("helpful") }, "有用"), " ",
        h("button", { type: "button", onclick: confirmForm },
          mark && mark.level === "confirmed" ? "改依据" : "确认为标准答案"), " ",
        mark ? h("button", { type: "button", class: "link-button", onclick: () => post(null) }, "取消标记") : null,
        " ", state, problem ? h("span", { class: "error", role: "status" }, " ", problem) : null]);
    };
    draw(this.marks.get(runId) || null);
    this.markBars.set(runId, bar);
    return bar;
  }

  historyRow(row) {
    const current = row.conversation === this.conversation;
    const open = h("a", { href: `#/ask/${encodeURIComponent(row.conversation)}`, class: "ask-history-title",
      "aria-current": current ? "true" : null, title: row.last_question ? `最后一问：${row.last_question}` : null },
    text(row.title));
    const rename = h("button", { type: "button", class: "link-button", disabled: row.read_only,
      onclick: () => this.renameRow(item, row) }, "改名");
    const remove = h("button", { type: "button", class: "link-button", disabled: row.running,
      onclick: () => this.deleteRow(row) }, "删除");
    const item = h("li", { class: current ? "ask-history-item current" : "ask-history-item" },
      open, h("div", { class: "muted ask-history-meta" }, historyMeta(row)),
      h("div", { class: "ask-history-actions" }, rename, remove));
    return item;
  }

  renameRow(item, row) {
    const input = h("input", { type: "text", value: row.title, maxlength: "80", "aria-label": "新的对话名" });
    const status = h("span", { class: "error", role: "status" });
    const save = async () => {
      const title = input.value.trim();
      if (!title) { status.textContent = "名字不能为空"; return; }
      const { status: code, body } = await postJson("/api/ask/conversation/title",
        { conversation: row.conversation, title });
      if (code !== 200) { status.textContent = message(body, code); return; }
      this.loadHistory();
    };
    const form = h("form", { class: "ask-history-rename",
      onsubmit: (event) => { event.preventDefault(); save(); } },
    input, h("button", { type: "submit" }, "保存"),
    h("button", { type: "button", onclick: () => this.loadHistory() }, "取消"), status);
    item.replaceChildren(form);
    input.focus();
    input.select();
  }

  async deleteRow(row) {
    if (!window.confirm(`删除对话「${row.title}」？\n记录会移到服务器存储目录下的 trash 文件夹，不会直接删掉。`)) return;
    const { status, body } = await postJson("/api/ask/conversation/delete", { conversation: row.conversation });
    if (status !== 200) {
      this.historyNote.textContent = message(body, status);
      return;
    }
    if (row.conversation === this.conversation) this.restart();
    this.loadHistory();
  }

  showLength() {
    const length = questionLength(this.question.value, this.maxChars);
    this.length.textContent = length.text;
    this.length.className = length.over ? "error ask-length" : "muted ask-length";
    return length;
  }

  setBusy(busy) {
    this.submit.disabled = busy;
    this.submit.hidden = busy;
    this.stop.disabled = !busy;
    this.stop.hidden = !busy;
    this.status.textContent = busy ? "回答中……" : "";
  }

  restart() {
    if (this.running) return;
    this.conversation = null;
    this.runs.replaceChildren();
    this.marks.clear();
    this.markBars.clear();
    this.reasonings.clear();
    setHash(null);
    this.question.focus();
    this.loadHistory();
  }

  async resume(conversation) {
    const { status, body } = await api("/api/ask/conversation", { conversation });
    if (status !== 200) {
      this.runs.append(h("p", { class: "error" }, message(body, status), " 可以直接开始新对话。"));
      setHash(null);
      return;
    }
    this.conversation = conversation;
    for (const turn of body.turns || []) if (turn.run && turn.mark) this.marks.set(turn.run, turn.mark);
    // A conversation read back from the store (after a restart) has turns but no runs: its
    // earlier answers are drawn from the record, as text.
    const older = (body.turns || []).slice(0, Math.max(0, (body.turns || []).length - (body.runs || []).length));
    for (const turn of older) this.runs.prepend(drawTurn(turn, this, body.read_only));
    if (body.read_only) {
      this.runs.prepend(h("p", { class: "error" }, "这个对话的记录是旧格式：只能看，不能接着问。可以开始新对话。"));
    }
    for (const run of body.runs) this.follow(run.run, run.question);
  }

  async send() {
    const question = this.question.value.trim();
    if (!question || this.running) return;
    if (this.showLength().over) {
      this.question.focus();
      return;
    }
    this.setBusy(true);
    const payload = { question };
    if (this.conversation) payload.conversation = this.conversation;
    if (this.picker && this.picker.value) payload.model = this.picker.value;
    const { status, body } = await postJson("/api/ask", payload);
    if (status !== 202) {
      this.setBusy(false);
      this.status.textContent = message(body, status);
      if (status === 404 && this.conversation) {
        this.conversation = null;
        setHash(null);
        this.status.textContent += "（下一问会开新对话）";
      }
      return;
    }
    this.conversation = body.conversation;
    setHash(body.conversation);
    retireCards(this.runs);
    this.question.value = "";
    this.showLength();
    this.loadHistory();
    this.follow(body.run, question);
  }

  async cancel() {
    if (!this.conversation) return;
    this.stop.disabled = true;
    const { status, body } = await postJson("/api/ask/cancel", { conversation: this.conversation });
    if (status !== 200) this.status.textContent = message(body, status);
  }

  async follow(runId, question) {
    const box = h("section", { class: "ask-run" }, h("h2", {}, question));
    this.runs.prepend(box); // newest first: the answer just asked for sits right under the form
    const events = [];
    let after = 0;
    for (;;) {
      const { status, body } = await api("/api/ask/events",
        { conversation: this.conversation, run: runId, after, wait: 20 });
      if (!this.root.isConnected && after > 0) return; // the reader went to another view
      if (status !== 200) {
        box.append(h("p", { class: "error" }, message(body, status)));
        break;
      }
      events.push(...body.events);
      after = body.next;
      const vm = viewModel(events);
      if (!body.done) { this.running = runId; this.setBusy(true); }
      drawRun(box, vm, this, runId);
      if (body.done) break;
    }
    if (this.running === runId || this.running === null) {
      this.running = null;
      this.setBusy(false);
    }
    if (this.root.isConnected) this.loadHistory();
  }
}

// ------------------------------------------------------------------ models added on the page (W4)

/** The manager's rows: [{id, label, model, connection name, what can be done}]. */
export function managerRows(view) {
  const names = new Map((view.connections || []).map((c) => [c.id, c.name]));
  return (view.models || []).map((m) => ({
    id: m.id, label: m.label, model: m.model || "", effort: m.effort, maxTokens: m.max_tokens,
    connection: m.stale ? "连接已不在启动文件" : (names.get(m.connection) || "—"),
    page: m.page, stale: m.stale, isDefault: m.default, available: m.available,
    canEdit: m.page && !m.stale && view.writable, canDelete: m.page && view.writable,
    canDefault: !m.default && !m.stale && m.available && view.writable,
  }));
}

/** Question kinds as answers stored before the rename call them. */
const OLD_KINDS = { 要数: "写取数 SQL", 要解释: "解释表或口径", 要核对: "审查给的 SQL", 改上一题: "修改上一版 SQL" };

/** 管理模型: shown only when the server lists /api/ask/models and answers it (started with
 * --ask-models, reachable from this machine only). Add on a connection, change or delete a
 * page model, make any model the default; the connection's address never shows. */
async function drawModelManager(box, changed) {
  const { status, body } = await api("/api/ask/models").catch(() => ({ status: 0 }));
  if (status !== 200 || !body) return;
  const note = h("p", { class: "muted", role: "status" });
  const call = async (path, payload) => {
    note.textContent = "正在保存……";
    const { status: code, body: answerBody } = await postJson(path, payload);
    if (code !== 200) {
      note.textContent = answerBody && answerBody.error ? answerBody.error.message : `没保存（HTTP ${code}）`;
      return;
    }
    note.textContent = "已保存，马上生效。";
    draw(answerBody);
    changed(answerBody);
  };
  const draw = (view) => {
    const rows = managerRows(view).map((row) => h("tr", {},
      h("td", {}, row.label, row.isDefault ? badge("默认") : null, row.page ? badge("页面加的") : null),
      h("td", {}, code(row.model)), h("td", {}, row.connection),
      h("td", {}, row.effort || "—", row.maxTokens ? ` · ${row.maxTokens}` : ""),
      h("td", {},
        row.canDefault ? h("button", { type: "button", onclick: () => call("/api/ask/models/default", { id: row.id }) }, "设为默认") : null,
        row.canEdit ? h("button", { type: "button", onclick: () => {
          const label = window.prompt("新的显示名", row.label);
          if (label) call("/api/ask/models/update", { id: row.id, label });
        } }, "改名") : null,
        row.canDelete ? h("button", { type: "button", onclick: () => call("/api/ask/models/delete", { id: row.id }) }, "删除") : null)));
    const fields = {
      connection: h("select", { "aria-label": "连接" }, (view.connections || []).map((c) => h("option", { value: c.id }, c.name))),
      id: h("input", { placeholder: "id（小写字母数字）", "aria-label": "模型 id", maxlength: "40" }),
      label: h("input", { placeholder: "显示名", "aria-label": "显示名", maxlength: "60" }),
      model: h("input", { placeholder: "服务商的模型名", "aria-label": "模型名", maxlength: "200" }),
      effort: h("input", { placeholder: "effort（可空）", "aria-label": "effort", maxlength: "20" }),
      maxTokens: h("input", { type: "number", min: "1", placeholder: "max_tokens（可空）", "aria-label": "max_tokens" }),
      isDefault: h("input", { type: "checkbox" }),
    };
    const form = h("form", { class: "ask-manage-form", onsubmit: (event) => {
      event.preventDefault();
      const payload = { connection: fields.connection.value, id: fields.id.value.trim(), model: fields.model.value.trim() };
      if (fields.label.value.trim()) payload.label = fields.label.value.trim();
      if (fields.effort.value.trim()) payload.effort = fields.effort.value.trim();
      if (fields.maxTokens.value) payload.max_tokens = Number(fields.maxTokens.value);
      if (fields.isDefault.checked) payload.default = true;
      call("/api/ask/models/add", payload);
    } }, "在连接 ", fields.connection, " 上加一个：", fields.id, fields.label, fields.model, fields.effort,
    fields.maxTokens, h("label", {}, fields.isDefault, " 设为默认"), h("button", { type: "submit" }, "添加"));
    const wasOpen = Boolean(box.querySelector("details.ask-manage-box")?.open);
    box.replaceChildren(h("details", { class: "ask-manage-box", open: wasOpen }, h("summary", {}, "管理模型"),
      h("p", { class: "muted" }, "页面加的模型存在启动文件旁边的 .page.json 里，启动文件不动；连接（地址、密钥变量、网关开关）只能改启动文件。"),
      view.writable ? null : h("p", { class: "error" }, `只读：${view.reason || "不能写"}`),
      h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {},
        ["模型", "模型名", "连接", "effort · max_tokens", ""].map((t) => h("th", { scope: "col" }, t)))), h("tbody", {}, rows))),
      view.writable ? form : null, note));
  };
  draw(body);
}

function modelPicker(models) {
  const picked = pickModel(models, remembered());
  const select = h("select", { id: "ask-model", "aria-label": "回答这个问题的模型",
    onchange: () => remember(select.value) },
  models.map((model) => h("option", {
    value: model.id, disabled: !model.available, selected: model.id === picked,
    title: model.available ? null : text(model.reason),
  }, modelOptionText(model))));
  return select;
}

// ------------------------------------------------------------------ one run

// ``options.badges`` adds badges to the heading (a stored turn's round, topic and SQL
// version); ``options.readOnly`` draws the mark bar without its buttons.
function drawRun(box, vm, panel, runId, options = {}) {
  const head = h("h2", {}, text(vm.question),
    ...(options.badges || []),
    vm.followUp && !options.badges ? badge("追问") : null,
    panel.picker && vm.modelLabel ? badge(vm.modelLabel) : null,
    panel.info.fake ? badge("假模型", "warn") : null,
    badge(STATUS_TEXT[vm.status] || vm.status, vm.status === "done" ? "ok" : vm.status === "running" ? null : "warn"));
  const steps = h("ol", { class: "ask-steps" }, vm.steps.map((step) => h("li", {}, drawStep(step))));
  // Once there is an answer the steps fold away, so it sits right under the question; a
  // run still going, or one that ended without an answer, keeps them in view. An answer
  // that carries the process view shows that instead: every step's purpose, what was done,
  // what came back and how it was used, with the raw result folded under each step.
  const folded = vm.answer && vm.status !== "running" && vm.steps.length;
  const process = vm.answer && vm.answer.process;
  const shown = process && process.phases && process.phases.length;
  const processParts = [...(shown
    ? [h("p", { class: "ask-process-summary" }, h("strong", {}, "这道题是怎么答出来的："), text(process.summary)),
      fold(`过程（${process.phases.reduce((n, p) => n + p.steps.length, 0)} 步）：每一步要干什么、做了什么、得到什么、怎么用上的`,
        false, drawProcess(process, vm.steps))]
    : !vm.steps.length && vm.status !== "running" ? []
      : [folded ? fold(`过程（${vm.steps.length} 步）`, false, steps) : steps])];
  // A finished answer with a reasoning view (W3) shows it right under the question and folds
  // the tool-call process to the end; otherwise the process stays where it was.
  const reasoned = vm.answer && vm.status === "done" && runId && panel.conversation;
  const parts = [head, ...(reasoned ? [panel.reasoningBox(runId, Boolean(options.readOnly))] : processParts)];
  if (vm.status === "running") parts.push(h("p", { class: "muted" }, `回答中…… 已用 ${vm.elapsed} 秒`));
  if (vm.answer) parts.push(drawAnswer(vm, panel));
  if (vm.answer && vm.status === "done" && runId) parts.push(panel.markBar(runId, Boolean(options.readOnly)));
  if (reasoned) parts.push(...processParts);
  if (vm.status !== "running") parts.push(drawEnd(vm));
  box.replaceChildren(...parts);
}

// ------------------------------------------------------------------ the four steps

const VERDICT_CLASS = { stop: "stop", confirm: "confirm", ok: "ok", none: "none" };
const FOUND_TEXT = { "找到": "找到", "近似": "找到近似的", "没找到": "没找到" };

function itemTag(id, items) {
  const index = Math.max(0, items.findIndex((it) => it.id === id));
  return h("span", { class: `st-e st-e${index % 6}` }, id || "?");
}

/** Under an item found only approximately, one button that records the asker's word as a
 * name of the first catalog object the answer used for it (a pending line, gap_type term). */
function termButton(found, items, record) {
  const object = found.verdict === "近似" ? found.related.find((r) => r.id) : null;
  const item = items.find((it) => it.id === found.item);
  if (!record || !object || !item || !item.phrase) return null;
  // the item's words may carry more than the word (a value, a condition): the asker trims it first
  const word = h("input", { type: "text", maxlength: "200", value: item.phrase,
    "aria-label": `${object.name || object.id} 的叫法（改成你说的那个词再记）` });
  const note = h("span", { class: "muted", role: "status" });
  const button = h("button", { type: "submit", class: "btn" }, "记为待确认的叫法");
  const form = h("form", { class: "ask-fill st-term", onsubmit: async (event) => {
    event.preventDefault();
    const said = word.value.trim();
    if (!said) { note.textContent = "先写上你说的那个词。"; return; }
    button.disabled = true;
    const { status, body } = await record(said, object);
    const result = pendingResult(status, body);
    note.textContent = result.text || message(body, status);
    if (result.done) word.disabled = true;
    else button.disabled = false;
  } }, h("span", { class: "muted" }, `「${object.name || object.id}」在你的问题里叫：`), word, button, note);
  return form;
}

/** The answer's four steps (steps.py): understood as, found, table chosen, method; the
 * closing line on top. Everything shown is what the model wrote while answering or what the
 * catalog says; nothing is read back from prose. */
export function drawSteps(box, view, options = {}) {
  const items = (view.plan && view.plan.items) || [];
  const v = view.verdict || {};
  const top = h("div", { class: `st-top ${VERDICT_CLASS[v.level] || ""}` },
    h("strong", {}, text(v.head)), (v.stop || []).length || (v.confirm || []).length
      ? h("ul", {}, [...(v.stop || []), ...(v.confirm || [])].map((c) => h("li", {},
        c.item ? itemTag(c.item, items) : null, text(c.text), c.effect ? h("span", { class: "muted" }, ` —— ${c.effect}`) : null)))
      : null);
  // step 1
  const plan = view.plan || {};
  const step1 = h("section", { class: "st-step" }, h("h4", {}, "第 1 步 理解问题，定思路"),
    plan.kind || plan.approach
      ? h("p", {}, plan.kind ? [h("strong", {}, `需求：${OLD_KINDS[plan.kind] || plan.kind}。`), " "] : null, plan.approach ? `思路：${plan.approach}` : null)
      : h("p", { class: "muted" }, "这次模型没有先写思路。"),
    items.length ? h("table", { class: "st-table" }, h("thead", {}, h("tr", {}, ["", "你说的", "要找什么", "准备怎么搜"].map((t) => h("th", {}, t)))),
      h("tbody", {}, items.map((it) => h("tr", {}, h("td", {}, itemTag(it.id, items), ` ${text(it.category)}`, it.carry ? h("span", { class: "muted" }, `（${it.carry}）`) : null),
        h("td", {}, text(it.phrase)), h("td", {}, text(it.find)), h("td", {}, (it.terms || []).join("、") || "—"))))) : null);
  // step 2
  const step2 = h("section", { class: "st-step" }, h("h4", {}, "第 2 步 在目录里找到了什么"),
    (view.found || []).map((f) => h("div", { class: "st-found" },
      h("p", {}, itemTag(f.item, items), h("strong", {}, FOUND_TEXT[f.verdict] || "模型没写结论"), f.related.length ? "：" : null,
        joined(f.related.map((r) => [r.name ? `「${r.name}」` : text(r.text),
          r.columns.length ? h("span", { class: "muted" }, `（${r.columns.slice(0, 3).map((c) => c.split(".").slice(1).join(".")).join("、")}${r.columns.length > 3 ? ` 等 ${r.columns.length + r.more} 处` : ""}）`) : null]), "；")),
      termButton(f, items, options.recordTerm),
      f.unrelated.length ? h("p", { class: "muted" }, "看过但不相关：",
        joined(f.unrelated.map((u) => u.name ? `「${u.name}」${u.why ? `（${u.why}）` : ""}` : u.text), "；")) : null,
      f.verdict === "没找到" && f.searched.length ? h("p", { class: "muted" }, "搜过：", f.searched.join("、")) : null,
      f.missed.length ? h("details", { class: "st-missed" }, h("summary", null, `搜到过、答案没提到的（${f.missed.length} 个，不一定相关，核对时再看）`),
        joined(f.missed.map((m) => `「${m.name}」${m.where ? `（${m.where.split("；").slice(1).join("；").split("、").slice(0, 2).join("、")}）` : ""}`), "；")) : null)),
    view.untagged ? h("p", { class: "muted" }, `另有 ${view.untagged} 次查询没标明是为哪一项。`) : null);
  // step 3
  const choice = view.choice || { tables: [] };
  const facts = [["row", "一行是"], ["unique", "唯一性"], ["time", "取数"], ["additivity", "度量可加性"]];
  const step3 = h("section", { class: "st-step" }, h("h4", {}, "第 3 步 选表"),
    choice.tables.length ? h("table", { class: "st-table st-choice" },
      h("thead", {}, h("tr", {}, h("th", {}, "要求 / 目录写的"), choice.tables.map((t) => h("th", { class: t.chosen ? "on" : null }, `${t.label}${t.chosen ? " ✓" : ""}`, h("div", { class: "muted" }, t.table))))),
      h("tbody", {},
        items.map((it) => h("tr", {}, h("td", {}, itemTag(it.id, items), ` ${text(it.phrase)}`),
          choice.tables.map((t) => {
            const cols = t.cells[it.id];
            if (cols === null || cols === undefined) return h("td", { class: t.chosen ? "on" : null }, "—");
            return h("td", { class: `${t.chosen ? "on" : ""}${cols.length ? "" : " no"}` }, cols.length ? cols.join("、") : "没有");
          }))),
        facts.map(([key, label]) => h("tr", { class: "st-fact" }, h("td", {}, label),
          choice.tables.map((t) => h("td", { class: t.chosen ? "on" : null }, text(t.facts[key] === "semi_additive" ? "半可加（不能直接跨行求和）" : t.facts[key] === "additive" ? "可加" : t.facts[key]))))))) : null,
    (choice.reasons || []).map((r) => h("p", {}, h("strong", {}, "选它："), `${r.what} —— ${text(r.why)}`)),
    (choice.unchosen || []).map((r) => h("p", { class: "muted" }, "没选：", `${r.what} —— ${text(r.why)}`)),
    h("p", { class: "muted" }, "表里的列、一行是、取数、可加性由服务按目录填；选哪张、为什么是模型写的。"));
  // step 4
  const m = view.method || {};
  const pairs = (list) => h("ul", {}, list.map((p) => h("li", {}, h("code", {}, p.what), p.why ? ` —— ${p.why}` : null)));
  const step4 = h("section", { class: "st-step" }, h("h4", {}, "第 4 步 定做法"),
    h("div", { class: "st-grp" }, "用哪张表"), pairs(m.tables || []),
    (m.joins || []).length ? [h("div", { class: "st-grp" }, "怎么接"), h("ul", {}, m.joins.map((j) => h("li", {}, j)))] : null,
    h("div", { class: "st-grp" }, "取哪个字段"), (m.takes || []).length ? pairs(m.takes) : h("p", { class: "muted" }, "模型没写。"),
    h("div", { class: "st-grp" }, "怎么算"), (m.calcs || []).length ? pairs(m.calcs) : h("p", { class: "muted" }, "模型没写。"),
    h("div", { class: "st-grp" }, "按哪些条件"),
    (m.conditions || []).length ? h("table", { class: "st-table" }, h("tbody", {}, m.conditions.map((g) => g.lines.map((c, i) =>
      h("tr", {}, i === 0 ? h("td", { rowspan: String(g.lines.length) }, g.group) : null,
        h("td", {}, c.item ? itemTag(c.item, items) : null, h("code", {}, c.what)), h("td", {}, text(c.why))))))) : h("p", { class: "muted" }, "没有条件。"),
    (m.without || []).length ? [h("div", { class: "st-grp" }, "没加的条件"), pairs(m.without)] : null,
    (m.assumptions || []).length ? [h("div", { class: "st-grp" }, "模型自己定的"), h("ul", {}, m.assumptions.map((a) => h("li", {}, a)))] : null);
  box.replaceChildren(h("div", { class: "rz-body st-body" },
    h("h3", {}, REASONING_TEXT.heading),
    options.card ? drawCard(options.card, options.ask) : null,
    top, step1, step2, step3, step4,
    (view.format || []).length ? h("p", { class: "muted" }, "回答格式不全：", view.format.join("；")) : null,
    options.compare || null));
  box.hidden = false;
}

// ------------------------------------------------------------------ the reasoning view (W3)

/** Text with where it came from (A): every span of the view says its source on the DOM. */
function src(kind, content, tag = "span", attrs = {}) {
  return h(tag, { "data-src": kind, ...attrs }, content);
}

function details(label, ...content) {
  return h("details", { class: "rz-det", "data-src": "详情层" }, h("summary", {}, label), h("div", {}, ...content));
}

export function drawReasoning(box, view, verdicts, options = {}) {
  const T = REASONING_TEXT;
  const m = reasoningModel(view);
  const sourceCell = (r) => {
    if (r.cat === "you" && r.quote) {
      return [r.quote[1] ? [src("提问者原话", `「${text(r.quote[1])}」`, "q"), h("br")] : null,
        src("固定文案", `你说的 · 第 ${r.quote[0]} 轮`, "span", { class: "chip you" })];
    }
    const cls = { cat: "chip cat", tent: "chip warn" }[r.cat] || "chip none";
    return [src("固定文案", r.chip, "span", { class: cls }),
      r.found ? [" ", src("固定文案", "出处存在", "span", { class: "chip ok", title: "答案写的「表 + 编号」在这一轮读到的目录材料里确实有；只说出处在，不说依据正确" })] : null];
  };
  const rowCells = (r) => {
    const basis = r.basis && r.basis.length
      ? [src("固定文案", r.strength === "strong" ? T.basisStrong : T.basisWeak), h("ul", {}, r.basis.map((w) => src("模型写的", text(w), "li")))]
      : [];
    const prem = r.premises && r.premises.length
      ? [src("固定文案", T.premises), h("ul", {}, r.premises.map((p) => src("模型写的", text(p), "li")))] : [];
    return [
      h("div", { class: `rz-src ${r.solid ? "solid" : "dashed"}` }, sourceCell(r)),
      h("div", { class: "rz-where" }, r.where ? src(r.tables && r.tables.length ? "目录名称" : "固定文案", r.where, "div", { class: "muted" }) : null),
      h("div", { class: "rz-what" },
        r.branch_label ? src("固定文案", `${r.branch_label}：`) : null,
        r.branch_all ? src("固定文案", "（各段都有）", "span", { class: "muted" }) : null,
        src("模板句", text(r.s)),
        r.warn.length ? [" ", src("固定文案", `待确认：${r.warn.join("、")}`, "span", { class: "chip warn" })] : null,
        details("详情", ...basis, ...prem, src("物理名与 SQL", r.sql.map((q) => text(q)).join("\n"), "pre")),
        options.ask ? changeBox(r, options.ask) : null),
    ];
  };
  const head = () => ["从哪来", "用的数据", "查询里怎么做的"].map((t) => src("固定文案", t, "div", { class: "rz-h" }));
  const blocks = m.blocks.map((b) => h("div", { class: "rz-block" },
    src("固定文案", b.title, "div", { class: "rz-title" }),
    b.shown.length ? h("div", { class: "rz-grid" }, head(), b.shown.map(rowCells)) : null,
    b.rest.length ? h("details", { class: "rz-more", "data-src": "固定文案" },
      h("summary", {}, `这一部分${b.shown.length ? "还有" : "有"} ${b.rest.length} 项做法（展开）`),
      h("div", { class: "rz-grid" }, head(), b.rest.map(rowCells))) : null,
    b.listed.length ? h("p", { class: "muted" }, src("固定文案", T.listed), src("目录名称", b.listed.join("、"))) : null));
  // the six steps: click one to see its panel (6 by default: the conclusion and what is unconfirmed)
  const panel = h("div", { class: "rz-panel" });
  const panels = {
    1: () => [src("提问者原话", `「${text(view.question)}」`, "p"),
      view.prev ? h("p", {}, src("固定文案", "接着上一个问题："), src("提问者原话", `「${text(view.prev)}」`)) : null],
    "1′": () => [src("固定文案", "模型这轮有一个问题要你回答：", "p"), src("模型写的", text(view.open_card ? view.open_card.text : view.open_question), "p")],
    2: () => [src("固定文案", "按顺序用过的目录工具：", "p"),
      h("ol", {}, (view.tools || []).map((t) => src("固定文案", TOOL_TEXT[t] || t, "li")))],
    3: () => [h("ul", {}, (view.tables || []).map((t) => src("目录名称", t, "li")))],
    4: () => [src("固定文案", "每一项做法从哪来，见下面「每项做法从哪来」。", "p")],
    5: () => [src("固定文案", "检查只说查询和目录不矛盾，不说口径一定对。最后一次检查：", "p"), src("模型写的", text(view.check || "（没有记录）"), "p")],
    6: () => [src("固定文案", `${m.n} 处待确认`, "strong"),
      src("固定文案", "（目录里还没写清楚的地方，可在下面「请帮忙核对」里回答）", "span", { class: "muted" }),
      h("ul", {}, m.groups.map((g) => h("li", {}, src("目录名称", g.name), src("固定文案", groupLine(g))))),
      (view.params || []).length ? h("details", {}, src("固定文案", `模型写下的 ${view.params.length} 条前提（模型写的，展开看）`, "summary"),
        h("ul", {}, view.params.map((p) => src("模型写的", text(p), "li")))) : null],
  };
  const stepButtons = m.steps.map((st) => h("button", {
    type: "button", class: `rz-step${st.ask ? " ask" : ""}`, "data-step": String(st.n),
    onclick: () => select(String(st.n)),
  }, src("固定文案", `第 ${st.n} 步`, "div", { class: "muted" }), src("固定文案", st.title, "div", { class: "rz-step-t" }),
  src("固定文案", st.line, "div", { class: "rz-step-r" })));
  const select = (n) => {
    stepButtons.forEach((b) => b.classList.toggle("on", b.dataset.step === n));
    panel.replaceChildren(...[].concat((panels[n] || panels[6])()).filter(Boolean));
  };
  // the checklist: one row per unconfirmed item, its buttons by kind
  const checkRow = (u) => {
    const mine = verdicts[u.ref];
    const note = h("span", { class: "muted rz-verdict", role: "status" }, mine ? T.verdictDone[mine.verdict] || "" : "");
    const save = async (verdict, text_) => {
      note.textContent = "正在记……";
      const { status, body } = await options.save(u.ref, verdict, text_ || null);
      if (status !== 200) { note.textContent = body && body.error ? body.error.message : `没记上（HTTP ${status}）`; return; }
      verdicts[u.ref] = body.verdicts[u.ref];
      note.textContent = T.verdictDone[verdict] || "";
    };
    const answerBox = h("textarea", { rows: "2", maxlength: "200", "aria-label": "你的回答", hidden: true });
    const buttons = options.readOnly ? [] : (T.verdicts[u.kind] || []).map(([value, label]) => h("button", {
      type: "button", class: "btn", "data-src": "固定文案",
      onclick: () => {
        if (value === "answer" || value === "doubt" || value === "change") {
          if (answerBox.hidden) { answerBox.hidden = false; answerBox.focus(); return; }
          save(value, answerBox.value.trim());
          return;
        }
        save(value);
      },
    }, label));
    let body;
    if (u.kind === "question") {
      body = [src("目录名称", u.name), u.table_label && u.table_label !== u.name ? src("固定文案", `（${u.table_label}）`) : null,
        h("div", {}, src("固定文案", "目录里的问题："), src("目录原文", text(u.text))),
        u.gloss ? h("div", { class: "muted" }, src("目录名称", `（文中 ${u.gloss}）`)) : null];
    } else if (u.kind === "tentative") {
      body = [src("目录名称", u.name), src("固定文案", "：答案说这一步是暂定的"), h("div", {}, src("模板句", text(u.text))),
        h("div", { class: "muted" }, src("固定文案", T.basisStrong), src("模型写的", (u.basis || []).join("；")))];
    } else {
      body = [src("目录名称", u.name), src("固定文案", "：一行是什么"),
        h("div", {}, src("固定文案", "目录写的（推断）："), src("目录原文", text(u.text)))];
    }
    return h("tr", {}, h("td", {}, body), h("td", {}, buttons, answerBox, " ", note));
  };
  box.replaceChildren(h("div", { class: "rz-body" },
    h("h3", {}, src("固定文案", T.heading), options.topicLabel ? [" ", src("固定文案", options.topicLabel, "span", { class: "chip none" })] : null),
    src("固定文案", ["颜色：", h("span", { class: "chip you" }, T.cats.you), h("span", { class: "chip cat" }, T.cats.cat),
      h("span", { class: "chip warn" }, T.cats.tent), h("span", { class: "chip none" }, "答案没写明 / 没写依据"),
      h("span", { class: "chip warn" }, "待确认"), " · ", T.legend], "p", { class: "muted rz-legend" }),
    options.card ? drawCard(options.card, options.ask)
      : view.open_question ? h("div", { class: "rz-ask" }, src("固定文案", "这轮有一个问题等你回答：", "strong"), src("模型写的", text(view.open_question))) : null,
    h("div", { class: "rz-top" },
      h("p", {}, src("固定文案", "结论", "strong"), " ", src("固定文案", "模型写的", "span", { class: "chip none" }), " ",
        src("模型写的", text(view.conclusion || "（模型没写结论）"))),
      src("固定文案", m.use, "p", { class: `rz-use ${view.tier}` }),
      h("button", { type: "button", class: "btn", "data-src": "固定文案", onclick: () => options.showSql && options.showSql() }, "查看查询")),
    h("div", { class: "rz-steps", role: "group", "aria-label": "六步" }, stepButtons),
    panel,
    options.compare || null,
    h("h4", {}, src("固定文案", "每项做法从哪来"), " ", src("固定文案", m.summary, "span", { class: "muted" })),
    blocks,
    h("h4", {}, src("固定文案", T.unmatched)),
    (view.unmatched || []).length ? h("ul", {}, view.unmatched.map((w) => src("模型写的", text(w), "li")))
      : src("固定文案", T.unmatchedNone, "p", { class: "muted" }),
    (view.unconfirmed || []).length ? [
      h("h4", {}, src("固定文案", T.checkTitle(m.n, m.total))),
      src("固定文案", T.checkHelp, "p", { class: "muted" }),
      h("table", { class: "rz-check" }, h("tbody", {}, view.unconfirmed.map(checkRow)))] : null,
  ));
  select("6");
  box.hidden = false;
}

/** Once a newer question is sent, the earlier turns' cards and change boxes stop asking:
 * only the latest turn is answered by a click (W1). */
function retireCards(root) {
  for (const control of root.querySelectorAll(".rz-card button, .rz-card input, .rz-change button, .rz-change input, .rz-change select")) {
    control.disabled = true;
  }
  for (const card of root.querySelectorAll(".rz-card")) {
    if (!card.querySelector(".rz-retired")) card.append(h("p", { class: "muted rz-retired", "data-src": "固定文案" }, "已有新的一问：这里只能看。"));
  }
}

/** W1: the question card -- on the latest turn, one button per option (its whole text is
 * sent), 「其他」 with a box; on an earlier turn, read only, with what was asked next. */
function drawCard(card, ask) {
  const live = card.clickable && ask;
  const other = h("input", { type: "text", placeholder: "其他：写你的意思", "aria-label": "其他回答" });
  return h("div", { class: "rz-ask rz-card" },
    src("固定文案", live ? "这轮有一个问题等你回答：" : "这一轮模型问过：", "strong"), " ", src("模型写的", text(card.text)),
    card.options.length ? h("div", { class: "rz-options" }, card.options.map((o) => live
      ? h("button", { type: "button", class: o.isDefault ? "btn primary" : "btn", "data-src": "模型写的", onclick: () => ask(o.send) },
        o.label, o.isDefault ? src("固定文案", "（暂按此计算）", "span", { class: "muted" }) : null)
      : src("模型写的", [o.label, o.isDefault ? "（暂按此计算）" : ""], "span", { class: "chip none" }))) : null,
    card.defaultLine ? src("模型写的", card.defaultLine, "p", { class: "muted" }) : null,
    live ? h("form", { class: "rz-other", onsubmit: (event) => { event.preventDefault(); if (other.value.trim()) ask(card.other(other.value)); } },
      other, h("button", { type: "submit", class: "btn", "data-src": "固定文案" }, "发送")) : null,
    live ? src("固定文案", "点选项或发送都会再问一次模型。", "p", { class: "muted" }) : null,
    card.answered ? src("固定文案", card.answered, "p", { class: "muted" }) : null);
}

/** W1: change one step the answer marked 暂定 or gave no reason for: a follow-up that names it. */
function changeBox(row, ask) {
  const choices = changeChoices(row);
  if (!choices || !choices.length) return null;
  const pick = choices.length > 1 ? h("select", { "aria-label": "改哪一条" }, choices.map((c) => h("option", { value: c }, c))) : null;
  const wanted = h("input", { type: "text", placeholder: "改成……", "aria-label": "改成" });
  return h("details", { class: "rz-change", "data-src": "固定文案" }, h("summary", {}, "改这一条"),
    h("form", { onsubmit: (event) => { event.preventDefault(); if (wanted.value.trim()) ask(changeText(pick ? pick.value : choices[0], wanted.value)); } },
      pick, wanted, h("button", { type: "submit", class: "btn" }, "发送"), h("span", { class: "muted" }, " 会再问一次模型")));
}

/** W2: the strip that says how this turn's SQL differs from the turn it follows, with the
 * earlier answer to read (from the record: no model call) and a follow-up to go back. */
function drawCompare(cmp, options = {}) {
  const m = compareModel(cmp);
  const diff = h("pre", { class: "rz-diff" }, cmp.sql.lines.map(([op, line]) =>
    h("span", { class: op === "+" ? "add" : op === "-" ? "del" : "same" }, `${op} ${line}\n`)));
  const previous = cmp.previous || {};
  return h("div", { class: "rz-compare", "data-src": "程序比较" },
    h("h4", {}, m.title),
    h("ul", {}, m.lines.map((line) => h("li", {}, text(line)))),
    cmp.sql.changed ? fold("SQL 差异（- 上一轮，+ 这一轮）", false, diff) : null,
    fold(`看第 ${previous.turn} 轮的回答（只读，不再问模型）`, false,
      h("div", {}, h("p", {}, h("strong", {}, "问题："), text(previous.question || "")),
        h("pre", { class: "rz-prev" }, text(previous.answer || "")))),
    options.readOnly ? null : h("p", {},
      h("button", { type: "button", class: "btn", onclick: () => options.ask && options.ask(m.back) }, m.back),
      h("span", { class: "muted" }, " 会再问一次模型")));
}

const USE_MARK = { used: "✓", unused: "✗", info: "·" };
const RETRY_TEXT = {
  max_tokens: "回答超出了输出上限，要模型简洁作答，重问了这一轮。",
  invalid_tool_input: "模型给的工具调用不完整（参数不是合法 JSON，或缺工具名），重问了这一轮。",
  empty_reply: "模型这一轮什么也没交回，重问了这一轮。",
};

function drawProcess(process, rawSteps) {
  const tools = rawSteps.filter((step) => step.kind === "tool");
  const out = [];
  for (const phase of process.phases) {
    out.push(h("h3", { class: "ask-phase" }, phase.title));
    for (const step of phase.steps) {
      const raw = tools[step.n - 1];
      out.push(h("div", { class: "ask-pstep" },
        h("div", { class: "ask-pstep-title" }, h("strong", {}, `第 ${step.n} 步 · 要干什么：`), text(step.purpose)),
        h("div", {}, h("span", { class: "ask-plabel" }, "做了什么："), text(step.did)),
        h("div", {}, h("span", { class: "ask-plabel" }, "得到什么："),
          step.got.length ? h("ul", {}, step.got.map((line) => h("li", {}, text(line)))) : "（没有返回）"),
        h("div", {}, h("span", { class: "ask-plabel" }, "怎么用上的："),
          step.used.length
            ? h("ul", { class: "ask-used" }, step.used.map((item) =>
              h("li", { class: `ask-use-${item.mark}` }, `${USE_MARK[item.mark] || "·"} `, text(item.text))))
            : "（这一步没有可对照的结果）"),
        raw ? fold("看原始结果", false, drawStep(raw)) : null));
    }
  }
  return out;
}

function drawStep(step) {
  if (step.kind === "note") return h("div", { class: "ask-note" }, step.text);
  if (step.kind === "fallback") return h("p", { class: "muted" }, `${text(step.from)} 拒答，改由 ${text(step.to)} 接着回答。`);
  if (step.kind === "retry") return h("p", { class: "muted" }, RETRY_TEXT[step.reason] || RETRY_TEXT.invalid_tool_input);
  const title = h("div", { class: "ask-step-title" }, h("strong", {}, TOOL_TEXT[step.name] || step.name),
    step.round ? ` 第 ${step.round} 轮` : null, " ", describeInput(step));
  if (!step.done) return [title, h("p", { class: "muted" }, "进行中……")];
  if (!step.ok) return [title, h("p", { class: "error" }, text(step.error))];
  return [title, drawResult(step)];
}

function describeInput(step) {
  const input = step.input || {};
  if (step.name === "search_catalog") {
    return h("span", { class: "muted" }, `「${text(input.text)}」`, input.kinds && input.kinds.length
      ? `，只看 ${input.kinds.map((kind) => KIND_TEXT[kind] || kind).join("、")}` : null);
  }
  if (step.name === "query_catalog") return h("span", {}, code(input.kind), " ", code(input.term));
  if (step.name === "catalog_context") {
    const flags = [input.brief ? "brief" : null, input.focus ? "focus" : null].filter(Boolean);
    return flags.length ? h("span", { class: "muted" }, flags.join(" · ")) : null;
  }
  return null;
}

function drawResult(step) {
  const data = step.data || {};
  if (step.name === "search_catalog") {
    if (!data.hits || !data.hits.length) return h("p", { class: "muted" }, "没有候选。");
    return grid(["种类", "名称", "id", "在"], data.hits.map((hit) => [
      KIND_TEXT[hit.kind] || text(hit.kind), text(hit.name), code(hit.id), text(hit.where)]));
  }
  if (step.name === "query_catalog") {
    return data.matches && data.matches.length
      ? h("p", {}, "命中：", joined(data.matches.map((item) => code(item))))
      : h("p", { class: "muted" }, "没有命中。");
  }
  if (step.name === "catalog_context") {
    return h("div", { class: "ask-idents" },
      line("表", data.tables), line("列", data.columns), line("概念", data.concepts),
      data.missing && data.missing.length ? h("p", { class: "error" }, "没找到：", data.missing.join("、")) : null);
  }
  if (step.name === "check_sql") {
    const counts = `错误 ${data.errors || 0}，警告 ${data.warnings || 0}，提示 ${data.infos || 0}`;
    return [
      h("p", {}, counts),
      data.findings && data.findings.length ? h("ul", { class: "plain" }, data.findings.map((finding) =>
        h("li", {}, badge(SEVERITY_TEXT[finding.severity] || finding.severity,
          finding.severity === "info" ? null : "warn"), " ", code(finding.rule), " ", text(finding.message)))) : null,
      data.sql ? fold("这一轮检查的 SQL", false, h("pre", { class: "sql" }, data.sql)) : null,
    ];
  }
  return null;
}

function line(label, items) {
  if (!items || !items.length) return null;
  return h("p", {}, `${label}：`, joined(items.map((item) => code(item))));
}

function drawAnswer(vm, panel) {
  const answer = vm.answer;
  const parsed = answer.parsed;
  const memory = answer.memory;
  const parts = [h("h3", {}, "答案", memory && memory.tag ? badge(memory.tag) : null)];
  if (memory && memory.notices.length) {
    parts.push(h("ul", { class: "plain ask-notices", role: "note" },
      memory.notices.map((line) => h("li", {}, badge("提醒", "warn"), " ", text(line)))));
  }
  if (memory && memory.problem) parts.push(h("p", { class: "muted" }, memory.problem));
  if (parsed.conclusion) parts.push(h("p", {}, h("strong", {}, "结论："), parsed.conclusion));
  if (answer.sql) parts.push(h("pre", { class: "sql" }, answer.sql));
  else parts.push(h("p", { class: "muted" }, "这题没有写 SQL。"));
  if (parsed.tables.length) {
    parts.push(h("h3", {}, "表和关联"), grid(["表", "一行是"], parsed.tables.map((item) => [code(item.text), item.basis])));
    if (parsed.joins.length) parts.push(h("ul", { class: "plain" }, parsed.joins.map((item) => h("li", {}, item))));
  }
  if (parsed.conditions.length) {
    parts.push(h("h3", {}, "条件和依据"),
      grid(["条件", "依据"], parsed.conditions.map((item) => [code(item.text, true), item.basis || "（没写依据）"])));
  }
  if (parsed.assumptions.length) {
    parts.push(h("h3", {}, "假设"), h("ul", { class: "plain" }, parsed.assumptions.map((item) => h("li", {}, item))));
  }
  if (memory && (memory.statements.length || memory.assumptions.length)) {
    parts.push(fold("现在生效的假设和你给过的说法", true, h("div", {},
      memory.statements.length ? [h("p", {}, h("strong", {}, "你的说法（逐字记下，同话题后面的题沿用）")),
        h("ul", { class: "plain" }, memory.statements.map((line) => h("li", {}, text(line))))] : null,
      memory.assumptions.length ? [h("p", {}, h("strong", {}, "当前话题的条件与假设")),
        h("ul", { class: "plain" }, memory.assumptions.map((line) => h("li", {}, text(line))))] : null)));
  }
  for (const other of (memory && memory.asks) || []) {
    parts.push(h("h3", {}, "另一问", other.tag ? badge(other.tag) : null),
      other.note ? h("p", { class: "muted" }, other.note) : null,
      h("pre", { class: "sql" }, other.sql),
      other.check ? h("p", { class: "muted" }, `check-sql：${other.check}`) : null);
  }
  parts.push(drawPlaceholders(vm, panel));
  if (answer.briefMissing && !memory) parts.push(h("p", { class: "error" }, "模型没有交回简报：追问会带上答案的开头。"));
  parts.push(fold("答案全文", false, h("div", { class: "ask-note" }, answer.text)));
  parts.push(fold("这一轮的增量块（服务据此更新对话状态卡）", false, h("pre", {}, answer.brief)));
  return h("div", { class: "ask-answer" }, parts);
}

function drawPlaceholders(vm, panel) {
  const asks = (vm.answer.memory && vm.answer.memory.asks) || [];
  const holes = [...(vm.answer.placeholders || []),
    ...asks.flatMap((other) => other.placeholders.map((hole) => ({ ...hole, of: other.tag })))];
  const parts = [h("h3", {}, "待确认")];
  if (!holes.length) {
    parts.push(h("p", { class: "muted" }, "SQL 里没有待确认的占位。"));
    return parts;
  }
  if (!panel.info.pending) {
    parts.push(h("p", { class: "muted" }, "服务没有待确认文件（--pending），这里只能看，不能记入。"));
  } else {
    parts.push(h("p", { class: "muted" },
      "模型没有记这些缺口。要交给目录负责人的，点「记入待确认」（定义可以不填）；不点不记。"));
  }
  parts.push(h("ul", { class: "plain ask-holes" }, holes.map((hole) => h("li", {}, drawHole(hole, vm, panel)))));
  return parts;
}

function drawHole(hole, vm, panel) {
  const where = hole.table && hole.column ? `${hole.table}.${hole.column}` : null;
  const head = h("div", {}, h("span", { class: "badge warn" }, "待确认"), " ", text(hole.text),
    where ? [" — ", code(where)] : h("span", { class: "muted" }, "（不归某一列）"),
    hole.of ? h("span", { class: "muted" }, `（${hole.of}）`) : null);
  if (!panel.info.pending) return head;
  const input = h("input", { type: "text", maxlength: "2000",
    placeholder: "（可不填）你知道的定义，比如：只算状态为 A 的", "aria-label": `${hole.text} 的定义（可不填）` });
  const button = h("button", { type: "submit" }, "记入待确认");
  const note = h("span", { class: "muted", role: "status" });
  const form = h("form", { class: "ask-fill", onsubmit: async (event) => {
    event.preventDefault();
    button.disabled = true;
    const { status, body } = await postJson("/api/pending", pendingPayload(hole, vm.question, input.value));
    const result = pendingResult(status, body);
    note.textContent = result.text || message(body, status);
    if (result.done) input.disabled = true;
    else button.disabled = false;
  } }, input, button, note);
  return [head, form];
}

function drawEnd(vm) {
  const parts = [h("strong", {}, STATUS_TEXT[vm.status] || vm.status)];
  if (vm.reason && vm.status !== "done") parts.push("：", REASON_TEXT[vm.reason] || vm.reason);
  let detail = null;
  if (vm.detail && typeof vm.detail === "object") {
    detail = [vm.detail.category, vm.detail.explanation].filter(Boolean).join("：");
  } else if (vm.detail && vm.status !== "max_tokens") {
    detail = String(vm.detail);
  }
  return h("div", { class: vm.status === "done" ? "ask-end" : "ask-end error" },
    h("p", {}, parts, detail ? ["（", detail, "）"] : null,
      vm.status === "max_tokens" && vm.detail ? h("span", { class: "ask-note" }, vm.detail) : null),
    vm.usage ? h("p", { class: "muted" }, usageText(vm.usage), vm.elapsed ? ` · ${vm.elapsed} 秒` : null) : null,
    vm.storeProblem ? h("p", {}, badge("没存上", "warn"), " ", text(vm.storeProblem)) : null);
}

// A turn read back from the server's record (a conversation reloaded after a restart), drawn
// with the same parts as a live answer (``storedViewModel``): its round, topic and SQL
// version as badges; the steps' raw results were not recorded, so only the process view
// (when it was kept) says how it was answered.
function drawTurn(turn, panel, readOnly) {
  const vm = storedViewModel(turn);
  const tag = [turn.topic ? `话题 #${turn.topic}` : null, turn.version ? `SQL v${turn.version}` : null]
    .filter(Boolean).join(" · ");
  const box = h("section", { class: "ask-run" });
  drawRun(box, vm, panel, turn.answer && turn.status === "done" ? turn.run : null,
    { readOnly: Boolean(readOnly), badges: [badge(`第 ${turn.turn} 轮`), tag ? badge(tag) : null] });
  if (!vm.answer) box.append(h("p", { class: "muted" }, "这一轮没有回答。"));
  return box;
}
