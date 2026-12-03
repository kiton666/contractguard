"""PDF 合同解析：按页抽取文本、切分条款并保留页码。

和 Markdown 解析器输出同一套条款字段，额外带上 page / pages / page_count，
回答引用可以落到「第 X 页」。

条款标题优先识别「第 N 条」；「政府采购服务合同」常见的中文序号分节
（「一、合同文件」）作为第二优先级；再退到阿拉伯编号。整份 PDF 都没有
条号时按页切分，保证仍然能检索和引用页码。页眉页脚里的裸页码会被过滤。
「政府采购合同专用条款」的三列表格会按行拆成独立条款，每行保留自己的
页码，避免整段表格稀释检索。表单里被 ✓ 勾中的选项按坐标还原成「☑选项」，
未勾选的方框和落单的 ✓ 直接丢弃，避免「☐是 ☐否 ✓」这类读不出勾了哪项
的文本进入索引。扫描件（无文本层）直接报错，不做 OCR。
"""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf

from parsing import normalize_text
from ocr import ocr_page_lines

CN_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}
CN_UNITS = {"十": 10, "百": 100}

CLAUSE_HEADING_RE = re.compile(
    r"^第\s*([0-9一二三四五六七八九十百零〇两]+)\s*条\s*[、.．:：]?\s*(.*)$"
)
ARABIC_HEADING_RE = re.compile(r"^(\d{1,2})(?:\.(\d{1,2}))?\s*[、.．]\s*(.{2,24})$")
CN_SECTION_RE = re.compile(r"^([一二三四五六七八九十百]{1,4})\s*[、.．]\s*(.*)$")
TYPE_LABELS = {"lease": "租赁", "procurement": "采购", "service": "服务", "other": "其他"}
TITLE_KEYWORDS = ("合同", "协议", "契约")
PARTY_KEYS = {
    "甲方": "party_a", "买方": "party_a", "委托方": "party_a", "采购人": "party_a",
    "乙方": "party_b", "卖方": "party_b", "受托方": "party_b", "供应商": "party_b",
}
CONTRACT_NO_RE = re.compile(
    r"(?:合同编号|合同编码|合同号|编号)\s*[：:]\s*([A-Za-z0-9][A-Za-z0-9\-_/.]{2,40})"
)
PARTY_RE = re.compile(
    r"^(甲方|乙方|丙方|买方|卖方|委托方|受托方|采购人|供应商)"
    r"[^：:]{0,15}[：:]\s*(.{2,60})$"
)
DATE_RE = re.compile(
    r"(?:签订日期|签署日期|签订时间|签署时间)\s*[：:]\s*([0-9]{4}\s*[年./-]\s*[0-9]{1,2}\s*[月./-]\s*[0-9]{1,2}\s*日?)"
)
PAGE_MARKER_RE = re.compile(
    r"^(?:-\s*)?第\s*\d+\s*页(?:\s*-\s*)?$|^\d+\s*/\s*\d+$|^第\s*\d+\s*页\s*共\s*\d+\s*页$"
)
BARE_PAGE_NUMBER_RE = re.compile(r"\d{1,4}")
HEADING_PREFIX_RE = re.compile(r"^[\d.\s、．]+")
TABLE_REF_RE = re.compile(r"款|项")
# PDF 文本层会在汉字之间插空格（「5 个工作 日」「整改 并重新申请验收」）。
# 不拼回去，槽位正则和字符二元组都会对不上同一个词。
CJK_GAP_RE = re.compile(r"(?<=[\u4e00-\u9fff])[ \t]+(?=[\u4e00-\u9fff])")
# 表单模板把填写值包在【】里（「自【2024】年【10】月【1】日起」），
# 去掉括号才能认成日期和数字；括号本身不承载合同含义。
FORM_BRACKETS_RE = re.compile(r"[【】]")
# 政府采购表单用「☐ + 独立 ✓」表示勾选：✓ 在坐标上压在它勾选的方框上，
# 文本层却把它拆成单独的块。不去处理，条款正文会变成
# 「☐委托第三方验收 ☐自行验收 ✓ 验收主体：…」，读不出到底勾了哪一项。
CHECK_BOX_CHARS = "☐□"
CHECK_MARK_CHARS = "✓√"
CHECK_GLYPH_RE = re.compile(r"[☐□✓√]")
OPTION_LABEL_MAX_CHARS = 16
OPTION_ROW_TOL = 8.0
OPTION_LABEL_GAP = 14.0
OPTION_MARK_MAX_OFFSET = 12.0
OPTION_LABEL_STOP_RE = re.compile(r"[，,：:；;。、\s（）()]")

# 长条款按子项拆分：超过 600 字且能识别出 3 段以上编号子项时拆开建索引，
# 避免一条 1800 字的条款把 Cross-Encoder 分数稀释到阈值以下。
LONG_CLAUSE_MIN_CHARS = 600
LONG_CLAUSE_MAX_PART_CHARS = 700
LONG_CLAUSE_MIN_PARTS = 3
LONG_CLAUSE_MIN_PART_CHARS = 40
SUB_ITEM_LEVELS = (
    ("l1", re.compile(r"^(\d{1,2})、")),
    ("l2", re.compile(r"^(\d{1,2})\.(\d{1,2})(?![\d.])")),
    ("paren", re.compile(r"^[（(](\d{1,2})[）)]")),
    ("letter", re.compile(r"^([a-zA-Z])[）)]")),
)


class PdfTextError(ValueError):
    """PDF 没有可提取文本（扫描件）或文件损坏。"""


def chinese_to_int(text: str) -> int | None:
    text = text.strip()
    if text.isdigit():
        return int(text)
    total = 0
    current = 0
    for char in text:
        if char in CN_DIGITS:
            current = CN_DIGITS[char]
        elif char in CN_UNITS:
            unit = CN_UNITS[char]
            if current == 0:
                current = 1
            total += current * unit
            current = 0
        else:
            return None
    return total + current


def _compact_pdf_text(text: str) -> str:
    """压缩空白、把汉字之间的空格拼回去，并去掉表单占位括号。"""
    return FORM_BRACKETS_RE.sub("", CJK_GAP_RE.sub("", normalize_text(text)))


def normalize_pdf_text(text: str) -> str:
    """在 _compact_pdf_text 基础上去掉勾选符号，得到可直接建索引的正文。"""
    return strip_checkbox_glyphs(_compact_pdf_text(text))


def _trim_option_label(text: str) -> str:
    """选项名只取第一个标点前的短语，避免把整句正文当成选项名。"""
    text = CHECK_GLYPH_RE.sub("", text or "").strip()
    return OPTION_LABEL_STOP_RE.split(text, maxsplit=1)[0].strip()[
        :OPTION_LABEL_MAX_CHARS
    ]


def _pair_box(mark: tuple, boxes: list[tuple]) -> tuple | None:
    """找出 ✓ 压在哪个 ☐ 上：✓ 比分框右移 3–4pt、低 3–4pt。"""
    best = None
    for box in boxes:
        offset = mark[0] - box[0]
        if abs(mark[1] - box[1]) > OPTION_ROW_TOL:
            continue
        if not -1.0 <= offset <= OPTION_MARK_MAX_OFFSET:
            continue
        distance = abs(mark[1] - box[1]) + abs(offset)
        if best is None or distance < best[0]:
            best = (distance, box)
    return best[1] if best else None


def _option_label(box: tuple, words: list[tuple]) -> str:
    """取方框对应的选项文字：方框词自带文字优先，其次取同排右侧最近的词。"""
    label = _trim_option_label(box[4][1:])
    if label:
        return label
    nearest = None
    for word in words:
        if word is box or not word[4] or word[4][0] in CHECK_BOX_CHARS + CHECK_MARK_CHARS:
            continue
        if abs(word[1] - box[1]) > OPTION_ROW_TOL:
            continue
        gap = word[0] - box[2]
        if -1.0 <= gap <= OPTION_LABEL_GAP and (nearest is None or gap < nearest[0]):
            nearest = (gap, word)
    return _trim_option_label(nearest[1][4]) if nearest else ""


def _checkbox_marks(page: pymupdf.Page) -> list[tuple[float, str]]:
    """返回本页每个 ✓ 的 (行坐标, 选项名)；归不到选项的 ✓ 直接丢弃。"""
    words = [word for word in page.get_text("words") if word[4]]
    boxes = [word for word in words if word[4][0] in CHECK_BOX_CHARS]
    marks = []
    for word in words:
        if word[4][0] not in CHECK_MARK_CHARS:
            continue
        # 方框被 ✓ 整个盖住时文本层里没有 ☐，这时就以 ✓ 自己的位置为准。
        box = _pair_box(word, boxes) or word
        label = _option_label(box, words)
        if label:
            marks.append((word[1], label))
    return marks


def strip_checkbox_glyphs(text: str) -> str:
    """去掉没被勾中的方框和落单的 ✓，正文只保留「☑选项」。"""
    return CHECK_GLYPH_RE.sub("", text or "")


def mark_checked_options(line: str, labels: list[str]) -> tuple[str, str | None]:
    """把行内的「☐选项」写成「☑选项」，返回 (新行, 用掉的选项名)。

    每行最多标一项，调用方把用掉的选项从待用列表里删掉，保证同一页里
    多个同名选项按出现顺序和 ✓ 一一配对。
    """
    for label in labels:
        marked, count = re.subn(
            rf"[☐□]\s*{re.escape(label)}", f"☑{label}", line, count=1
        )
        if count:
            return marked, label
    # 方框整个被 ✓ 盖住时行内没有 ☐（「固定总价 ☐ 固定单价」），
    # 只认行首的独立选项词，避免标到正文里同名的字。
    head, sep, rest = line.partition(" ")
    if head in labels:
        return f"☑{head}{sep}{rest}", head
    return line, None


def _split_two_column(blocks: list[tuple], page_width: float) -> tuple[list[tuple], list[tuple]] | None:
    """把页面正文块分成左右两栏；不是真正的双栏排版时返回 None。

    判定要保守：两栏各自的块都在中线一侧、中间有明显栏间距、两栏纵向范围
    有重叠，且没有跨中线的块（标题、整行表格会跨中线，不能被当成双栏）。
    """
    if len(blocks) < 4:
        return None
    center = page_width / 2
    left = [block for block in blocks if block[2] <= center - 4]
    right = [block for block in blocks if block[0] >= center + 4]
    if len(left) < 2 or len(right) < 2 or len(left) + len(right) != len(blocks):
        return None
    # 真正的两栏正文每栏内部左对齐；三列表格的「标签 + 空值格」会落在同一
    # 侧但左边缘参差，不能当双栏重排（否则会把整行表格拆成上下两半）。
    if any(
        max(block[0] for block in column) - min(block[0] for block in column)
        > page_width * 0.06
        for column in (left, right)
    ):
        return None
    gutter = min(block[0] for block in right) - max(block[2] for block in left)
    if gutter < page_width * 0.02:
        return None
    left_top = min(block[1] for block in left)
    left_bottom = max(block[3] for block in left)
    right_top = min(block[1] for block in right)
    right_bottom = max(block[3] for block in right)
    if min(left_bottom, right_bottom) <= max(left_top, right_top):
        return None
    return left, right


def _order_page_blocks(blocks: list[tuple], page_width: float) -> list[tuple]:
    """按阅读顺序排列页面块；双栏页面先左栏整栏、再右栏整栏。"""
    split = _split_two_column(blocks, page_width)
    if split is None:
        return sorted(blocks, key=lambda block: (round(block[1], 1), block[0]))
    ordered: list[tuple] = []
    for column in split:
        ordered.extend(sorted(column, key=lambda block: (round(block[1], 1), block[0])))
    return ordered


def extract_page_lines(doc: pymupdf.Document) -> list[tuple[int, str]]:
    """按阅读顺序返回 (页码, 行文本)，页码从 1 开始，过滤页眉页脚页码。"""
    lines: list[tuple[int, str]] = []
    for page_index, page in enumerate(doc, 1):
        height = page.rect.height
        # ✓ 可能和它勾选的选项不在同一个块里，按整页坐标算一次，
        # 再分给纵向范围覆盖它的块，保证多个同名选项不会串行。
        marks = _checkbox_marks(page)
        blocks = [block for block in page.get_text("blocks") if block[6] == 0]
        blocks = _order_page_blocks(blocks, page.rect.width)
        for block in blocks:
            block_text = normalize_pdf_text(str(block[4]))
            # 页脚常是「1」这样的裸页码；只删与当前页一致且位于页面上下边缘的
            # 数字块，避免误删表格里的数量、比例。
            if (
                BARE_PAGE_NUMBER_RE.fullmatch(block_text)
                and int(block_text) == page_index
                and (block[3] < height * 0.08 or block[1] > height * 0.92)
            ):
                continue
            pending = [
                label for y, label in marks if block[1] - 2 <= y <= block[3] + 2
            ]
            for raw_line in str(block[4]).splitlines():
                line, used = mark_checked_options(_compact_pdf_text(raw_line), pending)
                if used:
                    pending.remove(used)
                line = strip_checkbox_glyphs(line)
                if line and not PAGE_MARKER_RE.match(line):
                    lines.append((page_index, line))
    return lines


def extract_table_rows(doc: pymupdf.Document) -> list[dict]:
    """抽取「政府采购合同专用条款」表格行。

    专用条款表固定为三列：第二节条号 / 事项 / 约定值。通用条款和金额表
    的引用列不是「第二节 … 款/项」，会被过滤掉。
    """
    rows: list[dict] = []
    for page_index, page in enumerate(doc, 1):
        try:
            finder = page.find_tables()
        except Exception:  # noqa: BLE001 - 个别页面没有表格结构时跳过
            continue
        for table in finder.tables:
            for raw in table.extract():
                if not raw or len(raw) < 3:
                    continue
                ref = re.sub(r"\s+", "", normalize_text(raw[0] or ""))
                label = re.sub(r"\s+", "", normalize_text(raw[1] or ""))
                value = normalize_pdf_text(raw[2] or "")
                if (
                    not ref.startswith("第二节")
                    or not TABLE_REF_RE.search(ref)
                    or not label
                    or not value
                ):
                    continue
                rows.append({
                    "page": page_index,
                    "ref": ref.replace("第二节", "", 1),
                    "label": label,
                    "value": value,
                })
    return rows


def _table_row_slug(ref: str) -> str:
    """把「第 8.2（1）项」转成稳定 ID 片段「8_2_1」。"""
    text = re.sub(r"^第", "", ref)
    text = re.sub(r"(?:款|项)$", "", text)
    text = text.replace("（", "_").replace("）", "_")
    text = text.replace("(", "_").replace(")", "_")
    text = re.sub(r"[^0-9A-Za-z.]+", "_", text).strip("_")
    return text.replace(".", "_")


def _split_special_terms_clause(
    clause: dict, table_rows: list[dict]
) -> list[dict]:
    """把专用条款大条拆成表格行，每行带独立页码和条款 ID。"""
    probe = f"{clause.get('heading', '')} {clause.get('text', '')[:300]}"
    if "专用条款" not in probe or "第三节" not in clause.get("text", ""):
        return [clause]
    pages = set(clause.get("pages") or [clause["page"]])
    rows = [row for row in table_rows if row["page"] in pages]
    if len(rows) < 3:
        return [clause]
    parts = []
    used_ids: set[str] = set()
    for row in rows:
        slug = _table_row_slug(row["ref"]) or f"p{row['page']}"
        part_id = f"{clause['id']}_{slug}"
        suffix = 2
        while part_id in used_ids:
            part_id = f"{clause['id']}_{slug}_{suffix}"
            suffix += 1
        used_ids.add(part_id)
        text = f"{row['label']}：{row['value']}"
        parts.append({
            "id": part_id,
            "number": clause["number"],
            "no": row["ref"],
            "heading": row["label"],
            "text": text,
            "page": row["page"],
            "pages": [row["page"]],
            "char_count": len(text),
        })
    return parts


def _clean_heading(text: str) -> str:
    return HEADING_PREFIX_RE.sub("", text or "").strip()


def _looks_like_heading_title(text: str) -> bool:
    if not text or len(text) > 30:
        return False
    return not text.endswith(("。", "；", ";", "，", ",", "：", ":"))


def _find_clause_headings(
    lines: list[tuple[int, str]]
) -> tuple[list[tuple[int, int, str]], str]:
    """返回 ([(行号, 条号, 标题)], 切分方式)。

    优先级：「第 N 条」→ 中文序号「一、」→ 阿拉伯编号「1.」。中文序号要求
    从「一」开始且严格递增（至少 3 条），避免把正文里的枚举项当标题。
    """
    headings: list[tuple[int, int, str]] = []
    index = 0
    while index < len(lines):
        _, text = lines[index]
        match = CLAUSE_HEADING_RE.match(text)
        if match:
            number = chinese_to_int(match.group(1))
            title = match.group(2).strip()
            consumed = 1
            if not title and index + 1 < len(lines):
                candidate = lines[index + 1][1]
                if _looks_like_heading_title(candidate):
                    title = candidate
                    consumed = 2
            if number is not None:
                headings.append((index, number, title))
                index += consumed
                continue
        index += 1

    if headings:
        return headings, "clause_heading"

    # 政府采购服务合同常见「一、合同文件」这类中文序号分节，标题行本身
    # 也可能带正文（「七、售后服务：乙方应…」），因此整行保留进条款文本。
    sections: list[tuple[int, int, str]] = []
    for index, (_, text) in enumerate(lines):
        match = CN_SECTION_RE.match(text)
        if match:
            number = chinese_to_int(match.group(1))
            if number is not None:
                sections.append((index, number, match.group(2).strip()))
    numbers = [number for _, number, _ in sections]
    if (
        len(sections) >= 3
        and numbers[0] == 1
        and all(later > earlier for earlier, later in zip(numbers, numbers[1:]))
    ):
        return sections, "cn_section_heading"

    # 没有「第 N 条」时，把短编号行当作条款标题（如「1. 租赁期限」）。
    headings = []
    for index, (_, text) in enumerate(lines):
        match = ARABIC_HEADING_RE.match(text)
        if match:
            number = int(match.group(1))
            title = match.group(3).strip()
            if _looks_like_heading_title(title):
                headings.append((index, number, title))
    return headings, "clause_heading"


def _cn_section_title(text: str) -> str:
    """中文序号标题只取冒号/逗号前的短语，正文仍保留完整行。"""
    title = re.split(r"[：:，,。；;]", text, maxsplit=1)[0].strip()
    return title[:20]


def _marker_token(level: str, match: re.Match) -> str:
    if level == "l2":
        return f"{match.group(1)}.{match.group(2)}"
    if level == "l1":
        return f"{match.group(1)}、"
    if level == "paren":
        return f"（{match.group(1)}）"
    return f"{match.group(1).lower()})"


def _marker_slug(level: str, match: re.Match) -> str:
    if level == "l2":
        return f"{match.group(1)}_{match.group(2)}"
    if level == "l1":
        return match.group(1)
    if level == "paren":
        return f"p{match.group(1)}"
    return match.group(1).lower()


def _marker_primary(level: str, token: str) -> int:
    if level == "l2":
        return int(token.split(".")[0])
    if level == "letter":
        return ord(token[0]) - ord("a") + 1
    return int(re.sub(r"\D", "", token))


def _sequence_is_structured(level: str, tokens: list[str]) -> bool:
    """子项编号必须唯一、总体递增，最多允许一次从 1 重新开始。

    这条约束用来排除「专用条款表格残片」这类伪编号行：它们的编号会反复
    回到 1、出现重复项，按子项拆开会把一条条款切成一堆碎片。
    """
    if len(set(tokens)) != len(tokens):
        return False
    values = [_marker_primary(level, token) for token in tokens]
    restarts = 0
    for previous, current in zip(values, values[1:]):
        if current < previous:
            restarts += 1
            if current != 1 or restarts > 1:
                return False
    return True


def _short_item_title(rest: str) -> str | None:
    title = re.split(r"[：:，,。；;]", rest, maxsplit=1)[0].strip()
    if 2 <= len(title) <= 18:
        return title
    return None


def _split_long_clause(
    body_lines: list[tuple[int, str]],
    clause_id: str,
    number: int,
    no: str,
    heading: str,
) -> list[dict] | None:
    """把超长条款按编号子项拆成子条款；不满足条件时返回 None。

    只做切分不改写正文：每个子条款保留自己的页码，ID 为「父 ID_子项号」，
    同时记录 parent_clause_id，评测和引用都能追溯回原条款。
    """
    total_text = normalize_pdf_text(" ".join(text for _, text in body_lines))
    if len(total_text) <= LONG_CLAUSE_MIN_CHARS:
        return None
    if "专用条款" in total_text and "第三节" in total_text:
        return None

    for level, pattern in SUB_ITEM_LEVELS:
        matches = [
            (position, pattern.match(text))
            for position, (_, text) in enumerate(body_lines)
            if pattern.match(text)
        ]
        if len(matches) < 2:
            continue
        tokens = [_marker_token(level, match) for _, match in matches]
        if not _sequence_is_structured(level, tokens):
            continue

        positions = [position for position, _ in matches]
        parts: list[dict] = []
        for order, position in enumerate(positions):
            end = positions[order + 1] if order + 1 < len(positions) else len(body_lines)
            match = pattern.match(body_lines[position][1])
            parts.append({
                "marker": _marker_token(level, match),
                "slug": _marker_slug(level, match),
                "rest": body_lines[position][1][match.end():],
                "lines": list(body_lines[position:end]),
            })
        if positions[0] > 0:
            parts[0]["lines"] = [*body_lines[:positions[0]], *parts[0]["lines"]]

        merged: list[dict] = []
        pending: list[tuple[int, str]] = []
        for part in parts:
            lines = [*pending, *part["lines"]]
            pending = []
            size = sum(len(text) for _, text in lines)
            if size < LONG_CLAUSE_MIN_PART_CHARS:
                if merged:
                    merged[-1]["lines"].extend(lines)
                else:
                    pending = lines
                continue
            part["lines"] = lines
            merged.append(part)
        if pending:
            if merged:
                merged[-1]["lines"].extend(pending)
            else:
                continue

        if len(merged) < LONG_CLAUSE_MIN_PARTS:
            continue
        if max(
            sum(len(text) for _, text in part["lines"]) for part in merged
        ) > LONG_CLAUSE_MAX_PART_CHARS:
            continue

        used_ids: set[str] = set()
        parts_out = []
        for part in merged:
            text = normalize_pdf_text(" ".join(item for _, item in part["lines"]))
            if not text:
                continue
            suffix = part["slug"]
            part_id = f"{clause_id}_{suffix}"
            duplicate = 2
            while part_id in used_ids:
                part_id = f"{clause_id}_{suffix}_{duplicate}"
                duplicate += 1
            used_ids.add(part_id)
            title = _short_item_title(part["rest"])
            part_heading = f"{heading} {title or part['marker']}"[:30]
            pages = sorted({page for page, _ in part["lines"]})
            parts_out.append({
                "id": part_id,
                "number": number,
                "no": f"{no} {part['marker']}",
                "heading": part_heading,
                "text": text,
                "page": part["lines"][0][0],
                "pages": pages,
                "char_count": len(text),
                "parent_clause_id": clause_id,
            })
        if len(parts_out) >= LONG_CLAUSE_MIN_PARTS:
            return parts_out
    return None


def _page_fallback_clauses(
    lines: list[tuple[int, str]], contract_id: str
) -> list[dict]:
    by_page: dict[int, list[str]] = {}
    for page, text in lines:
        by_page.setdefault(page, []).append(text)
    clauses = []
    for page, page_lines in sorted(by_page.items()):
        body = normalize_pdf_text(" ".join(page_lines))
        if not body:
            continue
        clauses.append({
            "id": f"{contract_id}_p{page:03d}",
            "number": page,
            "no": f"第 {page} 页",
            "heading": page_lines[0][:24],
            "text": body,
            "page": page,
            "pages": [page],
            "char_count": len(body),
        })
    return clauses


def _infer_type(title: str, text: str) -> str:
    """标题里的合同性质优先，避免「政府采购服务合同」被正文的采购字样带偏。"""
    if any(word in title for word in ("租赁", "出租", "承租")):
        return "lease"
    if any(word in title for word in ("货物", "买卖", "供货", "购销")):
        return "procurement"
    if any(word in title for word in ("服务", "委托", "运维", "维保")):
        return "service"
    probe = f"{title} {text[:500]}"
    if any(word in probe for word in ("租赁", "出租", "承租")):
        return "lease"
    if any(word in probe for word in ("采购", "买卖", "供货", "购销")):
        return "procurement"
    if any(word in probe for word in ("服务", "委托", "运维", "维保")):
        return "service"
    return "other"


def parse_pdf_bytes(data: bytes, contract_id: str, source_name: str = "") -> dict:
    """解析 PDF 字节流，返回合同元数据与带页码的条款列表。"""
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # noqa: BLE001
        raise PdfTextError(f"PDF 无法打开：{exc}") from exc

    with doc:
        if doc.page_count == 0:
            raise PdfTextError("PDF 没有页面。")
        lines = extract_page_lines(doc)
        table_rows = extract_table_rows(doc)
        page_count = doc.page_count
        metadata = dict(doc.metadata or {})
        # 没有文本层时才走 OCR：正常 PDF 不受影响，装了可选依赖的部署
        # 也能直接上传扫描件；没装依赖时 ocr_page_lines 返回空列表。
        ocr_used = False
        if sum(len(text) for _, text in lines) < 20:
            ocr_lines = ocr_page_lines(doc)
            if ocr_lines:
                lines = ocr_lines
                ocr_used = True

    total_chars = sum(len(text) for _, text in lines)
    if total_chars < 20:
        raise PdfTextError(
            "PDF 没有可提取的文本层，可能是扫描件；未安装 OCR 可选依赖"
            "（requirements-ocr.txt）或 OCR 未识别出文字。"
        )

    headings, method = _find_clause_headings(lines)
    clauses: list[dict] = []
    sub_parts = 0
    section_no = 0
    if headings:
        for order, (line_index, number, heading) in enumerate(headings):
            next_index = (
                headings[order + 1][0] if order + 1 < len(headings) else len(lines)
            )
            body_lines = lines[line_index + 1:next_index]
            if method == "cn_section_heading":
                body_lines = [lines[line_index], *body_lines]
                heading = _cn_section_title(heading)
            text = normalize_pdf_text(" ".join(line for _, line in body_lines))
            page = lines[line_index][0]
            pages = sorted({page, *(line_page for line_page, _ in body_lines)})
            if not text:
                continue
            # 真实合同常有「协议书」「通用条款」两段各自从第 1 条开始，
            # 用顺序号保证 clause_id 唯一；原始条号保留在 number / no 里。
            # 只对真正产出了条款的标题编号，保持空标题不占用 ID。
            section_no += 1
            clause_id = f"{contract_id}_c{section_no:02d}"
            clause_heading = _clean_heading(heading) or f"第 {number} 条"
            parts = _split_long_clause(
                body_lines, clause_id, number, f"第 {number} 条", clause_heading
            )
            if parts:
                sub_parts += len(parts)
                clauses.extend(parts)
                continue
            clauses.append({
                "id": clause_id,
                "number": number,
                "no": f"第 {number} 条",
                "heading": clause_heading,
                "text": text,
                "page": page,
                "pages": pages,
                "char_count": len(text),
            })
    else:
        clauses = _page_fallback_clauses(lines, contract_id)
        method = "page_fallback"

    table_parts = 0
    if table_rows:
        split_clauses: list[dict] = []
        for clause in clauses:
            parts = _split_special_terms_clause(clause, table_rows)
            if len(parts) > 1:
                table_parts += len(parts)
                method = "clause_heading+table_split"
            split_clauses.extend(parts)
        clauses = split_clauses

    if sub_parts:
        method = f"{method}+sub_split"

    if not clauses:
        raise PdfTextError("PDF 中未识别出可索引的条款文本。")

    first_lines = [text for _, text in lines[:40]]
    title = next(
        (
            text for text in first_lines
            if len(text) <= 50 and any(word in text for word in TITLE_KEYWORDS)
        ),
        metadata.get("title", "").strip() or (first_lines[0] if first_lines else source_name),
    )
    head_text = " ".join(text for _, text in lines[:80])
    contract_no_match = CONTRACT_NO_RE.search(head_text)
    date_match = DATE_RE.search(head_text)
    parties: dict[str, str] = {}
    for text in first_lines:
        match = PARTY_RE.match(text)
        if match and match.group(1) in PARTY_KEYS:
            parties.setdefault(PARTY_KEYS[match.group(1)], match.group(2).strip())

    contract_type = _infer_type(title, " ".join(text for _, text in lines[:200]))
    for clause in clauses:
        clause.update({
            "clause_id": clause["id"],
            "contract_id": contract_id,
            "contract_type": contract_type,
            "contract_no": contract_no_match.group(1) if contract_no_match else "",
            "contract_title": title,
            "party_a": parties.get("party_a", ""),
            "party_b": parties.get("party_b", ""),
            "source_file": source_name or f"{contract_id}.pdf",
        })

    return {
        "contract_id": contract_id,
        "contract_no": contract_no_match.group(1) if contract_no_match else "",
        "title": title,
        "contract_type": contract_type,
        "type_label": TYPE_LABELS.get(contract_type, "其他"),
        "party_a": parties.get("party_a", ""),
        "party_b": parties.get("party_b", ""),
        "sign_date": date_match.group(1) if date_match else "",
        "source_file": source_name or f"{contract_id}.pdf",
        "page_count": page_count,
        "clauses": clauses,
        "extraction": {
            "method": method,
            "pages": page_count,
            "chars": total_chars,
            "clauses": len(clauses),
            "table_rows": len(table_rows),
            "table_parts": table_parts,
            "sub_parts": sub_parts,
            "ocr": ocr_used,
        },
    }


def parse_pdf_file(path: Path, contract_id: str | None = None) -> dict:
    return parse_pdf_bytes(
        path.read_bytes(),
        contract_id or f"pdf_{path.stem}",
        source_name=path.name,
    )
