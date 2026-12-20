-- CryptoRAG Agentic - relational database (SQLite)
-- Three tables linked by foreign keys:
--   cryptocurrencies (1) --< daily_prices (N)
--   cryptocurrencies (1) --< network_events (N)

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS network_events;
DROP TABLE IF EXISTS daily_prices;
DROP TABLE IF EXISTS cryptocurrencies;

-- Reference data: one row per cryptocurrency covered by the document corpus.
CREATE TABLE cryptocurrencies (
    id                  INTEGER PRIMARY KEY,
    symbol              TEXT    NOT NULL UNIQUE,          -- BTC, ETH, SOL
    name                TEXT    NOT NULL UNIQUE,
    launch_date         TEXT    NOT NULL,                 -- ISO date (YYYY-MM-DD)
    consensus_mechanism TEXT    NOT NULL,
    max_supply          REAL,                             -- NULL = no hard cap
    creator             TEXT    NOT NULL,
    block_time_seconds  REAL    NOT NULL,                 -- target block / slot time
    whitepaper_url      TEXT,
    market_pair         TEXT    NOT NULL                  -- Binance pair used for prices
);

-- Daily market data (Binance spot, quoted in USDT ~ USD), one row per day and asset.
CREATE TABLE daily_prices (
    id               INTEGER PRIMARY KEY,
    crypto_id        INTEGER NOT NULL REFERENCES cryptocurrencies(id),
    date             TEXT    NOT NULL,                    -- ISO date, UTC day
    open_usd         REAL    NOT NULL,
    high_usd         REAL    NOT NULL,
    low_usd          REAL    NOT NULL,
    close_usd        REAL    NOT NULL,
    volume_base      REAL    NOT NULL,                    -- traded quantity of the asset
    volume_usd       REAL    NOT NULL,                    -- traded value in USDT
    trades           INTEGER NOT NULL,                    -- number of trades
    UNIQUE (crypto_id, date),
    CHECK (low_usd <= high_usd)
);

-- Protocol upgrades, halvings, forks, outages, launches and regulatory / market events.
CREATE TABLE network_events (
    id              INTEGER PRIMARY KEY,
    crypto_id       INTEGER NOT NULL REFERENCES cryptocurrencies(id),
    event_date      TEXT    NOT NULL,                     -- ISO date (UTC)
    name            TEXT    NOT NULL,
    category        TEXT    NOT NULL CHECK (category IN
                        ('launch', 'upgrade', 'halving', 'fork', 'outage', 'regulation', 'market')),
    description     TEXT    NOT NULL,
    block_height    INTEGER,                              -- NULL when not applicable / unknown
    duration_hours  REAL,                                 -- outages only (approximate)
    source_url      TEXT    NOT NULL
);

CREATE INDEX idx_prices_crypto_date ON daily_prices (crypto_id, date);
CREATE INDEX idx_events_crypto_date ON network_events (crypto_id, event_date);
