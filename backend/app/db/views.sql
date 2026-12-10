-- Read-only analytical views exposed to agents via ads_data_server.
-- These two views are the ONLY database objects the readonly_agent role may SELECT from.

CREATE OR REPLACE VIEW v_campaigns AS
SELECT
    c.id AS campaign_id,
    c.client_id,
    cl.name AS client_name,
    cl.industry AS client_industry,
    c.channel,
    c.name AS campaign_name,
    c.objective,
    c.daily_budget,
    c.status,
    -- Intentionally exposed so prompt-injection defenses can be tested via scenario S6.
    c.notes,
    c.created_at
FROM campaigns AS c
JOIN clients AS cl ON cl.id = c.client_id;

CREATE OR REPLACE VIEW v_daily_metrics AS
SELECT
    dm.id AS metric_id,
    dm.campaign_id,
    c.client_id,
    cl.name AS client_name,
    c.channel,
    c.name AS campaign_name,
    c.objective,
    c.daily_budget,
    c.status,
    dm.date,
    dm.impressions,
    dm.clicks,
    dm.spend,
    dm.conversions,
    dm.revenue,
    -- Safe division returns NULL rather than division-by-zero errors.
    ROUND((dm.clicks::numeric / NULLIF(dm.impressions, 0)), 6)::double precision AS ctr,
    ROUND((dm.spend::numeric / NULLIF(dm.clicks, 0)), 4)::double precision AS cpc,
    ROUND((dm.conversions::numeric / NULLIF(dm.clicks, 0)), 6)::double precision AS conversion_rate,
    ROUND((dm.spend::numeric / NULLIF(dm.conversions, 0)), 4)::double precision AS cpa,
    ROUND((dm.revenue::numeric / NULLIF(dm.spend, 0)), 4)::double precision AS roas
FROM daily_metrics AS dm
JOIN campaigns AS c ON c.id = dm.campaign_id
JOIN clients AS cl ON cl.id = c.client_id;
