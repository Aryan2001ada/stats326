select
    *,
    strftime(invoice_date, '%Y-%m') as invoice_period
from {{ ref('stg_supplier_invoices') }}
