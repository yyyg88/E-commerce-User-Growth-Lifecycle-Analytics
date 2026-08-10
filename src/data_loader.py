"""数据加载模块。

职责：加载 SQL 加工后导出的 CSV 文件，转换为 pandas DataFrame。

项目数据由 SQL 层（sql/ 目录）加工完成后导出为 CSV，
本模块负责将其加载为 pandas DataFrame。

MySQL INTO OUTFILE 的特殊处理：
- 使用 utf-8-sig 编码（处理 BOM）
- NULL 值输出为 \\N，通过 na_values 参数处理
- datetime 格式不统一，使用 format="mixed" 解析
"""

import pandas as pd
from src.demo_generator import (  # noqa: F401 — 向后兼容
    generate_demo_orders,
    generate_demo_data,
    generate_demo_cohort_matrix,
)

# MySQL OUTFILE 通用读取参数
_CSV_KWARGS = dict(encoding="utf-8-sig", na_values=[r"\N"], keep_default_na=True)


def load_orders(filepath: str) -> pd.DataFrame:
    """加载干净订单 CSV。

    Args:
        filepath: CSV 文件路径

    Returns:
        含 order_id / user_id / pay_time / amount / quantity 的 DataFrame
    """
    df = pd.read_csv(filepath, **_CSV_KWARGS)
    if "pay_time" in df.columns:
        df["pay_time"] = pd.to_datetime(df["pay_time"], format="mixed")
    print(f"[数据加载] 干净订单: {len(df):,} 条, {df['user_id'].nunique():,} 个用户")
    return df


def load_features(filepath: str, name: str = "特征表") -> pd.DataFrame:
    """加载 SQL 加工后的用户特征 CSV（通用加载器）。

    适用于加载 user_purchase_features / user_repurchase_features /
    user_lifecycle_features 等 SQL 视图导出的 CSV。

    Args:
        filepath: CSV 文件路径
        name: 数据集名称（用于打印日志）

    Returns:
        pandas DataFrame
    """
    df = pd.read_csv(filepath, **_CSV_KWARGS)
    # 自动解析日期列
    date_cols = [c for c in df.columns if "date" in c.lower()]
    for col in date_cols:
        try:
            df[col] = pd.to_datetime(df[col], format="mixed")
        except Exception:
            pass
    print(f"[数据加载] {name}: {len(df):,} 行, {len(df.columns)} 列")
    return df


def load_cohort_matrix(filepath: str) -> pd.DataFrame:
    """加载同期群留存矩阵 CSV，自动识别长/宽格式。

    SQL 输出的长格式：cohort_month / month_offset / cohort_size / retention_pct
    Notebook 需要的宽格式：cohort_month 为索引，列 = month_0_pct ~ month_5_pct

    Args:
        filepath: CSV 文件路径

    Returns:
        宽格式 DataFrame，索引 = cohort_month，列含 cohort_size / month_N_pct
    """
    df = pd.read_csv(filepath, **_CSV_KWARGS)
    # 检测格式：有 month_offset 列则为长格式，透视转为宽格式
    if "month_offset" in df.columns:
        pivot = df.pivot_table(
            index="cohort_month",
            columns="month_offset",
            values="retention_pct",
            aggfunc="first",
        )
        pivot.columns = [f"month_{int(c)}_pct" for c in pivot.columns]
        sizes = df.groupby("cohort_month")["cohort_size"].first()
        pivot.insert(0, "cohort_size", sizes)
        df = pivot
    else:
        df = df.set_index("cohort_month")
    print(f"[数据加载] 同期群留存矩阵: {len(df)} 个同期群")
    return df
