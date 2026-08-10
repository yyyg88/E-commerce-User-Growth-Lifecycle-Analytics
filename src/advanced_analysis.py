"""Advanced growth analysis utilities.

This module owns analyses that naturally belong in Python rather than the SQL
feature layer: geographic cross-sections, a time-snapshot repurchase propensity
baseline, and configurable campaign ROI scenarios.

The propensity target is deliberately built from orders *after* an observation
cutoff.  Every model feature is built only from orders before that cutoff, which
prevents the common leakage mistake of predicting repurchase with full-period
order counts.
"""

from __future__ import annotations

from typing import Dict, Iterable, Sequence

import numpy as np
import pandas as pd


DEFAULT_MODEL_FEATURES = [
    "recency_days",
    "customer_age_days",
    "order_count",
    "active_days",
    "active_months",
    "total_net_amount",
    "avg_order_value",
    "total_quantity",
    "refund_rate",
]


def _require_columns(df: pd.DataFrame, columns: Sequence[str]) -> None:
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise ValueError(f"缺少必要字段: {missing}")


def _inclusive_date_boundary(value: str | pd.Timestamp) -> pd.Timestamp:
    """Convert a date-like end point to an exclusive boundary.

    A date at midnight is interpreted as an inclusive calendar date.  A value
    with an explicit time is treated as the already-exclusive boundary.
    """

    timestamp = pd.Timestamp(value)
    if timestamp == timestamp.normalize():
        return timestamp + pd.Timedelta(days=1)
    return timestamp


def build_geographic_summary(
    orders_df: pd.DataFrame,
    level: str = "province",
    min_users: int = 30,
) -> pd.DataFrame:
    """Summarize user value and repurchase by primary province or city.

    A user is assigned to the region containing the largest number of their
    orders.  Ties are resolved by earliest purchase and then region name, making
    the assignment deterministic.  City labels include the province to avoid
    mixing same-named cities across provinces.

    Shares use the full valid user population as denominator even when small
    regions are filtered out by ``min_users``.
    """

    if level not in {"province", "city"}:
        raise ValueError("level 只能是 'province' 或 'city'")
    if min_users < 1:
        raise ValueError("min_users 必须大于等于 1")

    required = ["user_id", "pay_time", "amount", level]
    if level == "city":
        required.append("province")
    _require_columns(orders_df, required)

    orders = orders_df.copy()
    orders["pay_time"] = pd.to_datetime(
        orders["pay_time"], format="mixed", errors="coerce"
    )
    orders = orders.dropna(subset=["user_id", "pay_time"])
    if orders.empty:
        return pd.DataFrame(
            columns=[
                "region",
                "user_count",
                "order_count",
                "repurchase_users",
                "repurchase_rate_pct",
                "repurchase_rate_lower_pct",
                "repurchase_rate_upper_pct",
                "total_net_revenue",
                "avg_user_ltv",
                "avg_order_value",
                "refund_rate_pct",
                "user_share_pct",
                "revenue_share_pct",
            ]
        )

    unknown = "未知"
    if level == "province":
        orders["region"] = orders["province"].fillna(unknown).astype(str).str.strip()
    else:
        province = orders["province"].fillna(unknown).astype(str).str.strip()
        city = orders["city"].fillna(unknown).astype(str).str.strip()
        orders["region"] = province + " / " + city
    orders.loc[orders["region"].eq(""), "region"] = unknown

    revenue_col = "net_amount" if "net_amount" in orders.columns else "amount"
    orders[revenue_col] = pd.to_numeric(orders[revenue_col], errors="coerce").fillna(0.0)
    orders["quantity"] = pd.to_numeric(
        orders.get("quantity", pd.Series(1, index=orders.index)), errors="coerce"
    ).fillna(0.0)
    orders["refund_flag"] = pd.to_numeric(
        orders.get("refund_flag", pd.Series(0, index=orders.index)), errors="coerce"
    ).fillna(0.0)

    region_frequency = (
        orders.groupby(["user_id", "region"], as_index=False)
        .agg(region_order_count=("region", "size"), first_region_order=("pay_time", "min"))
        .sort_values(
            ["user_id", "region_order_count", "first_region_order", "region"],
            ascending=[True, False, True, True],
        )
    )
    primary_region = region_frequency.drop_duplicates("user_id")[["user_id", "region"]]
    attributed = orders.drop(columns="region").merge(primary_region, on="user_id", how="inner")

    user_metrics = (
        attributed.groupby(["user_id", "region"], as_index=False)
        .agg(
            order_count=("pay_time", "size"),
            user_net_revenue=(revenue_col, "sum"),
            user_refund_orders=("refund_flag", "sum"),
        )
    )
    user_metrics["repurchase_flag"] = (user_metrics["order_count"] >= 2).astype(int)

    summary = (
        user_metrics.groupby("region", as_index=False)
        .agg(
            user_count=("user_id", "nunique"),
            order_count=("order_count", "sum"),
            repurchase_users=("repurchase_flag", "sum"),
            total_net_revenue=("user_net_revenue", "sum"),
            refund_orders=("user_refund_orders", "sum"),
        )
    )
    summary["repurchase_rate_pct"] = 100 * summary["repurchase_users"] / summary["user_count"]

    # Wilson interval is more decision-useful than ranking small regions by a
    # volatile point estimate alone.
    z = 1.96
    n = summary["user_count"].astype(float)
    p = summary["repurchase_users"] / n
    denominator = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denominator
    margin = z * np.sqrt((p * (1 - p) + z**2 / (4 * n)) / n) / denominator
    summary["repurchase_rate_lower_pct"] = 100 * (centre - margin)
    summary["repurchase_rate_upper_pct"] = 100 * (centre + margin)

    summary["avg_user_ltv"] = summary["total_net_revenue"] / summary["user_count"]
    summary["avg_order_value"] = summary["total_net_revenue"] / summary["order_count"]
    summary["refund_rate_pct"] = 100 * summary["refund_orders"] / summary["order_count"]
    total_users = summary["user_count"].sum()
    total_revenue = summary["total_net_revenue"].sum()
    summary["user_share_pct"] = 100 * summary["user_count"] / total_users
    summary["revenue_share_pct"] = np.where(
        total_revenue != 0,
        100 * summary["total_net_revenue"] / total_revenue,
        0.0,
    )

    summary = summary.loc[summary["user_count"] >= min_users].copy()
    numeric_columns = [
        "repurchase_rate_pct",
        "repurchase_rate_lower_pct",
        "repurchase_rate_upper_pct",
        "total_net_revenue",
        "avg_user_ltv",
        "avg_order_value",
        "refund_rate_pct",
        "user_share_pct",
        "revenue_share_pct",
    ]
    summary[numeric_columns] = summary[numeric_columns].round(2)
    return summary.drop(columns="refund_orders").sort_values(
        ["user_count", "region"], ascending=[False, True]
    ).reset_index(drop=True)


def build_repurchase_snapshot(
    orders_df: pd.DataFrame,
    observation_end: str | pd.Timestamp,
    prediction_end: str | pd.Timestamp,
) -> pd.DataFrame:
    """Build leakage-safe user features and a future repurchase label.

    Features use orders on or before ``observation_end``.  The target equals 1
    when the same user places any order after the observation window and on or
    before ``prediction_end``.  Refund orders retain their behavioral meaning;
    revenue features use ``net_amount`` when available.
    """

    _require_columns(orders_df, ["user_id", "pay_time", "amount"])
    observation_boundary = _inclusive_date_boundary(observation_end)
    prediction_boundary = _inclusive_date_boundary(prediction_end)
    if prediction_boundary <= observation_boundary:
        raise ValueError("prediction_end 必须晚于 observation_end")

    orders = orders_df.copy()
    orders["pay_time"] = pd.to_datetime(
        orders["pay_time"], format="mixed", errors="coerce"
    )
    orders = orders.dropna(subset=["user_id", "pay_time"])
    revenue_col = "net_amount" if "net_amount" in orders.columns else "amount"
    orders[revenue_col] = pd.to_numeric(orders[revenue_col], errors="coerce").fillna(0.0)
    orders["quantity"] = pd.to_numeric(
        orders.get("quantity", pd.Series(1, index=orders.index)), errors="coerce"
    ).fillna(0.0)
    orders["refund_flag"] = pd.to_numeric(
        orders.get("refund_flag", pd.Series(0, index=orders.index)), errors="coerce"
    ).fillna(0.0)

    history = orders.loc[orders["pay_time"] < observation_boundary].copy()
    future = orders.loc[
        (orders["pay_time"] >= observation_boundary)
        & (orders["pay_time"] < prediction_boundary)
    ].copy()
    if history.empty:
        raise ValueError("观察窗口内没有可用订单")

    history["purchase_date"] = history["pay_time"].dt.normalize()
    history["purchase_month"] = history["pay_time"].dt.to_period("M").astype(str)
    snapshot = (
        history.groupby("user_id", as_index=False)
        .agg(
            first_purchase=("pay_time", "min"),
            last_purchase=("pay_time", "max"),
            order_count=("pay_time", "size"),
            active_days=("purchase_date", "nunique"),
            active_months=("purchase_month", "nunique"),
            total_net_amount=(revenue_col, "sum"),
            avg_order_value=(revenue_col, "mean"),
            total_quantity=("quantity", "sum"),
            refund_rate=("refund_flag", "mean"),
        )
    )
    snapshot["recency_days"] = np.floor(
        (observation_boundary - snapshot["last_purchase"]).dt.total_seconds() / 86400
    ).clip(lower=0)
    snapshot["customer_age_days"] = np.floor(
        (observation_boundary - snapshot["first_purchase"]).dt.total_seconds() / 86400
    ).clip(lower=0)

    future_user = (
        future.groupby("user_id", as_index=False)
        .agg(future_order_count=("pay_time", "size"), future_net_amount=(revenue_col, "sum"))
    )
    snapshot = snapshot.merge(future_user, on="user_id", how="left")
    snapshot[["future_order_count", "future_net_amount"]] = snapshot[
        ["future_order_count", "future_net_amount"]
    ].fillna(0)
    snapshot["repurchase_next_window"] = (snapshot["future_order_count"] > 0).astype(int)
    snapshot["observation_end"] = observation_boundary - pd.Timedelta(microseconds=1)
    snapshot["prediction_end"] = prediction_boundary - pd.Timedelta(microseconds=1)

    ordered_columns = [
        "user_id",
        *DEFAULT_MODEL_FEATURES,
        "repurchase_next_window",
        "future_order_count",
        "future_net_amount",
        "first_purchase",
        "last_purchase",
        "observation_end",
        "prediction_end",
    ]
    return snapshot[ordered_columns].sort_values("user_id").reset_index(drop=True)


def _stratified_split(
    target: np.ndarray,
    test_size: float,
    random_state: int,
) -> tuple[np.ndarray, np.ndarray]:
    if not 0 < test_size < 1:
        raise ValueError("test_size 必须在 0 和 1 之间")
    rng = np.random.default_rng(random_state)
    train_parts: list[np.ndarray] = []
    test_parts: list[np.ndarray] = []
    for label in np.unique(target):
        indices = np.flatnonzero(target == label)
        if len(indices) < 2:
            raise ValueError("每个目标类别至少需要 2 个样本")
        rng.shuffle(indices)
        test_count = min(len(indices) - 1, max(1, int(round(len(indices) * test_size))))
        test_parts.append(indices[:test_count])
        train_parts.append(indices[test_count:])
    train_indices = np.concatenate(train_parts)
    test_indices = np.concatenate(test_parts)
    rng.shuffle(train_indices)
    rng.shuffle(test_indices)
    return train_indices, test_indices


def _sigmoid(values: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(values, -35, 35)))


def _roc_auc(target: np.ndarray, scores: np.ndarray) -> float:
    positive = target == 1
    positive_count = int(positive.sum())
    negative_count = len(target) - positive_count
    if positive_count == 0 or negative_count == 0:
        return float("nan")
    ranks = pd.Series(scores).rank(method="average").to_numpy()
    auc = (
        ranks[positive].sum() - positive_count * (positive_count + 1) / 2
    ) / (positive_count * negative_count)
    return float(auc)


def _ranking_metrics(
    target: np.ndarray,
    scores: np.ndarray,
    top_fraction: float,
) -> Dict[str, float]:
    if not 0 < top_fraction <= 1:
        raise ValueError("top_fraction 必须在 0 和 1 之间")
    selected_count = max(1, int(np.ceil(len(target) * top_fraction)))
    selected = np.argsort(-scores, kind="stable")[:selected_count]
    base_rate = float(target.mean())
    precision = float(target[selected].mean())
    positive_count = int(target.sum())
    recall = float(target[selected].sum() / positive_count) if positive_count else 0.0
    lift = float(precision / base_rate) if base_rate else float("nan")
    return {
        "top_fraction": top_fraction,
        "top_user_count": selected_count,
        "precision_at_top": precision,
        "recall_at_top": recall,
        "lift_at_top": lift,
    }


def train_repurchase_propensity_model(
    snapshot_df: pd.DataFrame,
    feature_columns: Sequence[str] = DEFAULT_MODEL_FEATURES,
    test_size: float = 0.25,
    random_state: int = 42,
    learning_rate: float = 0.08,
    max_iter: int = 3000,
    l2: float = 0.2,
    top_fraction: float = 0.2,
) -> Dict[str, object]:
    """Fit an explainable NumPy logistic baseline and evaluate a holdout set.

    The standardized coefficients and odds ratios make the model auditable.
    This intentionally avoids adding a heavyweight machine-learning dependency
    to the project; it is a targeting baseline, not a production causal model.
    """

    target_col = "repurchase_next_window"
    _require_columns(snapshot_df, ["user_id", target_col, *feature_columns])
    if max_iter < 1 or learning_rate <= 0 or l2 < 0:
        raise ValueError("模型超参数必须为有效正值（l2 可为 0）")

    snapshot = snapshot_df.reset_index(drop=True).copy()
    features = snapshot[list(feature_columns)].apply(pd.to_numeric, errors="coerce")
    if features.isna().any().any():
        missing = features.columns[features.isna().any()].tolist()
        raise ValueError(f"模型特征包含缺失或非数值: {missing}")
    target = pd.to_numeric(snapshot[target_col], errors="raise").to_numpy(dtype=int)
    if not set(np.unique(target)).issubset({0, 1}) or len(np.unique(target)) != 2:
        raise ValueError("目标字段必须同时包含 0 和 1")

    x = features.to_numpy(dtype=float)
    train_indices, test_indices = _stratified_split(target, test_size, random_state)
    mean = x[train_indices].mean(axis=0)
    scale = x[train_indices].std(axis=0)
    scale = np.where(scale == 0, 1.0, scale)
    x_standardized = (x - mean) / scale

    x_train = x_standardized[train_indices]
    y_train = target[train_indices].astype(float)
    positive_rate = np.clip(y_train.mean(), 1e-6, 1 - 1e-6)
    weights = np.zeros(x_train.shape[1], dtype=float)
    intercept = float(np.log(positive_rate / (1 - positive_rate)))

    for _ in range(max_iter):
        probabilities = _sigmoid(x_train @ weights + intercept)
        error = probabilities - y_train
        weight_gradient = x_train.T @ error / len(x_train) + l2 * weights / len(x_train)
        intercept_gradient = float(error.mean())
        weights -= learning_rate * weight_gradient
        intercept -= learning_rate * intercept_gradient

    all_scores = _sigmoid(x_standardized @ weights + intercept)
    test_target = target[test_indices]
    test_scores = all_scores[test_indices]
    clipped_scores = np.clip(test_scores, 1e-12, 1 - 1e-12)
    ranking = _ranking_metrics(test_target, test_scores, top_fraction)
    metrics = {
        "train_users": int(len(train_indices)),
        "test_users": int(len(test_indices)),
        "test_positive_users": int(test_target.sum()),
        "test_base_rate": float(test_target.mean()),
        "roc_auc": _roc_auc(test_target, test_scores),
        "log_loss": float(
            -np.mean(test_target * np.log(clipped_scores) + (1 - test_target) * np.log(1 - clipped_scores))
        ),
        **ranking,
    }

    coefficients = pd.DataFrame(
        {
            "feature": list(feature_columns),
            "coefficient_std": weights,
            "odds_ratio_per_std": np.exp(np.clip(weights, -20, 20)),
        }
    )
    coefficients["direction"] = np.where(
        coefficients["coefficient_std"] >= 0, "提高复购倾向", "降低复购倾向"
    )
    coefficients["abs_coefficient"] = coefficients["coefficient_std"].abs()
    coefficients = coefficients.sort_values("abs_coefficient", ascending=False).reset_index(drop=True)

    scored = snapshot.copy()
    scored["propensity_score"] = all_scores
    scored["data_split"] = "train"
    scored.loc[test_indices, "data_split"] = "test"
    score_percentile = scored["propensity_score"].rank(method="first", ascending=False, pct=True)
    scored["propensity_band"] = pd.cut(
        score_percentile,
        bins=[0, 0.2, 0.4, 0.6, 0.8, 1.0],
        labels=["A-最高", "B-较高", "C-中等", "D-较低", "E-最低"],
        include_lowest=True,
    )

    model = {
        "feature_columns": list(feature_columns),
        "feature_mean": mean,
        "feature_scale": scale,
        "coefficients": weights,
        "intercept": intercept,
    }
    return {
        "metrics": metrics,
        "coefficients": coefficients,
        "scored_users": scored.sort_values("propensity_score", ascending=False).reset_index(drop=True),
        "model": model,
    }


def score_repurchase_propensity(
    snapshot_df: pd.DataFrame,
    model: Dict[str, object],
) -> np.ndarray:
    """Score another snapshot with a fitted propensity model."""

    feature_columns = list(model["feature_columns"])
    _require_columns(snapshot_df, feature_columns)
    x = snapshot_df[feature_columns].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
    if np.isnan(x).any():
        raise ValueError("模型特征包含缺失或非数值")
    standardized = (x - np.asarray(model["feature_mean"])) / np.asarray(model["feature_scale"])
    return _sigmoid(standardized @ np.asarray(model["coefficients"]) + float(model["intercept"]))


def simulate_campaign_roi(
    scored_users: pd.DataFrame,
    target_fraction: float = 0.2,
    absolute_uplift_rates: Iterable[float] = (0.005, 0.01, 0.02, 0.03),
    average_revenue_per_conversion: float | None = None,
    gross_margin_rate: float = 0.35,
    contact_cost_per_user: float = 0.30,
    incentive_cost_per_conversion: float = 8.0,
) -> pd.DataFrame:
    """Evaluate editable campaign ROI scenarios for the top-scored users.

    Incentive cost is charged to *all* expected converters, not only incremental
    converters.  This conservative assumption accounts for discounts given to
    users who might have purchased anyway.  Uplift is an experiment assumption,
    not a causal estimate from this observational dataset.
    """

    _require_columns(scored_users, ["propensity_score"])
    if not 0 < target_fraction <= 1:
        raise ValueError("target_fraction 必须在 0 和 1 之间")
    if not 0 < gross_margin_rate <= 1:
        raise ValueError("gross_margin_rate 必须在 0 和 1 之间")
    if contact_cost_per_user < 0 or incentive_cost_per_conversion < 0:
        raise ValueError("成本参数不能为负数")

    target_count = max(1, int(np.ceil(len(scored_users) * target_fraction)))
    target_users = scored_users.nlargest(target_count, "propensity_score")
    if "repurchase_next_window" in target_users.columns:
        historical_rate = float(target_users["repurchase_next_window"].mean())
    else:
        historical_rate = float(target_users["propensity_score"].mean())

    if average_revenue_per_conversion is None:
        if "future_net_amount" not in target_users.columns:
            raise ValueError(
                "未提供 average_revenue_per_conversion，且数据中没有 future_net_amount"
            )
        if "repurchase_next_window" in target_users.columns:
            converters = target_users.loc[target_users["repurchase_next_window"] == 1]
        else:
            converters = target_users.loc[target_users["future_net_amount"] > 0]
        if converters.empty:
            raise ValueError("目标人群没有历史转化样本，无法估算单次转化收入")
        average_revenue_per_conversion = float(converters["future_net_amount"].mean())
    if average_revenue_per_conversion <= 0:
        raise ValueError("average_revenue_per_conversion 必须大于 0")

    contribution_per_incremental_conversion = (
        average_revenue_per_conversion * gross_margin_rate - incentive_cost_per_conversion
    )
    if contribution_per_incremental_conversion > 0:
        break_even_uplift = (
            contact_cost_per_user + historical_rate * incentive_cost_per_conversion
        ) / contribution_per_incremental_conversion
    else:
        break_even_uplift = float("inf")

    rows = []
    for uplift in absolute_uplift_rates:
        uplift = float(uplift)
        if uplift < 0 or historical_rate + uplift > 1:
            raise ValueError("absolute_uplift_rates 必须非负，且不能使转化率超过 100%")
        incremental_conversions = target_count * uplift
        expected_total_conversions = target_count * (historical_rate + uplift)
        incremental_revenue = incremental_conversions * average_revenue_per_conversion
        incremental_gross_profit = incremental_revenue * gross_margin_rate
        campaign_cost = (
            target_count * contact_cost_per_user
            + expected_total_conversions * incentive_cost_per_conversion
        )
        net_benefit = incremental_gross_profit - campaign_cost
        roi = net_benefit / campaign_cost if campaign_cost else float("inf")
        rows.append(
            {
                "targeted_users": target_count,
                "historical_conversion_rate_pct": historical_rate * 100,
                "absolute_uplift_pp": uplift * 100,
                "expected_incremental_conversions": incremental_conversions,
                "average_revenue_per_conversion": average_revenue_per_conversion,
                "incremental_revenue": incremental_revenue,
                "incremental_gross_profit": incremental_gross_profit,
                "campaign_cost": campaign_cost,
                "net_benefit": net_benefit,
                "roi_pct": roi * 100,
                "break_even_uplift_pp": break_even_uplift * 100,
            }
        )

    result = pd.DataFrame(rows)
    numeric_columns = result.select_dtypes(include="number").columns
    result[numeric_columns] = result[numeric_columns].round(2)
    return result
