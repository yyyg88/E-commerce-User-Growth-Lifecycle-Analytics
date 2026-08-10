-- ============================================================
-- 电商用户复购行为与生命周期分析 — 01 建表脚本
-- 说明：创建 4 张核心业务表，模拟企业订单数据库 ODS 层
--       执行前关闭外键检查，删表顺序先子后父，执行后恢复
-- ============================================================

SET FOREIGN_KEY_CHECKS = 0;

-- 先删子表，再删父表（避免外键依赖报错）
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS users;

SET FOREIGN_KEY_CHECKS = 1;

-- -------------------------------------------------
-- 用户信息表
-- -------------------------------------------------
CREATE TABLE users (
    user_id         VARCHAR(32) PRIMARY KEY COMMENT '用户唯一标识',
    register_date   DATE        NOT NULL    COMMENT '注册日期',
    city            VARCHAR(32)             COMMENT '所在城市',
    device          VARCHAR(16)             COMMENT '注册设备：iOS/Android/Web',
    channel         VARCHAR(32)             COMMENT '获客渠道'
) COMMENT '用户基础信息表';

-- -------------------------------------------------
-- 商品信息表
-- -------------------------------------------------
CREATE TABLE products (
    product_id      VARCHAR(32) PRIMARY KEY COMMENT '商品唯一标识',
    category_1      VARCHAR(32) NOT NULL    COMMENT '一级类目',
    category_2      VARCHAR(32)             COMMENT '二级类目',
    price           DECIMAL(10, 2) NOT NULL COMMENT '商品单价'
) COMMENT '商品信息表';

-- -------------------------------------------------
-- 订单表
-- -------------------------------------------------
CREATE TABLE orders (
    order_id        VARCHAR(32) PRIMARY KEY  COMMENT '订单唯一标识',
    user_id         VARCHAR(32) NOT NULL     COMMENT '用户 ID',
    order_time      DATETIME NOT NULL        COMMENT '下单时间',
    pay_time        DATETIME                 COMMENT '支付时间（分析复购周期时以此为准）',
    amount          DECIMAL(10, 2) NOT NULL  COMMENT '订单金额',
    quantity        INT NOT NULL DEFAULT 1   COMMENT '商品数量',
    is_paid         TINYINT NOT NULL DEFAULT 0 COMMENT '是否支付：0-否 1-是',
    refund_flag     TINYINT NOT NULL DEFAULT 0 COMMENT '是否全额退款：0-否 1-是',
    FOREIGN KEY (user_id) REFERENCES users(user_id)
) COMMENT '订单表';

-- -------------------------------------------------
-- 订单明细表
-- -------------------------------------------------
CREATE TABLE order_items (
    id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id        VARCHAR(32) NOT NULL     COMMENT '订单 ID',
    product_id      VARCHAR(32) NOT NULL     COMMENT '商品 ID',
    quantity        INT NOT NULL DEFAULT 1   COMMENT '购买数量',
    unit_price      DECIMAL(10, 2) NOT NULL  COMMENT '成交单价',
    FOREIGN KEY (order_id) REFERENCES orders(order_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id)
) COMMENT '订单明细表';

-- -------------------------------------------------
-- 索引：加速用户查询、订单时间查询、支付状态过滤和交易时间分析
-- -------------------------------------------------
CREATE INDEX idx_orders_user      ON orders(user_id);
CREATE INDEX idx_orders_time      ON orders(order_time);
CREATE INDEX idx_orders_paid      ON orders(is_paid);
CREATE INDEX idx_orders_pay_time  ON orders(pay_time);
CREATE INDEX idx_orders_user_time ON orders(user_id, order_time);
