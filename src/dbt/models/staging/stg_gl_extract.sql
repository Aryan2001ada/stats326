select
    gl_entry_id,
    cast(posting_date as date)        as posting_date,
    period,
    cast(account_code as varchar)     as account_code,
    account_name,
    cost_centre,
    cast(debit_amount as decimal(10,2))  as debit_amount,
    cast(credit_amount as decimal(10,2)) as credit_amount,
    source_doc_type,
    nullif(source_doc_id, '')         as source_doc_id
from {{ source('raw', 'gl_extract') }}
