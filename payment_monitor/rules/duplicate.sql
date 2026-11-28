-- Same card, same merchant, same amount, charged twice within a short time:
-- usually a double click or a retry bug, and the customer will ask for a refund.
SELECT later.id      AS transaction_id,
       later.card_id AS card_id,
       printf('same %.2f %s charge at %s repeated after %d seconds (first: #%d)',
              later.amount, later.currency, m.name,
              unixepoch(later.ts) - unixepoch(earlier.ts), earlier.id) AS details
FROM transactions later
JOIN transactions earlier
  ON earlier.card_id     = later.card_id
 AND earlier.merchant_id = later.merchant_id
 AND earlier.amount      = later.amount
 AND earlier.id          < later.id
 AND unixepoch(later.ts) - unixepoch(earlier.ts) BETWEEN 0 AND :duplicate_window_seconds
JOIN merchants m ON m.id = later.merchant_id
WHERE later.status = 'approved'
  AND earlier.status = 'approved';
