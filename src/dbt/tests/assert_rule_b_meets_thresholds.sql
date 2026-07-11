-- Rule sanity: every row rule_b_tolerance flags must actually satisfy
-- BOTH SPEC.md §3.3 conditions (>2% AND >$20). Guards against someone
-- loosening the model's WHERE clause without updating this invariant.
-- Does not touch ground_truth_faults.csv.

select *
from {{ ref('rule_b_tolerance') }}
where not (pct_variance > 0.02 and dollar_variance > 20)
