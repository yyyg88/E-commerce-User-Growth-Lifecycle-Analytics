"""数据分析模块。

职责：对 SQL 加工后的数据集进行统计汇总，输出结构化的指标结果。

所有函数的输入都是 SQL 视图直接导出的 DataFrame：
    - repurchase_df 来自 sql/04_user_repurchase_features
    - lifecycle_df  来自 sql/06_user_lifecycle_features
    - features_df   来自 sql/03_user_purchase_features

SQL 已完成的判定，Python 不再重复计算，只做聚合、分组与趋势提取。
"""

import pandas as pd
import numpy as np
from typing import Dict


# ============================================================
# 指标 1：用户复购率
# ============================================================

def summarize_repurchase_rate(
    repurchase_df: pd.DataFrame,
    flag_col: str = "repurchase_flag",
) -> Dict:
    """统计用户复购率（SQL 已生成 repurchase_flag 列，Python 只做聚合）。

    Args:
        repurchase_df: 含 repurchase_flag 列的数据框（0/1）
        flag_col: 复购标记列名

    Returns:
        {total_users, repurchase_users, rate_pct}
    """
    total = len(repurchase_df)
    repurchase = int(repurchase_df[flag_col].sum())

    return {
        "total_users": total,
        "repurchase_users": repurchase,
        "rate_pct": round(100.0 * repurchase / total, 1) if total > 0 else 0,
    }


# ============================================================
# 指标 2：二次购买率（从 purchase_count_group 列提取）
# ============================================================

def summarize_second_purchase_rate(
    repurchase_df: pd.DataFrame,
    flag_col: str = "has_second_purchase",
) -> Dict:
    """统计二次购买率（SQL 已生成 has_second_purchase 标记列）。

    定义：购买次数 ≥ 2 次的用户 / 总用户。

    Args:
        repurchase_df: 含 has_second_purchase 标记列的数据框（0/1）
        flag_col: 二购标记列名

    Returns:
        {first_purchase_users, second_purchase_users, rate_pct}
    """
    total = len(repurchase_df)
    flags = pd.to_numeric(repurchase_df[flag_col], errors="raise")
    invalid_flags = flags.dropna()[~flags.dropna().isin([0, 1])]
    if not invalid_flags.empty:
        raise ValueError(f"{flag_col} 只能包含 0/1，发现: {invalid_flags.unique().tolist()}")
    second = int(flags.fillna(0).sum())

    return {
        "first_purchase_users": total,
        "second_purchase_users": second,
        "rate_pct": round(100.0 * second / total, 1) if total > 0 else 0,
    }


def summarize_purchase_count_distribution(
    repurchase_df: pd.DataFrame,
    group_col: str = "purchase_count_group",
) -> pd.DataFrame:
    """统计购买次数分档的用户分布。

    Args:
        repurchase_df: 含 purchase_count_group 列的数据框
        group_col: 购买次数分档列名

    Returns:
        含 user_count / pct 的汇总表
    """
    order = ["1次", "2次", "3-5次", ">5次"]
    dist = repurchase_df[group_col].value_counts().reindex(
        [o for o in order if o in repurchase_df[group_col].unique()]
    )
    result = pd.DataFrame({"user_count": dist})
    result["pct"] = (100 * result["user_count"] / result["user_count"].sum()).round(1)
    return result


# ============================================================
# 指标 3：平均复购周期
# ============================================================

def summarize_purchase_cycle(
    repurchase_df: pd.DataFrame,
    interval_col: str = "avg_purchase_interval_days",
) -> Dict:
    """统计复购周期（SQL 已计算 avg_purchase_interval_days 列）。

    仅统计购买次数 ≥ 2 的用户。

    Args:
        repurchase_df: 含 avg_purchase_interval_days 列的数据框
        interval_col: 平均复购间隔列名

    Returns:
        {sample_size, avg_cycle_days, min_cycle_days, max_cycle_days}
    """
    valid = repurchase_df[repurchase_df[interval_col].notna()]

    if len(valid) == 0:
        return {
            "sample_size": 0,
            "avg_cycle_days": None,
            "min_cycle_days": None,
            "max_cycle_days": None,
        }

    return {
        "sample_size": len(valid),
        "avg_cycle_days": round(float(valid[interval_col].mean()), 1),
        "min_cycle_days": round(float(valid[interval_col].min()), 1),
        "max_cycle_days": round(float(valid[interval_col].max()), 1),
    }


def summarize_purchase_interval_distribution(
    repurchase_df: pd.DataFrame,
    group_col: str = "purchase_interval_group",
) -> pd.DataFrame:
    """统计复购间隔分档的用户分布（SQL 已分档）。

    Args:
        repurchase_df: 含 purchase_interval_group 列的数据框
        group_col: 间隔分档列名

    Returns:
        含 user_count / pct 的汇总表
    """
    order = ["≤7天", "8-30天", "31-60天", "61-90天", ">90天"]
    repurchase_groups = repurchase_df.loc[
        repurchase_df[group_col].notna() & (repurchase_df[group_col] != "仅购买1次"),
        group_col,
    ]
    dist = repurchase_groups.value_counts().reindex(
        [o for o in order if o in repurchase_df[group_col].unique()]
    )
    result = pd.DataFrame({"user_count": dist})
    result["pct"] = (100 * result["user_count"] / result["user_count"].sum()).round(1)
    return result


# ============================================================
# 指标 5：生命周期阶段分布
# ============================================================

def summarize_lifecycle_distribution(
    lifecycle_df: pd.DataFrame,
    stage_col: str = "lifecycle_stage",
) -> pd.DataFrame:
    """统计各生命周期阶段的用户规模与价值（SQL 已打标签）。

    Args:
        lifecycle_df: 含 lifecycle_stage 列的数据框
        stage_col: 生命周期标签列名

    Returns:
        含 user_count / user_pct / avg_order_count / avg_ltv /
        avg_recency_days 的阶段汇总表
    """
    stage_order = ["新用户", "成长用户", "活跃用户", "沉默用户", "流失风险用户"]

    summary = lifecycle_df.groupby(stage_col).agg(
        user_count=(stage_col, "count"),
        avg_order_count=("order_count", lambda x: round(x.mean(), 1)),
        avg_ltv=("total_amount", lambda x: round(x.mean(), 2)),
        avg_recency_days=("days_since_last_purchase", lambda x: round(x.mean(), 1)),
    ).reindex([s for s in stage_order if s in lifecycle_df[stage_col].unique()])

    summary["user_pct"] = (
        100 * summary["user_count"] / summary["user_count"].sum()
    ).round(1)

    return summary


def summarize_at_risk_value(
    lifecycle_df: pd.DataFrame,
    stage_col: str = "lifecycle_stage",
    amount_col: str = "total_amount",
) -> Dict:
    """估算沉默与流失风险用户的可召回价值。

    Args:
        lifecycle_df: 含 lifecycle_stage 列的数据框
        stage_col: 生命周期标签列名
        amount_col: 累计消费列名

    Returns:
        {at_risk_users, at_risk_revenue, pct_users, pct_revenue}
    """
    at_risk = lifecycle_df[
        lifecycle_df[stage_col].isin(["沉默用户", "流失风险用户"])
    ]
    total = len(lifecycle_df)
    total_amount = lifecycle_df[amount_col].sum()

    return {
        "at_risk_users": len(at_risk),
        "at_risk_revenue": round(float(at_risk[amount_col].sum()), 2),
        "pct_users": round(100.0 * len(at_risk) / total, 1) if total > 0 else 0,
        "pct_revenue": (
            round(100.0 * at_risk[amount_col].sum() / total_amount, 1)
            if total_amount > 0
            else 0
        ),
    }


# ============================================================
# 用户消费画像
# ============================================================

def summarize_purchase_frequency(
    features_df: pd.DataFrame,
) -> pd.Series:
    """购买频次分布统计。

    Args:
        features_df: user_purchase_features 数据框

    Returns:
        各频次区间的用户数
    """
    bins = [0, 1, 2, 5, 10, float("inf")]
    labels = ["1次", "2次", "3-5次", "6-10次", ">10次"]

    return pd.cut(
        features_df["order_count"],
        bins=bins,
        labels=labels,
        right=True,
    ).value_counts().reindex(labels)


def summarize_customer_value_segments(
    features_df: pd.DataFrame,
    amount_col: str = "total_amount",
) -> pd.DataFrame:
    """用户消费贡献分层。

    Args:
        features_df: user_purchase_features 数据框
        amount_col: 累计消费列名

    Returns:
        含 user_count / total_revenue / user_pct / revenue_pct 的分组表
    """
    bins = [float("-inf"), 100, 500, 1000, 5000, float("inf")]
    labels = ["<100", "100-500", "500-1K", "1K-5K", ">5K"]

    segments = pd.cut(features_df[amount_col], bins=bins, labels=labels, right=False)

    summary = features_df.groupby(segments, observed=False).agg(
        user_count=(amount_col, "count"),
        total_revenue=(amount_col, "sum"),
    ).reindex(labels)

    summary["user_pct"] = (
        100 * summary["user_count"] / summary["user_count"].sum()
    ).round(1)
    summary["revenue_pct"] = (
        100 * summary["total_revenue"] / summary["total_revenue"].sum()
    ).round(1)

    return summary


# ============================================================
# 同期群趋势（指标 4 的辅助分析）
# ============================================================

def summarize_cohort_trend(
    retention_matrix: pd.DataFrame,
    month: int = 1,
) -> pd.DataFrame:
    """从留存矩阵中提取指定月份的留存率趋势。

    Args:
        retention_matrix: data_loader 加载或生成的留存矩阵
        month: 目标月份偏移，1 = 次月留存

    Returns:
        含 cohort_month / cohort_size / retention_pct 的 DataFrame
    """
    col = f"month_{month}_pct"
    if col not in retention_matrix.columns:
        raise ValueError(f"留存矩阵中无列 {col}")

    trend = retention_matrix[["cohort_size", col]].reset_index()
    trend.columns = ["cohort_month", "cohort_size", "retention_pct"]
    return trend
