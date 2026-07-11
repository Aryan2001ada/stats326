-- The exceptions mart: union of Rules A-D (SPEC.md §3), left-joined to
-- conformed_exception_resolutions for owner/status (SPEC.md §5.4: joined
-- in, never derived), with aging bucketed per SPEC.md §3.6.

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
        r.owner,
        r.cleared_date,
        coalesce(
            date_diff('day', u.detected_date, r.cleared_date),
            date_diff('day', u.detected_date, cast('{{ var("report_date") }}' as date))
        ) as age_days,
        case when r.cleared_date is null then 'open' else 'cleared' end as status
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
