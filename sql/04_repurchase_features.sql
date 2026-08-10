-- ============================================================
-- 电商用户复购行为与生命周期分析 — 04 复购特征表
-- 定位：数据加工层。基于用户消费宽表生成复购相关业务特征
-- 说明：SQL 只负责打标签、分档，Python 负责指标计算与可视化
-- ============================================================

-- -------------------------------------------------
-- 用户复购特征表
-- -------------------------------------------------
CREATE OR REPLACE VIEW user_repurchase_features AS
SELECT
    user_id,

    -- 基础消费信息
    order_count,
    total_amount,
    avg_order_amount,

    -- 时间信息
    first_purchase_date,
    last_purchase_date,
    days_since_last_purchase,

    -- 复购周期
    avg_purchase_interval_days,

    -- 是否复购（购买 ≥2 次）
    CASE
        WHEN order_count >= 2 THEN 1
        ELSE 0
    END AS repurchase_flag,

    -- 是否完成二次购买（业务含义：从首购到二购的行为事实）
    CASE
        WHEN order_count >= 2 THEN 1
        ELSE 0
    END AS has_second_purchase,

    -- 购买次数分层
    CASE
        WHEN order_count = 1 THEN '1次'
        WHEN order_count = 2 THEN '2次'
        WHEN order_count <= 5 THEN '3-5次'
        ELSE '>5次'
    END AS purchase_count_group,

    -- 复购间隔分层
    CASE
        WHEN avg_purchase_interval_days IS NULL THEN '仅购买1次'
        WHEN avg_purchase_interval_days <= 7   THEN '≤7天'
        WHEN avg_purchase_interval_days <= 30  THEN '8-30天'
        WHEN avg_purchase_interval_days <= 60  THEN '31-60天'
        WHEN avg_purchase_interval_days <= 90  THEN '61-90天'
        ELSE '>90天'
    END AS purchase_interval_group

FROM user_purchase_features;

-- -------------------------------------------------
-- 验证：复购标记分布 + 消费差异
-- -------------------------------------------------
SELECT
    repurchase_flag,
    COUNT(*)                                                AS user_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER(), 1)       AS user_pct,
    ROUND(AVG(total_amount), 2)                             AS avg_total_spend,
    ROUND(AVG(order_count), 1)                              AS avg_order_count
FROM user_repurchase_features
GROUP BY repurchase_flag;
