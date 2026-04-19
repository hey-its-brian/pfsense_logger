-- =============================================================================
-- pfsense_logger schema
-- Applied idempotently on app startup. All policy knobs are placeholders the
-- Python loader substitutes from env vars before executing.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS timescaledb;

-- ---------------------------------------------------------------------------
-- Firewall events (pfSense filterlog)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS firewall_events (
    time           TIMESTAMPTZ      NOT NULL,
    source_host    TEXT             NOT NULL,
    rule_number    INTEGER,
    sub_rule       INTEGER,
    anchor         TEXT,
    tracker        BIGINT,
    iface          TEXT,
    reason         TEXT,
    action         TEXT,
    direction      TEXT,
    ip_version     SMALLINT,
    protocol       TEXT,
    src_ip         INET,
    dst_ip         INET,
    src_port       INTEGER,
    dst_port       INTEGER,
    length         INTEGER,
    tcp_flags      TEXT,
    extra          JSONB            NOT NULL DEFAULT '{}'::jsonb
);

SELECT create_hypertable('firewall_events', 'time', if_not_exists => TRUE, chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS firewall_events_src_ip_time_idx ON firewall_events (src_ip, time DESC);
CREATE INDEX IF NOT EXISTS firewall_events_dst_ip_time_idx ON firewall_events (dst_ip, time DESC);
CREATE INDEX IF NOT EXISTS firewall_events_action_time_idx ON firewall_events (action, time DESC);

-- ---------------------------------------------------------------------------
-- DHCP events (ISC dhcpd on pfSense)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dhcp_events (
    time           TIMESTAMPTZ      NOT NULL,
    source_host    TEXT             NOT NULL,
    event_type     TEXT             NOT NULL,
    mac            TEXT,
    ip             INET,
    hostname       TEXT,
    iface          TEXT,
    extra          JSONB            NOT NULL DEFAULT '{}'::jsonb
);

SELECT create_hypertable('dhcp_events', 'time', if_not_exists => TRUE, chunk_time_interval => INTERVAL '7 days');

CREATE INDEX IF NOT EXISTS dhcp_events_mac_time_idx ON dhcp_events (mac, time DESC);
CREATE INDEX IF NOT EXISTS dhcp_events_ip_time_idx  ON dhcp_events (ip, time DESC);

-- ---------------------------------------------------------------------------
-- DNS events (Unbound query log; works for pfSense resolver and remote Pi-hole/Unbound)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dns_events (
    time           TIMESTAMPTZ      NOT NULL,
    source_host    TEXT             NOT NULL,
    resolver_tag   TEXT,
    client_ip      INET,
    qname          TEXT,
    qtype          TEXT,
    qclass         TEXT,
    rcode          TEXT,
    extra          JSONB            NOT NULL DEFAULT '{}'::jsonb
);

SELECT create_hypertable('dns_events', 'time', if_not_exists => TRUE, chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS dns_events_client_ip_time_idx ON dns_events (client_ip, time DESC);
CREATE INDEX IF NOT EXISTS dns_events_qname_time_idx     ON dns_events (qname, time DESC);

-- ---------------------------------------------------------------------------
-- Device registry (mutable, MAC-keyed)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS devices (
    mac              TEXT PRIMARY KEY,
    vendor           TEXT,
    current_ip       INET,
    current_hostname TEXT,
    first_seen       TIMESTAMPTZ NOT NULL,
    last_seen        TIMESTAMPTZ NOT NULL,
    label            TEXT,          -- user-assigned friendly name
    is_approved      BOOLEAN NOT NULL DEFAULT FALSE,
    notes            TEXT
);

CREATE TABLE IF NOT EXISTS device_ip_history (
    mac         TEXT NOT NULL,
    ip          INET NOT NULL,
    hostname    TEXT,
    first_seen  TIMESTAMPTZ NOT NULL,
    last_seen   TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (mac, ip)
);

-- ---------------------------------------------------------------------------
-- Anomalies
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS anomalies (
    id              BIGSERIAL PRIMARY KEY,
    time            TIMESTAMPTZ NOT NULL,
    rule            TEXT NOT NULL,
    severity        TEXT NOT NULL,      -- info | warn | alert
    subject         TEXT,               -- MAC or IP that triggered
    title           TEXT NOT NULL,
    details         JSONB NOT NULL DEFAULT '{}'::jsonb,
    acknowledged_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS anomalies_time_idx        ON anomalies (time DESC);
CREATE INDEX IF NOT EXISTS anomalies_rule_time_idx   ON anomalies (rule, time DESC);
CREATE INDEX IF NOT EXISTS anomalies_subject_idx     ON anomalies (subject);
CREATE INDEX IF NOT EXISTS anomalies_unacked_idx     ON anomalies (time DESC) WHERE acknowledged_at IS NULL;

-- ---------------------------------------------------------------------------
-- Continuous aggregates — these are the "kept forever" views.
-- ---------------------------------------------------------------------------
CREATE MATERIALIZED VIEW IF NOT EXISTS firewall_hourly
WITH (timescaledb.continuous) AS
SELECT
    time_bucket(INTERVAL '1 hour', time) AS bucket,
    src_ip,
    dst_ip,
    dst_port,
    protocol,
    action,
    COUNT(*)           AS event_count,
    COALESCE(SUM(length), 0) AS bytes_sum
FROM firewall_events
GROUP BY bucket, src_ip, dst_ip, dst_port, protocol, action
WITH NO DATA;

CREATE MATERIALIZED VIEW IF NOT EXISTS device_traffic_hourly
WITH (timescaledb.continuous) AS
SELECT
    time_bucket(INTERVAL '1 hour', time) AS bucket,
    src_ip,
    COUNT(*)           AS event_count,
    COALESCE(SUM(length), 0) AS bytes_sum
FROM firewall_events
WHERE action = 'pass'
GROUP BY bucket, src_ip
WITH NO DATA;

CREATE MATERIALIZED VIEW IF NOT EXISTS dns_hourly
WITH (timescaledb.continuous) AS
SELECT
    time_bucket(INTERVAL '1 hour', time) AS bucket,
    client_ip,
    qname,
    qtype,
    COUNT(*) AS query_count
FROM dns_events
GROUP BY bucket, client_ip, qname, qtype
WITH NO DATA;

-- Refresh policies — keep aggregates continuously up to date.
SELECT add_continuous_aggregate_policy('firewall_hourly',
    start_offset => INTERVAL '2 hours',
    end_offset   => INTERVAL '5 minutes',
    schedule_interval => INTERVAL '5 minutes',
    if_not_exists => TRUE);

SELECT add_continuous_aggregate_policy('device_traffic_hourly',
    start_offset => INTERVAL '2 hours',
    end_offset   => INTERVAL '5 minutes',
    schedule_interval => INTERVAL '5 minutes',
    if_not_exists => TRUE);

SELECT add_continuous_aggregate_policy('dns_hourly',
    start_offset => INTERVAL '2 hours',
    end_offset   => INTERVAL '5 minutes',
    schedule_interval => INTERVAL '5 minutes',
    if_not_exists => TRUE);

-- ---------------------------------------------------------------------------
-- Compression — applied after RAW_RETENTION_DAYS. Keeps history cheap.
-- ---------------------------------------------------------------------------
ALTER TABLE firewall_events SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'src_ip,action',
    timescaledb.compress_orderby   = 'time DESC'
);
ALTER TABLE dhcp_events SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'mac',
    timescaledb.compress_orderby   = 'time DESC'
);
ALTER TABLE dns_events SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'client_ip',
    timescaledb.compress_orderby   = 'time DESC'
);

SELECT add_compression_policy('firewall_events', INTERVAL '{{RAW_RETENTION_DAYS}} days', if_not_exists => TRUE);
SELECT add_compression_policy('dhcp_events',     INTERVAL '{{RAW_RETENTION_DAYS}} days', if_not_exists => TRUE);
SELECT add_compression_policy('dns_events',      INTERVAL '{{RAW_RETENTION_DAYS}} days', if_not_exists => TRUE);
