-- Payments and the alerts raised on them. Timestamps are UTC, 'YYYY-MM-DD HH:MM:SS'.

CREATE TABLE IF NOT EXISTS merchants (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    category    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cards (
    id          INTEGER PRIMARY KEY,
    masked_pan  TEXT NOT NULL UNIQUE,      -- e.g. 4149 **** **** 0042
    country     TEXT NOT NULL              -- ISO code of the issuing country
);

CREATE TABLE IF NOT EXISTS transactions (
    id          INTEGER PRIMARY KEY,
    ts          TEXT NOT NULL,
    card_id     INTEGER NOT NULL REFERENCES cards(id),
    merchant_id INTEGER NOT NULL REFERENCES merchants(id),
    amount      REAL NOT NULL CHECK (amount > 0),
    currency    TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('approved', 'declined')),
    ip_country  TEXT NOT NULL              -- country of the payer's IP address
);

CREATE INDEX IF NOT EXISTS idx_tx_card_ts ON transactions(card_id, ts);
CREATE INDEX IF NOT EXISTS idx_tx_ts ON transactions(ts);

CREATE TABLE IF NOT EXISTS alerts (
    id              INTEGER PRIMARY KEY,
    rule            TEXT NOT NULL,
    transaction_id  INTEGER NOT NULL REFERENCES transactions(id),
    card_id         INTEGER NOT NULL REFERENCES cards(id),
    details         TEXT NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (rule, transaction_id)          -- re-running the checks never duplicates an alert
);
