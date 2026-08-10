-- ============================================================
-- 电商用户复购行为与生命周期分析 — 03 用户消费特征宽表
-- 定位：DWD → DWS。将订单事实表聚合为用户粒度分析宽表
-- 说明：每个用户一行，所有时间计算统一使用 pay_time 口径
--       这是连接 SQL 加工层与 Python 分析层的核心表
-- ============================================================

-- -------------------------------------------------
-- 用户消费特征宽表（DWS 层）
-- -------------------------------------------------
CREATE OR REPLACE VIEW user_purchase_features AS
SELECT
    user_id,

    -- 时间维度（统一口径：pay_time）
    MIN(pay_time)                                   AS first_purchase_date,
    MAX(pay_time)                                   AS last_purchase_date,
    DATEDIFF(MAX(pay_time), MIN(pay_time))          AS active_span_days,
    DATEDIFF(
        (SELECT MAX(pay_time) FROM clean_orders),   -- 分析基准日（全量数据最新支付日期）
        MAX(pay_time)
    )                                               AS days_since_last_purchase,
    DATEDIFF(
        (SELECT MAX(pay_time) FROM clean_orders),
        MIN(pay_time)
    )                                               AS days_since_first_purchase,

    -- 频次维度
    COUNT(DISTINCT order_id)                        AS order_count,
    COUNT(DISTINCT payment_date)                    AS active_days,
    COUNT(DISTINCT DATE_FORMAT(pay_time, '%Y-%m'))  AS purchase_month_count,

    -- 金额维度（使用 net_amount：退款订单收入计为 0）
    SUM(net_amount)                                 AS total_amount,
    ROUND(SUM(net_amount) / COUNT(DISTINCT order_id), 2) AS avg_order_amount,

    -- 复购间隔（仅 ≥2 次购买时有效）
    CASE
        WHEN COUNT(DISTINCT order_id) >= 2
        THEN ROUND(
            DATEDIFF(MAX(pay_time), MIN(pay_time)) * 1.0
            /
            (COUNT(DISTINCT order_id) - 1),
            1
        )
        ELSE NULL
    END                                             AS avg_purchase_interval_days

FROM clean_orders
GROUP BY user_id;

-- -------------------------------------------------
-- 特征概览统计（快速验证数据质量）
-- -------------------------------------------------
SELECT
    COUNT(*)                                    AS total_users,
    ROUND(AVG(order_count), 2)                  AS avg_order_count,
    ROUND(AVG(active_days), 1)                  AS avg_active_days,
    ROUND(AVG(purchase_month_count), 1)         AS avg_purchase_months,
    ROUND(AVG(total_amount), 2)                 AS avg_total_spend,
    ROUND(AVG(avg_order_amount), 2)             AS avg_order_value,
    ROUND(AVG(avg_purchase_interval_days), 1)   AS avg_repurchase_cycle_days
FROM user_purchase_features;
