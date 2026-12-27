import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".claude/skills/spreadsheet-formula-reference-audit/scripts/audit.py"


def cell(sheet="Model", addr="A1", kind="formula", refs=()):
    return {"sheet": sheet, "cell": addr, "kind": kind,
            "references": [{"sheet": s, "cell": a} for s, a in refs]}


def manifest(*rows, sheets=("Model",)):
    return {"schema": "formula-references-v1", "sheets": list(sheets), "cells": list(rows)}


class AuditCLI(unittest.TestCase):
    def run_path(self, path, code):
        proc = subprocess.run([sys.executable, str(SCRIPT), str(path)],
                              capture_output=True, text=True, timeout=12)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, "")
        result = json.loads(proc.stdout)
        self.assertEqual(result["status"], {0: "PASS", 1: "FAIL", 2: "INVALID"}[code])
        return result, proc.stdout

    def run_raw(self, value, code):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            path.write_bytes(value)
            before = hashlib.sha256(path.read_bytes()).digest()
            result = self.run_path(path, code)
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), before)
            return result

    def run_doc(self, value, code):
        return self.run_raw(json.dumps(value).encode(), code)[0]

    def test_clean_fixture(self):
        report, _ = self.run_path(ROOT / "examples/clean.json", 0)
        self.assertEqual(report["formula_records"], 3)
        self.assertEqual(report["unique_formula_references_resolved"], 4)

    def test_conflicts_fixture(self):
        report, raw = self.run_path(ROOT / "examples/conflicts.json", 1)
        self.assertEqual(report["findings_by_code"], {
            "duplicate_sheet": 1, "duplicate_cell": 1, "undeclared_cell_sheet": 1,
            "ambiguous_reference_cell": 1, "missing_reference_cell": 1,
            "unknown_reference_sheet": 1, "duplicate_reference": 1,
            "formula_cycle_component": 1, "formula_self_cycle": 1})
        self.assertNotIn("Inputs", raw)
        self.assertNotIn("B1", raw)
        self.assertEqual(report["findings_total"], 9)

    def test_no_formula(self):
        self.assertEqual(self.run_doc(manifest(cell(kind="literal")), 0)["formula_records"], 0)

    def test_constant_formula(self):
        self.run_doc(manifest(cell()), 0)

    def test_intentional_blank(self):
        report = self.run_doc(manifest(cell(refs=[("Model", "A2")]), cell(addr="A2", kind="blank")), 0)
        self.assertEqual(report["unique_formula_references_resolved"], 1)

    def test_missing_cell(self):
        self.assertEqual(self.run_doc(manifest(cell(refs=[("Model", "A2")])), 1)["findings_by_code"],
                         {"missing_reference_cell": 1})

    def test_missing_sheet(self):
        self.assertEqual(self.run_doc(manifest(cell(refs=[("Unknown", "A2")])), 1)["findings_by_code"],
                         {"unknown_reference_sheet": 1})

    def test_undeclared_cell_sheet(self):
        self.assertEqual(self.run_doc(manifest(cell(sheet="Other")), 1)["findings_by_code"],
                         {"undeclared_cell_sheet": 1})

    def test_case_sensitive_name(self):
        self.assertEqual(self.run_doc(manifest(cell(refs=[("model", "A1")])), 1)["findings_by_code"],
                         {"unknown_reference_sheet": 1})

    def test_unicode_sheet(self):
        self.run_doc(manifest(cell(sheet="Δοκιμή"), sheets=["Δοκιμή"]), 0)

    def test_duplicate_sheet(self):
        r = self.run_doc(manifest(cell(), sheets=["Model","Model"]), 1)
        self.assertEqual(r["findings"], [{"code":"duplicate_sheet","sheet_index":2,"first_index":1}])

    def test_duplicate_cell(self):
        r = self.run_doc(manifest(cell(),cell()), 1)
        self.assertEqual(r["findings"], [{"code":"duplicate_cell","cell_index":2,"first_index":1}])

    def test_ambiguous_target_not_cycle(self):
        r = self.run_doc(manifest(cell(refs=[("Model","A2")]),cell(addr="A2",refs=[("Model","A1")]),cell(addr="A2")), 1)
        self.assertEqual(r["findings_by_code"], {"duplicate_cell":1,"ambiguous_reference_cell":1})
        self.assertEqual(r["unique_formula_references_resolved"],0)

    def test_duplicate_edge(self):
        r = self.run_doc(manifest(cell(refs=[("Model","A2")]*2),cell(addr="A2",kind="literal")), 1)
        self.assertEqual(r["findings_by_code"], {"duplicate_reference":1})
        self.assertEqual(r["unique_formula_references_resolved"],1)

    def test_self_cycle(self):
        r = self.run_doc(manifest(cell(refs=[("Model","A1")])), 1)
        self.assertEqual(r["findings"], [{"code":"formula_self_cycle","cell_index":1}])

    def test_three_node_cycle(self):
        rows = [cell(addr=f"A{i}",refs=[("Model",f"A{1+i%3}")]) for i in (1,2,3)]
        r = self.run_doc(manifest(*rows),1)
        self.assertEqual(r["findings"], [{"code":"formula_cycle_component","component_size":3,"cell_indices":[1,2,3]}])

    def test_scc_not_ordered_path(self):
        rows = [cell(refs=[("Model","A3")]),cell(addr="A2",refs=[("Model","A1")]),cell(addr="A3",refs=[("Model","A2")])]
        r = self.run_doc(manifest(*rows),1)
        self.assertEqual(r["findings"][0]["cell_indices"],[1,2,3])

    def test_independent_components(self):
        rows=[cell(addr="A1",refs=[("Model","A2")]),cell(addr="A2",refs=[("Model","A1")]),
              cell(addr="A3",refs=[("Model","A3")]),cell(addr="A4",refs=[("Model","A2")])]
        r=self.run_doc(manifest(*rows),1)
        self.assertEqual(r["findings_by_code"],{"formula_cycle_component":1,"formula_self_cycle":1})

    def test_cross_sheet_cycle(self):
        r=self.run_doc(manifest(cell(refs=[("Other","A1")]),cell(sheet="Other",refs=[("Model","A1")]),sheets=["Model","Other"]),1)
        self.assertEqual(r["findings"][0]["component_size"],2)

    def test_diamond_acyclic(self):
        rows=[cell(refs=[("Model","A2"),("Model","A3")]),cell(addr="A2",refs=[("Model","A4")]),
              cell(addr="A3",refs=[("Model","A4")]),cell(addr="A4")]
        self.run_doc(manifest(*rows),0)

    def test_iterative_deep_chain(self):
        rows=[cell(addr=f"A{i}",refs=[("Model",f"A{i+1}")]) for i in range(1,2000)]
        rows.append(cell(addr="A2000"))
        self.assertEqual(self.run_doc(manifest(*rows),0)["unique_formula_references_resolved"],1999)

    def test_large_cycle_truncates_members_not_size(self):
        rows=[cell(addr=f"A{i}",refs=[("Model",f"A{1+i%150}")]) for i in range(1,151)]
        r=self.run_doc(manifest(*rows),1)
        self.assertEqual(r["findings"][0]["component_size"],150)
        self.assertEqual(len(r["findings"][0]["cell_indices"]),100)

    def test_findings_truncated(self):
        rows=[cell(addr=f"A{i}",refs=[("Missing","A1")]) for i in range(1,151)]
        r=self.run_doc(manifest(*rows),1)
        self.assertEqual(r["findings_total"],150)
        self.assertTrue(r["findings_truncated"])
        self.assertEqual(len(r["findings"]),100)

    def test_repeat_exact_output(self):
        r1, raw1=self.run_path(ROOT/"examples/conflicts.json",1)
        r2, raw2=self.run_path(ROOT/"examples/conflicts.json",1)
        self.assertEqual(raw1,raw2)

    def test_grid_upper_boundary(self):
        self.run_doc(manifest(cell(addr="XFD1048576")),0)

    def test_column_out_of_range(self):
        self.run_doc(manifest(cell(addr="XFE1")),2)

    def test_row_out_of_range(self):
        self.run_doc(manifest(cell(addr="A1048577")),2)

    def test_reference_range_not_supported(self):
        self.run_doc(manifest(cell(refs=[("Model","A1:B1")])),2)

    def test_absolute_reference_not_normalized(self):
        self.run_doc(manifest(cell(refs=[("Model","$A$1")])),2)

    def test_lowercase_cell(self):
        self.run_doc(manifest(cell(addr="a1")),2)

    def test_zero_padded_address(self):
        self.run_doc(manifest(cell(addr="A01")),2)

    def test_bad_reference_shape(self):
        row=cell()
        row["references"]=["Model!A1"]
        self.run_doc(manifest(row),2)

    def test_literal_references_invalid(self):
        self.run_doc(manifest(cell(kind="literal",refs=[("Model","A2")])),2)

    def test_blank_references_invalid(self):
        self.run_doc(manifest(cell(kind="blank",refs=[("Model","A2")])),2)

    def test_unknown_kind(self):
        self.run_doc(manifest(cell(kind="macro")),2)

    def test_incomplete_record(self):
        row=cell()
        del row["references"]
        self.run_doc(manifest(row),2)

    def test_extra_top_level(self):
        doc=manifest(cell())
        doc["workbook"]="confidential"
        self.run_doc(doc,2)

    def test_schema_mismatch(self):
        doc=manifest(cell())
        doc["schema"]="formula-references-v2"
        self.run_doc(doc,2)

    def test_empty_inventory(self):
        self.run_doc(manifest(),2)

    def test_blank_sheet_name(self):
        self.run_doc(manifest(cell(sheet=" "),sheets=[" "]),2)

    def test_control_sheet_name(self):
        self.run_doc(manifest(cell(sheet="A\n"),sheets=["A\n"]),2)

    def test_duplicate_json_key(self):
        self.run_raw(b'{"schema":"formula-references-v1","schema":"formula-references-v1"}',2)

    def test_nonfinite_json(self):
        self.run_raw(b'{"schema":NaN}',2)

    def test_invalid_utf8(self):
        self.run_raw(b"\xff",2)

    def test_excessive_nesting(self):
        self.run_raw(b"["*2000+b"]"*2000,2)

    def test_byte_limit(self):
        self.run_raw(b" "*2_000_001,2)

    def test_sheet_limit(self):
        self.run_doc(manifest(cell(),sheets=[f"S{i}" for i in range(501)]),2)

    def test_missing_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            report, raw=self.run_path(Path(tmp)/"nonexistent.json",2)
            self.assertNotIn(tmp,raw)

    def test_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_path(Path(tmp),2)

    def test_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            link=Path(tmp)/"link.json"
            try:
                link.symlink_to(ROOT/"examples/clean.json")
            except OSError:
                self.skipTest("symlinks unavailable")
            self.run_path(link,2)


if __name__ == "__main__":
    unittest.main()
