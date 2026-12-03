"""解析 Markdown 合同，切分条款，并与 contracts.json 清单交叉校验。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from parsing import parse_all  # noqa: E402

DATA = ROOT / "data"


def main():
    contracts = parse_all(DATA / "contracts")
    manifest = json.loads((DATA / "contracts.json").read_text(encoding="utf-8"))
    manifest_by_id = {item["id"]: item for item in manifest}
    parsed_by_id = {item["contract_id"]: item for item in contracts}

    flat = []
    for contract in contracts:
        for clause in contract["clauses"]:
            flat.append({
                "clause_id": clause["id"],
                "contract_id": contract["contract_id"],
                "contract_type": contract["contract_type"],
                "contract_title": contract["title"],
                "contract_no": contract["contract_no"],
                "party_a": contract["party_a"],
                "party_b": contract["party_b"],
                "sign_date": contract["sign_date"],
                "number": clause["number"],
                "no": clause["no"],
                "heading": clause["heading"],
                "text": clause["text"],
                "page": clause["page"],
                "char_count": clause["char_count"],
            })

    parsed_clause_ids = {item["clause_id"] for item in flat}
    manifest_clauses = {
        clause["id"]: (contract["id"], clause)
        for contract in manifest
        for clause in contract["clauses"]
    }
    manifest_clause_ids = set(manifest_clauses)

    missing_clauses = sorted(manifest_clause_ids - parsed_clause_ids)
    extra_clauses = sorted(parsed_clause_ids - manifest_clause_ids)
    text_mismatches = []
    heading_mismatches = []
    for clause_id in sorted(parsed_clause_ids & manifest_clause_ids):
        parsed = next(item for item in flat if item["clause_id"] == clause_id)
        contract_id, expected = manifest_clauses[clause_id]
        if parsed["text"] != expected["text"]:
            text_mismatches.append({
                "clause_id": clause_id,
                "parsed": parsed["text"],
                "expected": expected["text"],
            })
        if parsed["heading"] != expected["heading"]:
            heading_mismatches.append({
                "clause_id": clause_id,
                "parsed": parsed["heading"],
                "expected": expected["heading"],
            })

    metadata_mismatches = []
    for contract_id in sorted(set(manifest_by_id) | set(parsed_by_id)):
        if contract_id not in manifest_by_id or contract_id not in parsed_by_id:
            continue
        parsed = parsed_by_id[contract_id]
        expected = manifest_by_id[contract_id]
        checks = {
            "title": (parsed["title"], expected["title"]),
            "party_a": (parsed["party_a"], expected["parties"]["party_a"]),
            "party_b": (parsed["party_b"], expected["parties"]["party_b"]),
            "sign_date": (parsed["sign_date"], expected["sign_date"]),
        }
        for field, (actual, want) in checks.items():
            if actual != want:
                metadata_mismatches.append({
                    "contract_id": contract_id,
                    "field": field,
                    "parsed": actual,
                    "expected": want,
                })

    report = {
        "contracts_parsed": len(contracts),
        "clauses_parsed": len(flat),
        "manifest_contracts": len(manifest),
        "manifest_clauses": len(manifest_clauses),
        "missing_contracts": sorted(set(manifest_by_id) - set(parsed_by_id)),
        "extra_contracts": sorted(set(parsed_by_id) - set(manifest_by_id)),
        "missing_clauses": missing_clauses,
        "extra_clauses": extra_clauses,
        "text_mismatches": text_mismatches,
        "heading_mismatches": heading_mismatches,
        "metadata_mismatches": metadata_mismatches,
        "status": "pass",
    }
    if (
        report["contracts_parsed"] != 30
        or report["clauses_parsed"] != 360
        or report["missing_contracts"]
        or report["extra_contracts"]
        or report["missing_clauses"]
        or report["extra_clauses"]
        or report["text_mismatches"]
        or report["heading_mismatches"]
        or report["metadata_mismatches"]
    ):
        report["status"] = "fail"

    (DATA / "parsed_clauses.json").write_text(
        json.dumps(flat, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (DATA / "parse_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(json.dumps({
        "status": report["status"],
        "contracts_parsed": report["contracts_parsed"],
        "clauses_parsed": report["clauses_parsed"],
        "text_mismatches": len(report["text_mismatches"]),
        "heading_mismatches": len(report["heading_mismatches"]),
        "metadata_mismatches": len(report["metadata_mismatches"]),
    }, ensure_ascii=False, indent=2))
    if report["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
