#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Structural, provenance and exact block-coverage checks for pdf_parse.py."""

import argparse
import json
import re
import sys
from pathlib import Path

REQUIRED_MAP_KEYS = {
    "document", "metadata", "blocks", "sections", "tables", "formulas",
    "figures", "references", "boundary", "run_status",
}
PROVENANCE_RE = re.compile(r"<!-- provenance: (\{[^\r\n]*\}) -->")
REQUIRED_PROVENANCE = {"block_id", "page", "bbox", "kind", "column", "order", "source"}


def contract_fields(case):
    contract = case.get("output_contract", {}) if isinstance(case, dict) else {}
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            return list(contract["properties"])
        if isinstance(contract.get("fields"), dict):
            return list(contract["fields"])
        if isinstance(contract.get("fields"), list):
            contract = contract["fields"]
        else:
            return list(contract)
    names = []
    if isinstance(contract, list):
        for index, item in enumerate(contract):
            if isinstance(item, str):
                names.append(item)
            elif isinstance(item, dict):
                name = item.get("name", item.get("field", item.get("key")))
                names.append(name if isinstance(name, str) and name else "unresolved_field_{}".format(index + 1))
    elif isinstance(contract, str) and contract:
        names.append(contract)
    return names


def load_json(path, errors):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append("{}: {}".format(path, exc))
        return None


def verify(outdir, case_path=None):
    outdir = Path(outdir)
    errors = []
    for name in ("paper.md", "parse-map.json", "result.json"):
        if not (outdir / name).is_file():
            errors.append("missing artifact: {}".format(name))
    if errors:
        return errors
    try:
        paper = (outdir / "paper.md").read_text(encoding="utf-8")
    except Exception as exc:
        return ["paper.md is not readable UTF-8: {}".format(exc)]
    parse_map = load_json(outdir / "parse-map.json", errors)
    result = load_json(outdir / "result.json", errors)
    case = load_json(Path(case_path), errors) if case_path else None
    if not isinstance(parse_map, dict) or not isinstance(result, dict):
        errors.append("parse-map.json and result.json must be JSON objects")
        return errors

    missing = sorted(REQUIRED_MAP_KEYS - set(parse_map))
    if missing:
        errors.append("parse-map missing keys: {}".format(missing))
    blocks = parse_map.get("blocks")
    if not isinstance(blocks, list):
        errors.append("blocks must be a list")
        return errors
    document = parse_map.get("document", {})
    run_status = parse_map.get("run_status", {})
    if not isinstance(document, dict) or not isinstance(run_status, dict):
        errors.append("document and run_status must be objects")
        return errors

    by_id = {}
    for index, block in enumerate(blocks):
        prefix = "blocks[{}]".format(index)
        if not isinstance(block, dict):
            errors.append(prefix + " is not an object")
            continue
        required = {"block_id", "page", "bbox", "text", "kind", "column", "order", "include_in_paper", "source"}
        absent = required - set(block)
        if absent:
            errors.append("{} missing {}".format(prefix, sorted(absent)))
            continue
        identifier = block["block_id"]
        if not isinstance(identifier, str) or not identifier or identifier in by_id:
            errors.append("{} has missing/duplicate block_id {!r}".format(prefix, identifier))
        else:
            by_id[identifier] = block
        if not isinstance(block["text"], str):
            errors.append(prefix + ".text must be a string")
        if not isinstance(block["page"], int) or block["page"] < 1:
            errors.append(prefix + ".page must be a positive integer")
        bbox = block["bbox"]
        if not isinstance(bbox, list) or len(bbox) != 4 or not all(isinstance(v, (int, float)) for v in bbox):
            errors.append(prefix + ".bbox must contain four numbers")
        if not isinstance(block["order"], int) or block["order"] < 1:
            errors.append(prefix + ".order must be a positive integer")
        if block["include_in_paper"]:
            if block["kind"] != "body":
                errors.append(prefix + " non-body block cannot be included")
            if not block["text"]:
                errors.append(prefix + " included block has empty text")
        elif block["kind"] not in ("header", "footer") or not block.get("exclusion_reason"):
            errors.append(prefix + " excluded block lacks a repeated header/footer reason")

    markers = []
    for match in PROVENANCE_RE.finditer(paper):
        try:
            provenance = json.loads(match.group(1))
        except Exception as exc:
            errors.append("invalid provenance JSON at character {}: {}".format(match.start(), exc))
            continue
        markers.append((match, provenance))
    marker_ids = [item[1].get("block_id") for item in markers]
    if len(marker_ids) != len(set(marker_ids)):
        errors.append("duplicate provenance block_id in paper.md")
    expected = sorted((b for b in blocks if isinstance(b, dict) and b.get("include_in_paper")),
                      key=lambda b: b.get("order", 0))
    expected_ids = [b.get("block_id") for b in expected]
    if marker_ids != expected_ids:
        errors.append("paper provenance sequence does not equal included reading-order blocks")

    for index, (match, provenance) in enumerate(markers):
        identifier = provenance.get("block_id")
        block = by_id.get(identifier)
        if block is None:
            errors.append("provenance references unknown block {!r}".format(identifier))
            continue
        absent = REQUIRED_PROVENANCE - set(provenance)
        if absent:
            errors.append("{} provenance missing {}".format(identifier, sorted(absent)))
        for key in REQUIRED_PROVENANCE & set(provenance):
            if provenance[key] != block.get(key):
                errors.append("{} provenance {} differs from parse-map".format(identifier, key))
        end = markers[index + 1][0].start() if index + 1 < len(markers) else len(paper)
        actual_segment = paper[match.end():end]
        expected_segment = "\n" + block["text"] + "\n\n"
        if actual_segment != expected_segment:
            errors.append("{} text is missing, altered, duplicated, or has non-block content".format(identifier))

    coverage = document.get("coverage", {})
    if coverage.get("blocks_total") != len(blocks):
        errors.append("document.coverage.blocks_total mismatch")
    if coverage.get("blocks_emitted") != len(expected):
        errors.append("document.coverage.blocks_emitted mismatch")
    if coverage.get("emitted_character_coverage") != sum(len(b["text"]) for b in expected):
        errors.append("document.coverage.emitted_character_coverage mismatch")
    page_sizes = document.get("page_sizes")
    if not isinstance(page_sizes, dict) or document.get("page_count") != len(page_sizes):
        errors.append("document.page_count/page_sizes mismatch")
    for page in document.get("pages_with_text", []):
        if not any(b.get("page") == page and b.get("text", "").strip() for b in blocks):
            errors.append("pages_with_text contains unobserved page {}".format(page))

    for section in parse_map.get("sections", []):
        source = by_id.get(section.get("block_id"))
        if source is None or section.get("title") != source.get("text"):
            errors.append("section title is not tied to its observed source block")
    for reference in parse_map.get("references", []):
        source = by_id.get(reference.get("block_id"))
        if source is None or reference.get("text") != source.get("text"):
            errors.append("reference text is not tied to its observed source block")
    metadata = parse_map.get("metadata", {})
    title_source = by_id.get(metadata.get("title_block_id"))
    if metadata.get("title") is not None and (title_source is None or metadata["title"] != title_source.get("text")):
        errors.append("metadata.title is not its observed source block text")
    all_observed_text = "\n".join(b.get("text", "") for b in blocks)
    for key in ("doi", "authors_text"):
        if metadata.get(key) is not None and metadata[key] not in all_observed_text:
            errors.append("metadata.{} is absent from observed text".format(key))
    for formula in parse_map.get("formulas", []):
        source = by_id.get(formula.get("block_id"))
        if source is None or formula.get("text") not in source.get("text", ""):
            errors.append("formula text is not observed in its source block")
        if formula.get("latex") is not None and formula.get("latex_source") != "direct":
            errors.append("formula LaTeX lacks direct observed support")

    status = run_status.get("status")
    if status not in ("success", "partial", "failed"):
        errors.append("invalid run_status.status")
    if result.get("status") != status:
        errors.append("result.status and parse-map run_status.status differ")
    if not result.get("case_id"):
        errors.append("result.case_id is missing or empty")
    if case is not None:
        if result.get("case_id") != case.get("case_id"):
            errors.append("result.case_id differs from case.json")
        names = contract_fields(case)
        for name in names:
            if name not in result:
                errors.append("result missing output_contract field {!r}".format(name))
        if status == "success":
            for name in names:
                if name in result and (result[name] is None or result[name] == ""):
                    errors.append("success with unresolved empty contract field {!r}".format(name))
    declared = result.get("output_contract_fields", [])
    if not isinstance(declared, list):
        errors.append("result.output_contract_fields must be a list")
    else:
        for name in declared:
            if name not in result:
                errors.append("result missing declared contract field {!r}".format(name))
    if result.get("unresolved_contract_fields") and status == "success":
        errors.append("success conflicts with unresolved_contract_fields")

    if status == "success":
        if not expected or not any(b["text"].strip() for b in expected):
            errors.append("empty output cannot be marked success")
        if run_status.get("errors"):
            errors.append("run_status.errors is nonempty under success")
        if document.get("ocr", {}).get("pages"):
            errors.append("OCR-unresolved pages cannot be marked success")
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description="Verify paper.md, parse-map.json and result.json")
    parser.add_argument("--outdir", required=True)
    parser.add_argument("--case", help="case.json; strongly recommended for contract and case_id checks")
    args = parser.parse_args(argv)
    errors = verify(args.outdir, args.case)
    if errors:
        print("VERIFY FAIL ({} error(s))".format(len(errors)))
        for error in errors:
            print("- " + error)
        return 1
    print("VERIFY PASS: structure, provenance, exact block coverage, status and contract checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
