# B1 — Exceptions & Efficiency Suite

Synthetic procure-to-pay (P2P) and point-of-sale dataset for a generic NZ
retail/FMCG business, seeded with 50 known exceptions across four fault
categories (cut-off timing, price tolerance variance, duplicate invoice,
orphaned reference). A DuckDB + dbt pipeline detects these exceptions via
rule-based logic; a Power BI dashboard will operate as a reviewer
workflow tool. Headline metric: precision/recall of each detection rule
against the seeded ground truth.

Full requirements: [`SPEC.md`](./SPEC.md). Working conventions for this
repo: [`CLAUDE.md`](./CLAUDE.md). Session handoff notes: [`HANDOFF.md`](./HANDOFF.md).

## Status

Data generation and the dbt detection layer (staging → conformed →
exceptions mart, Rules A–D) are built. Scoring script and Power BI
dashboard are not yet built — see SPEC.md §7 "Open Items for Next
Session" and `HANDOFF.md` for what's next.

## Layout

```
/data     generated CSVs (source tables + ground truth) — committed, reproducible
/src      generator (generate.py) and the dbt project (dbt/)
/output   run artifacts: generation summary, DuckDB warehouse, exceptions summary
SPEC.md   source of truth for schema, fault taxonomy, and acceptance thresholds
CLAUDE.md working conventions for this repo
HANDOFF.md latest session handoff -- read this first
```

## Regenerating the data

```
python3 src/generate.py
```

Deterministic (fixed seed) — reruns overwrite `/data` with byte-identical
output. See the printed summary for row counts and fault counts by type,
checked against SPEC.md §2.1. Verify with:
`python3 src/generate.py && git diff --exit-code data/`

## Building the dbt project

```
python3 -m venv .venv && source .venv/bin/activate
pip install -r src/dbt/requirements.txt
cd src/dbt && export DBT_PROFILES_DIR=. && dbt build && dbt docs generate
python3 print_exceptions_summary.py
```

Reads `/data` CSVs directly (no seed/load step), builds staging →
conformed → `marts/exceptions` (Rules A–D per SPEC.md §3, plus the
defensive unscored quantity-mismatch check), and runs all schema + rule-
sanity tests. Warehouse and generated docs land in `/output` and
`src/dbt/target/` respectively (both gitignored, regenerable). Ground
truth is never a dbt source — see CLAUDE.md.
