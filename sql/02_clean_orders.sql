-- ============================================================
-- 电商用户复购行为与生命周期分析 — 02 数据清洗
-- 定位：ODS → DWD。将原始订单表加工为可分析的干净订单事实表
-- 说明：过滤无效交易 + 识别测试用户 + 统一时间口径 + 输出质量报告
-- ============================================================

-- -------------------------------------------------
-- 步骤 1：创建干净订单视图（DWD 层）
-- -------------------------------------------------
CREATE OR REPLACE VIEW clean_orders AS

WITH test_users AS (
    -- 注册当天产生异常高频交易（>10 单）的测试账户
    SELECT o.user_id
    FROM orders o
    INNER JOIN users u ON o.user_id = u.user_id
    WHERE DATE(o.order_time) = u.register_date
      AND o.is_paid = 1                         -- 仅统计已支付订单，避免未支付订单干扰判定
    GROUP BY o.user_id
    HAVING COUNT(*) > 10
)
SELECT
    o.order_id,
    o.user_id,
    o.order_time,
    o.pay_time,
    DATE(o.pay_time) AS payment_date,
    o.amount,
    o.quantity,
    o.refund_flag,
    -- 净收入：退款订单金额计为 0，用于 LTV 等收入指标
    CASE WHEN o.refund_flag = 1 THEN 0 ELSE o.amount END AS net_amount
FROM orders o
WHERE o.is_paid = 1                          -- 仅保留已支付订单
  AND o.pay_time IS NOT NULL                 -- 支付时间不得为空（后续分析以 pay_time 为准）
  AND o.amount > 0                           -- 剔除金额为 0 的异常记录
  AND o.amount < 50000                       -- 剔除极端大额订单（阈值根据业务场景设定）
  AND o.quantity > 0                         -- 剔除数量为 0 的异常记录
  AND NOT EXISTS (                           -- 剔除测试用户
      SELECT 1 FROM test_users t
      WHERE t.user_id = o.user_id
  );

-- -------------------------------------------------
-- 步骤 2：清洗质量报告
-- -------------------------------------------------
SELECT '原始订单数'        AS metric, COUNT(*) AS value FROM orders
UNION ALL
SELECT '异常订单数',        COUNT(*)
FROM orders o
LEFT JOIN clean_orders c ON o.order_id = c.order_id
WHERE c.order_id IS NULL
UNION ALL
SELECT '清洗后有效订单',     COUNT(*) FROM clean_orders
UNION ALL
SELECT '有效用户数',         COUNT(DISTINCT user_id) FROM clean_orders
UNION ALL
SELECT '数据保留率(%)',      ROUND(
    100.0 * (SELECT COUNT(*) FROM clean_orders) / (SELECT COUNT(*) FROM orders), 1
);
