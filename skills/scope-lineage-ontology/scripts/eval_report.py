#!/usr/bin/env python3
"""Check what the evaluation's reviewers hand back, and write the report (step S11b).

  eval_report.py check RUN FILE     one reviewer's file: every number judged, every quote found
  eval_report.py disputes RUN       what the reviewers judged differently -> evaluation/disputes.md
  eval_report.py report RUN         everything together -> evaluation/REPORT.md

The files are JSON Lines under ``$RUN/evaluation/``, one object a line; ``a``, ``b`` stand for
the two independent reviewers of a part (one small letter each; any other file name is reported,
not read), ``final`` for the third person who settles or merges:

  verdicts/a.jsonl  {"id": "S001", "verdict": 对 | 错 | 没依据 | 待确认 | 判不了, "reason",
                     "evidence": [{"file", "quote"}], "changes_result": true | false,
                     "overbroad": true, "fix", "missing"}
                     「错」 needs reason, changes_result and evidence, 「没依据」 a reason, 「判不了」
                     what is missing, 「待确认」 only for a statement the list marks so. A column binding (``B:<db.table>.<column>``) is written only
                     when it is wrong. ``final`` holds the numbers in disputes.md, each with a reason.
  missed/a.jsonl    {"id", "table", "aspect", "fact", "evidence"}, written before the catalog is
                     opened: every chosen table, every aspect, 「没有」 when there is nothing.
  missed/a.compare.jsonl  {"id", "verdict", "reason"}: that fact against documents and catalog.
  model/a.jsonl     {"id", "question": 1-6, "finding", "basis", "effect", "fix"}, or
                     ``needs_data`` in place of ``fix``.
  missed/final.jsonl, model/final.jsonl  the merged list: ``from`` names every source
                     (``a:<id>``); a source left out has a line {"from": [...], "drop": "<why>"}.

A quote is looked for in the material given to ``eval_list.py``, spaces and line breaks aside;
for a JSON file in its decoded strings too. Finding it proves only that it was not made up.

What was not judged, judged by one person, judged differently and not settled, or sent back is
listed as such and never counted as 「对」. The report has no total score and names no cause.

Exit 0 when nothing is open; 1 when the file has something to redo or the report is incomplete
(it is written all the same); 2 when the input is not there; 3 when the script itself failed. Standard library only.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import traceback
from collections import Counter
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_facts import ONTOLOGY, read_json, read_text  # noqa: E402

VERDICTS = ("对", "错", "没依据", "待确认", "判不了")
OPEN = "没判成"
ASPECTS = ("一行是什么", "读哪个分区", "哪些行不能相加", "哪些行被过滤掉", "哪些列不能按字面理解")
HELD = "都写了"
COMPARED = (HELD, "文档写了，目录没带", "写了事实，没写后果", "写错", "都没写")
NOTHING = "没有"
FINAL = "final"
FOUND = ("错", "没依据")
SHORTEST = 12
WHOLE = 3  # statements of one mistake shown with their whole text
SHOWN = 20
TITLES = {"id": "编号", "verdict": "判定", "table": "表", "aspect": "方面", "fact": "事实", "reason": "理由", "missing": "缺什么", "fix": "怎么改",
          "finding": "问题", "basis": "依据", "effect": "影响", "needs_data": "要查什么", "drop": "为什么不收"}


# -- quotes ------------------------------------------------------------------------------------

def _squeeze(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _strings(data):
    if isinstance(data, str):
        yield data
    elif isinstance(data, dict):
        for key, value in data.items():
            yield str(key)
            yield from _strings(value)
    elif isinstance(data, list):
        for value in data:
            yield from _strings(value)


class Material:
    """The raw material of one evaluation: finds a named file and a quote in it."""

    def __init__(self, roots: list[str]):
        self.roots = [Path(root) for root in roots]
        self._read: dict[Path, list[str]] = {}

    def _find(self, name: str) -> list[Path]:
        """Every file of that name: two material directories may hold the same relative path."""
        for spelled in (name, re.sub(r":[\d,\s–-]+$", "", name)):
            found = [path.resolve() for root in self.roots for path in (Path(spelled), root / spelled, root.parent / spelled)
                     if path.is_file() and (path.resolve() == root or root in path.resolve().parents)]
            if found:
                return list(dict.fromkeys(found))
        return []

    def _texts(self, path: Path) -> list[str]:
        if path not in self._read:
            data = path.read_bytes()
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("gb18030", errors="replace")
            texts = [text]
            if path.suffix.lower() in (".json", ".jsonl"):
                for part in ([text] if path.suffix.lower() == ".json" else text.splitlines()):
                    try:
                        texts += _strings(json.loads(part))
                    except ValueError:
                        pass
            self._read[path] = [_squeeze(one) for one in texts]
        return self._read[path]

    def problem(self, evidence) -> str | None:
        """Why this evidence does not stand, or None."""
        if not isinstance(evidence, list) or not evidence or not all(isinstance(e, dict) for e in evidence):
            return "没有依据（evidence 要写成 [{\"file\": …, \"quote\": …}]）"
        for item in evidence:
            quote, name = _squeeze(str(item.get("quote") or "")), str(item.get("file") or "")
            if len(quote) < SHORTEST:
                return f"引文太短：「{item.get('quote') or ''}」（不算空白至少 {SHORTEST} 个字，连着上下文一起抄）"
            paths = self._find(name) if name else []
            if not paths:
                return f"材料里没有这个文件：{name or '（没写 file）'}（写相对材料目录的路径）"
            if not any(quote in text for path in paths for text in self._texts(path)):
                return f"{name} 里找不到这段原文：「{str(item['quote'])[:60]}」（照抄，不要省略或改写）"
        return None


# -- one evaluation ----------------------------------------------------------------------------

def _rows(path: Path) -> tuple[list[dict], list[str]]:
    rows, problems = [], []
    text = read_text(path)
    if text is None:
        return [], [f"{path.name} 读不到"]
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            row = None
        if not isinstance(row, dict):
            problems.append(f"第 {number} 行不是 JSON 对象")
            continue
        if isinstance(row.get("id"), int):
            row["id"] = str(row["id"])
        strange = [f"{title}（{name}）" for name, title in TITLES.items() if not isinstance(row.get(name, ""), (str, type(None)))]
        origin = row.get("from")
        if origin is not None and not (isinstance(origin, list) and all(isinstance(one, str) for one in origin)):
            strange.append("来源（from，要写成一列文字）")
        if strange:
            problems.append(f"第 {number} 行（{row.get('id')}）：{'、'.join(strange)}要写成文字")
        else:
            rows.append(row)
    return rows, problems


def _filled(row: dict, name: str) -> bool:
    return bool(str(row.get(name) or "").strip())


class Evaluation:
    def __init__(self, folder: Path, listing: dict):
        self.folder, self.listing = folder, listing
        self.material = Material(listing["materials"])
        self.statements = {s["id"]: s for s in listing["statements"]}
        self.bindings = {b["id"]: b for b in listing["bindings"]}
        self.tables = [t["table"] for t in listing["tables"]]

    def reviewers(self, part: str) -> list[str]:
        """One small letter each: an older round somebody kept is not a second reviewer."""
        return sorted(p.stem for p in (self.folder / part).glob("*.jsonl") if re.fullmatch("[a-z]", p.stem))

    def has(self, part: str, name: str) -> bool:
        return (self.folder / part / f"{name}.jsonl").is_file()

    # Each reader returns what stands and what has to be redone. What has to be redone is not used.

    def _keyed(self, path: Path, judge) -> tuple[dict[str, dict], list[str]]:
        rows, problems = _rows(path)
        good: dict[str, dict] = {}
        counted = Counter(str(row.get("id") or "") for row in rows)
        for row in rows:
            key = str(row.get("id") or "")
            if counted[key] > 1:
                why = "判了两次，留一条" if key else "没写 id"
            else:
                why = judge(key, row) if key else "没写 id"
            if why:
                problems.append(f"{key or '（没有 id）'}：{why}")
            else:
                good[key] = row
        return good, list(dict.fromkeys(problems))

    def _verdict_problem(self, key: str, row: dict) -> str | None:
        if key not in self.statements and key not in self.bindings:
            return "清单里没有这个编号"
        verdict = row.get("verdict")
        if verdict not in VERDICTS:
            return f"判定只能是 {'、'.join(VERDICTS)}（写的是「{verdict}」）"
        if verdict in ("错", "没依据") and not _filled(row, "reason"):
            return f"判「{verdict}」要写理由（reason）"
        if verdict == "判不了" and not _filled(row, "missing"):
            return "判「判不了」要写缺什么（missing）"
        if verdict == "错":
            if not isinstance(row.get("changes_result"), bool):
                return "判「错」要写会不会让取数结果变（changes_result：true 或 false）"
            return self.material.problem(row.get("evidence"))
        if verdict == "待确认" and not self.statements.get(key, {}).get("pending"):
            return "清单里没有标待确认的，不能判「待确认」：材料里找不到就判「没依据」，缺材料就判「判不了」"
        return self.material.problem(row["evidence"]) if row.get("evidence") else None

    def _final_problem(self, key: str, row: dict) -> str | None:
        """The third person also says why, or a turned-down error would vanish without a word."""
        return self._verdict_problem(key, row) or \
            (None if _filled(row, "reason") or _filled(row, "missing") else "第三人的每一条都要写理由（reason）")

    @cache
    def verdicts(self, name: str) -> tuple[dict[str, dict], list[str]]:
        good, problems = self._keyed(self.folder / "verdicts" / f"{name}.jsonl", self._final_problem if name == FINAL else self._verdict_problem)
        rows, _ = _rows(self.folder / "verdicts" / f"{name}.jsonl")
        written = {str(row.get("id") or "") for row in rows}
        wanted = self.disputes() if name == FINAL else self.statements
        problems += [f"{key}：漏判" for key in wanted if key not in written]
        return good, problems

    @cache
    def facts(self, name: str) -> tuple[dict[str, dict], list[str]]:
        def judge(_key: str, row: dict) -> str | None:
            if row.get("table") not in self.tables:
                return f"table 不在选中的表里：{row.get('table')}"
            if row.get("aspect") not in ASPECTS:
                return f"aspect 只能是 {'、'.join(ASPECTS)}"
            if not _filled(row, "fact"):
                return "没写 fact"
            return None if row["fact"].strip() == NOTHING else self.material.problem(row.get("evidence"))

        path = self.folder / "missed" / f"{name}.jsonl"
        good, problems = self._keyed(path, judge)
        written = {(row.get("table"), row.get("aspect")) for row in _rows(path)[0]}
        problems += [f"{table}：漏了「{aspect}」（想不出就写「{NOTHING}」）"
                     for table in self.tables for aspect in ASPECTS if (table, aspect) not in written]
        return {key: row for key, row in good.items() if row["fact"].strip() != NOTHING}, problems

    @cache
    def compared(self, name: str) -> tuple[dict[str, dict], list[str]]:
        facts = self.facts(name)[0]

        def judge(key: str, row: dict) -> str | None:
            if key not in facts:
                return f"missed/{name}.jsonl 里没有这一件"
            if row.get("verdict") not in COMPARED:
                return f"判定只能是 {' / '.join(COMPARED)}"
            return None if _filled(row, "reason") else "没写理由（reason）"

        path = self.folder / "missed" / f"{name}.compare.jsonl"
        good, problems = self._keyed(path, judge)
        written = {str(row.get("id") or "") for row in _rows(path)[0]}
        return good, problems + [f"{key}：没有对" for key in facts if key not in written]

    @staticmethod
    def _opinion_problem(row: dict) -> str | None:
        if row.get("question") not in range(1, 7):
            return "question 写 1 到 6"
        for name, title in (("finding", "说的是什么"), ("basis", "依据哪张表哪些列"), ("effect", "哪类问题会答不出或答错")):
            if not _filled(row, name):
                return f"没写{title}（{name}）"
        return None if _filled(row, "fix") or _filled(row, "needs_data") else "没写怎么改（fix）；要看数据才能定的写 needs_data"

    def opinions(self, name: str) -> tuple[dict[str, dict], list[str]]:
        return self._keyed(self.folder / "model" / f"{name}.jsonl", lambda _key, row: self._opinion_problem(row))

    def _fact_problem(self, row: dict) -> str | None:
        if row.get("table") not in self.tables:
            return f"table 不在选中的表里：{row.get('table')}"
        if row.get("verdict") not in COMPARED:
            return f"判定只能是 {' / '.join(COMPARED)}"
        if not _filled(row, "fact") or not _filled(row, "reason"):
            return "没写 fact 或 reason"
        if row["verdict"] != HELD and not isinstance(row.get("changes_result"), bool):
            return "要写会不会让取数结果变（changes_result：true 或 false）"
        return self.material.problem(row.get("evidence"))

    @cache
    def merged(self, part: str) -> tuple[list[dict], list[dict], list[str]]:
        """The merged list of a part: what is in it, what was dropped with a reason, what to redo."""
        read, judge = (self.facts, self._fact_problem) if part == "missed" else (self.opinions, self._opinion_problem)
        sources = {f"{name}:{key}" for name in self.reviewers(part) for key in read(name)[0]}
        rows, problems = _rows(self.folder / part / f"{FINAL}.jsonl")
        kept, dropped, used = [], [], set()
        for number, row in enumerate(rows, 1):
            origin = row.get("from") if isinstance(row.get("from"), list) else []
            used.update(origin)
            strange = [str(one) for one in origin if one not in sources]
            why = "没写 from" if not origin else f"没有这个来源：{'、'.join(strange)}" if strange else None
            if not why and not _filled(row, "drop"):
                why = judge(row)
            if why:
                problems.append(f"第 {number} 条：{why}")
            else:
                (dropped if _filled(row, "drop") else kept).append(row)
        problems += [f"{one}：没有合进来，也没写为什么不要" for one in sorted(sources - used)]
        return kept, dropped, problems

    def problems(self, part: str, name: str) -> list[str] | None:
        """What has to be redone in one file; None when no such file belongs here."""
        if name != FINAL and not re.fullmatch(r"[a-z](\.compare)?" if part == "missed" else "[a-z]", name):
            return None
        if part == "verdicts":
            return self.verdicts(name)[1]
        if part in ("missed", "model") and name == FINAL:
            return self.merged(part)[2]
        if part == "missed":
            return self.compared(name[:-len(".compare")])[1] if name.endswith(".compare") else self.facts(name)[1]
        return self.opinions(name)[1] if part == "model" else None

    # -- the verdicts of several people --------------------------------------------------------

    @cache
    def _judged(self) -> dict[str, dict[str, dict]]:
        return {name: self.verdicts(name)[0] for name in self.reviewers("verdicts")}

    @cache
    def disputes(self) -> list[str]:
        """The numbers two reviewers judged differently, and the bindings not all of them reported."""
        judged = self._judged()
        if len(judged) < 2:
            return []
        out = []
        for key in self.statements:
            given = [rows[key]["verdict"] for rows in judged.values() if key in rows]
            if len(given) == len(judged) and len(set(given)) > 1:
                out.append(key)
        for key in self.bindings:
            given = [rows[key]["verdict"] for rows in judged.values() if key in rows]
            if given and (len(given) < len(judged) or len(set(given)) > 1):
                out.append(key)
        return out

    def settled(self) -> tuple[dict[str, dict], dict[str, str]]:
        """Per number the verdict that stands (with every reviewer's row for it), or why there is none."""
        judged = self._judged()
        final = self.verdicts(FINAL)[0] if self.has("verdicts", FINAL) else {}
        disputed, stands, unsettled = set(self.disputes()), {}, {}
        for key in [*self.statements, *self.bindings]:
            given = [rows[key] for rows in judged.values() if key in rows]
            if key in disputed:
                if key in final:
                    stands[key] = {"verdict": final[key]["verdict"], "rows": [final[key]]}
                else:
                    unsettled[key] = "两人判得不一样，第三人还没定" if len(given) > 1 else "只有一人报，第三人还没定"
            elif (key in self.statements or given) and (len(judged) < 2 or len(given) < len(judged)):
                unsettled[key] = "没有人判" if not given else "只有一人判过"
            elif given:
                stands[key] = {"verdict": given[0]["verdict"], "rows": given}
        return stands, unsettled


# -- the report ----------------------------------------------------------------------------------

def _line(text) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def _cell(text) -> str:
    return _line(text).replace("|", "\\|")


def _quotes(rows: list[dict]) -> list[str]:
    def one_name(file: str) -> str:  # with or without the material directory in front, it is one file
        return max((other for other, _ in named if other == file or other.endswith(f"/{file}")), key=len)
    named = list(dict.fromkeys((re.sub(r":[\d,\s–-]+$", "", _line(e["file"])), _line(e["quote"])) for row in rows for e in row.get("evidence") or []))
    seen = list(dict.fromkeys((one_name(file), quote) for file, quote in named))
    whole = [(file, quote) for file, quote in seen
             if not any(file == other and quote != longer and _squeeze(quote) in _squeeze(longer) for other, longer in seen)]
    return [f"  - 依据：`{file}`：「{quote}」" for file, quote in whole]


def _each(rows: list[dict], name: str) -> str:
    return "；".join(dict.fromkeys(_line(row[name]) for row in rows if _filled(row, name)))


def _facts_part(folder: Path) -> list[str]:
    if not (folder / "facts.md").is_file():
        return ["没做（`eval_facts.py` 没有跑）。"]
    try:
        text = (folder / "facts.md").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return ["`facts.md` 读不出（不是 UTF-8）：用 `eval_facts.py --out` 重写。"]
    if not text.strip():
        return ["`facts.md` 是空的：`eval_facts.py` 没有跑成。"]
    return [re.sub(r"^# .*\n+", "", text).strip()]


def _counts_part(ev: Evaluation, stands: dict, unsettled: dict) -> list[str]:
    listing, chosen = ev.listing, {t["table"]: t for t in ev.listing["tables"]}
    judged = ev._judged()
    names = list(judged)
    others = [table for table in listing["all_tables"] if table not in chosen]
    unread = ["", "| 没查的表 | |", "| --- | --- |", *(f"| `{table}` | 没查 |" for table in others[:SHOWN])] if others else []
    if len(others) > SHOWN:
        unread += ["", f"其余 {len(others) - SHOWN} 张也没查。"]
    out = [f"目录里全部 {listing['tables_total']} 张表，{'查' if len(names) > 1 else '选'}了 {len(chosen)} 张。没查的表有没有错，这份报告不知道，也不推算。", ""]
    if listing.get("materials_missing"):
        out += ["没有这些材料，依据可能在里面：" + "、".join(f"`{path}`" for path in listing["materials_missing"]) + "。", ""]
    if not names:
        return out + ["逐条核对没做：选中的表也没有逐条判过。", *unread]
    if len(names) < 2:
        out += [f"**只有 1 位评审人（`{names[0]}`）的结果**：要两个人各自独立判过才算，下面全部记为「{OPEN}」。", ""]

    def tally(keys: list[str]) -> list[int]:
        found = Counter(stands[key]["verdict"] if key in stands else OPEN for key in keys)
        return [found[name] for name in (*VERDICTS, OPEN)]

    heads = " | ".join((*VERDICTS, OPEN))
    out += [f"| 类别 | 全部 | 列了 | {heads} |", "| --- |" + " ---: |" * (len(VERDICTS) + 3)]
    for kind, count in listing["counts"].items():
        keys = [key for key, s in ev.statements.items() if s["kind"] == kind]
        out.append(f"| {kind} | {count['total']} | {count['listed']} | " + " | ".join(map(str, tally(keys))) + " |")
    out += ["", "「全部」是整份目录里这一类有多少，「列了」是这次要判的。关系、约束、指标、术语、跳过说明按整份目录抽，可能说到没查的表，那不算查过那张表。", "",
            f"| 表 | 怎么选的 | 加工 SQL | 陈述 | {heads} |", "| --- | --- | --- |" + " ---: |" * (len(VERDICTS) + 2)]
    for table, info in chosen.items():
        keys = [key for key, s in ev.statements.items() if s["table"] == table]
        sql = {True: "有", False: "没有", None: "不知道"}[info["has_sql"]]
        out.append(f"| `{table}` | {info['group']} | {sql} | {len(keys)} | " + " | ".join(map(str, tally(keys))) + " |")
    if any(info["has_sql"] is False for info in chosen.values()):
        out += ["", "没有加工 SQL 的表，依据只有元数据和读它的任务，「判不了」会多，不要和别的表比。"]
    out += unread
    wrong = [key for key in ev.bindings if key in stands and stands[key]["verdict"] in ("错", "没依据")]
    out += ["", f"列绑定不逐个判，只报有问题的：查的表共 {len(ev.bindings)} 个，报出并成立 {len(wrong)} 个。"]
    if len(names) > 1:
        errors = [{key for key, row in rows.items() if row["verdict"] == "错"} for rows in judged.values()]
        both = [key for key in ev.statements if all(key in rows for rows in judged.values())]
        same = sum(len({rows[key]["verdict"] for rows in judged.values()}) == 1 for key in both)
        out += ["", "，".join(f"`{name}` 报错 {len(found)} 条" for name, found in zip(names, errors))
                + f"，{'两' if len(names) == 2 else len(names)}人都报 {len(set.intersection(*errors))} 条；都判了的 {len(both)} 条里判定相同 {same} 条。"
                "一个人会漏，两个人都没报也不等于没有。"]
        settled, turned = [key for key in ev.disputes() if key in stands], [key for key, _ in _turned_down(ev, stands)]
        if settled:
            out += ["", f"{len(settled)} 条由第三人定，其中 {len(turned)} 条是有人报了问题、第三人没有采用"
                    + (f"：{'、'.join(turned)}，双方的理由在第三节末尾。" if turned else "。")]
    return out


def _said(ev: Evaluation, key: str) -> dict:
    return ev.statements.get(key) or {**ev.bindings[key], "kind": "列绑定"}


def _turned_down(ev: Evaluation, stands: dict) -> list[tuple[str, str]]:
    """What a reviewer reported and the third person did not take, with both reasons."""
    out = []
    for key in ev.disputes():
        if key not in stands or stands[key]["verdict"] in FOUND:
            continue
        said = [f"`{name}` 判「{rows[key]['verdict']}」：{_line(rows[key]['reason'])}" for name, rows in ev._judged().items()
                if key in rows and rows[key]["verdict"] in FOUND]
        if said:
            last = stands[key]["rows"][0]
            out.append((key, f"- **{key}**（{_said(ev, key)['kind']}）：{'；'.join(said)}。"
                             f"第三人定为「{last['verdict']}」：{_each([last], 'reason') or _each([last], 'missing')}"))
    return out


def _called_wrong(ev: Evaluation, key: str, verdict: str) -> list[str]:
    """The stronger word of a reviewer when the third person settled on 「没依据」."""
    if verdict == "错" or key not in ev.disputes():
        return []
    said = [(name, rows[key]) for name, rows in ev._judged().items() if key in rows and rows[key]["verdict"] == "错"]
    return [line for name, row in said for line in (f"  - `{name}` 判的是「错」：{_line(row['reason'])}", *_quotes([row]))]


def _marks(said: dict) -> str:
    return "【待确认】" * bool(said.get("pending")) + "【负责人确认过】" * bool(said.get("owner_confirmed"))


def _compared_as(ev: Evaluation, row: dict) -> str:
    """How the reviewers themselves compared the facts merged into this row, when the third person's word
    is nobody's, or is 「都写了」 against anyone's."""
    given = {}
    for one in row["from"]:
        name, _, key = one.partition(":")
        found = ev.compared(name)[0].get(key) if ev.has("missed", f"{name}.compare") else None
        if found:
            given[one] = found["verdict"]
    differs = any(verdict != HELD for verdict in given.values()) if row["verdict"] == HELD else row["verdict"] not in given.values()
    return "、".join(f"{one} 判「{verdict}」" for one, verdict in given.items()) if given and differs else ""


def _facts_not_taken(ev: Evaluation) -> list[str]:
    if not ev.has("missed", FINAL):
        return []
    kept, dropped, _ = ev.merged("missed")
    known = {f"{name}:{key}": row["fact"] for name in ev.reviewers("missed") for key, row in ev.facts(name)[0].items()}
    out = [f"- 查漏 {'、'.join(row['from'])}（{'；'.join(_line(known[one]) for one in row['from'])}）没有收：{_line(row['drop'])}" for row in dropped]
    return out + [f"- 查漏 {'、'.join(row['from'])}（{_line(row['fact'])}）：{_compared_as(ev, row)}，第三人定为「{HELD}」：{_line(row['reason'])}"
                  for row in kept if row["verdict"] == HELD and _compared_as(ev, row)]


def _problems_part(ev: Evaluation, stands: dict, kept: list[dict]) -> list[str]:
    groups: dict[str, list[str]] = {"会让取数结果变": [], "不影响取数结果": [], "没依据": []}
    found_in: dict[str, list[int]] = {group: [] for group in groups}  # per mistake, in how many statements
    same: dict[tuple, list[str]] = {}  # one mistake repeated in statements of a kind is told once
    for key, found in stands.items():
        if found["verdict"] in FOUND:
            rows, kind = found["rows"], _said(ev, key)["kind"]
            group = "没依据" if found["verdict"] == "没依据" else \
                "会让取数结果变" if any(row.get("changes_result") for row in rows) else "不影响取数结果"
            fix, stronger = _each(rows, "fix"), _called_wrong(ev, key, found["verdict"])
            alone = key if stronger or not fix else ""  # a stock reason without a fix says too little to join by
            same.setdefault((group, any(row.get("overbroad") is True for row in rows), kind, _each(rows, "reason"), fix, alone), []).append(key)
    for (group, wide, kind, reason, fix, _), keys in same.items():
        tables = list(dict.fromkeys(f"，`{_said(ev, key)['table']}`" for key in keys if _said(ev, key)["table"]))
        quotes = {key: _quotes(stands[key]["rows"]) for key in keys}
        shared = quotes[keys[0]] if len({tuple(q) for q in quotes.values()}) == 1 else \
            [line.replace("依据：", f"{key} 的依据：", 1) for key in keys for line in quotes[key]]
        wrote = [f"  - 目录写：{_line(_said(ev, keys[0])['text'])}"] if len(keys) == 1 else \
            ["  - 目录写：", *(f"    - {key}：{_line(_said(ev, key)['text'])}" for key in keys[:WHOLE])]
        if len(keys) > WHOLE:
            wrote.append("    - 其余的原文见 `statements.md`：" + "、".join(f"{key}（`{_said(ev, key)['object']}`）" for key in keys[WHOLE:]))
        found_in[group].append(len(keys))
        groups[group] += [f"- **{'、'.join(keys)}**（{kind}{''.join(tables)}{'，说宽了' if wide else ''}）", *wrote, f"  - 问题：{reason}",
                          *shared, *_called_wrong(ev, keys[0], stands[keys[0]]["verdict"]), f"  - 怎么改：{fix or '没写'}"]
    for row in kept:
        if row["verdict"] != HELD:
            changed = _compared_as(ev, row)
            groups["会让取数结果变" if row["changes_result"] else "不影响取数结果"] += [
                f"- **该写的没写好**（{row['verdict']}，`{row['table']}`，{_who(row)}）", f"  - 该知道的事：{_line(row['fact'])}",
                f"  - 问题：{_line(row['reason'])}", *([f"  - 第三人改了判定：{changed}"] if changed else []),
                *_quotes([row]), f"  - 怎么改：{_each([row], 'fix') or '没写'}"]
    out = []
    if not ev.reviewers("verdicts"):
        out += ["逐条核对没做。", ""]
    if not ev.reviewers("missed"):
        out += ["查漏（必须知道的事）没做。", ""]
    elif ev.has("missed", FINAL):
        held = sum(row["verdict"] == HELD for row in kept)
        out += [f"查漏：合并后 {len(kept)} 件必须知道的事，{HELD} {held} 件，其余列在下面。", ""]
    if not ev.reviewers("verdicts") and not kept:
        return out
    for title, lines in groups.items():
        said = found_in[title]
        total = [f"逐条核对报出 {len(said)} 处（{sum(said)} 条陈述）。", ""] if said else []
        out += [f"### {title}", "", *total, *(lines or ["没有报出来的。"]), ""]
    unknown = [f"- {key}（{_said(ev, key)['kind']}）：{_each(found['rows'], 'missing')}" for key, found in stands.items() if found["verdict"] == "判不了"]
    others = [line for _, line in _turned_down(ev, stands)] + _facts_not_taken(ev)
    for title, lines in (("判不了，缺材料", unknown), ("第三人没有采用的", others)):
        if lines:
            out += [f"### {title}", "", *lines, ""]
    return out


def _who(row: dict) -> str:
    people = {str(one).split(":")[0] for one in row["from"]}
    return "两人都提" if len(people) > 1 else "只有一人提"


def _model_part(ev: Evaluation, kept: list[dict], dropped: list[dict]) -> list[str]:
    if not ev.reviewers("model"):
        return ["没做。"]
    if not ev.has("model", FINAL):
        return ["两位评审人的意见还没有合并。"]
    out = ["按整份目录看的意见，没有对 SQL；采不采纳由人定。", ""]
    groups = {"两人都提": [], "只有一人提": [], "要看数据才能定": []}
    for row in kept:
        groups["要看数据才能定" if _filled(row, "needs_data") else _who(row)] += [
            f"- **{_line(row['finding'])}**", f"  - 依据：{_line(row['basis'])}", f"  - 影响：{_line(row['effect'])}",
            f"  - 要查：{_line(row['needs_data'])}" if _filled(row, "needs_data") else f"  - 怎么改：{_line(row['fix'])}"]
    for title, lines in groups.items():
        out += [f"### {title}", "", *(lines or ["没有。"]), ""]
    if dropped:
        out += ["### 合并时没有采用", "", *(f"- {'、'.join(row['from'])}：{_line(row['drop'])}" for row in dropped), ""]
    return out


def _open_part(ev: Evaluation, unsettled: dict) -> list[str]:
    out: list[str] = []
    if not any(ev.reviewers(part) for part in ("verdicts", "missed", "model")):
        out.append("- 一位评审人的结果都没有：这份报告只有输入事实和清单条数")
    if len(ev.reviewers("verdicts")) > 1:
        out += [f"- {key}：{why}" for key, why in unsettled.items()]
    elif ev.reviewers("verdicts"):
        out.append(f"- 逐条核对只有 1 位评审人，{len(unsettled)} 条都不算判过")
    for part, title in (("missed", "查漏"), ("model", "建模评审")):
        names = ev.reviewers(part)
        if names and not ev.has(part, FINAL):
            out.append(f"- {title}：还没有合并（{part}/{FINAL}.jsonl）")
        if len(names) == 1:
            out.append(f"- {title}：只有 1 位评审人")
    out += [f"- 查漏：`{name}` 只写了事，还没有对目录（missed/{name}.compare.jsonl）"
            for name in ev.reviewers("missed") if not ev.has("missed", f"{name}.compare")]
    for part in ("verdicts", "missed", "model"):
        for path in sorted((ev.folder / part).glob("*.jsonl")):
            found = ev.problems(part, path.stem)
            if found is None:
                out.append(f"- `{part}/{path.name}`：不认识的文件名，没有读。评审人用一个小写字母，如 a.jsonl；留底请挪出这个目录")
                continue
            out += [f"- `{part}/{path.name}` 要返工：{_line(one)}" for one in found]
    return out


def report(ev: Evaluation, ontology: Path) -> tuple[str, bool]:
    stands, unsettled = ev.settled()
    facts_kept, _, _ = ev.merged("missed") if ev.has("missed", FINAL) else ([], [], [])
    kept, dropped, _ = ev.merged("model") if ev.has("model", FINAL) else ([], [], [])
    left = _open_part(ev, unsettled)
    out = ["# 本体评价报告", "", "只说查了什么、查出什么。不给分，也不写原因；改工具或流程之前，原因要单独查。", ""]
    if not ontology.is_file() or hashlib.sha256(ontology.read_bytes()).hexdigest() != ev.listing["ontology_sha256"]:
        out += ["**目录在列清单之后改过**：下面说的是改之前的那一份。", ""]
    if left:
        out += [f"**还没做完**：{len(left)} 处，见第五节。", ""]
    parts = (("一、输入事实表", _facts_part(ev.folder)), ("二、查了多少", _counts_part(ev, stands, unsettled)),
             ("三、问题清单", _problems_part(ev, stands, facts_kept)), ("四、建模意见", _model_part(ev, kept, dropped)),
             ("五、没做完的", left or ["没有。"]))
    for title, lines in parts:
        out += [f"## {title}", "", *lines, ""]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).rstrip() + "\n", not left


def disputes_page(ev: Evaluation) -> tuple[str, int]:
    keys, judged = ev.disputes(), ev._judged()
    out = ["# 两人判得不一样的", "", f"{len(keys)} 条。", ""]
    for key in keys:
        said = ev.statements.get(key) or {**ev.bindings[key], "kind": "列绑定"}
        out += [f"## {key}（{said['kind']}{'，' + said['table'] if said['table'] else ''}）", "", f"目录写：{_marks(said)}{_line(said['text'])}", ""]
        for name, rows in judged.items():
            row = rows.get(key)
            if row is None:
                out.append(f"- `{name}`：没有报")
                continue
            why = "；".join(filter(None, (_each([row], "reason"), _each([row], "missing"))))
            out += [f"- `{name}`：**{row['verdict']}**" + (f"。{why}" if why else ""), *_quotes([row])]
        out.append("")
    return "\n".join(out), len(keys)


USAGE = "usage: eval_report.py check RUN FILE | eval_report.py disputes RUN | eval_report.py report RUN"


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else ""
    if (command, len(argv)) not in (("check", 4), ("disputes", 3), ("report", 3)):
        print(USAGE, file=sys.stderr)
        return 2
    run = Path(argv[2])
    folder = run / "evaluation"
    listing = read_json(folder / "statements.json")
    if listing is None:
        print(f"eval_report.py: 读不到 {folder / 'statements.json'}，先跑 eval_list.py", file=sys.stderr)
        return 2
    ev = Evaluation(folder, listing)
    if command == "check":
        path = Path(argv[3])
        inside = path.is_file() and path.suffix == ".jsonl" and path.resolve().parent.parent == folder.resolve()
        found = ev.problems(path.resolve().parent.name, path.stem) if inside else None
        if found is None:
            print(f"eval_report.py: 不是评审结果文件，或文件不存在：{path}", file=sys.stderr)
            return 2
        for one in found:
            print(one)
        print(f"{path.name}：{len(found)} 处要返工" if found else f"{path.name}：通过")
        return 1 if found else 0
    if command == "disputes":
        text, count = disputes_page(ev)
        (folder / "disputes.md").write_text(text, encoding="utf-8")
        print(f"{count} 条判得不一样 -> {folder / 'disputes.md'}")
        return 0
    text, complete = report(ev, run / ONTOLOGY)
    (folder / "REPORT.md").write_text(text, encoding="utf-8")
    print(f"-> {folder / 'REPORT.md'}" + ("" if complete else "（还没做完，见第五节）"))
    return 0 if complete else 1


def _guarded(argv: list[str]) -> int:
    try:
        return main(argv)
    except Exception:  # noqa: BLE001 -- Python's own exit code 1 would read as "something to redo"
        traceback.print_exc()
        return 3


if __name__ == "__main__":
    raise SystemExit(_guarded(sys.argv))
