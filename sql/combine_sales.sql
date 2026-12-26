-- Join the five official files (1990 to 2026) into one table, and tidy the columns.
-- union_by_name lines the columns up by name, because only the newer files have "remaining_lease".
CREATE OR REPLACE TABLE sales AS
SELECT
    CAST(substr(month, 1, 4) AS INTEGER)                    AS year,
    CAST(substr(month, 6, 2) AS INTEGER)                    AS month,
    town,
    trim(street_name)                                       AS street_name,
    trim(block)                                             AS block,
    replace(flat_type, 'MULTI-GENERATION', 'MULTI GENERATION') AS flat_type,
    -- "10 TO 12" becomes the middle floor, 11
    (CAST(substr(storey_range, 1, 2) AS INTEGER)
     + CAST(right(storey_range, 2) AS INTEGER)) / 2.0       AS floor_level,
    CAST(floor_area_sqm AS DOUBLE)                          AS floor_area_sqm,
    CAST(lease_commence_date AS INTEGER)                    AS lease_start,
    CAST(resale_price AS DOUBLE)                            AS price
FROM read_csv('raw/Resale*.csv', union_by_name = true, all_varchar = true);
