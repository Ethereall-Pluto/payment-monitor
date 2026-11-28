-- Payment far above what this merchant normally takes.
-- The baseline is the average approved payment at the merchant, excluding the
-- payment being checked, so one huge outlier does not hide itself.
WITH merchant_stats AS (
    SELECT merchant_id,
           SUM(amount) AS total,
           COUNT(*)    AS n
    FROM transactions
    WHERE status = 'approved'
    GROUP BY merchant_id
)
SELECT t.id      AS transaction_id,
       t.card_id AS card_id,
       printf('%.2f %s at %s is %.1fx the usual amount (%.2f)',
              t.amount, t.currency, m.name,
              t.amount / ((s.total - t.amount) / (s.n - 1)),
              (s.total - t.amount) / (s.n - 1)) AS details
FROM transactions t
JOIN merchant_stats s ON s.merchant_id = t.merchant_id
JOIN merchants m      ON m.id = t.merchant_id
WHERE t.status = 'approved'
  AND s.n > :min_history
  AND t.amount >= :high_amount_multiplier * ((s.total - t.amount) / (s.n - 1));
