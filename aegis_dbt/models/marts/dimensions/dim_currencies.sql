{{ config(materialized='table') }}

/*
  Dimension: dim_currencies
  Grain: Exactly one row per supported ISO-4217 currency.
  Purpose: Governs minor-unit exponent scaling and zero-decimal handling
           for all downstream financial reconciliation facts.
*/

WITH raw_currencies AS (
SELECT 'EUR' AS currency_code, 'Euro' AS currency_name, 2 AS currency_exponent, 'Cent' AS subdivision_name
UNION ALL SELECT 'USD', 'US Dollar', 2, 'Cent'
UNION ALL SELECT 'GBP', 'British Pound', 2, 'Penny'
UNION ALL SELECT 'JPY', 'Japanese Yen', 0, 'Yen'
UNION ALL SELECT 'BHD', 'Bahraini Dinar', 3, 'Fils'
)
SELECT
    md5(currency_code) AS currency_key,
    currency_code,
    currency_name,
    currency_exponent,
    subdivision_name,
    CASE WHEN currency_exponent = 0 THEN TRUE ELSE FALSE END AS is_zero_decimal,
    current_timestamp AS created_at
FROM raw_currencies
