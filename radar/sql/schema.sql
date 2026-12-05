CREATE DATABASE IF NOT EXISTS radar;

CREATE TABLE IF NOT EXISTS radar.watchlist
(
    package String,
    category String
)
ENGINE = MergeTree
ORDER BY (package);

CREATE TABLE IF NOT EXISTS radar.downloads_daily
(
    package String,
    date Date,
    downloads UInt64,
    ci_downloads Nullable(UInt64),
    nonci_downloads Nullable(UInt64),
    source String,
    loaded_at DateTime
)
ENGINE = ReplacingMergeTree(loaded_at)
ORDER BY (package, date);

CREATE VIEW IF NOT EXISTS radar.downloads_share_daily AS
SELECT package, date,
       toFloat64(downloads) / greatest(toFloat64(sum(downloads) OVER (PARTITION BY date)), 1.0) * 1000000 AS share_ppm
FROM radar.downloads_daily FINAL;

CREATE TABLE IF NOT EXISTS radar.forecasts
(
    run_id String,
    package String,
    made_at DateTime,
    cutoff_date Date,
    target_date Date,
    model String,
    q10 Float64,
    q50 Float64,
    q90 Float64,
    q95 Float64,
    kind LowCardinality(String),
    q05 Float64,
    q99 Float64
)
ENGINE = MergeTree
ORDER BY (run_id, package, target_date);

CREATE TABLE IF NOT EXISTS radar.critic_verdicts
(
    run_id String,
    package String,
    verdict String,
    reason String,
    made_at DateTime
)
ENGINE = MergeTree
ORDER BY (run_id, package);

CREATE TABLE IF NOT EXISTS radar.briefings
(
    run_id String,
    made_at DateTime,
    content String
)
ENGINE = MergeTree
ORDER BY (run_id);

CREATE TABLE IF NOT EXISTS radar.devrel_actions
(
    run_id String,
    package String,
    action String,
    priority String,
    reasoning String,
    status String,
    decided_at DateTime
)
ENGINE = MergeTree
ORDER BY (run_id, package);

CREATE TABLE IF NOT EXISTS radar.backtest_results
(
    run_id String,
    package String,
    cutoff_date Date,
    mae Float64,
    wape Float64,
    coverage_q10_q90 Float64,
    model String,
    baseline_wape Float64,
    n_days UInt16
)
ENGINE = MergeTree
ORDER BY (run_id, package);

CREATE TABLE IF NOT EXISTS radar.runs
(
    run_id String,
    started_at DateTime,
    finished_at Nullable(DateTime),
    trigger String,
    plan String,
    status String,
    langfuse_trace_id String,
    cost_usd Nullable(Float64)
)
ENGINE = MergeTree
ORDER BY (run_id);

CREATE TABLE IF NOT EXISTS radar.universe
(
    package String,
    downloads_30d UInt64,
    rank UInt32,
    snapshot_date Date
)
ENGINE = MergeTree
ORDER BY (snapshot_date, rank, package);

CREATE TABLE IF NOT EXISTS radar.downloads_ci_daily
(
    package String,
    date Date,
    ci_downloads UInt64,
    nonci_downloads UInt64,
    unknown_downloads UInt64,
    loaded_at DateTime
)
ENGINE = ReplacingMergeTree(loaded_at)
ORDER BY (package, date);

CREATE TABLE IF NOT EXISTS radar.concentration
(
    package String,
    window String,
    since Date,
    until Date,
    total UInt64,
    n_countries UInt64,
    top_country String,
    top_country_share Float64,
    top_installer String,
    top_installer_share Float64,
    top_version String,
    top_version_share Float64,
    loaded_at DateTime
)
ENGINE = ReplacingMergeTree(loaded_at)
ORDER BY (package, window, since, until);
ALTER TABLE radar.critic_verdicts ADD COLUMN IF NOT EXISTS confidence Float64;
ALTER TABLE radar.critic_verdicts ADD COLUMN IF NOT EXISTS evidence String;
ALTER TABLE radar.critic_verdicts ADD COLUMN IF NOT EXISTS rule_verdict String;
ALTER TABLE radar.devrel_actions ADD COLUMN IF NOT EXISTS card String;
ALTER TABLE radar.devrel_actions ADD COLUMN IF NOT EXISTS trace_id String;
ALTER TABLE radar.devrel_actions ADD COLUMN IF NOT EXISTS created_at DateTime;
ALTER TABLE radar.devrel_actions ADD COLUMN IF NOT EXISTS decided_by String;
ALTER TABLE radar.devrel_actions ADD COLUMN IF NOT EXISTS critic_verdict String;
