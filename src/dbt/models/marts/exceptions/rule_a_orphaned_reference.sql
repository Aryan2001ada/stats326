-- Rule A -- Orphaned Reference (SPEC.md §3.2). Three sub-checks unioned:
-- bad po_id, invoiced with no GRN as of the invoice date, and a GL entry
-- with no matching invoice.

with invoices as (
    select * from {{ ref('conformed_supplier_invoices') }}
),

purchase_order_lines as (
    select * from {{ ref('conformed_purchase_orders') }}
),

goods_receipt_lines as (
    select * from {{ ref('conformed_goods_receipts') }}
),

gl as (
    select * from {{ ref('conformed_gl_extract') }}
),

bad_po_id as (
    select
        i.invoice_line_id as record_id,
        'A'                as rule,
        'orphaned_reference' as fault_type,
        'invoice_bad_po_id' as subtype,
        i.supplier_id,
        i.invoice_date     as detected_date,
        i.total_incl_gst   as dollar_at_risk
    from invoices i
    left join purchase_order_lines p
        on i.po_id = p.po_id and i.po_line_id = p.po_line_id
    where p.po_line_id is null
),

invoiced_before_grn as (
    select
        i.invoice_line_id as record_id,
        'A'                as rule,
        'orphaned_reference' as fault_type,
        'invoice_before_grn' as subtype,
        i.supplier_id,
        i.invoice_date     as detected_date,
        i.total_incl_gst   as dollar_at_risk
    from invoices i
    inner join purchase_order_lines p
        on i.po_id = p.po_id and i.po_line_id = p.po_line_id
    left join goods_receipt_lines g
        on g.po_line_id = i.po_line_id and g.grn_date <= i.invoice_date
    where g.grn_id is null
),

gl_no_matching_invoice as (
    select
        gl.gl_entry_id     as record_id,
        'A'                as rule,
        'orphaned_reference' as fault_type,
        'gl_no_matching_invoice' as subtype,
        cast(null as varchar) as supplier_id,
        gl.posting_date    as detected_date,
        gl.debit_amount    as dollar_at_risk
    from gl
    left join invoices i on gl.source_doc_id = i.invoice_id
    where gl.source_doc_type = 'AP_INVOICE'
      and gl.source_doc_id is not null
      and i.invoice_id is null
)

select * from bad_po_id
union all
select * from invoiced_before_grn
union all
select * from gl_no_matching_invoice
