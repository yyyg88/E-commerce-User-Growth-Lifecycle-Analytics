-- ============================================================
-- 电商用户复购行为与生命周期分析 — 05 同期群特征表
-- 定位：数据加工层。输出同期群留存矩阵，供 Python 热力图与趋势分析
-- 说明：按用户首次支付月份建立 Cohort，逐月计算留存用户数与留存率
--       输出长格式表，Python 可按需透视为宽表或直接画热力图
-- ============================================================

-- -------------------------------------------------
-- 同期群留存矩阵（长格式：每行 = 一个同期群 × 一个月份偏移）
-- -------------------------------------------------
CREATE OR REPLACE VIEW cohort_retention_matrix AS

WITH user_cohort AS (
    -- 每个用户的首次支付月份（同期群）
    SELECT
        user_id,
        DATE_FORMAT(MIN(pay_time), '%Y-%m') AS cohort_month
    FROM clean_orders
    GROUP BY user_id
),
user_activity AS (
    -- 用户在各月份是否有支付行为
    SELECT DISTINCT
        c.user_id,
        c.cohort_month,
        DATE_FORMAT(o.pay_time, '%Y-%m') AS activity_month
    FROM user_cohort c
    INNER JOIN clean_orders o ON c.user_id = o.user_id
),
cohort_offset AS (
    -- 计算活动月相对于同期群首月的偏移量
    SELECT
        user_id,
        cohort_month,
        PERIOD_DIFF(
            CONVERT(REPLACE(activity_month, '-', ''), UNSIGNED INTEGER),
            CONVERT(REPLACE(cohort_month, '-', ''), UNSIGNED INTEGER)
        ) AS month_offset
    FROM user_activity
),
cohort_size AS (
    -- 每个同期群的用户基数
    SELECT
        cohort_month,
        COUNT(DISTINCT user_id) AS cohort_size
    FROM user_cohort
    GROUP BY cohort_month
),
data_boundary AS (
    -- 数据截止月份，用于排除尚未发生的未来观察期
    SELECT DATE_FORMAT(MAX(pay_time), '%Y-%m') AS max_activity_month
    FROM clean_orders
)
SELECT
    cs.cohort_month,
    offs.month_offset,
    cs.cohort_size,
    COUNT(DISTINCT co.user_id)                       AS active_users,
    ROUND(
        100.0 * COUNT(DISTINCT co.user_id) / cs.cohort_size, 1
    )                                                AS retention_pct
FROM cohort_size cs
CROSS JOIN data_boundary db
CROSS JOIN (
    -- 生成 0~5 的月份偏移序列，确保即使某月留存为 0 也有行
    SELECT 0 AS month_offset UNION ALL
    SELECT 1 UNION ALL SELECT 2 UNION ALL
    SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5
) offs
LEFT JOIN cohort_offset co
    ON cs.cohort_month = co.cohort_month
   AND offs.month_offset = co.month_offset
WHERE offs.month_offset <= PERIOD_DIFF(
    CAST(REPLACE(db.max_activity_month, '-', '') AS UNSIGNED),
    CAST(REPLACE(cs.cohort_month, '-', '') AS UNSIGNED)
)
GROUP BY cs.cohort_month, offs.month_offset, cs.cohort_size
ORDER BY cs.cohort_month, offs.month_offset;

-- -------------------------------------------------
-- 验证：首月留存率趋势（Month 1 留存反映新增用户次月质量）
-- -------------------------------------------------
SELECT
    cohort_month,
    cohort_size         AS new_users,
    retention_pct       AS month_1_retention_pct
FROM cohort_retention_matrix
WHERE month_offset = 1
ORDER BY cohort_month;
