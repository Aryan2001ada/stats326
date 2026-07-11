-- Rule sanity: every row rule_d_cutoff flags must really have a period
-- mismatch between invoice_period and gl_period (SPEC.md §3.5).

select *
from {{ ref('rule_d_cutoff') }}
where invoice_period = gl_period
