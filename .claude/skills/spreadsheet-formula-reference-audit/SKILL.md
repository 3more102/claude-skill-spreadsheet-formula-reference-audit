---
name: spreadsheet-formula-reference-audit
description: Check an explicitly normalized spreadsheet cell inventory and formula-reference graph for missing or ambiguous targets, duplicate declarations and circular dependencies before reviewing a model. Use for supplied local dependency manifests, not for evaluating formulas or directly parsing workbook files.
---
# Spreadsheet formula reference audit

Use this read-only audit when the user needs to determine whether declared spreadsheet formula references can resolve and whether their formula dependency graph has circular components.

1. Confirm the caller has a normalized JSON manifest and has declared the intended workbook scope. Read `references/manifest.md` for exact input and result semantics. If only an XLSX or raw formula is supplied, explain that an appropriate extractor must first enumerate cells and resolved references; do not invent dependencies. Explicitly identify unsupported dynamic, external, range or named references before calling the helper. Do not treat an omitted dependency as absence of a dependency.
2. Run `python3 <this-skill-directory>/scripts/audit.py <caller-selected-manifest.json>`. Do not execute workbook macros or formulas. Do not upload workbook data. The helper emits numeric record positions, not cell contents or sheet labels.
3. Exit 0 means no findings in this supplied graph; exit 1 means findings; exit 2 means invalid input or unreadable data. Explain the observed finding categories and use the input positions locally, only as needed. A strongly connected component is a set of mutually dependent formula cells, not an ordered cycle path. Duplicate declarations can make dependency checks incomplete.
4. Explain coverage limitations: this is not an Excel-compatible parser, calculation engine, spreadsheet correctness proof, or a guarantee that the exported graph includes every real formula dependency. Do not modify workbook or manifest unless separately requested.

Do not read unrelated workbooks or attempt to resolve external links. Keep the audit scoped to the requested model.
