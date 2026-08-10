# 电商用户复购行为与生命周期分析

[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
[![SQL](https://img.shields.io/badge/SQL-MySQL%208.0-orange.svg)](https://www.mysql.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

> **业务问题**：电商平台获客成本持续上升，但大量用户首购后未产生复购，用户生命周期价值不足。本项目通过订单数据，识别复购规律、量化留存趋势、划分生命周期，为精细化运营提供数据支持。

---

## 分析框架

```
业务数据库
    ↓
SQL 数据加工（sql/）         ← 清洗、聚合、打标签、生成特征字段
    ↓
分析数据集（CSV）
    ↓
Python 分析展示（src/ + notebooks/）  ← 统计、可视化、业务洞察
    ↓
运营策略建议
```

**核心原则**：SQL 负责数据处理，Python 负责分析展示。各司其职，不重复计算。

---

## 项目结构

```
E-commerce-LifeCycle-Analysis/
├── sql/                                # SQL 数据加工层
│   ├── 01_create_tables.sql            #   建表（4 张业务表 + 索引）
│   ├── 02_clean_orders.sql             #   清洗（剔除测试用户、未支付、异常值）
│   ├── 03_user_purchase_features.sql   #   用户消费特征宽表（聚合）
│   ├── 04_repurchase_features.sql      #   复购特征字段（repurchase_flag 等）
│   ├── 05_cohort_features.sql          #   同期群留存矩阵
│   └── 06_lifecycle_features.sql       #   生命周期标签表
├── src/                                # Python 分析展示层
│   ├── data_loader.py                  #   数据加载（支持真实 CSV 与模拟数据）
│   ├── demo_generator.py               #   与 SQL 字段口径对齐的可复现模拟数据
│   ├── analysis.py                     #   统计分析（读取 SQL 加工后的数据计算指标）
│   ├── advanced_analysis.py            #   地域交叉、无泄漏倾向模型、ROI 情景
│   └── visualization.py                #   商业图表（6 张）
├── notebooks/                          # 分析报告（可交互）
│   ├── 01_data_exploration.ipynb       #   数据探索与质量验证
│   ├── 02_purchase_behavior.ipynb      #   用户消费画像
│   ├── 03_repurchase_analysis.ipynb    #   ★ 复购三大指标
│   ├── 04_lifecycle_analysis.ipynb     #   生命周期阶段分析
│   ├── 05_cohort_analysis.ipynb        #   同期群留存验证
│   ├── 06_rfm_analysis.ipynb           #   RFM 用户价值分层
│   ├── 07_geographic_analysis.ipynb    #   省市 × 复购 × LTV 交叉分析
│   └── 08_repurchase_prediction_roi.ipynb # 无泄漏倾向模型与 ROI 情景
├── tests/                              # Python 指标与数据契约测试
├── reports/
│   └── analysis_report.md              #   完整分析报告
├── requirements.txt
├── LICENSE
└── README.md
```

---

## 快速开始

> **数据提示**：仓库当前包含订单样例、原始 Excel 和衍生 CSV。对外发布前必须确认
> 数据授权与脱敏状态；如无法确认，应从仓库及 Git 历史中移除这些文件，仅使用
> `src.demo_generator` 提供的固定随机种子模拟数据。

```bash
pip install -r requirements.txt
jupyter notebook
# 按编号顺序打开 notebooks/ 下的文件，每个均可独立运行

# 运行自动化测试
python -m unittest discover -s tests -v
```

Notebook 默认读取仓库 `data/` 下的 SQL 导出结果。`src.demo_generator` 仅用于
无源环境下的数据契约测试与口径回归验证。

高级分析 Notebook 直接读取订单级 `clean_orders.csv`：`07` 按用户主归属地生成
省市经营画像并给出复购率 95% Wilson 置信区间；`08` 以 2019-04-30 为时间截点，
只用截点前行为预测未来 61 天复购，避免用全周期购买次数预测全周期复购标签。

MySQL 流程按 `sql/01` → 导入业务数据 → `sql/02` 至 `sql/06` 执行。复现仓库内
样例时，通过 MySQL 客户端的 `--database` 参数选择目标库，在 `temp/import_data.sql`
后执行 `temp/update_refund_only.sql` 写入退款标记；这些脚本不会再自行切换数据库。
`orders.refund_flag` 已在建表脚本中定义；其他数据源应在导入时写入该字段，未提供时
默认按未退款处理。

---

## 五个核心指标

| # | 指标 | SQL 做了什么 | Python 做了什么 |
|---|------|-------------|----------------|
| 1 | **用户复购率** | `04_repurchase_features` 生成 `repurchase_flag` 字段（0/1） | `analysis.summarize_repurchase_rate()` 统计占比 |
| 2 | **二次购买率** | `04_repurchase_features` 生成 `has_second_purchase` 字段（0/1） | `analysis.summarize_second_purchase_rate()` 统计占比 |
| 3 | **平均复购周期** | `04` 计算 `avg_purchase_interval_days` 并分档 `purchase_interval_group` | `analysis.summarize_purchase_cycle()` 汇总统计 |
| 4 | **Cohort 留存率** | `05_cohort_features` 产出留存矩阵（行=同期群，列=Month N） | `visualization.plot_cohort_heatmap()` 热力图 |
| 5 | **生命周期占比** | `06_lifecycle_features` 打 `lifecycle_stage` 标签 | `analysis.summarize_lifecycle_distribution()` 分组统计 |

当前用户粒度定义下，“用户复购率”和“二次购买率”都表示购买次数 ≥ 2 的用户占比，
因此数值相同；分别保留是为了对应用户留存和首购转化两种业务表达。Cohort 仅统计
数据截止月份之前已经成熟的观察期，未来月份保留为空值而不是记为 0%。

---

## 生命周期阶段定义

| 阶段 | SQL 判定规则（优先级从高到低） | 运营含义 |
|------|------------|---------|
| **流失风险用户** | 超过 90 天未购买 | 先判风险：召回成本高，聚焦高价值用户 |
| **活跃用户** | 近 30 天有购买，累计 ≥ 3 次 | 核心用户，优先维系 |
| **新用户** | 30 天内首次购买，仅 1 次 | 需引导二次转化 |
| **成长用户** | 已复购（≥2 次），且未进入流失窗口 | 有潜力，需提升频次 |
| **沉默用户** | 其余情况（兜底） | 可召回，需评估 ROI |

---

## 高级增长分析

| 模块 | 方法 | 当前样例结果 | 使用边界 |
|------|------|-------------|---------|
| 地域交叉 | 主归属省市、规模/复购/LTV、Wilson 区间 | 上海规模最大；主要城市中南京复购率较高 | 描述性相关，不代表地域导致复购 |
| 复购倾向 | 时间快照、L2 逻辑回归、25% 用户留出 | AUC 0.575；Top 20% 提升度 1.49× | 交易字段有限，正式上线需时间外验证 |
| ROI 情景 | 毛利、触达成本、全部转化优惠蚕食 | 基准假设盈亏平衡约 2.84 个百分点 | 提升率是假设，必须由 A/B 实验估计 |

原始 Excel 不包含渠道和商品品类字段，因此项目没有构造虚假维度。后续数据源只要
补充 `channel`、`category` 或活动标识，即可沿用地域交叉与倾向评估框架扩展分析。

---

## 技术栈与关键词

`Python` `Pandas` `NumPy` `SQL` `MySQL` `用户复购分析` `Cohort 分析` `生命周期分析` `逻辑回归` `ROI` `数据可视化` `用户留存`

---

## 项目定位与适用边界

本项目聚焦交易发生后的用户留存与价值增长，覆盖复购、购买周期、Cohort、生命周期、
RFM、地域经营和营销 ROI。由于源数据不包含曝光、点击、商品品类、渠道及营销触达
记录，项目不评估站内转化漏斗、推荐效果或活动因果增量；相关结论均按现有字段能力
限定使用范围。

---

## License

MIT
