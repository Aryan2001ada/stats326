-- Rule D -- Cut-off Timing Breach (SPEC.md §3.5): flags when the
-- accounting period implied by invoice_date doesn't match the linked
-- gl_extract.period.

with invoices as (
    select
        invoice_line_id,
        invoice_id,
        supplier_id,
        invoice_date,
        invoice_period
    from {{ ref('conformed_supplier_invoices') }}
),

gl as (
    select
        source_doc_id,
        gl_period,
        debit_amount
    from {{ ref('conformed_gl_extract') }}
    where source_doc_type = 'AP_INVOICE'
)

select
    i.invoice_line_id as record_id,
    'D'                as rule,
    'cutoff_timing'    as fault_type,
    case when g.gl_period > i.invoice_period then 'gl_period_plus1' else 'gl_period_minus1' end as subtype,
    i.supplier_id,
    i.invoice_date     as detected_date,
    g.debit_amount     as dollar_at_risk,
    i.invoice_period,
    g.gl_period
from invoices i
inner join gl g on g.source_doc_id = i.invoice_id
where g.gl_period <> i.invoice_period
