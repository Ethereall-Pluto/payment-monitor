-- Payer's IP is in a different country than the card was issued in,
-- for a payment large enough to matter.
SELECT t.id      AS transaction_id,
       t.card_id AS card_id,
       printf('card from %s paid %.2f %s from an IP in %s',
              c.country, t.amount, t.currency, t.ip_country) AS details
FROM transactions t
JOIN cards c ON c.id = t.card_id
WHERE t.status = 'approved'
  AND t.ip_country <> c.country
  AND t.amount >= :mismatch_min_amount;
