{{ config(materialized='table') }}

/*
  Fact: fact_card_authorizations
  Grain: Exactly one row per card authorization attempt.
  Type: Transactional Fact Table.
  Purpose: Connects payment measurements (minor and scaled amounts) to
           surrogate foreign keys from dimensions, with point-in-time
           customer KYC resolution.
*/


WITH raw_authorizations AS (
    SELECT * FROM {{ ref('stg_silver_authorizations') }}
)

SELECT
md5(a.authorization_id) AS authorization_key,
a.authorization_id,  cust.customer_key, m.merchant_key, c.currency_key, a.auth_amount_minor,
(cast(a.auth_amount_minor as double) / power(10, c.currency_exponent)) AS auth_amount_scaled,
a.auth_status, cast(a.authorized_at as timestamp) AS authorized_at,
current_timestamp AS created_at
FROM raw_authorizations a

LEFT JOIN {{ ref('dim_currencies') }} c ON a.currency_code = c.currency_code
LEFT JOIN {{ ref('dim_merchants') }} m ON a.merchant_id = m.merchant_id
LEFT JOIN {{ ref('dim_customers') }} cust ON a.customer_id = cust.customer_id
AND cast(a.authorized_at as timestamp) >= cust.valid_from AND (cast(a.authorized_at as timestamp) < cust.valid_to OR cust.valid_to IS NULL)
