# B1 — Exceptions & Efficiency Suite

Synthetic procure-to-pay (P2P) and point-of-sale dataset for a generic NZ
retail/FMCG business, seeded with 50 known exceptions across four fault
categories (cut-off timing, price tolerance variance, duplicate invoice,
orphaned reference). A DuckDB + dbt pipeline will detect these exceptions
via rule-based logic; a Power BI dashboard will operate as a reviewer
workflow tool. Headline metric: precision/recall of each detection rule
against the seeded ground truth.

Full requirements: [`SPEC.md`](./SPEC.md). Working conventions for this
repo: [`CLAUDE.md`](./CLAUDE.md).

## Status

Data generation only (this session). dbt project, DuckDB build, scoring
script, and Power BI dashboard are not yet built — see SPEC.md §7 "Open
Items for Next Session."

## Layout

```
/data     generated CSVs (source tables + ground truth) — committed, reproducible
/src      generator and (later) dbt project / scoring scripts
/output   run artifacts: generation summaries, future dbt/scoring output
SPEC.md   source of truth for schema, fault taxonomy, and acceptance thresholds
CLAUDE.md working conventions for this repo
```

## Regenerating the data

```
python3 src/generate.py
```

Deterministic (fixed seed) — reruns overwrite `/data` with byte-identical
output. See the printed summary for row counts and fault counts by type,
checked against SPEC.md §2.1.
