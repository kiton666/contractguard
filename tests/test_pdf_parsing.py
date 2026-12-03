"""PDF 解析：条款切分、页码保留、勾选框清洗与扫描件报错。"""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from pdf_parsing import (
    PdfTextError,
    _order_page_blocks,
    _split_two_column,
    mark_checked_options,
    normalize_pdf_text,
    parse_pdf_bytes,
    parse_pdf_file,
    strip_checkbox_glyphs,
)
from answer import slot_present

ROOT = Path(__file__).resolve().parents[1]


def test_two_column_blocks_are_ordered_by_column():
    """左右分栏正文不能按整页纵坐标交错读；应先读完左栏再读右栏。"""
    blocks = [
        (40, 50, 120, 64, "LEFT ONE", 0, 0),
        (40, 90, 120, 104, "LEFT TWO", 0, 0),
        (40, 130, 120, 144, "LEFT THREE", 0, 0),
        (320, 50, 400, 64, "RIGHT ONE", 0, 0),
        (320, 90, 400, 104, "RIGHT TWO", 0, 0),
        (320, 130, 400, 144, "RIGHT THREE", 0, 0),
    ]
    ordered = _order_page_blocks(blocks, page_width=600)
    assert [block[4] for block in ordered] == [
        "LEFT ONE", "LEFT TWO", "LEFT THREE",
        "RIGHT ONE", "RIGHT TWO", "RIGHT THREE",
    ]


def test_three_column_table_blocks_are_not_treated_as_two_column():
    """三列表格的标签列 + 数值列不是双栏正文，必须保持逐行阅读顺序。"""
    blocks = [
        (60, 50, 130, 64, "LABEL ONE", 0, 0),
        (110, 90, 180, 104, "LABEL TWO", 0, 0),
        (160, 130, 230, 144, "LABEL THREE", 0, 0),
        (380, 50, 450, 64, "VALUE ONE", 0, 0),
        (380, 90, 450, 104, "VALUE TWO", 0, 0),
        (380, 130, 450, 144, "VALUE THREE", 0, 0),
    ]
    assert _split_two_column(blocks, page_width=600) is None
    ordered = _order_page_blocks(blocks, page_width=600)
    assert [block[4] for block in ordered] == [
        "LABEL ONE", "VALUE ONE",
        "LABEL TWO", "VALUE TWO",
        "LABEL THREE", "VALUE THREE",
    ]


def test_pdf_text_space_inside_words_is_compacted():
    # PDF 文本层会把「工作日」拆成「工作 日」，期限槽位正则因此漏判。
    text = normalize_pdf_text(
        "若验收不合格，乙方应在接到甲方通知后5 个工作 日内进行整改，并重新申请验收。"
    )
    assert "5 个工作日内" in text
    assert slot_present("duration", text)
    # 数字 / 英文两侧的空格不合并。
    assert normalize_pdf_text("合同编号：ABC 123") == "合同编号：ABC 123"


def build_pdf(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(
            pymupdf.Rect(50, 50, 550, 800), text, fontname="china-s", fontsize=11
        )
    data = doc.tobytes()
    doc.close()
    return data


def test_parse_pdf_keeps_page_numbers():
    data = build_pdf([
        "设备租赁合同\n"
        "合同编号：LEASE-TEST-001\n"
        "甲方（出租方）：北京示例科技有限公司\n"
        "乙方（承租方）：上海测试设备有限公司\n"
        "签订日期：2025 年 12 月 20 日\n\n"
        "第一条 租赁期限\n"
        "本合同租赁期限为 12 个月，自 2026 年 1 月 1 日起至 2026 年 12 月 31 日止。",
        "第二条 租金及支付方式\n"
        "每月租金为人民币 48,000 元。\n\n"
        "第三条 维修与保养\n"
        "租赁期间设备的维修和保养由乙方负责。",
    ])
    contract = parse_pdf_bytes(data, "pdf_test", "test.pdf")

    assert contract["title"] == "设备租赁合同"
    assert contract["contract_no"] == "LEASE-TEST-001"
    assert contract["contract_type"] == "lease"
    assert contract["page_count"] == 2
    assert contract["extraction"]["method"] == "clause_heading"

    clauses = contract["clauses"]
    assert [clause["heading"] for clause in clauses] == ["租赁期限", "租金及支付方式", "维修与保养"]
    assert clauses[0]["page"] == 1 and clauses[0]["pages"] == [1]
    assert clauses[1]["page"] == 2 and clauses[1]["pages"] == [2]


def test_parse_pdf_falls_back_to_page_split_without_clause_headings():
    data = build_pdf([
        "设备租赁合同\n甲方将设备出租给乙方使用，租期十二个月。",
        "乙方应于每月五日前支付租金人民币 48000 元。",
    ])
    contract = parse_pdf_bytes(data, "pdf_pages", "pages.pdf")

    assert contract["extraction"]["method"] == "page_fallback"
    assert [clause["page"] for clause in contract["clauses"]] == [1, 2]
    assert all(clause["pages"] == [clause["page"]] for clause in contract["clauses"])


def test_parse_pdf_accepts_chinese_section_headings():
    data = build_pdf([
        "政府采购服务合同\n"
        "合同编号：SERVICE-TEST-001\n"
        "一、合同文件\n"
        "本合同所附下列文件为本合同不可分割的组成部分。\n"
        "二、服务期限\n"
        "服务期限自 2026 年 1 月 1 日起至 2026 年 12 月 31 日止。\n"
        "三、履约保证金\n"
        "乙方向甲方支付履约保证金人民币 0 元整。",
    ])
    contract = parse_pdf_bytes(data, "pdf_service", "service.pdf")

    assert contract["contract_type"] == "service"
    assert contract["extraction"]["method"] == "cn_section_heading"
    assert [clause["heading"] for clause in contract["clauses"]] == [
        "合同文件", "服务期限", "履约保证金"
    ]
    # 标题行本身带正文时（「七、售后服务：乙方应…」）整行保留，不能丢内容。
    assert "三、履约保证金" in contract["clauses"][2]["text"]
    assert contract["clauses"][2]["pages"] == [1]


def test_parse_pdf_drops_footer_page_numbers():
    doc = pymupdf.open()
    for index, text in enumerate(("甲方：示例采购人\n乙方：示例供应商", "第一条 合同价款\n合同总价为 100 元。"), 1):
        page = doc.new_page()
        page.insert_textbox(
            pymupdf.Rect(50, 50, 550, 700), text, fontname="china-s", fontsize=11
        )
        page.insert_textbox(
            pymupdf.Rect(290, 790, 320, 810), str(index), fontname="helv", fontsize=10
        )
    data = doc.tobytes()
    doc.close()

    contract = parse_pdf_bytes(data, "pdf_footer", "footer.pdf")
    clause = contract["clauses"][0]
    assert clause["pages"] == [2]
    assert "2 第一条" not in clause["text"]


def test_long_clause_is_split_by_sub_items():
    filler = "乙方应保留服务记录并按月提交甲方确认。" * 10
    data = build_pdf([
        "政府采购服务合同\n"
        "第一条 服务要求\n"
        + "\n".join(
            f"{index}.1 第 {index} 项服务要求如下。{filler}"
            for index in (1, 2, 3)
        ),
    ])
    contract = parse_pdf_bytes(data, "pdf_split", "split.pdf")

    assert contract["extraction"]["method"] == "clause_heading+sub_split"
    assert contract["extraction"]["sub_parts"] == 3
    clauses = contract["clauses"]
    assert [clause["clause_id"] for clause in clauses] == [
        "pdf_split_c01_1_1", "pdf_split_c01_2_1", "pdf_split_c01_3_1"
    ]
    assert all(
        clause["parent_clause_id"] == "pdf_split_c01" for clause in clauses
    )
    assert clauses[0]["heading"].startswith("服务要求")


def test_short_clause_with_numbered_items_is_not_split():
    data = build_pdf([
        "设备租赁合同\n"
        "第一条 租赁期限\n"
        "1.1 租赁期限为 12 个月。\n"
        "1.2 到期后自动终止。",
    ])
    contract = parse_pdf_bytes(data, "pdf_short", "short.pdf")

    assert contract["extraction"]["sub_parts"] == 0
    assert [clause["clause_id"] for clause in contract["clauses"]] == ["pdf_short_c01"]


def test_checkbox_marks_pair_with_option_text():
    # 「☐是 ☐否」里有一个 ✓ 时，只标被勾中的那一项。
    assert mark_checked_options("☐是 ☐否", ["否"]) == ("☐是 ☑否", "否")
    # 已经标过的行不会重复标，同名选项留给调用方配下一行。
    assert mark_checked_options("☐是 ☑否", ["否"]) == ("☐是 ☑否", None)


def test_checkbox_mark_falls_back_to_line_head():
    # 方框被 ✓ 整个盖住时文本层里没有 ☐，只能认行首的独立选项词。
    assert mark_checked_options("固定总价 ☐固定单价", ["固定总价"]) == (
        "☑固定总价 ☐固定单价", "固定总价"
    )
    # 正文里以选项名开头的句子不能被误标。
    line, used = mark_checked_options("是否邀请专家参加验收： ☐是", ["否"])
    assert line == "是否邀请专家参加验收： ☐是"
    assert used is None


def test_strip_checkbox_glyphs_keeps_checked_marker():
    assert strip_checkbox_glyphs("☐大型企业 ☑小微型企业 ✓") == "大型企业 ☑小微型企业 "


def test_fujian_form_checkboxes_are_cleaned():
    contract = parse_pdf_file(
        ROOT / "data" / "pdf_contracts" / "fujian_lab.pdf", "pdf_fujian_lab"
    )
    texts = [clause["text"] for clause in contract["clauses"]]
    assert not any("☐" in text or "✓" in text for text in texts)
    pricing = next(text for text in texts if "合同定价方式" in text)
    assert "☑固定总价" in pricing


def test_parse_pdf_rejects_scanned_file_without_ocr(monkeypatch):
    # 固定为「OCR 不可用 / 没识别出文字」，避免本机装了 OCR 时测试变慢且不稳定。
    monkeypatch.setattr("pdf_parsing.ocr_page_lines", lambda doc: [])
    doc = pymupdf.open()
    doc.new_page()
    data = doc.tobytes()
    doc.close()
    with pytest.raises(PdfTextError, match="扫描件"):
        parse_pdf_bytes(data, "pdf_scan", "scan.pdf")


def test_parse_pdf_uses_ocr_lines_for_scanned_file(monkeypatch):
    monkeypatch.setattr(
        "pdf_parsing.ocr_page_lines",
        lambda doc: [
            (1, "房屋租赁合同"),
            (1, "合同编号：OCR-TEST-001"),
            (1, "第一条 租赁期限"),
            (1, "租赁期限为 12 个月，自 2026 年 1 月 1 日起至 2026 年 12 月 31 日止。"),
            (2, "第二条 租金"),
            (2, "每月租金为人民币 48000 元。"),
        ],
    )
    doc = pymupdf.open()
    doc.new_page()
    doc.new_page()
    data = doc.tobytes()
    doc.close()

    contract = parse_pdf_bytes(data, "pdf_scan_ocr", "scan.pdf")
    assert contract["extraction"]["ocr"] is True
    assert contract["page_count"] == 2
    assert [clause["heading"] for clause in contract["clauses"]] == ["租赁期限", "租金"]
    assert contract["clauses"][1]["page"] == 2
    assert "48000 元" in contract["clauses"][1]["text"]

TABLE_ROW_CONTRACTS = [
    ("pdf_fujian_lab", "fujian_lab.pdf"),
    ("pdf_neimenggu_toilet", "neimenggu_toilet.pdf"),
    ("pdf_fujian_frame_goods", "fujian_frame_goods.pdf"),
    ("pdf_zhangzhou_vocational", "zhangzhou_vocational.pdf"),
]


@pytest.mark.parametrize(("contract_id", "filename"), TABLE_ROW_CONTRACTS)
def test_special_terms_rows_are_single_page_and_not_absorbed(contract_id, filename):
    """15 份主集里带专用条款三列表格的合同：每行必须单页、不串行。"""
    contract = parse_pdf_file(ROOT / "data" / "pdf_contracts" / filename, contract_id)
    rows = [clause for clause in contract["clauses"] if "_c36_" in clause["clause_id"]]
    assert len(rows) >= 20
    for index, row in enumerate(rows):
        assert len(row["pages"]) == 1, row["clause_id"]
        assert row["heading"].strip(), row["clause_id"]
        assert row["text"].strip(), row["clause_id"]
        if index + 1 < len(rows):
            next_heading = rows[index + 1]["heading"]
            if len(next_heading) >= 4:
                assert next_heading not in row["text"], (
                    f"{row['clause_id']} 串行吃进了 {next_heading}"
                )


def test_zhangzhou_vocational_table_rows_keep_values():
    """漳州合同的表格行要能定位到具体行、具体页，且值没有串到下一行。"""
    contract = parse_pdf_file(
        ROOT / "data" / "pdf_contracts" / "zhangzhou_vocational.pdf",
        "pdf_zhangzhou_vocational",
    )
    rows = {
        clause["heading"]: clause
        for clause in contract["clauses"]
        if "_c36_" in clause["clause_id"]
    }
    warranty = rows["质量保证期"]
    assert warranty["page"] == 13
    assert "五年" in warranty["text"]
    response = rows["货物质量缺陷响应时间"]
    assert response["page"] == 14
    assert "24小时" in response["text"]
    payment = rows["合同价款支付时间"]
    assert payment["page"] == 14
    assert "30日" in payment["text"]
