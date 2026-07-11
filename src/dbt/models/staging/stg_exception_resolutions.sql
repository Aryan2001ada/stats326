-- cleared_date arrives already typed as DATE by read_csv_auto -- empty
-- cells are inferred as NULL directly, so no nullif() is needed (or safe:
-- comparing a DATE column to '' fails at bind time, not row-evaluation
-- time).
select
    exception_key,
    owner,
    cleared_date
from {{ source('raw', 'exception_resolutions') }}
