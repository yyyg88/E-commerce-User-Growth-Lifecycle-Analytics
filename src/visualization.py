"""可视化模块。

职责：对分析结果进行图表渲染。所有图表函数接收已加工好的数据
（来自 analysis.py 输出或 SQL 视图直接导出），不重复做数据计算。

包含 6 张标准商业图表：
    1. 用户复购率柱状图
    2. 二次购买率漏斗图
    3. 购买周期分布图
    4. 同期群留存热力图
    5. 生命周期阶段占比图
    6. 用户消费贡献分布图

输出规范：中英文双语标题、统一配色、300dpi、返回 Figure 对象。
"""

import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import seaborn as sns
import pandas as pd
import numpy as np
from typing import Optional, Dict

# 全局样式
plt.rcParams.update({
    "font.size": 12,
    "axes.titlesize": 14,
    "axes.labelsize": 12,
    "figure.dpi": 150,
    "savefig.bbox": "tight",
    "savefig.dpi": 300,
})

# 生命周期阶段配色
LIFECYCLE_COLORS = {
    "新用户": "#4CAF50",
    "成长用户": "#8BC34A",
    "活跃用户": "#2196F3",
    "沉默用户": "#FF9800",
    "流失风险用户": "#F44336",
}

# 全局色板
BLUE_PRIMARY = "#2196F3"
BLUE_LIGHT = "#90CAF9"
BLUE_DARK = "#1565C0"


def plot_repurchase_rate(
    metrics: Dict,
    title: str = "用户复购率",
    save_path: Optional[str] = None,
) -> plt.Figure:
    """复购率柱状图：总购买用户 vs 复购用户。

    Args:
        metrics: analysis.summarize_repurchase_rate 的输出
        title: 图表标题
        save_path: 保存路径（可选）
    """
    fig, ax = plt.subplots(figsize=(7, 5))

    categories = ["总购买用户", "复购用户"]
    values = [metrics["total_users"], metrics["repurchase_users"]]
    colors = [BLUE_LIGHT, BLUE_PRIMARY]

    bars = ax.bar(categories, values, color=colors, edgecolor="white", width=0.5)

    for bar, val in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + max(values) * 0.02,
            f"{val:,}",
            ha="center",
            fontsize=13,
            fontweight="bold",
        )

    rate = metrics["rate_pct"]
    ax.text(
        1, values[1] / 2,
        f"复购率\n{rate}%",
        ha="center", va="center",
        fontsize=14, fontweight="bold", color="white",
    )

    ax.set_title(f"图 X {title} / Repurchase Rate")
    ax.set_ylabel("用户数")
    ax.yaxis.set_major_formatter(ticker.StrMethodFormatter("{x:,.0f}"))
    sns.despine()

    if save_path:
        fig.savefig(save_path)
    return fig


def plot_second_purchase_funnel(
    metrics: Dict,
    title: str = "二次购买转化漏斗",
    save_path: Optional[str] = None,
) -> plt.Figure:
    """二次购买率漏斗图：首购 → 二购转化。

    Args:
        metrics: analysis.summarize_second_purchase_rate 的输出
        title: 图表标题
        save_path: 保存路径（可选）
    """
    fig, ax = plt.subplots(figsize=(7, 5))

    stages = ["首次购买用户", "二次购买用户"]
    values = [metrics["first_purchase_users"], metrics["second_purchase_users"]]

    colors = ["#64B5F6", BLUE_DARK]
    ax.barh(stages, values, color=colors, edgecolor="white", height=0.4)
    ax.invert_yaxis()

    max_val = values[0]
    for i, (val, stage) in enumerate(zip(values, stages)):
        pct = 100 if stage == "首次购买用户" else metrics["rate_pct"]
        ax.text(
            val + max_val * 0.02,
            i,
            f"{val:,} ({pct}%)",
            va="center",
            fontsize=12,
            fontweight="bold",
        )

    ax.set_xlabel("用户数")
    ax.set_title(f"图 X {title} / Second Purchase Funnel")
    ax.xaxis.set_major_formatter(ticker.StrMethodFormatter("{x:,.0f}"))
    sns.despine()

    if save_path:
        fig.savefig(save_path)
    return fig


def plot_purchase_interval_distribution(
    interval_df: pd.DataFrame,
    title: str = "用户复购周期分布",
    save_path: Optional[str] = None,
) -> plt.Figure:
    """购买间隔分布柱状图。

    Args:
        interval_df: analysis.summarize_purchase_interval_distribution 的输出
        title: 图表标题
        save_path: 保存路径（可选）
    """
    fig, ax = plt.subplots(figsize=(9, 5))

    colors = sns.color_palette("Blues_r", len(interval_df))
    bars = ax.bar(
        range(len(interval_df)),
        interval_df["user_count"],
        color=colors,
        edgecolor="white",
    )

    for i, (bar, (_, row)) in enumerate(zip(bars, interval_df.iterrows())):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 3,
            f"{int(row['user_count'])}\n({row['pct']}%)",
            ha="center",
            fontsize=10,
        )

    ax.set_xticks(range(len(interval_df)))
    ax.set_xticklabels(interval_df.index)
    ax.set_ylabel("用户数")
    ax.set_title(f"图 X {title} / Repurchase Cycle Distribution")
    ax.yaxis.set_major_formatter(ticker.StrMethodFormatter("{x:,.0f}"))
    sns.despine()

    if save_path:
        fig.savefig(save_path)
    return fig


def plot_cohort_heatmap(
    retention_matrix: pd.DataFrame,
    title: str = "同期群留存矩阵",
    save_path: Optional[str] = None,
) -> plt.Figure:
    """同期群留存率热力图。

    Args:
        retention_matrix: load_cohort_matrix 或 generate_demo_cohort_matrix 的输出
        title: 图表标题
        save_path: 保存路径（可选）
    """
    heatmap_data = retention_matrix.drop(columns=["cohort_size"], errors="ignore")

    fig, ax = plt.subplots(figsize=(12, 6))

    sns.heatmap(
        heatmap_data,
        annot=True,
        fmt=".0f",
        cmap="YlOrRd",
        vmin=0,
        vmax=100,
        linewidths=0.5,
        cbar_kws={"label": "留存率 (%)"},
        ax=ax,
    )

    ax.set_title(f"图 X {title} / Cohort Retention Heatmap (%)")
    ax.set_xlabel("第 N 月")
    ax.set_ylabel("同期群（首购月份）")

    if save_path:
        fig.savefig(save_path)
    return fig


def plot_lifecycle_distribution(
    lifecycle_summary: pd.DataFrame,
    title: str = "用户生命周期阶段分布",
    save_path: Optional[str] = None,
) -> plt.Figure:
    """生命周期阶段分布柱状图。

    Args:
        lifecycle_summary: analysis.summarize_lifecycle_distribution 的输出
        title: 图表标题
        save_path: 保存路径（可选）
    """
    fig, ax = plt.subplots(figsize=(9, 5))

    colors = [
        LIFECYCLE_COLORS.get(s, "#9E9E9E")
        for s in lifecycle_summary.index
    ]

    bars = ax.bar(
        lifecycle_summary.index,
        lifecycle_summary["user_count"],
        color=colors,
        edgecolor="white",
    )

    for bar, (_, row) in zip(bars, lifecycle_summary.iterrows()):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 3,
            f"{int(row['user_count'])}\n({row['user_pct']}%)",
            ha="center",
            fontsize=10,
        )

    ax.set_ylabel("用户数")
    ax.set_title(f"图 X {title} / Lifecycle Stage Distribution")
    ax.yaxis.set_major_formatter(ticker.StrMethodFormatter("{x:,.0f}"))
    sns.despine()

    if save_path:
        fig.savefig(save_path)
    return fig


def plot_customer_value_distribution(
    value_summary: pd.DataFrame,
    title: str = "用户消费贡献分布",
    save_path: Optional[str] = None,
) -> plt.Figure:
    """用户消费贡献分布：用户占比 vs 收入占比。

    Args:
        value_summary: analysis.summarize_customer_value_segments 的输出
        title: 图表标题
        save_path: 保存路径（可选）
    """
    fig, ax = plt.subplots(figsize=(10, 5))

    x = range(len(value_summary))
    width = 0.35

    bars1 = ax.bar(
        [i - width / 2 for i in x],
        value_summary["user_pct"],
        width,
        label="用户占比 (%)",
        color="#64B5F6",
        edgecolor="white",
    )
    bars2 = ax.bar(
        [i + width / 2 for i in x],
        value_summary["revenue_pct"],
        width,
        label="收入占比 (%)",
        color=BLUE_DARK,
        edgecolor="white",
    )

    for bars in [bars1, bars2]:
        for bar in bars:
            h = bar.get_height()
            if pd.notna(h):
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    h + 0.5,
                    f"{h:.1f}%",
                    ha="center",
                    fontsize=9,
                )

    ax.set_xticks(x)
    ax.set_xticklabels(value_summary.index)
    ax.set_ylabel("占比 (%)")
    ax.set_title(f"图 X {title} / Customer Value Distribution")
    ax.legend(loc="upper right")
    sns.despine()

    if save_path:
        fig.savefig(save_path)
    return fig
