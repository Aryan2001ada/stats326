-- Rule sanity: every exception_resolutions.exception_key must resolve to
-- either an invoice_line_id or a gl_entry_id (SPEC.md §2.3 grain
-- convention), independent of ground_truth_faults.csv.

select er.*
from {{ ref('conformed_exception_resolutions') }} er
where er.exception_key not in (
    select invoice_line_id from {{ ref('conformed_supplier_invoices') }}
    union
    select gl_entry_id from {{ ref('conformed_gl_extract') }}
)
