"""模拟数据生成模块。

职责：在不依赖 MySQL 数据库的情况下，生成与 SQL 视图等价的分析数据集，
确保 Notebook 可独立运行、结果可复现（seed=42 固定）。

SQL 视图与模拟函数的对应关系：
    - sql/03_user_purchase_features  → generate_demo_features()
    - sql/04_user_repurchase_features → generate_demo_repurchase()
    - sql/06_user_lifecycle_features  → generate_demo_lifecycle()
    - sql/05_cohort_features          → generate_demo_cohort_matrix()
"""

import pandas as pd
import numpy as np
from typing import Tuple


def _generate_base_orders(
    n_users: int = 5000,
    n_orders: int = 20000,
    seed: int = 42,
) -> pd.DataFrame:
    """内部函数：生成模拟原始订单，等价 ODS 层 orders 表清洗后的结果。

    模拟 clean_orders 视图：仅保留已支付、有支付时间、金额大于 0 的记录。

    Args:
        n_users: 模拟用户数
        n_orders: 模拟订单数
        seed: 随机种子（固定可复现）

    Returns:
        含订单时间、金额、退款标记和净收入字段的 DataFrame
    """
    np.random.seed(seed)

    df = pd.DataFrame({
        "order_id": [f"ORD_{i:06d}" for i in range(n_orders)],
        "user_id": [
            f"U{np.random.randint(1, n_users + 1):05d}"
            for _ in range(n_orders)
        ],
        "order_time": pd.date_range("2025-01-01", "2026-06-30", periods=n_orders)
        .to_series()
        .sample(n_orders, replace=True, random_state=seed)
        .sort_values()
        .values,
        "amount": np.random.lognormal(mean=4.5, sigma=0.8, size=n_orders).round(2),
        "quantity": np.random.randint(1, 5, size=n_orders),
    })

    # 模拟支付时间（略晚于下单时间，约 90% 已支付）
    df["pay_time"] = df["order_time"] + pd.to_timedelta(
        np.random.randint(1, 120, size=n_orders), unit="m"
    )
    df["is_paid"] = np.random.choice([0, 1], size=n_orders, p=[0.1, 0.9])

    # 清洗：仅保留已支付订单（对齐 clean_orders 视图）
    df = df[(df["is_paid"] == 1) & (df["pay_time"].notna()) & (df["amount"] > 0)].copy()

    # 模拟全额退款；行为指标保留订单，收入指标使用净收入。
    df["refund_flag"] = np.random.choice([0, 1], size=len(df), p=[0.965, 0.035])
    df["net_amount"] = np.where(df["refund_flag"] == 1, 0, df["amount"])
    df["payment_date"] = df["pay_time"].dt.date

    return df


# ----------------------------------------------------------------
# 公共 API：原始订单生成（供 Notebook 01 数据探索使用）
# ----------------------------------------------------------------
def generate_demo_orders(
    n_users: int = 5000,
    n_orders: int = 20000,
    seed: int = 42,
) -> pd.DataFrame:
    """生成模拟原始订单数据（等价 ODS 层 orders 表 + clean_orders 清洗）。

    供 Notebook 01（数据探索）使用，不依赖任何 SQL 加工步骤。

    Args:
        n_users: 模拟用户数
        n_orders: 模拟订单数
        seed: 随机种子（固定可复现）

    Returns:
        含订单时间、金额、退款标记和净收入字段的 DataFrame
    """
    orders = _generate_base_orders(n_users, n_orders, seed)
    print(f"[模拟数据] 原始订单: {len(orders):,} 条, {orders['user_id'].nunique():,} 个用户")
    return orders


def _aggregate_features(orders: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """内部函数：从订单表聚合为用户消费特征宽表。

    等价于 sql/03_user_purchase_features 视图的输出结构。

    Args:
        orders: _generate_base_orders 的输出
        seed: 随机种子

    Returns:
        用户消费特征 DataFrame，字段对齐 SQL 03 视图
    """
    np.random.seed(seed)
    # MySQL DATEDIFF 只比较日期部分，因此先归一化到自然日。
    ref_date = orders["pay_time"].max().normalize()

    agg = orders.groupby("user_id").agg(
        first_purchase_date=("pay_time", "min"),
        last_purchase_date=("pay_time", "max"),
        order_count=("order_id", "nunique"),
        active_days=("pay_time", lambda x: x.dt.date.nunique()),
        purchase_month_count=("pay_time", lambda x: x.dt.to_period("M").nunique()),
        total_amount=("net_amount", "sum"),
    ).reset_index()

    # 时间维度（对齐 sql/03 字段）
    agg["active_span_days"] = (
        agg["last_purchase_date"].dt.normalize()
        - agg["first_purchase_date"].dt.normalize()
    ).dt.days
    agg["days_since_last_purchase"] = (
        ref_date - agg["last_purchase_date"].dt.normalize()
    ).dt.days
    agg["days_since_first_purchase"] = (
        ref_date - agg["first_purchase_date"].dt.normalize()
    ).dt.days

    # 复购间隔（仅 ≥2 次购买时有效）
    agg["avg_purchase_interval_days"] = np.where(
        agg["order_count"] >= 2,
        (agg["active_span_days"] / (agg["order_count"] - 1)).round(1),
        np.nan,
    )

    agg["total_amount"] = agg["total_amount"].round(2)
    agg["avg_order_amount"] = (agg["total_amount"] / agg["order_count"]).round(2)

    return agg[[
        "user_id",
        "first_purchase_date",
        "last_purchase_date",
        "active_span_days",
        "days_since_last_purchase",
        "days_since_first_purchase",
        "order_count",
        "active_days",
        "purchase_month_count",
        "total_amount",
        "avg_order_amount",
        "avg_purchase_interval_days",
    ]]


def generate_demo_features(
    n_users: int = 5000,
    n_orders: int = 20000,
    seed: int = 42,
) -> pd.DataFrame:
    """生成模拟用户消费特征表（等价 sql/03_user_purchase_features）。

    供 Notebook 02（用户消费画像）使用。

    Args:
        n_users: 模拟用户数
        n_orders: 模拟订单数
        seed: 随机种子

    Returns:
        用户消费特征 DataFrame
    """
    orders = _generate_base_orders(n_users, n_orders, seed)
    features = _aggregate_features(orders, seed)
    print(f"[模拟数据] 用户消费特征表: {len(features):,} 个用户, {len(features.columns)} 个字段")
    return features


def generate_demo_repurchase(
    n_users: int = 5000,
    n_orders: int = 20000,
    seed: int = 42,
) -> pd.DataFrame:
    """生成模拟复购特征表（等价 sql/04_user_repurchase_features）。

    供 Notebook 03（复购分析）使用。

    Args:
        n_users: 模拟用户数
        n_orders: 模拟订单数
        seed: 随机种子

    Returns:
        复购特征 DataFrame，含 repurchase_flag / purchase_count_group /
        purchase_interval_group 等 SQL 已计算标签
    """
    features = generate_demo_features(n_users, n_orders, seed)

    repurchase = features.copy()
    repurchase["repurchase_flag"] = (repurchase["order_count"] >= 2).astype(int)
    repurchase["has_second_purchase"] = repurchase["repurchase_flag"]

    # 购买次数分层（对齐 sql/04 的 purchase_count_group）
    repurchase["purchase_count_group"] = pd.cut(
        repurchase["order_count"],
        bins=[0, 1, 2, 5, float("inf")],
        labels=["1次", "2次", "3-5次", ">5次"],
        right=True,
    )

    # 复购间隔分层（对齐 sql/04 的 purchase_interval_group）
    repurchase["purchase_interval_group"] = pd.cut(
        repurchase["avg_purchase_interval_days"],
        bins=[-1, 7, 30, 60, 90, float("inf")],
        labels=["≤7天", "8-30天", "31-60天", "61-90天", ">90天"],
    ).cat.add_categories(["仅购买1次"]).fillna("仅购买1次")

    print(f"[模拟数据] 复购特征表: {len(repurchase):,} 个用户")
    return repurchase


def generate_demo_lifecycle(
    n_users: int = 5000,
    n_orders: int = 20000,
    seed: int = 42,
) -> pd.DataFrame:
    """生成模拟生命周期标签表（等价 sql/06_user_lifecycle_features）。

    供 Notebook 04（生命周期分析）使用。

    判定规则严格对齐 sql/06 的 CASE WHEN 优先级：
        1. 流失风险用户 — days_since_last_purchase > 90
        2. 活跃用户     — days_since_last_purchase ≤ 30 AND order_count ≥ 3
        3. 新用户       — days_since_first_purchase ≤ 30 AND order_count = 1
        4. 成长用户     — order_count ≥ 2 AND days_since_last_purchase ≤ 90
        5. 沉默用户     — 其余情况（兜底）

    Args:
        n_users: 模拟用户数
        n_orders: 模拟订单数
        seed: 随机种子

    Returns:
        生命周期特征 DataFrame，含 lifecycle_stage 标签
    """
    features = generate_demo_features(n_users, n_orders, seed)

    lifecycle = features.copy()

    # 优先级从高到低的判定条件（严格对齐 sql/06）
    conditions = [
        lifecycle["days_since_last_purchase"] > 90,
        (lifecycle["days_since_last_purchase"] <= 30)
        & (lifecycle["order_count"] >= 3),
        (lifecycle["days_since_first_purchase"] <= 30)
        & (lifecycle["order_count"] == 1),
        (lifecycle["order_count"] >= 2)
        & (lifecycle["days_since_last_purchase"] <= 90),
    ]
    choices = ["流失风险用户", "活跃用户", "新用户", "成长用户"]
    lifecycle["lifecycle_stage"] = np.select(conditions, choices, default="沉默用户")

    print(f"[模拟数据] 生命周期标签表: {len(lifecycle):,} 个用户")
    return lifecycle


def generate_demo_cohort_matrix(
    n_users: int = 5000,
    n_orders: int = 20000,
    n_periods: int = 6,
    seed: int = 42,
) -> pd.DataFrame:
    """生成同期群留存矩阵（等价 sql/05_cohort_features 长格式输出）。

    供 Notebook 05（同期群分析）使用。

    按用户首次支付月份建立 Cohort，逐月计算留存率。
    返回宽格式表；尚未到达数据截止月份的观察期保留为 NaN。

    Args:
        n_users: 模拟用户数
        n_orders: 模拟订单数
        n_periods: 回溯期数（默认 6 个月）
        seed: 随机种子

    Returns:
        同期群留存矩阵 DataFrame，行索引 = cohort_month，
        列含 cohort_size / month_0_pct ~ month_{n_periods-1}_pct
    """
    orders = _generate_base_orders(n_users, n_orders, seed)

    # 同期群：首购月份
    cohort = orders.groupby("user_id")["pay_time"].min().reset_index()
    cohort["cohort_month"] = cohort["pay_time"].dt.to_period("M")

    # 合并订单月份
    orders["order_month"] = orders["pay_time"].dt.to_period("M")
    orders = orders.merge(cohort[["user_id", "cohort_month"]], on="user_id")
    max_activity_month = orders["order_month"].max()

    # 月偏移量
    orders["month_offset"] = (
        orders["order_month"] - orders["cohort_month"]
    ).apply(lambda x: x.n)

    # 同期群规模
    cohort_sizes = cohort.groupby("cohort_month")["user_id"].nunique()

    # 构建宽格式留存矩阵
    rows = []
    for cohort_m, size in cohort_sizes.items():
        row = {"cohort_size": size}
        for offset in range(n_periods):
            if cohort_m + offset > max_activity_month:
                row[f"month_{offset}_pct"] = np.nan
                continue
            retained = orders[
                (orders["cohort_month"] == cohort_m)
                & (orders["month_offset"] == offset)
            ]["user_id"].nunique()
            row[f"month_{offset}_pct"] = round(100.0 * retained / size, 1)
        row["cohort_month"] = str(cohort_m)
        rows.append(row)

    matrix = pd.DataFrame(rows).set_index("cohort_month")
    # 列排序：cohort_size 在前，月份列在后
    cols = ["cohort_size"] + [
        c for c in matrix.columns if c != "cohort_size"
    ]
    print(f"[模拟数据] 同期群留存矩阵: {len(matrix)} 个同期群")
    return matrix[cols]


# ----------------------------------------------------------------
# 向后兼容：保留 generate_demo_data() 供旧 notebook 逐步迁移
# ----------------------------------------------------------------
def generate_demo_data(
    n_users: int = 5000,
    n_orders: int = 20000,
    seed: int = 42,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """一次性生成四张表（向后兼容）。

    新 notebook 请使用独立的 generate_demo_* 函数，按需加载。

    Returns:
        (orders_df, features_df, repurchase_df, lifecycle_df)
    """
    orders = _generate_base_orders(n_users, n_orders, seed)
    features = _aggregate_features(orders, seed)

    # 手动构造 repurchase 和 lifecycle（避免重复日志输出）
    repurchase = features.copy()
    repurchase["repurchase_flag"] = (repurchase["order_count"] >= 2).astype(int)
    repurchase["has_second_purchase"] = repurchase["repurchase_flag"]
    repurchase["purchase_count_group"] = pd.cut(
        repurchase["order_count"],
        bins=[0, 1, 2, 5, float("inf")],
        labels=["1次", "2次", "3-5次", ">5次"],
        right=True,
    )
    repurchase["purchase_interval_group"] = pd.cut(
        repurchase["avg_purchase_interval_days"],
        bins=[-1, 7, 30, 60, 90, float("inf")],
        labels=["≤7天", "8-30天", "31-60天", "61-90天", ">90天"],
    ).cat.add_categories(["仅购买1次"]).fillna("仅购买1次")

    lifecycle = features.copy()
    conditions = [
        lifecycle["days_since_last_purchase"] > 90,
        (lifecycle["days_since_last_purchase"] <= 30)
        & (lifecycle["order_count"] >= 3),
        (lifecycle["days_since_first_purchase"] <= 30)
        & (lifecycle["order_count"] == 1),
        (lifecycle["order_count"] >= 2)
        & (lifecycle["days_since_last_purchase"] <= 90),
    ]
    choices = ["流失风险用户", "活跃用户", "新用户", "成长用户"]
    lifecycle["lifecycle_stage"] = np.select(conditions, choices, default="沉默用户")

    print(f"[模拟数据] 有效用户: {len(features):,} | 有效订单: {len(orders):,}")
    print(f"[模拟数据] 输出: orders / features / repurchase / lifecycle 四张表")

    return orders, features, repurchase, lifecycle
