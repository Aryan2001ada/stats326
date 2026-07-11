-- The exceptions mart: union of Rules A-D (SPEC.md §3), LEFT JOINed to
-- conformed_exception_resolutions for owner/status (SPEC.md §5.4: joined
-- in, never derived), with aging bucketed per SPEC.md §3.6.
--
-- Firewall (CLAUDE.md, gate v0.4): the four rule_x models never reference
-- exception_resolutions -- only this final aggregation step may. The
-- LEFT JOIN is deliberate: a flag with no matching resolution row still
-- appears here (owner/status coalesced to a safe default) rather than
-- being silently dropped, so a rule bug that flags something with no
-- resolution row stays visible instead of vanishing behind an INNER JOIN.

with unioned as (
    select record_id, rule, fault_type, subtype, supplier_id, detected_date, dollar_at_risk
    from {{ ref('rule_a_orphaned_reference') }}
    union all
    select record_id, rule, fault_type, subtype, supplier_id, detected_date, dollar_at_risk
    from {{ ref('rule_b_tolerance') }}
    union all
    select record_id, rule, fault_type, subtype, supplier_id, detected_date, dollar_at_risk
    from {{ ref('rule_c_duplicate') }}
    union all
    select record_id, rule, fault_type, subtype, supplier_id, detected_date, dollar_at_risk
    from {{ ref('rule_d_cutoff') }}
),

resolved as (
    select
        u.record_id,
        u.rule,
        u.fault_type,
        u.subtype,
        u.supplier_id,
        u.detected_date,
        u.dollar_at_risk,
        coalesce(r.owner, 'unassigned') as owner,
        r.cleared_date,
        coalesce(
            date_diff('day', u.detected_date, r.cleared_date),
            date_diff('day', u.detected_date, cast('{{ var("report_date") }}' as date))
        ) as age_days,
        coalesce(case when r.cleared_date is null then 'open' else 'cleared' end, 'open') as status
    from unioned u
    left join {{ ref('conformed_exception_resolutions') }} r
        on u.record_id = r.exception_key
)

select
    record_id,
    rule,
    fault_type,
    subtype,
    supplier_id,
    detected_date,
    dollar_at_risk,
    owner,
    cleared_date,
    status,
    age_days,
    case
        when age_days <= 30 then '0-30'
        when age_days <= 60 then '31-60'
        when age_days <= 90 then '61-90'
        else '90+'
    end as aging_bucket
from resolved
