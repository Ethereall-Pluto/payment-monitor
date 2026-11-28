-- Several declined attempts on one card in a short time: card testing or a
-- customer stuck at checkout. Alerts once, on the attempt that reaches the limit.
WITH declined AS (
    SELECT id, card_id, ts,
           COUNT(*) OVER (
               PARTITION BY card_id
               ORDER BY unixepoch(ts)
               RANGE BETWEEN :burst_window_seconds PRECEDING AND CURRENT ROW
           ) AS attempts_in_window
    FROM transactions
    WHERE status = 'declined'
)
SELECT id      AS transaction_id,
       card_id AS card_id,
       printf('%d declined attempts within %d minutes',
              attempts_in_window, :burst_window_seconds / 60) AS details
FROM declined
WHERE attempts_in_window = :burst_count;
