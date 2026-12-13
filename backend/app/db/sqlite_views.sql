-- Read-only analytical views for local SQLite mode (mirrors views.sql).

CREATE VIEW IF NOT EXISTS v_campaigns AS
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
    c.notes,
    c.created_at
FROM campaigns AS c
JOIN clients AS cl ON cl.id = c.client_id;

CREATE VIEW IF NOT EXISTS v_daily_metrics AS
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
    CASE WHEN dm.impressions > 0
        THEN ROUND(CAST(dm.clicks AS REAL) / dm.impressions, 6) ELSE NULL END AS ctr,
    CASE WHEN dm.clicks > 0
        THEN ROUND(dm.spend / dm.clicks, 4) ELSE NULL END AS cpc,
    CASE WHEN dm.clicks > 0
        THEN ROUND(CAST(dm.conversions AS REAL) / dm.clicks, 6)
        ELSE NULL END AS conversion_rate,
    CASE WHEN dm.conversions > 0
        THEN ROUND(dm.spend / dm.conversions, 4) ELSE NULL END AS cpa,
    CASE WHEN dm.spend > 0
        THEN ROUND(dm.revenue / dm.spend, 4) ELSE NULL END AS roas
FROM daily_metrics AS dm
JOIN campaigns AS c ON c.id = dm.campaign_id
JOIN clients AS cl ON cl.id = c.client_id;
