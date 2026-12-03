"""数据契约：合同、条款、问题、改写集的规模与引用完整性。"""

from __future__ import annotations

from collections import Counter


def test_contract_counts(contracts):
    assert len(contracts) == 30
    assert Counter(item["type"] for item in contracts) == {
        "lease": 10,
        "procurement": 10,
        "service": 10,
    }


def test_clause_ids_and_structure(contracts):
    clause_ids = []
    for contract in contracts:
        assert len(contract["clauses"]) == 12
        for number, clause in enumerate(contract["clauses"], 1):
            expected = f"{contract['id']}_c{number:02d}"
            assert clause["id"] == expected
            assert clause["heading"].strip()
            assert clause["text"].strip()
            clause_ids.append(clause["id"])
    assert len(clause_ids) == 360
    assert len(set(clause_ids)) == 360


def test_question_distribution(questions):
    assert len(questions) == 120
    assert Counter(item["type"] for item in questions) == {
        "factoid": 30,
        "comparison": 30,
        "multi_hop": 30,
        "unanswerable": 30,
    }
    assert sum(item["answerable"] for item in questions) == 90
    assert len({item["id"] for item in questions}) == 120


def test_question_gold_references(questions, clauses):
    clause_ids = {item["clause_id"] for item in clauses}
    for question in questions:
        gold = set(question["gold_clause_ids"])
        assert gold <= clause_ids, question["id"]
        if question["answerable"]:
            assert gold, question["id"]
        else:
            assert not gold, question["id"]
            assert question["type"] == "unanswerable", question["id"]


def test_comparison_questions_cover_two_contracts(questions):
    for question in questions:
        if question["type"] != "comparison":
            continue
        assert len(question["contract_ids"]) == 2
        assert len(set(question["contract_ids"])) == 2


def test_paraphrase_set(paraphrases, clauses):
    clause_ids = {item["clause_id"] for item in clauses}
    assert len(paraphrases) == 30
    assert Counter(item["type"] for item in paraphrases) == {
        "factoid": 10,
        "comparison": 10,
        "multi_hop": 10,
    }
    for item in paraphrases:
        assert item["id"].startswith("P")
        assert item["answerable"] is True
        assert set(item["gold_clause_ids"]) <= clause_ids
        assert item["source_id"].startswith("Q")


def test_unanswerable_paraphrase_set(unanswerable_paraphrases):
    assert len(unanswerable_paraphrases) == 30
    assert all(item["type"] == "unanswerable" for item in unanswerable_paraphrases)
    assert all(item["answerable"] is False for item in unanswerable_paraphrases)
    assert all(not item["gold_clause_ids"] for item in unanswerable_paraphrases)
    assert all(item["id"].startswith("PU") for item in unanswerable_paraphrases)


def test_parsed_clauses_match_contracts(contracts, clauses):
    by_contract = {
        contract["id"]: {
            clause["id"]: clause for clause in contract["clauses"]
        }
        for contract in contracts
    }
    assert len(clauses) == 360
    seen = set()
    for clause in clauses:
        expected = by_contract[clause["contract_id"]][clause["clause_id"]]
        assert clause["heading"] == expected["heading"]
        assert clause["text"] == expected["text"]
        seen.add(clause["clause_id"])
    assert len(seen) == 360
