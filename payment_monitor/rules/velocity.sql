-- Too many approved payments on one card within an hour.
-- Alerts once, on the payment that reaches the limit.
WITH approved AS (
    SELECT id, card_id,
           COUNT(*) OVER (
               PARTITION BY card_id
               ORDER BY unixepoch(ts)
               RANGE BETWEEN :velocity_window_seconds PRECEDING AND CURRENT ROW
           ) AS payments_in_window,
           SUM(amount) OVER (
               PARTITION BY card_id
               ORDER BY unixepoch(ts)
               RANGE BETWEEN :velocity_window_seconds PRECEDING AND CURRENT ROW
           ) AS amount_in_window
    FROM transactions
    WHERE status = 'approved'
)
SELECT id      AS transaction_id,
       card_id AS card_id,
       printf('%d approved payments (%.2f total) within %d minutes',
              payments_in_window, amount_in_window, :velocity_window_seconds / 60) AS details
FROM approved
WHERE payments_in_window = :velocity_count;
