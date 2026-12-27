# Spreadsheet Formula Reference Audit — Claude Code skill

Find missing spreadsheet dependency targets, ambiguous cell declarations, duplicate inventory entries and circular formula components before interpreting a model. This is an original deterministic, offline helper for an **explicit normalized manifest**, not an XLSX parser or formula evaluator.

## Install / invoke

Clone or download this repository, then copy `.claude/skills/spreadsheet-formula-reference-audit` into your project's `.claude/skills/` directory (or your own `~/.claude/skills/` directory for personal use). Keep the entire folder, including scripts/references. Claude Code can select the skill when relevant, or type:

```
/spreadsheet-formula-reference-audit examples/clean.json
```

If the installed skill is not detected, see the [official Claude Code skills documentation](https://code.claude.com/docs/en/skills). No Claude Code runtime or XLSX export library is required to run the helper independently.

## Run the included synthetic examples (Python 3.9+)

From the repository root:

```sh
python3 .claude/skills/spreadsheet-formula-reference-audit/scripts/audit.py examples/clean.json
python3 .claude/skills/spreadsheet-formula-reference-audit/scripts/audit.py examples/conflicts.json
python3 -m unittest discover -s tests -v
```

Exit 0: manifest-only pass. Exit 1: detected issues. Exit 2: invalid or unreadable input. Results use original input record positions and resource counts without revealing actual sheet names or cell addresses. No file mutation or network access. Input is bounded; formula references must be normalized to individual cells, and intended blanks must be declared. The helper does not evaluate Excel expressions, resolve workbook formulas, infer missing dependencies, verify exported data, execute macros, or establish model correctness. See [manifest specification](.claude/skills/spreadsheet-formula-reference-audit/references/manifest.md).

The examples and tests are synthetic; evidence is actual native Python subprocess testing of the CLI, not proof of live Claude Code invocation or Excel equivalence.
