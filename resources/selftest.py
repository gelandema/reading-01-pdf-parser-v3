#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stdlib-only executable tests against the synthetic text-block fixture."""

import copy
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

RESOURCES = Path(__file__).resolve().parent
FIXTURE = RESOURCES / "examples" / "synthetic_fixture.txt"
CASE_FILE = RESOURCES / "examples" / "example_case.json"
TASK_FILE = RESOURCES / "examples" / "example_task.md"


def load_module(name, path):
    specification = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def fixture_blocks():
    blocks = []
    counts = {}
    for raw_line in FIXTURE.read_text(encoding="utf-8").splitlines():
        if not raw_line or raw_line.startswith("#"):
            continue
        page, x0, y0, x1, y1, font_size, text = raw_line.split("|", 6)
        page_number = int(page)
        counts[page_number] = counts.get(page_number, 0) + 1
        blocks.append({
            "block_id": "p{:04d}-b{:04d}".format(page_number, counts[page_number]),
            "page": page_number,
            "bbox": [float(x0), float(y0), float(x1), float(y1)],
            "text": text.replace("\\n", "\n"),
            "font_sizes": [float(font_size)],
            "kind": "body", "column": None, "order": None,
            "include_in_paper": True, "exclusion_reason": None,
            "source": "synthetic.text-fixture",
        })
    return blocks


def main():
    pdf_parse = load_module("weekly_pdf_parse", RESOURCES / "pdf_parse.py")
    verify_parse = load_module("weekly_verify_parse", RESOURCES / "verify_parse.py")
    case = json.loads(CASE_FILE.read_text(encoding="utf-8"))
    task_text = TASK_FILE.read_text(encoding="utf-8")
    checks = 0

    def check(condition, message):
        nonlocal checks
        checks += 1
        if not condition:
            raise AssertionError(message)
        print("ok {:02d} - {}".format(checks, message))

    # Keep even temporary test outputs inside this challenge directory.
    with tempfile.TemporaryDirectory(prefix=".selftest-", dir=str(RESOURCES)) as temporary:
        outdir = Path(temporary) / "out"
        parse_map, result = pdf_parse.emit_outputs(
            outdir=outdir, case=copy.deepcopy(case), task_text=task_text,
            blocks=fixture_blocks(),
            page_sizes={"1": {"width": 600.0, "height": 800.0},
                        "2": {"width": 600.0, "height": 800.0}},
            backend="synthetic.text-fixture", tables=[], figures=[],
            warnings=[], errors=[], started_at="2026-01-01T00:00:00+00:00",
            table_backend=None,
        )
        body = sorted((b for b in parse_map["blocks"] if b["include_in_paper"]),
                      key=lambda block: block["order"])
        texts = [block["text"] for block in body]
        check(texts[:5] == [
            "Synthetic Column Study", "Left first.", "Left second = α + β.",
            "Right first.", "Right second.",
        ], "two-column reading order is left column then right column")
        check(texts[5:] == [
            "Page two left.", "Page two left again.",
            "Page two right.", "Page two right again.",
        ], "column ordering also holds on the second page")
        check(all(parse_map["document"]["columns"][str(page)]["columns"] == 2 for page in (1, 2)),
              "both fixture pages are detected as two-column")

        omitted = [block for block in parse_map["blocks"] if not block["include_in_paper"]]
        check(len(omitted) == 4 and {block["kind"] for block in omitted} == {"header", "footer"},
              "repeated headers and footers on both pages are detected")
        paper = (outdir / "paper.md").read_text(encoding="utf-8")
        check("ACME JOURNAL" not in paper and "Example Press" not in paper,
              "repeated headers and footers are removed from paper.md")
        check(sum(block["text"] == "ACME JOURNAL" for block in parse_map["blocks"]) == 2 and
              sum(block["text"] == "Example Press" for block in parse_map["blocks"]) == 2,
              "omitted original text remains verbatim in parse-map.json")
        check(paper.count("<!-- provenance:") == len(body) == 9,
              "every and only included blocks receive provenance comments")
        check(parse_map["metadata"]["title"] == "Synthetic Column Study",
              "title metadata comes from the observed prominent text block")
        check(parse_map["formulas"] and all(formula["latex"] is None for formula in parse_map["formulas"]),
              "formula candidates retain original text and null LaTeX")
        check(set(pdf_parse.contract_fields(case)).issubset(result) and result["case_id"] == "synthetic-selftest",
              "result.json contains case_id and every output_contract field")
        check(result["status"] == "success" and not result["unresolved_contract_fields"],
              "fully resolved synthetic run has a truthful success status")
        errors = verify_parse.verify(outdir, CASE_FILE)
        check(errors == [], "independent verifier accepts exact structure, provenance and coverage")

        # Negative test: a required field is emptied while success is falsely retained.
        result["title"] = None
        result["status"] = "success"
        result["unresolved_contract_fields"] = []
        parse_map["run_status"]["status"] = "success"
        pdf_parse.write_json(outdir / "result.json", result)
        pdf_parse.write_json(outdir / "parse-map.json", parse_map)
        negative_errors = verify_parse.verify(outdir, CASE_FILE)
        check(any("unresolved empty contract field 'title'" in error for error in negative_errors),
              "verifier rejects an unresolved empty field dishonestly marked success")

    print("SELFTEST PASS: {} checks; all temporary outputs removed".format(checks))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("SELFTEST FAIL: {}: {}".format(type(exc).__name__, exc), file=sys.stderr)
        raise
