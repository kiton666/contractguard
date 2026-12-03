"""抽取式回答：选句、引用与拒答。

流程：
1. 用 Cross-Encoder 分数（若提供）选证据条款；对比题按合同分组用主题词法分数选；
2. 多跳题先做规则分解，每个方面单独选证据条款；多要点场景（对比 / 多跳 / 问整节约定）
   引用整条证据条款（最多 3 句），避免只抽一句漏掉赔偿上限等第二个要点；
   其他题在证据条款里用 IDF 加权覆盖率挑句子，并保证引用句覆盖问题要求的取值类型；
3. 拒答由两道门控组成：
   - 证据相关性：CE 分数低于阈值；
   - 答案槽位：问题在问金额 / 比例 / 期限 / 频次 / 姓名 / 地点等具体值，
     但条款只谈了相关话题、没有约定该事项；问题点名了返工 / 交接 / 标准 / 行使 /
     购买等具体事项时，条款正文也必须真的提到该事项。

对比题每份合同各取一条证据并整条引用；多跳题每个方面一条证据条款（最多 3 条）；
槽位门控只用于单条款事实型问题。
多跳题在按方面选句前，先用方面标题把候选条款限定到标题覆盖最高的一组，
避免「验收」这类词把「合同解除」条款也选进来。
"""

from __future__ import annotations

import re
import unicodedata

from embeddings import HashEmbedder
from query_decomposition import decompose_query, drop_premise_only_aspects
from query_expansion import expand_query

SENTENCE_SPLIT_RE = re.compile(r"[。！？\n]+")
NON_WORD_RE = re.compile(r"[^0-9a-zA-Z\u4e00-\u9fff]+")

SCAFFOLD_WORDS = (
    "请问一下", "请问", "有没有", "是否", "约定了", "约定",
    "什么时候", "何时", "多久", "多长", "什么", "多少", "怎么样", "怎么", "怎样", "如何",
    "哪些", "哪个", "哪一方", "谁", "为什么", "几份", "几期",
    "对比", "比较", "差异", "区别", "分别", "以及", "并且", "如果", "那么",
    "上的", "中的", "下的", "里的", "方面", "情况", "具体", "相关",
    "主要", "一般", "通常", "可以", "需要", "应当", "应该",
    "开始", "结束", "起止", "截止", "日期", "时间",
    "的话", "从", "到", "是", "吗", "呢", "了", "的",
)

CONTRACT_PREFIXES = ("lease", "procurement", "service")
CONTRACT_ID_RE = re.compile(r"(?:lease|procurement|service)_\d{3}")

# 按提问意图判断槽位，命中第一个即停止。
# 例：「租金应在每月几日前支付」问的是时间，不应该同时要求金额。
SLOT_RULES = (
    ("ratio", ("比例", "涨幅", "涨多少", "涨价", "上浮", "折扣", "利率", "百分比", "百分之")),
    ("frequency", ("频次", "频率", "次数", "几次", "几期", "分期", "期数")),
    ("name", (
        "姓名", "名称", "联系人", "联系方式", "身份证号", "序列号", "单号", "编号",
        "代码", "账号", "号码",
    )),
    ("formula", ("公式", "调价机制", "调整机制", "计算方式")),
    ("location", ("地点", "地址", "哪里", "法院")),
    ("quantity", (
        "数量", "规模", "多少台", "多少份", "多少条", "多少名", "多少辆",
        "多少人", "多少位", "多少间", "多少座", "多少个", "几名", "几辆", "几人", "几台",
        "面积", "层数", "人数", "多重", "多高", "多少米", "层高",
    )),
    ("duration", (
        "期限", "工期", "多久", "多长时间", "多少天", "多少日", "几天", "几小时",
        "多少小时", "几日", "多少个工作日", "几年", "几个月", "什么时候", "何时",
    )),
    ("amount", (
        "金额", "价格", "总价", "费用", "租金", "押金", "赔偿", "违约金",
        "补偿", "投保", "免赔", "延保", "多少", "多少钱", "是多少",
    )),
)

SLOT_PATTERNS = {
    "amount": (
        r"\d[\d,.]*\s*(?:元|万元)|人民币\s*\d|不超过|上限|为限"
        r"|(?:小写|金额|价款|总价|合同价)[：:]\s*[¥￥]?\s*\d[\d,.]*"
        r"|[¥￥]\s*\d[\d,.]*"
        r"|(?:\d+(?:\.\d+)?|[一二三四五六七八九十百壹贰叁肆伍陆柒捌玖拾佰]+)\s*倍"
        r"|(?:\d+|[一二三四五六七八九十百壹贰叁肆伍陆柒捌玖拾佰]+)\s*个?月租金"
        # 分期付款表里的金额写成「154,845.00」「475,290.00」，没有「元」字。
        r"|\d{1,3}(?:,\d{3})+(?:\.\d+)?"
        # 「按合同总额的30%支付违约金」也是金额答复，只是以比例表述。
        r"|\d+(?:\.\d+)?\s*(?:%|％|‰)"
    ),
    "ratio": r"\d+(?:\.\d+)?\s*(?:%|％)|百分之|万分之",
    "duration": r"\d{4}-\d{2}-\d{2}|\d+\s*(?:日|天|个月|年|个工作日)|[一二三四五六七八九十百零〇两壹贰叁肆伍陆柒捌玖拾佰仟]+\s*(?:日|天|个月|年|个工作日)|永久|长期|无限期",
    "frequency": r"每(?:日|天|周|月|季|年)|每\s*\d+\s*(?:小时|天|月)|定期|每年至少|每月至少|期数|分期|分\s*[一二三四五六七八九十百零〇两\d]+\s*期|\d+\s*次",
    "name": r"\d{6,}|[A-Za-z]{2,}-?\d+|联系人\s*[:：]|姓名\s*[:：]|名称\s*[:：]",
    "location": r"地址|地点|市|区|县|路|街|号|法院|仲裁委员会",
    "quantity": r"\d+\s*(?:台|份|条|套|个|项|人|名|辆|位|间|座|GB|TB)"
                r"|数量[^0-9]{0,16}[：:]?\s*\d[\d,]*"
                r"|\d[\d,.]*\s*(?:平方米|平米|㎡|层|米|吨|kg|KG)"
                r"|\d{1,3}(?:,\d{3})+(?:\.\d+)?",
    "formula": r"=|公式|按.{0,10}(?:指数|系数|比例).{0,10}调整|计算",
}

PROPERTY_MARKERS = ("是否固定", "是否自动", "是否有上限", "是否继续", "是否有效", "是否受")
CONCRETE_COURT_RE = re.compile(r"[\u4e00-\u9fff]{2,8}(?:市|区|县|旗)人民法院")
NONE_HEADS = ("质量保证期", "质量缺陷", "响应时间", "履约保证金", "交货时间")
SHARE_HINTS = ("几份", "多少份", "份数")
SHARE_TEXT_RE = re.compile(
    r"一式\s*[一二三四五六七八九十百零〇两\d壹贰叁肆伍陆柒捌玖拾佰仟]+\s*份"
)
PARTY_HINTS = ("是谁", "分别", "哪一方")
# 签署块里的写法有「单位名称」「法定代表人」「法定（授权）代表人」「（盖章）」几种。
PARTY_BLOCK_MARKERS = ("单位名称", "法定代表人", "代表人", "公章", "盖章")
# 只有签署块会用「甲方（采购人）」「单位名称（公章或合同章）」这种署名格式。
# 电子合同也会写成「甲方：(盖电子公章)」，同样只出现在签署块里。
PARTY_BLOCK_TEXT_RE = re.compile(
    r"甲方\s*[（(]|单位名称\s*[（(]|纳税人识别号"
    r"|(?:甲方|乙方)\s*[：:]\s*[（(][^）)\n]{0,10}(?:公章|盖章)"
)
INSTALLMENT_HINTS = ("几期", "分期", "期数")
# 付款表头的写法有「期数」「分期」，也有政府采购模板的「期次」。
INSTALLMENT_TABLE_HINTS = ("期数", "分期", "期次")
# 「甲乙方各派谁做联系人」要按委派主体选条款，不能拿对方联系人的条款顶上。
CONTACT_ASSIGN_RE = re.compile(r"(甲方|乙方)\s*委派[^。]{0,12}联系人")
# 合同金额条款一定带大写金额，分期付款表和签署信息块不会。
CONTRACT_AMOUNT_HINTS = ("合同总金额", "合同金额", "合同价款", "合同总价")
# 「第12期」「每期」问的是分期付款表里的某一行，不是付款责任条款。
INSTALLMENT_INDEX_RE = re.compile(r"第\s*\d+\s*期|每期")
INSTALLMENT_TABLE_RE = re.compile(r"期次|计划支付日期|分期|期数")
# 分期付款表每一行以「期次 + 金额」开头，用来定位被问到的那一行。
INSTALLMENT_ORDINAL_RE = re.compile(r"第\s*(\d{1,2})\s*期")
INSTALLMENT_LAST_HINTS = ("最后一期", "最后一次", "末期")
ROW_START_RE = re.compile(r"(?:^|[\s，,。])(\d{1,2})\s+(?=[\d,]+\.\d{2})")
# 专用条款表一行就是「字段：取值」，字段名往往正是问题问的那个字段。
FIELD_LABEL_RE = re.compile(r"([\u4e00-\u9fff]{4,12})\s*[：:]\s*(\S+)")
FIELD_ROW_NULL_RE = re.compile(r"([\u4e00-\u9fff]{4,12})\s*[：:]\s*(?:不涉及|无|/)\s*(?:$|[。；;])")
# 一题问多个字段时，表单里任一行都对得上其中一个，字段行偏好会帮倒忙。
MULTI_FIELD_HINTS = ("分别", "以及", "、")
# 问题直接点名字段名（「定价方式」「施工工期」「项目编号」）时，条款正文也写了同一字段
# 并给出取值，就按字段级精确匹配处理，不让 CE 阈值决定是否拒答。
FIELD_HEAD_HINTS = (
    "合同定价方式", "定价方式", "施工工期", "工期", "采购项目编号", "项目编号",
)
# 货物类表单常把名称、型号、数量挤在一条里，按字段覆盖率选条款。
PRODUCT_FIELD_HEADS = ("名称", "型号", "规格", "数量", "品牌", "单价", "总价", "产地")
# 起止类问题要的是「起—止」两个日期，续签条款、验收条款里只有一个日期。
DATE_RANGE_RE = re.compile(
    r"\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日\s*起?\s*[-—~至]\s*\d{4}\s*年"
)
DATE_RANGE_HINTS = ("起止", "起始")
# 问整节约定（「违约责任是什么」「什么情况下可以解除」）时引用整条条款；
# 问具体取值（多久 / 多少 / 是否）时仍只抽对应的句子。
WHOLE_CLAUSE_EXCLUDES = (
    "多久", "多少", "几", "是否", "哪些", "哪里", "什么时候", "何时", "多长",
)
WHOLE_CLAUSE_HEADING_COVERAGE = 0.6
# 「附件：物业服务内容及标准」只是指个路，答案正文在别的条款里。
ATTACHMENT_POINTER_RE = re.compile(r"^\s*附件\s*[：:]")


def asks_parties(question: str) -> bool:
    """问题是否在问甲乙双方的具体身份，而不是双方的权利义务。"""
    if "是否" in question or "有无" in question:
        # 「是否约定了分包供应商的名称」问的是有没有这项约定，不是问某方叫什么。
        return False
    named = ("甲方" in question or "采购人" in question) or (
        "乙方" in question or "供应商" in question
    )
    asks_name = any(hint in question for hint in PARTY_HINTS) or "名称" in question
    return named and asks_name and "权利义务" not in question


# 联系人、开户行、账号、税号这类字段只出现在签署块里，通用条款不会写。
PARTY_ATTR_HINTS = (
    "联系人", "联系电话", "电话", "开户", "账号", "账户", "纳税人识别号",
    "信用代码", "单位名称", "邮编", "通信地址", "注册地址", "地址",
)


def asks_party_detail(question: str) -> bool:
    """问题是否在问某一方的签署信息（联系人 / 开户行 / 账号 / 税号等）。"""
    if "是否" in question or "有无" in question:
        return False
    named = any(party in question for party in ("甲方", "乙方", "采购人", "供应商"))
    return (
        named
        and any(hint in question for hint in PARTY_ATTR_HINTS)
        and "权利义务" not in question
    )


def is_party_block(text: str) -> bool:
    """是否是签署信息块（甲乙方名称、代表人、账号都集中在这一条）。

    正文的「合同份数」「合同生效」条款也会同时出现「甲方」「乙方」「公章」，
    所以还要求出现「甲方（…）」这类署名格式，避免把正文条款当成签署块。
    """
    return (
        "甲方" in text
        and "乙方" in text
        and bool(PARTY_BLOCK_TEXT_RE.search(text))
        and any(marker in text for marker in PARTY_BLOCK_MARKERS)
    )


def field_row_matches(question: str, text: str) -> bool:
    """条款是否是「字段：取值」行，且字段名正是问题里问的那个字段。

    一题问多个字段时（「品牌、规格型号和数量分别是什么」）不适用：表单里随便
    一行都对得上其中某个字段，会把含全部答案的条款挤掉。勾选框的「是 / 否」
    也不是取值。
    """
    if any(hint in question for hint in MULTI_FIELD_HINTS):
        return False
    for label, value in FIELD_LABEL_RE.findall(text or ""):
        if label in question and value.strip() not in ("是", "否"):
            return True
    return False


def field_row_null(question: str, evidence: str) -> bool:
    """「字段：不涉及 / 无」是该字段的明确约定，不是检索缺失。"""
    return any(
        label in question for label in FIELD_ROW_NULL_RE.findall(evidence or "")
    )
OTHER_TERMS_NONE_RE = re.compile(r"其他专用条款\s*[:：]?\s*无(?=\s|$|[，。；;])")


def explicit_none(question: str, evidence: str) -> bool:
    """合同用「无」明确表示未约定时，不按缺少取值类型拒答。

    只认紧跟在事项后的独立「无」，避免把「无质量问题」「无息退还」当成未约定。
    """
    for head in (head for head in NONE_HEADS if head in question):
        pattern = rf"{re.escape(head)}.{{0,16}}[:：]?\s*无(?=\s|$|[，。；;])"
        if re.search(pattern, evidence):
            return True
    return False


def is_special_terms_none(text: str) -> bool:
    """条款是否是整行填「无」的「其他专用条款」单元格。"""
    return bool(OTHER_TERMS_NONE_RE.search(text or ""))


def special_terms_none(question: str, evidence: str) -> bool:
    """专用条款表整行填「无」时，问题点名的字段视为未单独约定。

    真实合同常把整张「其他专用条款」表写成一个单元格「其他专用条款：无」，
    此时「交货时间」等字段虽没有取值，但这是合同的明确约定，不是检索缺失。
    只对 NONE_HEADS 里跟踪的字段生效，避免放宽无关问题的拒答。
    """
    if not any(head in question for head in NONE_HEADS):
        return False
    return is_special_terms_none(evidence)


def existence_object(question: str) -> str:
    """取出「合同是否约定了 X」里的 X。

    去掉「的要求 / 的规定」这类泛化后缀，并只保留最后一个「的」之后的核心名词，
    因为真正的约定事项通常落在短语尾部（服务人员的体检 → 体检）。
    """
    match = EXISTENCE_OBJECT_RE.search(question or "")
    if not match:
        return ""
    phrase = match.group("object").strip()
    changed = True
    while changed:
        changed = False
        for tail in GENERIC_OBJECT_TAILS:
            if phrase.endswith(tail) and len(phrase) > len(tail):
                phrase = phrase[: -len(tail)].rstrip("的 ")
                changed = True
    return phrase.rsplit("的", 1)[-1].strip()

# 值类型之外，问题还会点名条款里的具体事项（如「返工期限」「交接费」）。
# 条款只谈了相邻事项时，即使值类型对上也不能算回答。
ATTRIBUTE_HEADS = ("标准", "返工", "交接", "行使", "购买", "交付")

# 「合同是否约定了 X」是存在性提问：向量检索只要沾到相关话题就会命中，
# 但只有条款真的谈到 X 才能回答「是」。这里要求证据覆盖 X 的字符二元组。
EXISTENCE_OBJECT_RE = re.compile(
    r"(?:是否|有没有|有无)(?:明确)?(?:约定|规定|载明|写明)了?(?P<object>[^？?。，,；;！!]+)"
)
GENERIC_OBJECT_TAILS = (
    "的相关条款", "的相关内容", "的具体内容", "的具体金额", "的具体数量",
    "的具体价格", "的具体标准", "的安排", "的要求", "的规定",
    "相关约定", "相关条款", "要求", "规定", "条款", "内容", "事项",
    "安排", "措施", "情况", "细节",
)
OBJECT_MIN_COVERAGE = 0.5


def split_sentences(text: str) -> list[str]:
    return [part.strip() for part in SENTENCE_SPLIT_RE.split(text or "") if part.strip()]


def detect_question_type(question: str) -> str:
    # 改写对比题可能不写“对比”，但同时点名两个合同编号。
    if "对比" in question or len(set(CONTRACT_ID_RE.findall(question))) == 2:
        return "comparison"
    if question.startswith("如果") or question.count("？") + question.count("?") >= 2:
        return "multi_hop"
    return "factoid"


def detect_slots(question: str) -> list[str]:
    """返回主槽位；只取优先级最高的一个，避免一次问题同时要求多个值。"""
    # 「什么时候生效」通常由盖章/签字等事件触发，不强制要求日期。
    if "生效" in question:
        return []
    for slot, triggers in SLOT_RULES:
        # 「包含哪些费用」是在要清单，不是在问金额。
        if slot == "amount" and "哪些" in question and "多少" not in question:
            continue
        if any(trigger in question for trigger in triggers):
            return [slot]
    return []


def slot_present(slot: str, text: str) -> bool:
    return bool(re.search(SLOT_PATTERNS[slot], text))


class ExtractiveAnswerer:
    def __init__(
        self,
        min_evidence: float = 0.25,
        lexical_min_evidence: float = 0.2,
        multi_hop_floor: float = 0.2,
        max_clauses: int = 3,
        weight_fn=None,
        sentence_scorer=None,
    ):
        self.min_evidence = min_evidence
        self.lexical_min_evidence = lexical_min_evidence
        self.multi_hop_floor = multi_hop_floor
        self.max_clauses = max_clauses
        self.weight_fn = weight_fn or (lambda token: 1.0)
        # 可选的语义句子打分：callable(query, sentences) -> list[float]，与词法覆盖按 4:6 融合。
        self.sentence_scorer = sentence_scorer
        self.embedder = HashEmbedder()

    def _terms(self, text: str) -> set[str]:
        text = NON_WORD_RE.sub(" ", unicodedata.normalize("NFKC", text or "").lower())
        return {token for token in self.embedder.tokenize(text) if len(token) > 1}

    def _query_terms(self, question: dict) -> set[str]:
        text = question["question"]
        for word in SCAFFOLD_WORDS:
            text = text.replace(word, " ")
        contract_ids = question.get("contract_ids") or []
        is_comparison = len(contract_ids) == 2
        if is_comparison:
            for contract_id in contract_ids:
                text = text.replace(contract_id, " ")
        terms = self._terms(text)
        if is_comparison:
            terms = {
                token for token in terms
                if token not in CONTRACT_PREFIXES and not token.isdigit()
            }
        return terms

    def _coverage(self, query_terms: set[str], text: str) -> float:
        if not query_terms:
            return 0.0
        text_terms = self._terms(text)
        total = sum(self.weight_fn(token) for token in query_terms)
        if total <= 0:
            return 0.0
        hit = sum(
            self.weight_fn(token)
            for token in query_terms
            if token in text_terms
        )
        return hit / total

    def score_clauses(self, question: dict, retrieved: list[dict]) -> list[dict]:
        query_terms = self._query_terms(question)
        scored = []
        for rank, clause in enumerate(retrieved, 1):
            heading = clause.get("heading", "")
            clause_score = self._coverage(query_terms, f"{heading} {clause['text']}")
            best_sentence = None
            best_sentence_score = -1.0
            for sentence in split_sentences(clause["text"]):
                score = self._coverage(query_terms, sentence)
                if score > best_sentence_score:
                    best_sentence = sentence
                    best_sentence_score = score
            if best_sentence is None:
                continue
            scored.append({
                "clause_id": clause["clause_id"],
                "contract_id": clause["contract_id"],
                "heading": heading,
                "text": clause["text"],
                "sentence": best_sentence,
                "sentence_score": round(best_sentence_score, 4),
                "score": round(clause_score, 4),
                "rank": rank,
            })
        return scored

    def _installment_row(self, sentences: list[str], ordinal: int) -> str | None:
        """分期付款表按行取句：ordinal 为 -1 时取期次最大的那一行。"""
        rows = [
            (int(numbers[0]), sentence)
            for sentence in sentences
            if (numbers := ROW_START_RE.findall(sentence))
        ]
        if not rows:
            return None
        if ordinal < 0:
            return max(rows)[1]
        return next((sentence for number, sentence in rows if number == ordinal), None)

    def _pick_sentences(
        self,
        item: dict,
        query_terms: set[str],
        slots: list[str],
        ordinal: int | None = None,
        prefer_date_range: bool = False,
    ) -> list[str]:
        sentences = split_sentences(item["text"])
        if not sentences:
            return [item["sentence"]]
        ranked = sorted(
            (
                (
                    self._coverage(query_terms, sentence)
                    + 0.15 * sum(1 for slot in slots if slot_present(slot, sentence)),
                    sentence,
                )
                for sentence in sentences
            ),
            key=lambda pair: (-pair[0], -len(pair[1])),
        )
        chosen = [ranked[0][1]]
        if prefer_date_range:
            # 「自 X 起至 Y 止」和续签条款可能在同一小节里，起止题先取含完整区间的句子。
            range_sentence = next(
                (sentence for sentence in sentences if DATE_RANGE_RE.search(sentence)),
                None,
            )
            if range_sentence:
                chosen = [range_sentence]
        if ordinal is not None:
            row = self._installment_row(sentences, ordinal)
            if row is not None:
                chosen = [row]
        for slot in slots:
            if any(slot_present(slot, sentence) for sentence in chosen):
                continue
            for _, sentence in ranked:
                if sentence not in chosen and slot_present(slot, sentence):
                    chosen.append(sentence)
                    break
        return chosen[:2]

    def _clause_sentences(self, item: dict, limit: int = 3) -> list[str]:
        """多要点题引用整条证据条款。

        只抽一句会漏掉同一条款里的赔偿上限、验收期限、第三方主张责任等要点
        （Q031 / Q043 / Q061 / Q073 都属于这种漏要点）。条款通常 1–3 句，
        超过 3 句时截断，避免把长条款整段搬进回答。
        """
        sentences = split_sentences(item["text"])
        return sentences[:limit] if sentences else [item["sentence"]]

    def _asks_whole_clause(
        self, question: str, item: dict, slots: list[str]
    ) -> bool:
        """问题是否在问整节约定，而不是某个具体取值。

        例如「逾期交货的违约责任是什么」需要同时答违约金和赔偿上限，
        而「违约金比例是多少」只要那一句。问题点名了具体取值类型或
        时效 / 数量词时，仍按句子精确抽取。
        """
        if slots or any(marker in question for marker in WHOLE_CLAUSE_EXCLUDES):
            return False
        heading_terms = self._terms(item.get("heading", ""))
        if not heading_terms:
            return False
        # 用等权覆盖率做结构判断：IDF 权重会随语料变化，不能决定题型路由。
        question_terms = self._terms(question)
        hit = sum(1 for term in heading_terms if term in question_terms)
        return hit / len(heading_terms) >= WHOLE_CLAUSE_HEADING_COVERAGE

    def _score_sentences(
        self, query: str, terms: set[str], sentences: list[str]
    ) -> list[float]:
        lexical = [self._coverage(terms, sentence) for sentence in sentences]
        if self.sentence_scorer is None:
            return lexical
        semantic = self.sentence_scorer(query, sentences)
        return [
            0.4 * lex + 0.6 * sem
            for lex, sem in zip(lexical, semantic)
        ]

    def _pick_aspect_evidence(
        self, scored: list[dict], aspects: list[dict]
    ) -> list[tuple[dict, str, float]]:
        """多跳题按方面分别选证据句。

        整题词法覆盖会被问法更接近的方面主导，另一个方面的关键句就选不进来。
        这里对每个方面用「条款标题 + 同义词」作为查询，单独选该方面得分最高的句子。
        像「验收」这样的词会同时出现在「验收」和「合同解除」条款正文里，
        所以先按条款标题把候选限定到覆盖最高的一组，标题都不匹配时再放开。
        """
        picked: list[tuple[dict, str, float]] = []
        used: set[tuple[str, str]] = set()
        # 按方面在问题里出现的顺序组织证据，回答顺序与提问顺序一致。
        for aspect in sorted(aspects, key=lambda item: item.get("position", 1 << 30)):
            query = aspect["heading"]
            terms = self._terms(expand_query(query))
            candidates = scored
            heading_terms = self._terms(query)
            if heading_terms:
                # 只保留标题覆盖最高的条款：像「服务标准与 SLA」会同时命中
                # 「服务范围」「服务期限」，取 max 才能排除共享的泛词「服务」。
                heading_scores = {
                    item["clause_id"]: self._coverage(heading_terms, item["heading"])
                    for item in scored
                }
                best_heading = max(heading_scores.values(), default=0.0)
                if best_heading > 0:
                    candidates = [
                        item for item in scored
                        if heading_scores[item["clause_id"]] == best_heading
                    ]
            best = None
            best_score = 0.0
            for item in candidates:
                sentences = split_sentences(item["text"]) or [item["sentence"]]
                for sentence, score in zip(
                    sentences, self._score_sentences(query, terms, sentences)
                ):
                    key = (item["clause_id"], sentence)
                    if key in used or score <= best_score:
                        continue
                    best = (item, sentence, round(score, 4))
                    best_score = score
            if best is None and candidates is not scored:
                # 标题完全对上但正文没有字面重合（如「违约责任」条款正文写「应赔偿」），
                # 仍应取该条款，否则整个方面会被静默丢掉。
                item = candidates[0]
                sentence = (split_sentences(item["text"]) or [item["sentence"]])[0]
                if (item["clause_id"], sentence) not in used:
                    best = (item, sentence, 0.0)
            if best is not None:
                picked.append(best)
                used.add((best[0]["clause_id"], best[1]))
        return picked

    def _align_comparison_headings(
        self, contract_ids: list[str], scored: list[dict], grouped: dict[str, dict], rank
    ) -> dict[str, dict]:
        """对比题两侧按同一标题对齐，避免改写题把两侧选到不同事项。"""
        left = grouped.get(contract_ids[0])
        right = grouped.get(contract_ids[1])
        if not left or not right or left["heading"] == right["heading"]:
            return grouped
        if rank(left) >= rank(right):
            strong, weak_id = left, contract_ids[1]
        else:
            strong, weak_id = right, contract_ids[0]
        target = strong["heading"]
        candidates = [
            item for item in scored
            if item["contract_id"] == weak_id and item["heading"] == target
        ]
        if not candidates:
            return grouped
        aligned = dict(grouped)
        aligned[weak_id] = max(candidates, key=rank)
        return aligned

    def _object_present(self, phrase: str, text: str) -> bool:
        """条款是否真的谈到了短语里的核心事项。

        用字符二元组覆盖率而不是整串匹配，容忍「项目负责人 / 负责人」这类词序差异；
        但「苗木」覆盖不了「苗木成活率」，只沾边的条款仍会判为没谈到。
        """
        terms = self._terms(phrase)
        if not terms:
            return True
        text_terms = self._terms(text)
        # 末尾双字通常是核心名词（押金 / 体检 / 成活率），必须真的出现；
        # 只覆盖「房屋」「租赁」这类修饰词不算谈到该事项。
        head = phrase[-2:]
        if len(head) == 2 and all("\u4e00" <= char <= "\u9fff" for char in head):
            if head not in text_terms:
                return False
        hit = sum(1 for term in terms if term in text_terms)
        return hit / len(terms) >= OBJECT_MIN_COVERAGE

    def _answer_multi_hop(
        self,
        picked: list[tuple[dict, str, float]],
        external_score,
    ) -> dict:
        selected = []
        seen = set()
        for item, _, _ in picked:
            if item["clause_id"] in seen:
                continue
            selected.append(item)
            seen.add(item["clause_id"])
        selected = selected[: self.max_clauses]
        allowed = {item["clause_id"] for item in selected}
        picked = [row for row in picked if row[0]["clause_id"] in allowed]

        confidence = max(
            (
                external_score(item)
                if external_score(item) is not None
                else item["score"]
            )
            for item in selected
        )
        threshold = (
            self.min_evidence
            if any(external_score(item) is not None for item in selected)
            else self.lexical_min_evidence
        )
        if confidence < threshold:
            return self._refusal(
                f"最高证据分数 {confidence:.2f}，低于阈值 {threshold:.2f}。"
            )
        # 每个方面引用整条证据条款，避免只抽一句时漏掉同条款里的第二个要点。
        sentences = []
        seen_sentences: set[str] = set()
        for item in selected:
            for sentence in self._clause_sentences(item):
                if sentence in seen_sentences:
                    continue
                seen_sentences.add(sentence)
                sentences.append(sentence)
        return {
            "answer": "。".join(sentence.rstrip("。") for sentence in sentences) + "。",
            "citations": [item["clause_id"] for item in selected],
            "refused": False,
            "confidence": round(confidence, 4),
            "evidence": selected,
            "question_type": "multi_hop",
        }

    def answer(
        self,
        question: dict,
        retrieved: list[dict],
        evidence_scores: dict[str, float] | None = None,
    ) -> dict:
        scored = self.score_clauses(question, retrieved)
        if not scored:
            return self._refusal("没有检索到可引用的条款。")
        by_id = {item["clause_id"]: item for item in scored}
        query_terms = self._query_terms(question)
        question_type = detect_question_type(question["question"])

        def external_score(item: dict) -> float | None:
            if evidence_scores is None:
                return None
            return evidence_scores.get(item["clause_id"])

        if question_type == "comparison":
            def rank(item: dict) -> float:
                # 原题会点名主题（如「验收期限」），标题匹配是最强信号；
                # 用「标题词被问题覆盖的比例」，避免被问题里的其他词稀释。
                # 改写题去掉了标题词，标题分为 0，自然退化为 CE 主导。
                heading_terms = self._terms(item["heading"])
                heading_hit = (
                    self._coverage(heading_terms, question["question"])
                    if heading_terms
                    else 0.0
                )
                external = external_score(item)
                if external is None:
                    return heading_hit if heading_hit > 0 else item["score"]
                # 标题词只做粗筛：像「维修责任」会同时命中「维修与保养」和「违约责任」，
                # 单靠标题分会让泛词（责任）压过真正的主题词，所以把 CE 权重提到 0.4。
                return 0.6 * heading_hit + 0.4 * external

            grouped: dict[str, dict] = {}
            for item in scored:
                current = grouped.get(item["contract_id"])
                if current is None or rank(item) > rank(current):
                    grouped[item["contract_id"]] = item
            # 改写题经常去掉标题词（「各自负责哪些事」代替「服务范围」），CE 可能
            # 把两侧选到不同事项（一边服务范围、一边服务人员）。对比题两侧应回答
            # 同一事项：以证据更强一侧的标题为准，另一侧优先选同标题候选。
            if len(question["contract_ids"]) == 2:
                grouped = self._align_comparison_headings(
                    question["contract_ids"], scored, grouped, rank
                )
            parts = []
            citations = []
            confidences = []
            for contract_id in question["contract_ids"]:
                item = grouped.get(contract_id)
                if item is None:
                    parts.append(f"{contract_id}：未找到相关条款。")
                    continue
                # 对比题的参考答案就是两侧完整条款；只抽一句会漏掉租金金额、
                # 违约金比例、验收期限等真正的差异点（Q031 / Q043 / Q035）。
                sentences = self._clause_sentences(item)
                parts.append(
                    f"{contract_id}："
                    + "。".join(sentence.rstrip("。") for sentence in sentences)
                    + "。"
                )
                citations.append(item["clause_id"])
                external = external_score(item)
                confidences.append(external if external is not None else item["score"])
            if not citations:
                return self._refusal("两份合同都没有检索到相关条款。")
            return {
                "answer": "\n".join(parts),
                "citations": citations,
                "refused": False,
                "confidence": round(min(confidences), 4),
                "evidence": [by_id[clause_id] for clause_id in citations],
                "question_type": question_type,
            }

        if question_type == "multi_hop":
            # 先按方面分别取证据句；识别不到方面时回退到下面的整题选证据逻辑。
            aspects = drop_premise_only_aspects(
                question["question"], decompose_query(question["question"])
            )
            picked = self._pick_aspect_evidence(scored, aspects) if aspects else []
            if picked:
                return self._answer_multi_hop(picked, external_score)

        # 问题点名的取值类型要先算出来：选条款时优先选真正含该值的条款，
        # 避免 CE 把「合同标的及金额」这类泛条款排在「合同金额」前面。
        slots = [] if question_type == "multi_hop" else detect_slots(question["question"])
        property_question = any(
            marker in question["question"] for marker in PROPERTY_MARKERS
        )
        if property_question:
            slots = []

        limit = self.max_clauses if question_type == "multi_hop" else 1
        ce_ranked = sorted(
            scored,
            key=lambda item: (
                -(external_score(item) if external_score(item) is not None else item["score"]),
                item["rank"],
            ),
        )
        lexical_ranked = sorted(scored, key=lambda item: (-item["score"], item["rank"]))
        # 「附件：物业服务内容及标准」这类条款只是指个路，正文在别的条款里。
        pool = [
            item for item in ce_ranked
            if "附件" in question["question"]
            or not ATTACHMENT_POINTER_RE.match(item["text"])
        ]
        selected = [pool[0] if pool else ce_ranked[0]]
        share_selected = False
        if any(hint in question["question"] for hint in SHARE_HINTS):
            for item in ce_ranked:
                if "份数" in item["heading"]:
                    selected = [item]
                    share_selected = True
                    break
            if not share_selected:
                # 标题没写「份数」时，用「一式 N 份」这个说法兜底，
                # 避免短条款被拆细后把份数条款挤出 Top-1。
                for item in ce_ranked:
                    if SHARE_TEXT_RE.search(item["text"]):
                        selected = [item]
                        share_selected = True
                        break
        none_selected = False
        none_heads = [head for head in NONE_HEADS if head in question["question"]]
        # 「无」只对问是否存在 / 问某个值的题有约束力；问形式、清单、流程时不该被它劫持。
        none_applicable = bool(slots) or "是否" in question["question"] or "有无" in question["question"]
        if none_heads and none_applicable:
            for item in ce_ranked[:5]:
                candidate_text = f"{item['heading']} {item['text']}"
                if any(explicit_none(head, candidate_text) for head in none_heads):
                    selected = [item]
                    none_selected = True
                    break
        court_selected = False
        if "法院" in question["question"]:
            for item in ce_ranked[:5]:
                if CONCRETE_COURT_RE.search(item["text"]):
                    selected = [item]
                    court_selected = True
                    break
            if not court_selected:
                # 「向租赁房屋所在地人民法院起诉」没有具体法院名，但「人民法院 + 起诉 /
                # 管辖」就是管辖条款，不能因为 CE 分数低而拒答。
                for item in ce_ranked[:5]:
                    text = item["text"]
                    if "人民法院" in text and ("起诉" in text or "管辖" in text):
                        selected = [item]
                        court_selected = True
                        break
        effect_selected = False
        if "生效" in question["question"] and not none_selected:
            # 「什么时候生效」问的是合同生效条款，不能被「通知送达生效」带偏。
            for item in ce_ranked:
                if "生效" in item["heading"]:
                    selected = [item]
                    effect_selected = True
                    break
            if not effect_selected:
                for item in ce_ranked:
                    if "生效" in item["text"]:
                        selected = [item]
                        effect_selected = True
                        break
        party_selected = False
        if (
            asks_parties(question["question"])
            or asks_party_detail(question["question"])
        ) and not none_selected:
            # 问甲乙方是谁 / 联系人 / 开户行时，优先选签署信息条款：
            # 这些字段只写在签署块里，和问法的字面重合却常常很低。
            for item in ce_ranked:
                if is_party_block(item["text"]):
                    selected = [item]
                    party_selected = True
                    break
        installment_selected = False
        if any(hint in question["question"] for hint in INSTALLMENT_HINTS) and not none_selected:
            # 「分几期付款」要选真的写了期数 / 分期安排的条款，而不是逾期付款责任。
            for item in ce_ranked:
                text = f"{item['heading']} {item['text']}"
                if any(hint in text for hint in INSTALLMENT_TABLE_HINTS):
                    selected = [item]
                    installment_selected = True
                    break
        installment_index_selected = False
        if INSTALLMENT_INDEX_RE.search(question["question"]) and not none_selected:
            # 「第12期支付金额」问的是分期付款表里的一行，不能落到签署信息或违约条款。
            for item in ce_ranked:
                if INSTALLMENT_TABLE_RE.search(f"{item['heading']} {item['text']}"):
                    selected = [item]
                    installment_index_selected = True
                    break
        form_selected = False
        if "形式" in question["question"] and not none_selected:
            # 问「可以用哪些形式」时，含「非现金形式」的条款才是答案。
            for item in ce_ranked:
                if "形式" in item["text"]:
                    selected = [item]
                    form_selected = True
                    break
        contact_selected = False
        if "联系人" in question["question"]:
            want = next((party for party in ("甲方", "乙方") if party in question["question"]), "")
            if want:
                for item in ce_ranked[:5]:
                    if any(
                        match.group(1) == want
                        for match in CONTACT_ASSIGN_RE.finditer(item["text"])
                    ):
                        selected = [item]
                        contact_selected = True
                        break
        contract_total_selected = False
        if (
            any(hint in question["question"] for hint in CONTRACT_AMOUNT_HINTS)
            and slots == ["amount"]
            and not none_selected
        ):
            for item in ce_ranked[:5]:
                if "大写" in item["text"]:
                    selected = [item]
                    contract_total_selected = True
                    break
        date_range_selected = False
        if (
            any(hint in question["question"] for hint in DATE_RANGE_HINTS)
            and not (share_selected or none_selected or court_selected or party_selected)
        ):
            # 起止时间要的是「起—止」两个日期，避免被续签条款 / 验收条款顶掉。
            for item in ce_ranked:
                if DATE_RANGE_RE.search(item["text"]):
                    selected = [item]
                    date_range_selected = True
                    break
        field_head_selected = False
        if not (
            share_selected or none_selected or court_selected or effect_selected
            or party_selected or installment_selected or installment_index_selected
            or form_selected or contact_selected or contract_total_selected
            or date_range_selected
        ) and "是否" not in question["question"] and "有无" not in question["question"]:
            # 「定价方式」「施工工期」「项目编号」是合同里的字段名，条款写了同名字段
            # 并给出取值时，比 CE 的语义打分可靠。
            head = next(
                (hint for hint in FIELD_HEAD_HINTS if hint in question["question"]), ""
            )
            if head:
                for item in ce_ranked:
                    text = f"{item['heading']} {item['text']}"
                    if head in text and all(slot_present(slot, text) for slot in slots):
                        selected = [item]
                        field_head_selected = True
                        break
        multi_field_selected = False
        asked_heads = [
            hint for hint in PRODUCT_FIELD_HEADS if hint in question["question"]
        ]
        if (
            not (
                share_selected or none_selected or court_selected or effect_selected
                or party_selected or installment_selected or installment_index_selected
                or form_selected or contact_selected or contract_total_selected
                or date_range_selected or field_head_selected
            )
            and len(asked_heads) >= 2
            and ("分别" in question["question"] or "、" in question["question"])
            and "是否" not in question["question"]
            and "有无" not in question["question"]
        ):
            # 「货物名称、品牌型号和数量分别是什么」：表单把多个字段挤在一条里，
            # 按字段覆盖率选，不要求逐行匹配。
            for item in ce_ranked:
                text = f"{item['heading']} {item['text']}"
                hits = sum(1 for hint in asked_heads if hint in text)
                if hits >= len(asked_heads) - 1:
                    selected = [item]
                    multi_field_selected = True
                    break
        field_row_selected = False
        if not (
            share_selected or none_selected or court_selected or effect_selected
            or party_selected or installment_selected or installment_index_selected
            or form_selected or contact_selected or contract_total_selected
            or date_range_selected or field_head_selected or multi_field_selected
        ):
            # 专用条款表一行写「字段：取值」，字段名对上时这一行比通用条款更贴近提问。
            for item in ce_ranked[:5]:
                if field_row_matches(question["question"], item["text"]):
                    selected = [item]
                    field_row_selected = True
                    break
        guarded = (
            share_selected
            or none_selected
            or court_selected
            or effect_selected
            or party_selected
            or installment_selected
            or installment_index_selected
            or form_selected
            or contact_selected
            or contract_total_selected
            or date_range_selected
            or field_head_selected
            or multi_field_selected
            or field_row_selected
        )
        if slots and not guarded:
            top_score = external_score(ce_ranked[0])
            top_lexical = ce_ranked[0]["score"]
            for item in ce_ranked[:5]:
                candidate_text = f"{item['heading']} {item['text']}"
                if not all(slot_present(slot, candidate_text) for slot in slots):
                    continue
                candidate_score = external_score(item)
                if candidate_score is not None and top_score is not None:
                    if candidate_score < top_score * 0.5:
                        continue
                elif candidate_score is None and item["score"] < top_lexical * 0.5:
                    # 没有 CE 时同样要防止「只含取值类型、但和问题几乎无关」的条款
                    # 把高分条款挤掉（如用「贰倍」条款回答「能源费包含哪些」）。
                    continue
                selected = [item]
                break
        if slots and not guarded:
            selected_text = f"{selected[0]['heading']} {selected[0]['text']}"
            if not all(slot_present(slot, selected_text) for slot in slots):
                # 专用条款表整行填「无」是该字段的明确约定，优先于「相关但没给值」的条款。
                for item in ce_ranked:
                    if special_terms_none(
                        question["question"], f"{item['heading']} {item['text']}"
                    ):
                        selected = [item]
                        none_selected = True
                        break
        if question_type == "multi_hop":
            # 多跳题的证据可能分属不同条款：CE 负责语义相关，词法负责覆盖第二个子问题。
            for item in ce_ranked[1:2] + lexical_ranked[:2]:
                if len(selected) >= limit:
                    break
                if any(chosen["clause_id"] == item["clause_id"] for chosen in selected):
                    continue
                external = external_score(item)
                if external is not None and external < 0.01:
                    continue
                if item["score"] < 0.05:
                    continue
                selected.append(item)
        best_external = external_score(selected[0])

        evidence_text = " ".join(f"{item['heading']} {item['text']}" for item in selected)
        object_phrase = existence_object(question["question"])
        if (
            object_phrase
            and question_type == "factoid"
            and not guarded
            and not property_question
        ):
            # 「是否约定了 X」：条款只谈到相邻事项时不能算回答。
            # 先在候选里找真正谈到 X 的条款，找不到才拒答。
            if not self._object_present(object_phrase, evidence_text):
                replacement = next(
                    (
                        item for item in ce_ranked[:3]
                        if self._object_present(
                            object_phrase, f"{item['heading']} {item['text']}"
                        )
                    ),
                    None,
                )
                if replacement is None:
                    return self._refusal(
                        f"条款没有谈到问题点名的约定事项：{object_phrase}。"
                    )
                selected = [replacement]
                best_external = external_score(replacement)
                evidence_text = f"{replacement['heading']} {replacement['text']}"
        missing = [slot for slot in slots if not slot_present(slot, evidence_text)]
        special_none = special_terms_none(question["question"], evidence_text)
        field_null = field_row_null(question["question"], evidence_text)
        if (
            missing
            and not explicit_none(question["question"], evidence_text)
            and not special_none
            and not field_null
            and not party_selected
            and not multi_field_selected
        ):
            return self._refusal(f"条款缺少问题要求的取值类型：{', '.join(missing)}。")
        missing_attributes = [
            word for word in ATTRIBUTE_HEADS
            if word in question["question"] and word not in evidence_text
        ]
        if missing_attributes and question_type == "factoid":
            # 事项词缺失时，先看候选里有没有真的谈到该事项的条款；
            # 例如问「逾期交付」被「逾期付款」条款抢走时，改引含「交付」的条款。
            for item in ce_ranked[:3]:
                text = f"{item['heading']} {item['text']}"
                if all(word in text for word in missing_attributes):
                    selected = [item]
                    best_external = external_score(item)
                    evidence_text = text
                    missing_attributes = []
                    break
        if missing_attributes:
            return self._refusal(
                f"条款没有谈到问题中的具体事项：{', '.join(missing_attributes)}。"
            )

        confidence = best_external if best_external is not None else selected[0]["score"]
        threshold = self.min_evidence if best_external is not None else self.lexical_min_evidence
        installment_match = (
            any(hint in question["question"] for hint in INSTALLMENT_HINTS)
            and any(hint in evidence_text for hint in INSTALLMENT_TABLE_HINTS)
        )
        if (
            special_none or field_null or installment_match or party_selected
            or field_row_selected or date_range_selected or installment_index_selected
            or field_head_selected or multi_field_selected or effect_selected
            or contract_total_selected or court_selected
        ):
            # 「其他专用条款：无」「付款期数：三期」、签署信息块、字段行、起止日期
            # 都是字段级精确匹配，不靠语义相似度，也不应被 CE / 词法阈值拦下。
            confidence = 1.0
        elif confidence < threshold:
            return self._refusal(
                f"最高证据分数 {confidence:.2f}，低于阈值 {threshold:.2f}。"
            )

        ordinal = None
        ordinal_match = INSTALLMENT_ORDINAL_RE.search(question["question"])
        if ordinal_match:
            ordinal = int(ordinal_match.group(1))
        elif any(hint in question["question"] for hint in INSTALLMENT_LAST_HINTS):
            ordinal = -1
        sentences = []
        for item in selected:
            if (
                question_type == "factoid"
                and self._asks_whole_clause(question["question"], item, slots)
            ):
                # 问整节约定时引用整条条款，避免只抽一句漏掉同条款的第二个要点。
                sentences.extend(self._clause_sentences(item))
                continue
            sentences.extend(
                self._pick_sentences(
                    item, query_terms, slots, ordinal,
                    prefer_date_range=date_range_selected,
                )
            )
        return {
            "answer": "。".join(sentence.rstrip("。") for sentence in sentences) + "。",
            "citations": [item["clause_id"] for item in selected],
            "refused": False,
            "confidence": round(confidence, 4),
            "evidence": selected,
            "question_type": question_type,
        }

    def _refusal(self, reason: str) -> dict:
        return {
            "answer": "合同未约定该事项，或现有条款中没有足够依据。",
            "citations": [],
            "refused": True,
            "confidence": 0.0,
            "evidence": [],
            "refusal_reason": reason,
        }

