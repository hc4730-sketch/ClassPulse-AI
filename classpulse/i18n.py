"""Interface translations (English / Chinese) for classpulse_app.py.

English is the reference text and the default. Only the interface is translated: prompts sent to the AI,
stored records, downloads and AI output stay in English. Chinese texts for the course context, signal
definitions and the brief's quotes are the team's reference translation (pending team confirmation),
never a replacement for the original wording.

tr(lang, english_template, **values)  -> interface text
msg(lang, message)                     -> a message produced by the checks (matched against MESSAGES templates)
Missing translations fall back to English; tests/test_classpulse.py checks that none are missing.
"""
import re

LANGS = {"en": "English", "zh": "中文"}


def tr(lang: str, text: str, /, **values) -> str:
    template = ZH.get(text, text) if lang == "zh" else text
    return template.format(**values) if values else template


# ---------------------------------------------------------------- data shown in the interface
SET_TITLES_ZH = {
    "Ollama (local)": "Ollama（本地）","demo": "演示班级（试跑 + 表单输入）", "dev": "开发集", "eval": "最终评估集"}
SIGNAL_TITLES_ZH = {
    "demonstrated_comprehension": "已表现出理解",
    "conceptual_confusion": "概念混淆",
    "applied_transfer_difficulty": "应用迁移困难",
    "pacing_concern": "节奏问题",
    "support_need": "需要支持",
}
SIGNAL_DEFINITIONS_ZH = {
    "demonstrated_comprehension": "反思能用学生自己的话正确解释或运用该主题的概念。",
    "conceptual_confusion": "学生表示或表现出对某个概念的含义、或两个概念之间区别的不确定或误解。",
    "applied_transfer_difficulty": "学生大体理解概念，但难以把它应用到案例、情境或自己的项目上。",
    "pacing_concern": "学生表示进度、内容量或给的时间太快、太慢或太多。",
    "support_need": "学生请求或表示需要额外帮助或资源（答疑时间、回顾、更多例子），或提到影响其学习的客观限制。",
}
TOPICS_ZH = {
    "T1": {"title": "技术成熟度与就绪程度",
           "description": "判断一项技术处于“能成功演示”与“能在整个机构可靠使用”之间的哪个阶段。"},
    "T2": {"title": "采用障碍与规模化路径",
           "description": "把方案从原型推进到试点、再到更大范围采用时，组织需要什么，以及可能被什么阻碍。"},
    "T3": {"title": "负责任的技术与治理",
           "description": "AI 方案在机构部署前需要具备的隐私、监督、可靠性和适当使用方面的控制措施。"},
}
OBJECTIVES_ZH = {
    "T1-O1": "将一项技术放到就绪连续体（技术上可行、可演示、可运营、可在机构内规模化）上，并用证据说明理由。",
    "T1-O2": "区分“演示成功”与“可运营”以及“可在机构内规模化”。",
    "T2-O1": "找出将方案引入组织时的采用障碍和基础设施要求（技术、数据、系统集成、技能、运营能力）。",
    "T2-O2": "概述从原型到试点、再到更大范围机构采用的步骤。",
    "T3-O1": "识别 AI 方案在隐私、安全、偏见/可靠性和人工监督方面的风险，以及机构部署前需要的控制措施。",
    "T3-O2": "解释为什么教师是最终决策者，以及哪些用途被禁止（例如给学生打分、排名或监控学生）。",
}
QUOTES_ZH = {
    "Where is the underlying technology in its development and adoption lifecycle?":
        "这项底层技术处于其发展和采用生命周期的哪个阶段？",
    "Technically Possible → Demonstrable → Operationally Viable → Institutionally Scalable":
        "技术上可行 → 可演示 → 可运营 → 可在机构内规模化",
    "Teams should not assume that a successful demonstration establishes production readiness.":
        "各团队不应认为一次成功的演示就证明已具备投入实际使用的条件。",
    "What could prevent an organization from implementing the solution?": "有哪些因素可能阻碍组织实施该方案？",
    "What technology, data, integrations, skills, or operational capabilities would be required?":
        "需要哪些技术、数据、系统集成、技能或运营能力？",
    "What would need to happen to move from the prototype to a pilot and eventually to broader institutional adoption?":
        "要从原型走到试点，并最终实现更大范围的机构采用，需要做到什么？",
    "The solution must explicitly address responsible implementation, including student disclosure, privacy, data "
    "minimization, aggregation, appropriate use, human oversight, FERPA-aware assumptions, bias and reliability, "
    "security, data retention, prohibited uses, and accountability.":
        "方案必须明确说明如何负责任地实施，包括向学生披露、隐私、数据最小化、汇总呈现、适当使用、人工监督、"
        "考虑 FERPA 的前提假设、偏见与可靠性、安全、数据保留、禁止用途以及问责。",
    "Faculty remain the final decision makers.": "教师始终是最终决策者。",
    "What controls would need to exist before institutional deployment?": "在机构部署之前需要具备哪些控制措施？",
}
CONTEXT_NOTE_ZH = ("现有课程材料（class doc/）是期末小组项目说明和小组的项目提案，其中没有每周课表。以下主题取自项目说明中的概念。"
                   "主题标题、描述和学习目标是小组的草稿概括，中文为小组参考译文，均待组员确认。只有引用框中的英文是项目说明原文。")


def signal_title(lang: str, label: str) -> str:
    from .schema import SIGNAL_TITLES
    return SIGNAL_TITLES_ZH[label] if lang == "zh" else SIGNAL_TITLES[label]


def signal_definition(lang: str, label: str) -> str:
    from .schema import SIGNALS
    return SIGNAL_DEFINITIONS_ZH[label] if lang == "zh" else SIGNALS[label]


def topic_text(lang: str, ctx: dict, topic_id: str, field: str) -> str:
    if lang == "zh" and topic_id in TOPICS_ZH:
        return TOPICS_ZH[topic_id][field]
    return next((t[field] for t in ctx["topics"] if t["topic_id"] == topic_id), topic_id)


def objective_text(lang: str, objective: dict) -> str:
    return OBJECTIVES_ZH.get(objective["objective_id"], objective["text"]) if lang == "zh" else objective["text"]


def context_note(lang: str, ctx: dict) -> str:
    return CONTEXT_NOTE_ZH if lang == "zh" else ctx["source_note"]


# ---------------------------------------------------------------- messages produced by the checks
# (English template with {placeholders}, Chinese template). Placeholders keep their English values.
MESSAGES = [
    # importer: whole reply
    ("The reply contains {n} code blocks; expected exactly one.", "回复里有 {n} 个代码块，应当只有一个。"),
    ("No JSON object was found in the reply.", "回复里没有找到 JSON 对象。"),
    ("The JSON could not be parsed: {err}", "JSON 无法解析：{err}"),
    ("The JSON must be an object with a 'results' list.", "JSON 必须是一个包含 'results' 列表的对象。"),
    ("Unknown batch_id '{id}': no export with this ID exists on this computer.",
     "未知的 batch_id '{id}'：这台电脑上没有这个编号的导出批次。"),
    ("context_version '{a}' does not match the exported '{b}'.", "context_version '{a}' 与导出时的 '{b}' 不一致。"),
    ("prompt_version '{a}' does not match the exported '{b}'.", "prompt_version '{a}' 与导出时的 '{b}' 不一致。"),
    ("The course context file has changed since this batch was exported. Export a new batch.",
     "这个批次导出后，课程上下文文件被修改过。请重新导出一个批次。"),
    ("This batch was exported with an older prompt version. Export a new batch.",
     "这个批次是用旧版提示词导出的。请重新导出一个批次。"),
    ("Reflection {id} changed or disappeared after export. Export a new batch.",
     "反思 {id} 在导出后被修改或不存在了。请重新导出一个批次。"),
    # importer: items
    ("result item is not a JSON object", "结果条目不是 JSON 对象"),
    ("result item has no text reflection_id", "结果条目没有文本格式的 reflection_id"),
    ("missing field '{f}'", "缺少字段 '{f}'"),
    ("unknown topic_id '{t}'", "未知的 topic_id '{t}'"),
    ("objective_ids is not a list", "objective_ids 不是列表"),
    ("objective '{o}' does not belong to topic '{t}'", "学习目标 '{o}' 不属于主题 '{t}'"),
    ("signals is not a list", "signals 不是列表"),
    ("each signal must have exactly 'label' and 'evidence'", "每个信号必须恰好包含 'label' 和 'evidence'"),
    ("unknown signal label '{s}'", "未知的信号标签 '{s}'"),
    ("signal label '{s}' appears twice", "信号标签 '{s}' 出现了两次"),
    ("empty evidence for '{s}'", "'{s}' 的证据为空"),
    ("paraphrase is empty", "转述为空"),
    ("paraphrase longer than {n} characters", "转述超过 {n} 个字符"),
    ("needs_review is not true/false", "needs_review 不是 true/false"),
    ("review_reason is not text", "review_reason 不是文本"),
    ("needs_review is true but review_reason is empty", "needs_review 为 true，但 review_reason 为空"),
    ("reflection_id appears more than once in the reply", "这个 reflection_id 在回复中出现了不止一次"),
    ("reflection_id is not part of this batch", "这个 reflection_id 不属于本批次"),
    ("already imported (from batch {b}); not counted again", "已经导入过（来自批次 {b}），不会重复计数"),
    ("evidence not found word-for-word in the reflection text: {labels}", "证据未能在反思原文中逐字找到：{labels}"),
    ("model topic {a} differs from the selected topic {b}", "模型判断的主题 {a} 与学生所选主题 {b} 不一致"),
    ("model flagged for review: {reason}", "模型自己标记为需要复核：{reason}"),
    ("Ignored unexpected fields: {fields}", "已忽略多余的字段：{fields}"),
    # summary: whole reply
    ("The JSON must be an object with a 'topics' list.", "JSON 必须是一个包含 'topics' 列表的对象。"),
    ("Unknown summary_id '{id}': no class-summary export with this ID exists.",
     "未知的 summary_id '{id}'：没有这个编号的班级总结导出。"),
    ("A reply for this summary has already been imported; it is not imported again.", "这份总结的回复已经导入过，不会再次导入。"),
    ("The course context differs from the one used for this export. Export a new summary prompt.",
     "课程上下文与导出时不一致。请重新导出一份总结提示词。"),
    ("prompt_version does not match. Export a new summary prompt.", "prompt_version 不一致。请重新导出一份总结提示词。"),
    ("The class data changed after this summary prompt was exported (new results or review decisions). Export a new "
     "summary prompt.", "这份总结提示词导出后，班级数据发生了变化（有新结果或新的复核决定）。请重新导出一份总结提示词。"),
    # summary: parts
    ("topic is not in the exported class data (unknown or suppressed)", "这个主题不在导出的班级数据里（未知或已被抑制）"),
    ("topic appears more than once", "这个主题出现了不止一次"),
    ("missing or not a list", "缺失或不是列表"),
    ("no valid theme; topic not imported", "没有有效的主题，这个主题未导入"),
    ("not a JSON object", "不是 JSON 对象"),
    ("supporting_reflection_ids must be a non-empty list", "supporting_reflection_ids 必须是非空列表"),
    ("reflection '{id}' is not one of this topic's reflections", "反思 '{id}' 不属于这个主题"),
    ("a reflection ID is listed twice", "有一个反思编号列了两次"),
    ("related_signals must be a list", "related_signals 必须是列表"),
    ("unknown signal '{s}'", "未知的信号 '{s}'"),
    ("signal '{s}' is not carried by any of the supporting reflections", "所引用的反思中没有一条带有信号 '{s}'"),
    ("{f}: empty text", "{f}：文本为空"),
    ("{f}: longer than {n} characters", "{f}：超过 {n} 个字符"),
    ("{f}: contains a number (statistics come from the software only)", "{f}：含有数字（统计数字只能由软件给出）"),
    ("{f}: contains a quantity word ('{w}'); statistics come from the software only",
     "{f}：含有数量词（'{w}'）；统计数字只能由软件给出"),
    ("{where}: only the first {n} entries are kept", "{where}：只保留前 {n} 条"),
    ("{t}: suggestion '{s}' names a theme that is not among the accepted themes", "{t}：建议 '{s}' 对应的主题不在已接受的主题中"),
    # store, privacy, dataset, aggregate
    ("A reviewer's reason is required.", "必须填写复核原因。"),
    ("{id} has already been reviewed; the decision is not changed.", "{id} 已经复核过，决定不会被更改。"),
    ("Unknown import '{id}'.", "未知的导入记录 '{id}'。"),
    ("Only {fields} can be corrected.", "只能更正 {fields}。"),
    ("Assistant must be one of {names}.", "助手必须是以下之一：{names}。"),
    ("Both the new value and the reason are required.", "新值和原因都必须填写。"),
    ("The new value is the same as the current value.", "新值与当前值相同。"),
    ("Decision must be one of: {names}.", "决定必须是以下之一：{names}。"),
    ("A note from the reviewer is required.", "必须填写复核备注。"),
    ("Unknown summary import '{id}'.", "未知的总结导入记录 '{id}'。"),
    ("This summary draft has already been reviewed; the decision is not changed.", "这份总结草稿已经复核过，决定不会被更改。"),
    ("Choose the chat assistant ({names}).", "请选择聊天助手（{names}）。"),
    ("Enter the model name shown in the chat.", "请填写聊天界面上显示的模型名称。"),
    ("The masking model is not available, so the reflection cannot be masked.", "脱敏模型不可用，无法对反思进行脱敏。"),
    ("Text is too long for the AI model: {n} tokens (limit {limit}, including special tokens). Please shorten the text. "
     "Nothing was truncated.", "文本超出脱敏模型的长度限制：{n} 个 token（上限 {limit}，含特殊符号）。请缩短文本。没有做任何截断。"),
    ("The dataset file changed after the split was made. Make a new dataset version and split.",
     "数据集文件在划分之后被修改过。请建立新的数据集版本并重新划分。"),
    # local helper of the Chrome extension
    ("This preview is no longer available (it was already submitted, or the local helper was restarted). Please preview the reflection again.",
     "这次预览已失效（已经提交过，或本地助手程序重新启动过）。请重新预览这条反思。"),
    ("This exact reflection has already been submitted ({id}).", "完全相同的反思已经提交过（{id}）。"),
    ("The masking model could not be loaded. {err}", "脱敏模型无法加载。{err}"),
    ("Unknown topic.", "未知的课程主题。"),
    ("Unknown reflection set.", "未知的反思集合。"),
    ("'{key}' must be text.", "'{key}' 必须是文本。"),
    ("Unknown reflection.", "未知的反思。"),
    ("Unknown batch.", "未知的批次。"),
    ("Unknown data set.", "未知的数据集合。"),
    ("Confirm that the prompt is frozen before loading the final evaluation set.", "加载最终评估集前，请先确认提示词已冻结。"),
    ("Malformed request.", "请求格式不正确。"),
    ("Unknown action '{name}'.", "未知的操作 '{name}'。"),
    ("params must be an object.", "params 必须是对象。"),
    ("Fewer than {k} valid reflections (including none): nothing is shown.", "有效反思少于 {k} 条（包括没有）：不显示任何内容。"),
    ("Total submitted and excluded counts are withheld because they would reveal how many valid reflections a topic "
     "below the minimum has.", "提交总数和排除数不予显示，因为它们会暴露某个低于最低条数的主题有几条有效反思。"),
    ("Manually imported AI analysis results (copied from a chat assistant by a person), not live API calls. Counts are "
     "numbers of AI-assigned labels, not verified correct labels. No accuracy is shown.",
     "手动导入的 AI 分析结果（由人从聊天助手复制回来），不是实时 API 调用。数量是 AI 标注的数量，不是经过核实的正确数量。不显示准确率。"),
]


def _compile(template: str) -> re.Pattern:
    parts = re.split(r"(\{\w+\})", template)
    return re.compile("^" + "".join(f"(?P<{p[1:-1]}>.+?)" if re.fullmatch(r"\{\w+\}", p) else re.escape(p)
                                    for p in parts) + "$", re.S)


_PATTERNS = [(_compile(en), zh) for en, zh in MESSAGES]


def msg(lang: str, message: str) -> str:
    if lang != "zh":
        return message
    for pattern, zh in _PATTERNS:
        m = pattern.match(message)
        if m:
            return zh.format(**m.groupdict())
    return message


# ---------------------------------------------------------------- interface texts (English template -> Chinese)
# Keys are the exact English templates used with T() in classpulse_app.py (sorted; one entry per text).
ZH = {
    "(none)":
        "（无）",
    "**Class-summary reply** for {id} · {label}":
        "**班级总结回复**：{id} · {label}",
    "**Data sets**":
        "**数据集合**",
    "**For the instructor to judge**":
        "**需要教师判断的地方**",
    "**Learning signals** (draft definitions - pending team confirmation; the AI prompt always uses the English definitions)":
        "**学习信号**（定义为草稿，待组员确认；发给 AI 的提示词始终使用英文定义）",
    "**Main themes**":
        "**主要主题**",
    "**Objectives referenced**":
        "**涉及的学习目标**",
    "**Recurring issues** (draft rule: ≥ 2 reflections)":
        "**反复出现的问题**（草稿规则：≥ 2 条反思）",
    "**Reflection analysis** for batch {id} ({set})":
        "**逐条分析回复**：批次 {id}（{set}）",
    "**Review decisions**":
        "**复核决定**",
    "**Submitted** as {rid}":
        "**已提交**，编号 {rid}",
    "**Teaching suggestions**":
        "**教学建议**",
    "**What happens next:** an administrator will include your reflection in the next analysis (done with ChatGPT or Claude and imported here). Until then it is not part of any class summary. Only the masked text was stored.":
        "**接下来会怎样：** 管理员会把你的反思放进下一次分析（用 ChatGPT 或 Claude 完成后导入本应用）。在那之前，它不会出现在任何班级汇总中。系统只保存了脱敏后的文本。",
    "**Why it needs review**":
        "**需要复核的原因**",
    "**{code} {title}** · {term} · context version `{version}` · file hash `{hash}`":
        "**{code} {title}** · {term} · 上下文版本 `{version}` · 文件哈希 `{hash}`",
    "- **AI analysis is done by hand.** The app exports a fixed prompt; an administrator pastes it into a chat assistant (ChatGPT or Claude) and imports the JSON reply. Results are **manually imported real AI outputs, not live API calls**.\n- **Masking only.** Before anything is stored, a local model (Piiranha) and fixed rules replace names, phone numbers and e-mail addresses. Masking can miss things. The local model does not analyse or understand the reflections.\n- **This computer only.** Data is saved in this project folder on this computer. Students and faculty on other computers do not share it.\n- **No accounts.** The three views are for convenience; there is no login or access control.\n- **Not for grading.** ClassPulse does not grade, rank or monitor students; faculty make every decision. All reflections in this demo are fictional.":
        "- **AI 分析由人工完成。** 应用导出一份固定的提示词，由管理员粘贴到聊天助手（ChatGPT 或 Claude）中，再导入 JSON 回复。页面上的结果是**手动导入的真实 AI 分析结果，不是实时 API 调用**。\n- **本地只做脱敏。** 保存任何内容之前，本地模型（Piiranha）和固定规则会替换姓名、电话和邮箱。脱敏可能有遗漏。本地模型不分析、也不理解反思内容。\n- **只在这台电脑上。** 数据保存在这台电脑的项目文件夹里。其他电脑上的学生和教师不会共享这些数据。\n- **没有账号。** 三个视图只是为了方便使用，没有登录或访问控制。\n- **不用于打分。** ClassPulse 不给学生打分、不排名、不监控学生；所有决定由教师做出。本演示中的反思全部是虚构的。",
    "- {signal}: {n} of {total}":
        "- {signal}：{total} 条中有 {n} 条",
    "A class summary prompt for the current data exists ({id}); copy it below and paste the reply in step 4.":
        "当前数据已有一份班级总结提示词（{id}）；请在下面复制，并在第 4 步粘贴回复。",
    "A class-summary draft is waiting for your decision (see below).":
        "有一份班级总结草稿等待你做决定（见下方）。",
    "A prompt for this set already exists (batch {id}, {n} reflection(s) still waiting for a reply). Continue with step 2.":
        "这个集合已经有一份提示词（批次 {id}，还有 {n} 条反思在等待回复）。请继续第 2 步。",
    "A reflection-analysis reply has a batch_id; a class-summary reply has a summary_id. The app recognises which one it is.":
        "逐条分析的回复含 batch_id，班级总结的回复含 summary_id，应用会自动识别。",
    "A topic is shown once it has at least {k} valid reflections.":
        "一个主题至少有 {k} 条有效反思后才会显示。",
    "AI judgement":
        "AI 的判断",
    "AI note: {text}":
        "AI 的说明：{text}",
    "AI paraphrases (one per reflection)":
        "AI 转述（每条反思一句）",
    "AI reply (the whole message, or just the JSON)":
        "AI 回复（整条消息，或只粘贴 JSON）",
    "About":
        "关于",
    "Accept and include":
        "接受并计入汇总",
    "Accepted records in topics that are shown (at least {k} valid reflections). Records in topics below the minimum are not counted here.":
        "只统计可显示主题（有效反思至少 {k} 条）中已通过的记录；低于最低条数的主题中的记录不计入这里。",
    "Administration records: every stored reflection with its status, and every prompt and import. Small-group suppression applies to the Faculty view and the downloads, not to this list.":
        "管理记录：所有已保存的反思及其状态，以及每一份提示词和每一次导入。小样本抑制规则适用于教师视图和下载文件，不适用于这份清单。",
    "Append correction":
        "追加更正",
    "Assistant":
        "助手",
    "At":
        "时间",
    "Awaiting analysis":
        "等待分析",
    "Awaiting analysis again (last reply failed the checks)":
        "等待重新分析（上一次回复未通过检查）",
    "Back to edit":
        "返回修改",
    "Batch":
        "批次",
    "Batch {id} · {n} reflections · prompt `{prompt}` (always in English). Use the copy icon at the top right of the box, or download it.":
        "批次 {id} · {n} 条反思 · 提示词 `{prompt}`（始终为英文）。可用框右上角的复制图标复制，或下载。",
    "Chat assistant":
        "聊天助手",
    "Chat assistant used":
        "使用的聊天助手",
    "ChatGPT":
        "ChatGPT",
    "Check a reply first; saving becomes available when there is something valid to save.":
        "请先检查回复；有可以保存的有效内容时才能保存。",
    "Check reply":
        "检查回复",
    "Check the reply":
        "检查回复",
    "Choose the chat assistant and enter the model name before saving.":
        "保存前请选择聊天助手并填写模型名称。",
    "Choose the records to analyse":
        "选择要分析的记录",
    "Class or data set":
        "班级或数据集合",
    "Class overview":
        "班级概况",
    "Class summary":
        "班级总结",
    "Class summary draft":
        "班级总结草稿",
    "Class summary prompt":
        "班级总结提示词",
    "Class-summary draft saved for {id} ({n} topic(s)). Faculty can now see it in the class overview.":
        "已保存 {id} 的班级总结草稿（{n} 个主题）。教师现在可以在班级概况中查看。",
    "ClassPulse tried to hide names, phone numbers and e-mail addresses. Some may still be missed; check before submitting.":
        "已尝试遮挡姓名、电话和邮箱，仍可能存在遗漏；提交前请检查。",
    "Claude":
        "Claude",
    "Compare the AI judgement with the reflection and its evidence. Accepting keeps the AI labels exactly as they are; excluding keeps the record out of the summary. Both need a reason and are final.":
        "对照反思和证据检查 AI 的判断。接受会原样保留 AI 标签；排除则不把这条记录计入汇总。两种决定都必须写明原因，且一经做出不能更改。",
    "Copy the prompt":
        "复制提示词",
    "Correct the source of a saved import (appends a correction; nothing is overwritten)":
        "更正已保存导入的来源（追加一条更正，不覆盖任何内容）",
    "Corrected to":
        "更正为",
    "Corrected value":
        "更正后的值",
    "Correction {id} appended: {field} '{old}' -> '{new}'.":
        "已追加更正 {id}：{field} '{old}' -> '{new}'。",
    "Course and data setup":
        "课程与数据设置",
    "Course topic":
        "课程主题",
    "Create a new prompt instead (only if that chat failed)":
        "改为新建一份提示词（仅在那次对话失败时）",
    "Create a prompt in step 1 first.":
        "请先在第 1 步创建提示词。",
    "Create analysis prompt ({n} reflections)":
        "创建分析提示词（{n} 条反思）",
    "Create class summary prompt":
        "创建班级总结提示词",
    "Created {created} · reflections {ids} · context `{context}` · prompt hash `{hash}` (computed by this app)":
        "创建于 {created} · 反思 {ids} · 上下文 `{context}` · 提示词哈希 `{hash}`（由本应用计算）",
    "Created {created} · {n} reflections ({ids}) · prompt `{prompt}` · context `{context}` · prompt hash `{hash}` (computed by this app)":
        "创建于 {created} · {n} 条反思（{ids}） · 提示词 `{prompt}` · 上下文 `{context}` · 提示词哈希 `{hash}`（由本应用计算）",
    "Current values: assistant **{assistant}**, model name **{model}** ({n} correction(s) so far).":
        "当前值：助手 **{assistant}**，模型名称 **{model}**（目前共 {n} 条更正）。",
    "Dataset v1: 120 fictional reflections drafted by an AI assistant for testing, split once (frozen) into a development set and a final evaluation set of 60 each. Development: used to check and adjust the prompt. Final evaluation: analysed only with a frozen prompt and never used to adjust it. Both are kept apart from the demo class.":
        "数据集 v1：120 条由 AI 助手起草、用于测试的虚构反思，已一次性划分（已冻结）为开发集和最终评估集，各 60 条。开发集用于检查和调整提示词；最终评估集只在提示词冻结后分析，绝不用来调整提示词。两者都与演示班级分开。",
    "Decision":
        "决定",
    "Definition":
        "定义",
    "Demo class: {n} fictional pilot reflections about T1, plus reflections submitted in the Student view.":
        "演示班级：{n} 条关于 T1 的虚构试跑反思，以及在学生视图中提交的反思。",
    "Download class summary prompt (.txt)":
        "下载班级总结提示词（.txt）",
    "Download prompt (.txt)":
        "下载提示词（.txt）",
    "Download summary (JSON, same suppression applied)":
        "下载汇总（JSON，应用同样的抑制规则）",
    "Draft - pending team confirmation":
        "草稿 —— 待组员确认",
    "Earlier review decisions":
        "之前的复核决定",
    "Evidence given by the AI":
        "AI 给出的证据",
    "Evidence: masked quotes behind each signal":
        "证据：每个信号对应的脱敏引用",
    "Exclude from summary":
        "不计入汇总",
    "Excluded after review":
        "复核后已排除",
    "Exported prompts":
        "已导出的提示词",
    "Faculty":
        "教师",
    "Faculty decision ({at}): **{decision}** — {note}":
        "教师决定（{at}）：**{decision}** —— {note}",
    "Field":
        "字段",
    "Final evaluation set: export it only with the frozen prompt (`{version}`), and do not change the prompt or rules because of these results.":
        "最终评估集：只能用已冻结的提示词（`{version}`）导出，并且不能因为这些结果修改提示词或规则。",
    "For example: I understood ..., but I am not sure how to ...":
        "例如：I understood ..., but I am not sure how to ...",
    "For the person who runs the analysis: create a prompt, get the reply from ChatGPT or Claude, check it and save it. This area is not protected by a login; anyone using this computer can open it.":
        "供负责分析的人使用：创建提示词，从 ChatGPT 或 Claude 获取回复，检查并保存。这个区域没有登录保护，任何使用这台电脑的人都能打开。",
    "For theme: {theme} · Based on: {ids}":
        "对应主题：{theme} · 依据：{ids}",
    "Format and evidence checks passed":
        "格式与证据检查通过",
    "Found word-for-word in the reflection":
        "能否在反思中逐字找到",
    "Full records and sources":
        "完整记录与来源",
    "Get the reply from ChatGPT or Claude":
        "从 ChatGPT 或 Claude 获取回复",
    "Held because":
        "待复核原因",
    "I have copied the prompt":
        "我已复制提示词",
    "I have the reply":
        "我已拿到回复",
    "ID":
        "编号",
    "Import":
        "导入记录",
    "Imported at":
        "导入时间",
    "Imported from the chat assistant; not changed.":
        "从聊天助手导入，未作修改。",
    "Imported {at} from {assistant} (model as entered: {model}); prompt `{prompt}`. Manually imported, not a live API call. The themes are shown in each topic above; every number comes from the software, not from the AI.":
        "导入时间 {at}，来源 {assistant}（填写的模型：{model}）；提示词 `{prompt}`。手动导入，不是实时 API 调用。主题内容显示在上方各主题中；所有数字都来自软件，而不是 AI。",
    "In an exported prompt":
        "已在导出的提示词中",
    "Included in summary":
        "已纳入汇总",
    "Item 1 of {n} · {rid} · {set}":
        "第 1 条，共 {n} 条 · {rid} · {set}",
    "Label":
        "标签",
    "Learning objectives (team draft):":
        "学习目标（小组草稿）：",
    "Main learning issues":
        "主要学习问题",
    "Manage analysis":
        "分析管理",
    "Mask and add the {n} reflections of the {set}":
        "脱敏并添加{set}的 {n} 条反思",
    "Mask and add the {n} remaining pilot reflections":
        "脱敏并添加剩余的 {n} 条试跑反思",
    "Masked text":
        "脱敏文本",
    "Masked, as the AI saw it.":
        "脱敏后的文本，即 AI 看到的内容。",
    "Masking {n} reflections on this computer...":
        "正在这台电脑上对 {n} 条反思脱敏……",
    "Metadata corrections":
        "元数据更正",
    "Missing from reply":
        "回复中缺少",
    "Missing from the reply (stay unanalysed): {ids}":
        "回复中缺少（保持未分析状态）：{ids}",
    "Model (entered by user, not verified)":
        "模型（用户填写，未核实）",
    "Model name":
        "模型名称",
    "Model name shown in the chat (as entered by you)":
        "聊天界面显示的模型名称（由你填写）",
    "More":
        "更多",
    "Name":
        "名称",
    "Needs review":
        "待复核",
    "Needs your attention":
        "需要你处理的事项",
    "New items appear here after an AI reply is imported in Manage analysis.":
        "在分析管理中导入 AI 回复后，新的待复核记录会出现在这里。",
    "No class-summary draft has been imported for this set yet. The administrator can create one in Manage analysis → Class summary prompt.":
        "这个集合还没有导入班级总结草稿。管理员可以在 分析管理 → 班级总结提示词 中创建。",
    "No imports yet.":
        "还没有导入记录。",
    "No items are waiting for review.":
        "没有等待复核的记录。",
    "No reflections yet":
        "还没有反思",
    "No reflections yet.":
        "还没有反思。",
    "None under the current rule.":
        "按当前规则没有。",
    "Not enough analysed reflections":
        "已分析的反思还不够",
    "Not shown (fewer than {k} valid reflections, including none): {topics}":
        "未显示（有效反思少于 {k} 条，包括没有）：{topics}",
    "Note (required)":
        "备注（必填）",
    "Nothing can be saved. Your pasted text is kept: fix the problem (for example paste the complete reply) and check again.":
        "没有可以保存的内容。你粘贴的文本已保留：请解决问题（例如粘贴完整的回复）后再检查一次。",
    "Nothing in this reply can be imported.":
        "这份回复中没有可以导入的内容。",
    "Nothing in this set has been analysed yet.":
        "这个集合中还没有任何记录被分析。",
    "Nothing is waiting for analysis. New reflections come from the Student view; demo and test sets can be added under Course and data setup below.":
        "没有等待分析的记录。新反思来自学生视图；演示和测试集合可以在下方的 课程与数据设置 中添加。",
    "Nothing needs your decision right now.":
        "目前没有需要你做决定的事项。",
    "Objectives: {objectives}":
        "学习目标：{objectives}",
    "Only the chat assistant or the model name can be corrected. The original import record, the analysis results and the review decisions stay unchanged.":
        "只能更正聊天助手或模型名称。原导入记录、分析结果和复核决定都保持不变。",
    "Only the text you confirm in this preview is saved; your original input is not stored separately. Automatic masking may miss things.":
        "仅保存你在预览中确认的文本，不另存原始输入。自动遮挡可能存在遗漏。",
    "Open a **new chat**, paste the whole prompt, and copy the whole reply (the JSON block). Before pasting, check the chat assistant's privacy settings (for example, whether conversations may be used for training). Only masked text is in the prompt.":
        "打开一个**新对话**，粘贴整段提示词，再复制整段回复（JSON 代码块）。粘贴前请检查聊天助手的隐私设置（例如对话是否可能被用于训练）。提示词里只有脱敏后的文本。",
    "Open class overview":
        "打开班级概况",
    "Original / previous value":
        "原值/上一个值",
    "Original AI output for {id} (unchanged)":
        "{id} 的原始 AI 输出（未修改）",
    "Other":
        "其他",
    "Paraphrase: {text}":
        "转述：{text}",
    "Parts rejected":
        "被拒绝的部分",
    "Paste the reply and say where it came from":
        "粘贴回复，并注明来源",
    "Pilot reflections already added":
        "试跑反思已添加",
    "Please write a reflection first.":
        "请先填写反思。",
    "Please write the reviewer's reason first.":
        "请先填写复核原因。",
    "Preview submission":
        "预览提交内容",
    "Quote":
        "引用",
    "Reason":
        "原因",
    "Reason for the correction (required)":
        "更正原因（必填）",
    "Reasons":
        "原因",
    "Record decision":
        "记录决定",
    "Recorded at":
        "记录时间",
    "Recorded via":
        "记录方式",
    "Reference translation (not the original): {text}":
        "中文参考译文（非原文）：{text}",
    "Reflection":
        "反思",
    "Reflection set (a batch never mixes sets)":
        "反思集合（一个批次不混用集合）",
    "Reflection set to summarise":
        "要总结的反思集合",
    "Reflections with this signal":
        "带有此信号的反思数",
    "Rejected":
        "被拒绝",
    "Rejected (not saved)":
        "被拒绝（不保存）",
    "Result":
        "结果",
    "Review pending items":
        "复核待处理记录",
    "Review pending items ({n})":
        "复核待处理记录（{n}）",
    "Reviewer's reason":
        "复核原因",
    "Reviewer's reason (required; saved with the decision)":
        "复核原因（必填，会和决定一起保存）",
    "Run records":
        "运行记录",
    "Save":
        "保存",
    "Save class-summary draft ({n} topic(s))":
        "保存班级总结草稿（{n} 个主题）",
    "Save {n} result(s)":
        "保存 {n} 条结果",
    "Saved batch {id}: {n} result(s) passed the format and evidence checks, {held} need human review. The full raw reply and its source were kept.":
        "已保存批次 {id}：{n} 条结果格式与证据检查通过，{held} 条待人工复核。完整的原始回复和来源均已保留。",
    "Saved demo results: these are previously imported analyses of fictional reflections, not a live analysis. Source: {source}.":
        "已保存的演示结果：这些是之前导入的、针对虚构反思的分析，不是实时分析。来源：{source}。",
    "Set":
        "集合",
    "Shown in summary":
        "可展示的汇总记录",
    "Signal":
        "信号",
    "Signals: {signals} · Based on: {ids}":
        "信号：{signals} · 依据：{ids}",
    "Source":
        "来源",
    "Status":
        "状态",
    "Student":
        "学生",
    "Student reflections → masked on this computer → analysed by an administrator with ChatGPT or Claude → reviewed and summarised for faculty. Analysis is not automatic.":
        "学生反思 → 在这台电脑上脱敏 → 管理员用 ChatGPT 或 Claude 分析 → 复核并汇总给教师。分析不是自动完成的。",
    "Students submit them in the Student view; demo and test sets can be added in Manage analysis → Course and data setup.":
        "学生在学生视图中提交；演示和测试集合可以在 分析管理 → 课程与数据设置 中添加。",
    "Submit a reflection":
        "提交反思",
    "Submit this text":
        "提交这段文本",
    "Submitted":
        "已提交",
    "Technical details":
        "技术细节",
    "Text that will be saved":
        "将保存的文本",
    "The latest class-summary draft ({id}) was made from earlier class data. It is not shown, because the numbers and reflections have changed since. Create a new class summary prompt.":
        "最新的班级总结草稿（{id}）基于较早的班级数据生成。由于之后数字和反思已有变化，这份草稿不再显示。请新建一份班级总结提示词。",
    "The limit comes from the local masking model; please write a shorter reflection.":
        "这个长度限制来自本地脱敏模型，请写短一些。",
    "The local masking model failed to load, so new reflections cannot be masked or added. Details: {details}":
        "本地脱敏模型加载失败，因此无法对新反思脱敏或添加新反思。详情：{details}",
    "The masking model also tagged these as possibly personal but they are **not** masked (out of scope): {items}. Edit the text if needed.":
        "脱敏模型还把以下内容标为可能的个人信息，但它们**没有**被遮挡（不在处理范围内）：{items}。如有需要请修改文本。",
    "The next prompt will contain {n} of the {total} waiting reflection(s) (at most {max} per prompt).":
        "下一份提示词将包含 {total} 条等待分析的反思中的 {n} 条（每份最多 {max} 条）。",
    "The prompt is frozen for final evaluation: I will not change the prompt or the rules after seeing these results.":
        "提示词已为最终评估冻结：看到这些结果后，我不会再修改提示词或规则。",
    "The reply changed after the check. Click **Check reply** again.":
        "检查之后回复内容有改动，请再次点击**检查回复**。",
    "The software computes all numbers and includes only topics that pass small-group suppression. The AI writes themes, teaching suggestions and points for faculty judgement, each citing reflection IDs, and may not add or restate numbers. Paste its reply in step 4.":
        "所有数字由软件计算，并且只包含通过小样本抑制规则的主题。AI 只写主要主题、教学建议和需要教师判断的地方，每项都要注明依据的反思编号，不得新增或复述任何数字。请在第 4 步粘贴它的回复。",
    "This exact reflection has already been submitted ({rid}), so it will not be added again.":
        "完全相同的反思已经提交过（{rid}），不会重复添加。",
    "This is a fictional example. You can edit it or submit it as it is.":
        "这是一条虚构示例。你可以修改，也可以原样提交。",
    "Topic":
        "主题",
    "Topic: {ai} (student selected {selected})":
        "主题：{ai}（学生所选：{selected}）",
    "Topics":
        "主题",
    "Topics accepted":
        "已接受的主题",
    "Topics included: {included} · suppressed (fewer than {k} valid reflections): {suppressed}":
        "包含的主题：{included} · 被抑制（有效反思少于 {k} 条）：{suppressed}",
    "Topics missing from reply":
        "回复中缺少的主题",
    "Topics with fewer than {k} valid reflections are suppressed everywhere: counts, paraphrases, quotes and the download (the download is in English). Valid = passed all checks, or accepted by a human reviewer. Teaching decisions stay with faculty.":
        "有效反思少于 {k} 条的主题在所有地方都被抑制：计数、转述、引用和下载文件（下载文件为英文）。有效 = 通过全部检查，或经人工复核接受。教学决定由教师做出。",
    "Total withheld (—) when it would reveal the size of a topic below the minimum of {k}.":
        "如果总数会暴露某个低于最低 {k} 条的主题有几条记录，就不显示（—）。",
    "Try a fictional example":
        "试用虚构示例",
    "Use 'Not recorded' if the real model name is unknown.":
        "如果不知道真实的模型名称，请填 'Not recorded'。",
    "View":
        "视图",
    "View saved demo results":
        "查看已保存的演示结果",
    "Waiting for analysis":
        "等待分析",
    "What the class is struggling with, what needs your decision, and what can inform the next class.":
        "班级在哪些地方有困难、哪些事项需要你决定，以及哪些结果可以帮助安排下一次课。",
    "Where":
        "位置",
    "Why: {why} · Based on: {ids}":
        "原因：{why} · 依据：{ids}",
    "Will save: {n} topic(s) of the class-summary draft · source: {source}. Rejected parts are not saved; the full raw reply is kept.":
        "将保存：班级总结草稿中的 {n} 个主题 · 来源：{source}。被拒绝的部分不保存；完整的原始回复会保留。",
    "Will save: {official} result(s) that passed the format and evidence checks and {held} for human review · not saved: {rejected} rejected, {missing} missing · source: {source}. The full raw reply is kept.":
        "将保存：{official} 条格式与证据检查通过的结果，{held} 条待人工复核 · 不保存：{rejected} 条被拒绝，{missing} 条缺失 · 来源：{source}。完整的原始回复会保留。",
    "Write a few sentences about this week's topic: what you understood, what confused you, where it was hard to apply. Your text is masked on this computer before it is stored, and analysed later.":
        "就本周主题写几句话：你理解了什么，什么让你困惑，哪里难以应用。文本会先在这台电脑上脱敏再保存，之后再进行分析。",
    "Write another reflection":
        "再写一条反思",
    "Your decision on this draft":
        "你对这份草稿的决定",
    "Your original text":
        "你的原文",
    "Your reflection (English)":
        "你的反思（请用英文填写）",
    "Your submissions in this browser session":
        "你在本次浏览器会话中的提交",
    "accepted":
        "已接受",
    "batch {id} · {n} reflections":
        "批次 {id} · {n} 条反思",
    "checked":
        "已检查",
    "copied":
        "已复制",
    "current step":
        "当前步骤",
    "do not use":
        "不使用",
    "excluded":
        "已排除",
    "fix the reply here":
        "请在这里修正回复",
    "no":
        "否",
    "none":
        "无",
    "not needed for the pasted reply":
        "已粘贴的回复不需要这一步",
    "reply received":
        "已拿到回复",
    "use as a starting point":
        "作为参考使用",
    "yes":
        "是",
    "{assistant} (model: {model}, imported {date})":
        "{assistant}（模型：{model}，导入于 {date}）",
    "{assistant}, model as entered: {model}":
        "{assistant}，填写的模型：{model}",
    "{id} (batch {batch})":
        "{id}（批次 {batch}）",
    "{n} AI result(s) need your review before they can count in the summary.":
        "有 {n} 条 AI 结果需要你复核后才能计入汇总。",
    "{n} part(s) of the AI reply were rejected at import and are not shown; the full raw reply is kept in the import record.":
        "AI 回复中有 {n} 个部分在导入时被拒绝，不予显示；完整的原始回复保存在导入记录中。",
    "{n} reflection(s) are waiting for analysis. They are not part of the summary yet (administrator: Manage analysis).":
        "有 {n} 条反思在等待分析，尚未计入汇总（由管理员在 分析管理 中处理）。",
    "{n} reflection(s) must be analysed again because the last AI reply for them failed the checks (administrator: Manage analysis).":
        "有 {n} 条反思需要重新分析，因为上一次针对它们的 AI 回复未通过检查（由管理员在 分析管理 中处理）。",
    "{n} valid reflections ({accepted} accepted after human review). Counts are AI-assigned labels, not verified correct labels.":
        "{n} 条有效反思（其中 {accepted} 条经人工复核后接受）。数量是 AI 标注的数量，不是经过核实的正确数量。",
    "{rid} accepted: it now counts in the summary.":
        "{rid} 已接受：现在已计入汇总。",
    "{rid} excluded: it stays out of the summary.":
        "{rid} 已排除：不会计入汇总。",
    "{set} already added":
        "{set}已添加",
    "{set}: {n} waiting":
        "{set}：{n} 条等待分析",
    "{status} (title, description and objectives)":
        "{status}（标题、描述和学习目标）",
    "← Back to class overview":
        "← 返回班级概况",
}

# Local-generation interface messages (stored diagnostics remain English).
ZH.update({
    "Unknown local run.": "未知的本地运行编号。",
    "Choose a supported local model and task.": "请选择受支持的本地模型和任务。",
    "Create a prompt before running local analysis.": "请先创建提示词，再运行本地分析。",
    "The course context changed. Create a new prompt.": "课程上下文已变更，请创建新提示词。",
    "The reflections changed. Create a new prompt.": "反思内容已变更，请创建新提示词。",
    "This batch has already been imported.": "这个批次已经导入。",
    "The class data changed. Create a new summary prompt.": "班级数据已变更，请创建新的总结提示词。",
    "This summary has already been imported.": "这份总结已经导入。",
    "The saved prompt changed. Create a new prompt.": "保存的提示词已变更，请创建新提示词。",
    "A local generation is already running in this helper. Wait for it to finish.": "本地助手已有正在生成的任务，请等待完成。",
    "Local model reply is missing or exceeds the import limit.": "本地模型回复缺失或超过导入长度限制。",
    "Local generation did not finish normally (possibly token limit). Nothing can be saved.": "本地生成未正常结束，可能达到输出上限，不能保存。",
    "Ollama returned a different model tag. Nothing can be saved.": "Ollama 返回了不同的模型标签，不能保存。",
    "Local model did not return a single bare JSON object. Raw reply was retained.": "本地模型没有返回单个纯 JSON 对象，原始回复已保留。",
    "The helper stopped during generation. Start a new run explicitly.": "本地助手在生成时停止，请明确启动新的任务。",
    "This local run did not pass structural checks. Nothing was saved.": "这次本地运行没有通过结构检查，未保存任何分析结果。",
    "Batch size must be an integer from 1 to 25.": "每批条数必须为1到25之间的整数。",
    "Ollama redirected the request; only the fixed local endpoint is allowed.": "Ollama 重定向了请求；只允许固定的本机端点。",
    "Ollama response exceeds the local response limit.": "Ollama 回复超过本地长度限制。",
    "Ollama returned an invalid response object.": "Ollama 返回了无效的回复对象。",
    "Cannot reach local Ollama or the request timed out. Open Ollama and retry; no cloud fallback is used.": "无法连接本机 Ollama 或请求超时。请打开 Ollama 后重试；不会转为云端调用。",
    "Ollama did not return valid JSON.": "Ollama 没有返回有效 JSON。",
    "Choose one of the supported installed local models.": "请选择已安装且受支持的本地模型。",
    "The selected model is not installed in local Ollama. No model is downloaded automatically.": "所选模型未安装在本机 Ollama 中，不会自动下载。",
    "Prompt exceeds the conservative local context budget. Create a smaller analysis batch; large class summaries must use manual export. Nothing was truncated or sent for generation.": "提示词超过本地保守上下文预算。请减少每批反思条数；大型班级总结请使用人工导出。内容没有被截断，也没有发送进行生成。"
})

# Local summary-evidence review diagnostics.
ZH.update({
    "Complete a current evidence review before adopting this draft.": "采用草稿前，请完成当前版本的证据复核。",
    "Unknown summary draft.": "未知的总结草稿。",
    "Unknown evidence review.": "未知的证据复核记录。",
    "The course context changed. Create a new summary prompt.": "课程上下文已变更，请创建新的总结提示词。",
    "Masked source text changed after the summary export. Export a new summary prompt.": "总结导出后的脱敏原文已变更，请重新导出总结提示词。",
    "Masked source text changed after the summary export. Create a new prompt.": "总结导出后的脱敏原文已变更，请创建新提示词。",
    "No accepted summary items are available for evidence review.": "没有可供证据复核的有效总结条目。",
    "Evidence review did not finish normally or returned a different model.": "证据复核未正常结束或返回了不同模型。",
    "Evidence review did not return a single JSON object.": "证据复核未返回单个JSON对象。",
    "Evidence review is out of date because the source data changed.": "来源数据已变化，证据复核已过期。"
})
