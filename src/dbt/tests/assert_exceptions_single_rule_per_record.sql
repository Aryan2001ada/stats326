-- Rule sanity: no record_id should be flagged by more than one rule.
-- Each fault pool in src/generate.py is sampled without replacement from
-- a shared pool, so every seeded line belongs to exactly one fault
-- category by construction -- this is a regression guard on that
-- invariant, not a check against ground truth.

select record_id, count(distinct rule) as rule_count
from {{ ref('fct_exceptions') }}
group by record_id
having count(distinct rule) > 1
