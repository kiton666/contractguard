"""真实 PDF 评测集契约：题目、gold 条款与页码必须能对上解析结果。"""

from __future__ import annotations

import json
from pathlib import Path

from pdf_parsing import parse_pdf_file

ROOT = Path(__file__).resolve().parents[1]
DATASET = json.loads((ROOT / "data" / "pdf_qa.json").read_text(encoding="utf-8"))


def test_dataset_counts_and_ids():
    questions = DATASET["questions"]
    assert len(questions) == 367
    assert len({item["id"] for item in questions}) == 367
    assert sum(item["answerable"] for item in questions) == 308
    assert sum(not item["answerable"] for item in questions) == 59
    assert set(DATASET["contracts"]) == {
        "pdf_fujian_lab",
        "pdf_neimenggu_toilet",
        "pdf_huhehaote_greening",
        "pdf_shanghai_lease",
        "pdf_fujian_frame_goods",
        "pdf_fuzhou_renda_property",
        "pdf_xiamen_heshan_property",
        "pdf_xiamen_ship_platform",
        "pdf_zhangzhou_drain_project",
        "pdf_hui_an_market",
        "pdf_sichuan_scgov_lease",
        "pdf_sichuan_chengdu_lease",
        "pdf_hlj_repair_engineering",
        "pdf_putian_housing_platform",
        "pdf_zhangzhou_vocational",
    }


def test_zhangzhou_vocational_contract_extension_is_parsed_and_labelled():
    """2026-11-29 第三批扩样：漳州职业技术学院（中等城市、货物类）的条款/页码。"""
    meta = DATASET["contracts"]["pdf_zhangzhou_vocational"]
    assert meta["pages"] == 16
    assert meta["city"] == "漳州市"
    assert meta["city_tier"] == "中等城市"
    assert meta["contract_type"] == "货物类"
    contract = parse_pdf_file(
        ROOT / "data" / "pdf_contracts" / meta["file"], "pdf_zhangzhou_vocational"
    )
    assert contract["page_count"] == 16
    assert len(contract["clauses"]) == 73
    clauses = {clause["clause_id"]: clause for clause in contract["clauses"]}
    assert "1,679,600.00" in clauses["pdf_zhangzhou_vocational_c02"]["text"]
    assert "83,980.00" in clauses["pdf_zhangzhou_vocational_c03"]["text"]
    assert "五年" in clauses["pdf_zhangzhou_vocational_c36_8_2_1"]["text"]


def test_putian_platform_contract_extension_is_parsed_and_labelled():
    """2026-11-29 第二批扩样：莆田平台类（中等城市、服务类）的条款/页码/城市层级。"""
    meta = DATASET["contracts"]["pdf_putian_housing_platform"]
    assert meta["pages"] == 7
    assert meta["city"] == "莆田市"
    assert meta["city_tier"] == "中等城市"
    assert meta["contract_type"] == "服务类"
    contract = parse_pdf_file(
        ROOT / "data" / "pdf_contracts" / meta["file"], "pdf_putian_housing_platform"
    )
    assert contract["page_count"] == 7
    assert len(contract["clauses"]) == 18
    clauses = {clause["clause_id"]: clause for clause in contract["clauses"]}
    assert "81,300.00" in clauses["pdf_putian_housing_platform_c02"]["text"]
    assert "360日内交付" in clauses["pdf_putian_housing_platform_c02"]["text"]
    assert "24,390.00" in clauses["pdf_putian_housing_platform_c09"]["text"]


def test_engineering_contract_extension_is_parsed_and_labelled():
    """2026-11-29 扩样：牡丹江工程合同（中等城市、工程类）的条款/页码/城市层级。"""
    meta = DATASET["contracts"]["pdf_hlj_repair_engineering"]
    assert meta["pages"] == 5
    assert meta["city"] == "牡丹江市"
    assert meta["city_tier"] == "中等城市"
    assert meta["contract_type"] == "工程类"
    contract = parse_pdf_file(
        ROOT / "data" / "pdf_contracts" / meta["file"], "pdf_hlj_repair_engineering"
    )
    assert contract["page_count"] == 5
    assert len(contract["clauses"]) == 27
    clauses = {clause["clause_id"]: clause for clause in contract["clauses"]}
    assert "274天" in clauses["pdf_hlj_repair_engineering_c01"]["text"]
    assert "付款期数" in clauses["pdf_hlj_repair_engineering_c07"]["text"]
    assert "质量保修期为1年" in clauses["pdf_hlj_repair_engineering_c09"]["text"]


def test_renewal_clause_does_not_absorb_contract_term():
    """续签条款和合同期限必须分开建索引，否则起止日期题会答成续签条件。"""
    contract = parse_pdf_file(
        ROOT / "data" / "pdf_contracts" / "xiamen_heshan_property.pdf",
        "pdf_xiamen_heshan_property",
    )
    clauses = {clause["clause_id"]: clause for clause in contract["clauses"]}
    term = clauses["pdf_xiamen_heshan_property_c11"]
    assert "2025年11月1日至2026年10月31日" in term["text"]
    assert "续签" not in term["text"]
    renewal = clauses["pdf_xiamen_heshan_property_c02"]
    assert "再续签一年" in renewal["text"]


def test_special_terms_table_is_split_by_row():
    contract = parse_pdf_file(
        ROOT / "data" / "pdf_contracts" / "fujian_lab.pdf", "pdf_fujian_lab"
    )
    rows = [
        clause for clause in contract["clauses"]
        if clause["clause_id"].startswith("pdf_fujian_lab_c36_")
    ]
    assert len(rows) >= 20
    assert all(clause["pages"] == [clause["page"]] for clause in rows)
    warranty = next(clause for clause in rows if clause["heading"] == "质量保证期")
    assert warranty["clause_id"] == "pdf_fujian_lab_c36_8_2_1"
    assert warranty["page"] == 18
    assert "保修三年" in warranty["text"]
    dispute = next(clause for clause in rows if clause["heading"] == "解决争议的方法")
    assert dispute["clause_id"] == "pdf_fujian_lab_c36_19_2"
    assert dispute["page"] == 19
    assert "厦门市人民法院" in dispute["text"]


def test_service_contract_uses_cn_section_headings():
    contract = parse_pdf_file(
        ROOT / "data" / "pdf_contracts" / "huhehaote_greening.pdf",
        "pdf_huhehaote_greening",
    )
    assert contract["extraction"]["method"] == "cn_section_heading+sub_split"
    assert contract["contract_type"] == "service"
    assert len(contract["clauses"]) == 36
    headings = [clause["heading"] for clause in contract["clauses"]]
    assert headings[0] == "合同文件"
    assert headings[-1] == "其他约定事项"
    deposit = next(
        clause for clause in contract["clauses"]
        if clause["clause_id"] == "pdf_huhehaote_greening_c09"
    )
    assert deposit["page"] == 6
    assert "0 元" in deposit["text"]
    staff = next(
        clause for clause in contract["clauses"]
        if clause["clause_id"] == "pdf_huhehaote_greening_c05_2_3"
    )
    assert staff["parent_clause_id"] == "pdf_huhehaote_greening_c05"
    assert "水车4 辆" in staff["text"]
    assert staff["pages"] == [4]


def test_gold_clauses_and_pages_exist():
    parsed = {}
    for contract_id, meta in DATASET["contracts"].items():
        parsed[contract_id] = parse_pdf_file(
            ROOT / "data" / "pdf_contracts" / meta["file"], contract_id
        )

    for item in DATASET["questions"]:
        contract = parsed[item["contract_id"]]
        clause_map = {clause["clause_id"]: clause for clause in contract["clauses"]}
        if not item["answerable"]:
            assert item["gold_clause_ids"] == []
            assert item["gold_pages"] == []
            continue
        assert item["gold_clause_ids"], item["id"]
        assert item["gold_pages"], item["id"]
        for clause_id in item["gold_clause_ids"]:
            assert clause_id in clause_map, f"{item['id']} missing {clause_id}"
        for page in item["gold_pages"]:
            assert 1 <= page <= contract["page_count"], f"{item['id']} page {page}"
        for clause_id in item["gold_clause_ids"]:
            clause_pages = set(clause_map[clause_id]["pages"])
            assert set(item["gold_pages"]) & clause_pages, f"{item['id']} page outside clause"




