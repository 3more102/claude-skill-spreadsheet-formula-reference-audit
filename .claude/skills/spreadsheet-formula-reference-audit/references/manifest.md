# Normalized manifest v1

Supply one UTF-8 JSON object with exactly `schema`, `sheets`, and `cells`. The schema string is `formula-references-v1`. Both inventories must be nonempty. Each sheet is a case-sensitive printable name. All names must be normalized by the extractor (for example, do not use differently cased names to mean the same sheet). Each cell record has exactly:

* `sheet`: declared sheet name.
* `cell`: canonical uppercase A1, e.g. A1 or XFD1048576; no dollar signs, ranges or whitespace.
* `kind`: literal, blank, or formula.
* `references`: array of objects, each containing exactly sheet and cell; must be empty for literal and blank.

Declare intentionally blank target cells explicitly. A dependency-free formula may have an empty array. An extractor must resolve ranges, aliases, names, absolute references and cross-sheet references to explicit normalized individual cell references in advance. The helper cannot establish extraction completeness. Do not silently omit dynamic (e.g., INDIRECT), external workbook, unresolved range or named dependencies; disclose them and limit any conclusion. No workbook content, formulas, macros, values or files other than this single manifest are accepted.

Duplicate reference entries are reported as inventory defects, not necessarily formula errors (two occurrences of the same cell in Excel may be valid; export each target once). Unknown sheet and absent cell are different findings; ambiguous cell identities do not participate in a definitive cycle analysis. Cycles use only resolved formula-to-formula edges from unique source and target records. Each multi-node strongly connected component is one finding with sorted 1-based input cell indices (first 100), independent of graph traversal order; self-loop singleton is a separate finding. An SCC can include multiple cycle paths, and its member list is not an ordered cycle. Components with multiple nodes may contain self-loops without an extra self-loop finding.

All positions are 1-based; reference indices are local to a cell record. Counts cover all findings, but only the first 100 finding records are printed. `unique_formula_references_resolved` counts distinct declared references from unambiguous formula records to unambiguous existing targets, including blank and literal. Duplicates, unknown sheet/cell and ambiguity prevent a full positive assessment. PASS indicates no detected issues only within the supplied manifest. FAIL means at least one finding. INVALID (exit 2) means the document or file is unusable.

Bounds: 2,000,000 bytes, 500 sheets, 20,000 cell records, 80,000 references total, names 1–100 printable characters, A1 grid through XFD1048576. The helper reads only a selected regular local file, rejects a leaf symlink, and does not assume an adversarial concurrent filesystem snapshot. No network or writes. JSON keys must be unique; nonfinite constants are rejected.
