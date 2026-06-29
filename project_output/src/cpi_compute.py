# -*- coding: utf-8 -*-
"""
电商高频消费者价格指数 (CPI) 计算系统 — 云端版
=======================================================
支持两种运行模式：
  --mode local   : 本地 CSV 计算 (默认, 无需云服务)
  --mode cloud   : ClickHouse + OSS 云端计算 (需配置 config.yaml)

技术栈：阿里云 OSS → ClickHouse (S3引擎) → Python 聚合 → Matplotlib 可视化

算法核心：
  1. 拉氏价格指数 (Laspeyres Index)
  2. 以首日(2025-05-17)为基期
  3. 三级分层加权聚合：小类(3) → 中类(2) → 大类(1)
  4. 异常值处理（Z-score > 3 过滤）
"""

import os, sys, argparse, warnings
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from collections import defaultdict

warnings.filterwarnings("ignore")

# ============================================================
# 0. 配置
# ============================================================
DATA_DIR = r"C:\Users\123\Desktop\dsj\data"
OUTPUT_DIR = r"C:\Users\123\Desktop\dsj\project_output\output"
BASE_DATE = "2025-05-17"
ENCODING = "gbk"
ZSCORE_THRESHOLD = 3.0

os.makedirs(OUTPUT_DIR, exist_ok=True)

# 中文字体
plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def run_cloud_mode():
    """
    云端模式：ClickHouse S3引擎直读 OSS → SQL聚合 → Python取结果画图
    架构：本地CSV →(oss_upload.py)→ OSS →(S3引擎)→ ClickHouse →(clickhouse-driver)→ Python
    """
    from clickhouse_driver import Client
    import yaml

    # 加载配置
    CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.yaml")
    if not os.path.exists(CONFIG_PATH):
        print("错误: 云端模式需要 config.yaml")
        print("请复制 config.yaml.template → config.yaml 并填入真实密钥")
        sys.exit(1)

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    ck_cfg = config["clickhouse"]

    print("=" * 60)
    print("  [云端模式] 连接 ClickHouse ...")
    print("=" * 60)

    client = Client(
        host=ck_cfg["host"],
        port=ck_cfg["port"],
        user=ck_cfg["user"],
        password=ck_cfg["password"],
        database=ck_cfg["database"],
    )

    # 测试连接
    result = client.execute("SELECT count() FROM daily_price_oss")
    print(f"  OSS外表总行数: {result[0][0]}")
    print(f"  ClickHouse 连接成功!")

    # ============================================================
    # 加载元数据（本地表）
    # ============================================================
    cat_df = pd.read_csv(os.path.join(DATA_DIR, "categories.csv"), encoding=ENCODING)
    cat_df["category_id"] = cat_df["category_id"].astype(np.int64)
    cat_df["parent"] = cat_df["parent"].fillna(0).astype(np.int64)

    top_cats = cat_df[cat_df["hierarchy"] == 1].copy()
    top_cat_weights = dict(zip(top_cats["category_id"], top_cats["weight"]))

    # 构建父子映射
    parent_map = {}
    for _, row in cat_df.iterrows():
        if row["parent"] != 0:
            parent_map[row["category_id"]] = row["parent"]

    def find_top_category(cat_id):
        depth = 0
        while cat_id in parent_map and depth < 10:
            cat_id = parent_map[cat_id]
            depth += 1
        return cat_id

    # 构建 category_id → top_category_id
    cat_to_top = {row["category_id"]: find_top_category(row["category_id"])
                  for _, row in cat_df.iterrows()}

    # ============================================================
    # ClickHouse SQL：每日各小类加权均价
    # ============================================================
    print("=" * 60)
    print("  ClickHouse 聚合计算中 ...")
    print("=" * 60)

    # 基期价格
    base_rows = client.execute("""
        SELECT dp.category_id,
               sum(dp.price * p.weight) / sum(p.weight) AS base_price
        FROM daily_price_oss AS dp
        INNER JOIN products AS p ON dp.product_id = p.product_id
        WHERE toDate(dp.change_date) = '2025-05-17'
          AND dp.price IS NOT NULL AND dp.price > 0
        GROUP BY dp.category_id
    """)
    base_prices = {int(row[0]): float(row[1]) for row in base_rows}
    print(f"  基期价格覆盖 {len(base_prices)} 个分类")

    # 每日价格
    daily_rows = client.execute("""
        SELECT toDate(dp.change_date) AS date,
               dp.category_id,
               sum(dp.price * p.weight) / sum(p.weight) AS avg_price
        FROM daily_price_oss AS dp
        INNER JOIN products AS p ON dp.product_id = p.product_id
        WHERE dp.price IS NOT NULL AND dp.price > 0
        GROUP BY date, dp.category_id
        ORDER BY date, dp.category_id
    """)

    print(f"  获取 {len(daily_rows)} 条日聚合记录")

    # ============================================================
    # 拉氏指数计算（三级加权聚合, Python侧完成）
    # ============================================================
    daily_data = defaultdict(list)  # date_str → [(category_id, avg_price)]
    for row in daily_rows:
        date_str = str(row[0])
        daily_data[date_str].append((int(row[1]), float(row[2])))

    all_dates = sorted(daily_data.keys())
    daily_overall = []

    for date_str in all_dates:
        cat_ratios = {}
        for cat_id, avg_price in daily_data[date_str]:
            if cat_id in base_prices and base_prices[cat_id] > 0:
                cat_ratios[cat_id] = avg_price / base_prices[cat_id]

        # 聚合到大类
        top_ratios = defaultdict(list)
        for cat_id, ratio in cat_ratios.items():
            top_cat = cat_to_top.get(cat_id, cat_id)
            top_ratios[top_cat].append(ratio)

        # 大类均值
        top_mean_ratios = {}
        for top_cat, ratios in top_ratios.items():
            top_mean_ratios[top_cat] = sum(ratios) / len(ratios) if ratios else 1.0

        # 总体 CPI
        weighted_sum = 0.0
        weight_total = 0.0
        for top_cat, ratio in top_mean_ratios.items():
            w = top_cat_weights.get(top_cat, 0)
            weighted_sum += ratio * w
            weight_total += w

        overall_index = (weighted_sum / weight_total) * 100 if weight_total > 0 else 100.0
        daily_overall.append(overall_index)

    # ============================================================
    # 可视化（同本地模式）
    # ============================================================
    print("=" * 60)
    print("  可视化")
    print("=" * 60)

    dates = pd.to_datetime(all_dates)

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(16, 10))
    ax1.plot(dates, daily_overall, color="#2196F3", linewidth=1.2, alpha=0.9)
    ax1.axhline(y=100, color="red", linestyle="--", linewidth=0.8, alpha=0.5, label="基期线 (100)")
    ax1.set_title("电商高频CPI — 日度趋势 (ClickHouse云端计算)", fontsize=16, fontweight="bold")
    ax1.set_ylabel("价格指数 (基期=100)")
    ax1.legend(loc="upper left")
    ax1.grid(True, alpha=0.3)
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax1.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    plt.setp(ax1.xaxis.get_majorticklabels(), rotation=45)

    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_DIR, "cpi_cloud.png"), dpi=150, bbox_inches="tight")
    plt.close()
    print("  已保存: cpi_cloud.png")

    # 保存 CSV
    ts_df = pd.DataFrame({"date": dates, "cpi": daily_overall})
    ts_df.to_csv(os.path.join(OUTPUT_DIR, "cpi_cloud_series.csv"), index=False, encoding="utf-8-sig")
    print("  已保存: cpi_cloud_series.csv")

    print("\n  [云端模式] 全部完成!")


def run_local_mode():
    """本地模式：原始逻辑，直接读本地 CSV"""
    print("=" * 60)
    print("  [本地模式] 加载分类体系与产品元数据")
    print("=" * 60)

    cat_df = pd.read_csv(os.path.join(DATA_DIR, "categories.csv"), encoding=ENCODING)
    cat_df["category_id"] = cat_df["category_id"].astype(np.int64)
    cat_df["parent"] = cat_df["parent"].fillna(0).astype(np.int64)
    print(f"  分类表: {cat_df.shape[0]} 行")

    children_map = defaultdict(list)
    parent_map = {}
    for _, row in cat_df.iterrows():
        if row["parent"] != 0:
            children_map[row["parent"]].append(row["category_id"])
            parent_map[row["category_id"]] = row["parent"]

    top_cats = cat_df[cat_df["hierarchy"] == 1].copy()
    print(f"  大类(一级)数量: {len(top_cats)}")

    prod_df = pd.read_csv(os.path.join(DATA_DIR, "products.csv"), encoding=ENCODING)
    prod_df["product_id"] = prod_df["product_id"].astype(np.int64)
    prod_df["category_id"] = prod_df["category_id"].astype(np.int64)
    print(f"  产品表: {prod_df.shape[0]} 行")

    prod_cat_map = dict(zip(prod_df["product_id"], prod_df["category_id"]))

    def find_top_category(cat_id, max_depth=10):
        depth = 0
        while cat_id in parent_map and depth < max_depth:
            cat_id = parent_map[cat_id]
            depth += 1
        return cat_id

    cat_to_top = {cid: find_top_category(cid) for cid in cat_df["category_id"]}
    top_cat_weights = dict(zip(top_cats["category_id"], top_cats["weight"]))

    print("=" * 60)
    print("  Step 2: 加载每日价格数据并计算加权均价")
    print("=" * 60)

    daily_files = sorted(os.listdir(os.path.join(DATA_DIR, "daily_price")))
    print(f"  发现 {len(daily_files)} 个日价格文件")

    base_prices = {}
    all_dates = []
    daily_indices_l1 = []
    daily_overall = []

    for fi, fname in enumerate(daily_files):
        date_str = fname.replace("daily_prices_", "").replace(".csv", "")

        df = pd.read_csv(os.path.join(DATA_DIR, "daily_price", fname), encoding=ENCODING)
        df["product_id"] = df["product_id"].astype(np.int64)
        df["category_id"] = df["category_id"].astype(np.int64)

        df = df.dropna(subset=["price"])

        log_prices = np.log1p(df["price"].values)
        mean_lp = log_prices.mean()
        std_lp = log_prices.std()
        if std_lp > 0:
            z_scores = np.abs((log_prices - mean_lp) / std_lp)
            df = df[z_scores < ZSCORE_THRESHOLD]

        if fi == 0:
            for _, row in df.iterrows():
                base_prices[row["product_id"]] = row["price"]

        cat_prices = defaultdict(list)
        for _, row in df.iterrows():
            cat_prices[row["category_id"]].append(row["price"])

        cat_avg = {}
        for cid, prices in cat_prices.items():
            cat_avg[cid] = sum(prices) / len(prices)

        if fi == 0:
            base_cat_avg = dict(cat_avg)

        cat_ratios = {}
        for cid, avg_p in cat_avg.items():
            if cid in base_cat_avg and base_cat_avg[cid] > 0:
                cat_ratios[cid] = avg_p / base_cat_avg[cid]

        top_ratios = defaultdict(list)
        for cid, ratio in cat_ratios.items():
            top_cat = cat_to_top.get(cid, cid)
            top_ratios[top_cat].append(ratio)

        top_mean_ratios = {}
        for tc, ratios in top_ratios.items():
            top_mean_ratios[tc] = sum(ratios) / len(ratios) if ratios else 1.0

        weighted_sum = 0.0
        weight_total = 0.0
        for tc, ratio in top_mean_ratios.items():
            w = top_cat_weights.get(tc, 0)
            weighted_sum += ratio * w
            weight_total += w

        overall = (weighted_sum / weight_total) * 100 if weight_total > 0 else 100.0
        all_dates.append(date_str)
        daily_overall.append(overall)

        if (fi + 1) % 200 == 0 or fi == 0:
            print(f"  处理进度: {fi+1}/{len(daily_files)} ... CPI = {overall:.2f}")

    # ============================================================
    # 可视化
    # ============================================================
    print("=" * 60)
    print("  可视化")
    print("=" * 60)

    dates = pd.to_datetime(all_dates)

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(16, 10))
    ax1.plot(dates, daily_overall, color="#2196F3", linewidth=1.2, alpha=0.9)
    ax1.axhline(y=100, color="red", linestyle="--", linewidth=0.8, alpha=0.5, label="基期线 (100)")
    ax1.set_title("电商高频CPI — 日度趋势 (本地计算)", fontsize=16, fontweight="bold")
    ax1.set_ylabel("价格指数 (基期=100)")
    ax1.legend(loc="upper left")
    ax1.grid(True, alpha=0.3)
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax1.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    plt.setp(ax1.xaxis.get_majorticklabels(), rotation=45)

    colors = plt.cm.tab10(np.linspace(0, 1, 8))
    for ci, (_, cat_row) in enumerate(top_cats.iterrows()):
        cat_name = cat_row["category"]
        cat_id = cat_row["category_id"]
        series = []
        for day_data in daily_indices_l1:
            match = day_data[day_data["top_cat"] == cat_id]
            if len(match) > 0:
                series.append(match.iloc[0]["cat_ratio"] * 100)
            else:
                series.append(np.nan)
        ax2.plot(dates, series, color=colors[ci], linewidth=0.9, alpha=0.85, label=cat_name)

    ax2.set_title("八大类商品价格指数分项趋势", fontsize=14, fontweight="bold")
    ax2.set_ylabel("分类价格指数 (基期=100)")
    ax2.legend(loc="upper left", fontsize=8, ncol=2)
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_DIR, "cpi_overall.png"), dpi=150, bbox_inches="tight")
    plt.close()
    print("  已保存: cpi_overall.png")

    # 统计
    valid = [x for x in daily_overall if not np.isnan(x)]
    print(f"  总天数: {len(all_dates)}")
    print(f"  最终 CPI: {valid[-1]:.2f}  最高: {max(valid):.2f}  最低: {min(valid):.2f}")

    ts_df = pd.DataFrame({"date": dates, "cpi": daily_overall})
    ts_df.to_csv(os.path.join(OUTPUT_DIR, "cpi_time_series.csv"), index=False, encoding="utf-8-sig")
    print("  已保存: cpi_time_series.csv")
    print("\n  [本地模式] 全部完成!")


# ============================================================
# 入口
# ============================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="电商高频CPI计算系统")
    parser.add_argument("--mode", choices=["local", "cloud"], default="local",
                        help="local=本地CSV计算, cloud=ClickHouse云端计算")
    args = parser.parse_args()

    if args.mode == "cloud":
        run_cloud_mode()
        print("\n  架构: CSV → OSS → ClickHouse (S3引擎) → Python 可视化")
    else:
        run_local_mode()
        print("\n  架构: CSV → Python (pandas/numpy) 本地计算")
