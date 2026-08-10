-- ============================================================
-- 电商用户复购行为与生命周期分析 — 06 生命周期特征表
-- 定位：数据加工层。基于用户消费宽表，按业务规则划分生命周期阶段
-- 说明：不使用 RFM 模型，而是综合 recency + frequency + purchase_span
--       等业务变量判定。生命周期判定基准日为数据集最后支付日期。
-- ============================================================

-- -------------------------------------------------
-- 生命周期标签表
-- 判定逻辑（按优先级）：
--   1. 流失风险用户 — 高风险：超过 90 天未购买
--   2. 活跃用户  — 当前活跃 + 高频：近 30 天有购买且累计 ≥ 3 次
--   3. 新用户    — 生命周期早期：30 天内首次购买且仅购买 1 次
--   4. 成长用户  — 已产生复购但活跃度一般：≥2 次购买且未进入流失期
--   5. 沉默用户  — 暂时沉寂：31~90 天未购买
-- -------------------------------------------------
CREATE OR REPLACE VIEW user_lifecycle_features AS
SELECT
    u.user_id,
    u.order_count,
    u.total_amount,
    u.avg_order_amount,
    u.days_since_first_purchase,
    u.days_since_last_purchase,
    u.active_days,
    u.purchase_month_count,
    u.avg_purchase_interval_days,
    u.first_purchase_date,
    u.last_purchase_date,

    CASE
        -- 流失风险用户：超过 90 天未购买
        WHEN u.days_since_last_purchase > 90
            THEN '流失风险用户'

        -- 活跃用户：近 30 天有购买，且累计 ≥ 3 次
        WHEN u.days_since_last_purchase <= 30
         AND u.order_count >= 3
            THEN '活跃用户'

        -- 新用户：首次购买在 30 天内，且仅购买 1 次
        WHEN u.days_since_first_purchase <= 30
         AND u.order_count = 1
            THEN '新用户'

        -- 成长用户：已产生复购（≥2 次），且尚未进入流失窗口
        WHEN u.order_count >= 2
         AND u.days_since_last_purchase <= 90
            THEN '成长用户'

        -- 沉默用户：未形成稳定复购关系，且近期无购买行为（兜底）
        ELSE '沉默用户'
    END AS lifecycle_stage

FROM user_purchase_features u;

-- -------------------------------------------------
-- 验证：各阶段用户数与价值概况
-- -------------------------------------------------
SELECT
    lifecycle_stage,
    COUNT(*)                                                AS user_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER(), 1)       AS user_pct,
    ROUND(AVG(order_count), 1)                              AS avg_order_count,
    ROUND(AVG(total_amount), 2)                             AS avg_ltv,
    ROUND(AVG(days_since_last_purchase), 1)                 AS avg_recency_days
FROM user_lifecycle_features
GROUP BY lifecycle_stage
ORDER BY FIELD(lifecycle_stage, '新用户', '成长用户', '活跃用户', '沉默用户', '流失风险用户');
