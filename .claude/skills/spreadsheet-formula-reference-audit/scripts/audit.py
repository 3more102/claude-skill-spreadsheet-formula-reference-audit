#!/usr/bin/env python3
"""Audit explicit normalized workbook cell dependencies; never evaluate formulas."""
import argparse
import json
import os
import re
import stat
import sys

MAX_BYTES = 2_000_000
MAX_CELLS = 20_000
MAX_EDGES = 80_000
MAX_SHEETS = 500
MAX_FINDINGS = 100
ADDRESS = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,6})\Z")


class Invalid(ValueError):
    pass


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Invalid("duplicate JSON object key")
        result[key] = value
    return result


def invalid_constant(_value):
    raise Invalid("nonfinite JSON constant")


def load(path):
    # Read only a caller-selected finite regular file. Do not follow a leaf symlink.
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    if os.path.islink(path):
        raise Invalid("input must be a regular file, not a symlink")
    with os.fdopen(os.open(path, flags), "rb") as src:
        if not stat.S_ISREG(os.fstat(src.fileno()).st_mode):
            raise Invalid("input must be a regular file")
        raw = src.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise Invalid("input byte limit exceeded")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                          parse_constant=invalid_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise Invalid("invalid UTF-8 JSON or excessive nesting") from None


def shape(obj, keys, label):
    if type(obj) != dict or set(obj) != set(keys):
        raise Invalid(label + " has unsupported or missing fields")


def array(obj, limit, label):
    if type(obj) != list or len(obj) > limit:
        raise Invalid(label + " must be an array within its size limit")
    return obj


def sheet_name(value):
    if (type(value) != str or not 1 <= len(value) <= 100
            or not value.strip() or any(not c.isprintable() for c in value)):
        raise Invalid("sheet name must be a nonblank printable string (1–100 characters)")
    return value


def address(value):
    match = ADDRESS.fullmatch(value) if type(value) == str else None
    if not match:
        raise Invalid("cell address must be canonical uppercase A1 notation")
    column = 0
    for c in match[1]:
        column = column * 26 + ord(c) - ord("A") + 1
    if column > 16384 or int(match[2]) > 1048576:
        raise Invalid("cell address exceeds supported grid")
    return value


def reference(obj):
    shape(obj, ("sheet", "cell"), "reference")
    return sheet_name(obj["sheet"]), address(obj["cell"])


def components(graph):
    """Iterative Kosaraju SCC; O(V+E), no recursion limit on dependency depth."""
    seen, order = set(), []
    for start in graph:
        if start in seen:
            continue
        seen.add(start)
        stack = [(start, iter(graph[start]))]
        while stack:
            node, edges = stack[-1]
            target = next(edges, None)
            if target is None:
                order.append(node)
                stack.pop()
            elif target not in seen:
                seen.add(target)
                stack.append((target, iter(graph[target])))
    reverse = {v: [] for v in graph}
    for node, edges in graph.items():
        for target in edges:
            reverse[target].append(node)
    seen.clear()
    for start in reversed(order):
        if start in seen:
            continue
        part, stack = [], [start]
        seen.add(start)
        while stack:
            node = stack.pop()
            part.append(node)
            for target in reverse[node]:
                if target not in seen:
                    seen.add(target)
                    stack.append(target)
        yield sorted(part)


def audit(doc):
    shape(doc, ("schema", "sheets", "cells"), "manifest")
    if doc["schema"] != "formula-references-v1":
        raise Invalid("unsupported manifest schema")
    sheets = array(doc["sheets"], MAX_SHEETS, "sheets")
    rows = array(doc["cells"], MAX_CELLS, "cells")
    if not sheets or not rows:
        raise Invalid("sheet and cell inventories must be nonempty")
    sheet_positions, cell_positions, parsed = {}, {}, []
    findings, counts = [], {}
    total = 0

    def issue(code, **details):
        counts[code] = counts.get(code, 0) + 1
        if len(findings) < MAX_FINDINGS:
            findings.append({"code": code, **details})

    for i, name in enumerate(sheets, 1):
        name = sheet_name(name)
        if name in sheet_positions:
            issue("duplicate_sheet", sheet_index=i, first_index=sheet_positions[name])
        else:
            sheet_positions[name] = i

    for i, row in enumerate(rows, 1):
        shape(row, ("sheet", "cell", "kind", "references"), "cell record")
        key = sheet_name(row["sheet"]), address(row["cell"])
        kind = row["kind"]
        if type(kind) != str or kind not in ("literal", "blank", "formula"):
            raise Invalid("unsupported cell kind")
        refs = array(row["references"], MAX_EDGES, "references")
        total += len(refs)
        if total > MAX_EDGES:
            raise Invalid("total reference limit exceeded")
        if kind != "formula" and refs:
            raise Invalid("only formula cells may declare references")
        if key[0] not in sheet_positions:
            issue("undeclared_cell_sheet", cell_index=i)
        cell_positions.setdefault(key, []).append(i)
        if len(cell_positions[key]) > 1:
            issue("duplicate_cell", cell_index=i, first_index=cell_positions[key][0])
        parsed.append((key, kind, [reference(ref) for ref in refs]))

    # Ambiguous source/targets cannot participate in a defensible cycle decision.
    formulas = {i: [] for i, (key, kind, _) in enumerate(parsed, 1)
                if kind == "formula" and len(cell_positions[key]) == 1
                and key[0] in sheet_positions}
    checked = 0
    for i, (key, kind, refs) in enumerate(parsed, 1):
        seen = set()
        for j, target in enumerate(refs, 1):
            if target in seen:
                issue("duplicate_reference", cell_index=i, reference_index=j)
                continue
            seen.add(target)
            if target[0] not in sheet_positions:
                issue("unknown_reference_sheet", cell_index=i, reference_index=j)
                continue
            matches = cell_positions.get(target, [])
            if not matches:
                issue("missing_reference_cell", cell_index=i, reference_index=j)
                continue
            if len(matches) != 1:
                issue("ambiguous_reference_cell", cell_index=i, reference_index=j)
                continue
            if i not in formulas:
                continue
            checked += 1
            if matches[0] in formulas:
                formulas[i].append(matches[0])

    for part in sorted(components(formulas), key=lambda p: p[0]):
        if len(part) > 1:
            # A component is not an ordered cycle path.
            issue("formula_cycle_component", component_size=len(part),
                  cell_indices=part[:MAX_FINDINGS])
        elif part[0] in formulas[part[0]]:
            issue("formula_self_cycle", cell_index=part[0])
    count = sum(counts.values())
    report = {
        "status": "FAIL" if count else "PASS",
        "scope": "supplied normalized manifest only",
        "sheets_declared": len(sheets),
        "cell_records": len(rows),
        "formula_records": sum(kind == "formula" for _, kind, _ in parsed),
        "references_declared": total,
        "unique_formula_references_resolved": checked,
        "findings_total": count,
        "findings_by_code": counts,
        "findings_truncated": count > len(findings),
        "findings": findings,
    }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="caller-selected local normalized JSON file")
    args = parser.parse_args()
    try:
        report = audit(load(args.manifest))
    except (Invalid, OSError, ValueError, RecursionError) as exc:
        # Do not emit OS exception paths, input values or JSON source excerpts.
        detail = str(exc) if isinstance(exc, Invalid) else "cannot read or parse input"
        print(json.dumps({"status": "INVALID", "reason": detail}, sort_keys=True))
        return 2
    print(json.dumps(report, sort_keys=True, indent=2))
    return 1 if report["findings_total"] else 0


if __name__ == "__main__":
    sys.exit(main())
