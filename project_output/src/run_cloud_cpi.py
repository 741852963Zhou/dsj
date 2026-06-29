import requests, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
from collections import defaultdict
import os

host = "cc-bp1920384z4zy0s9z.public.clickhouse.ads.aliyuncs.com"
auth = ("dsj_admin", "123456Zhou@")

def q(sql):
    r = requests.post(f"http://{host}:8123/", auth=auth, data=sql.encode(), timeout=120)
    if r.status_code == 200:
        return r.text.strip()
    else:
        raise Exception(f"Query failed: {r.text[:200]}")

print("=== ClickHouse 云端 CPI 计算 ===")

# 基期价格
print("\n[1] 基期加权均价 (2025-05-17)...")
base_rows = q("""
SELECT dp.category_id,
       sum(dp.price * COALESCE(p.weight,1)) / sum(COALESCE(p.weight,1)) AS base_price
FROM cpi_db.daily_price_local AS dp
INNER JOIN cpi_db.products AS p ON dp.product_id = p.product_id
WHERE dp.change_date = '2025-05-17'
  AND dp.price IS NOT NULL AND dp.price > 0
GROUP BY dp.category_id
""")

base_prices = {}
for line in base_rows.split("\n"):
    if line:
        parts = line.split("\t")
        base_prices[int(parts[0])] = float(parts[1])
print(f"  基期覆盖 {len(base_prices)} 个分类")

# 每日加权均价
print("\n[2] 每日加权均价聚合...")
daily_rows = q("""
SELECT dp.change_date, dp.category_id,
       sum(dp.price * COALESCE(p.weight,1)) / sum(COALESCE(p.weight,1)) AS avg_price
FROM cpi_db.daily_price_local AS dp
INNER JOIN cpi_db.products AS p ON dp.product_id = p.product_id
WHERE dp.price IS NOT NULL AND dp.price > 0
GROUP BY dp.change_date, dp.category_id
ORDER BY dp.change_date, dp.category_id
""")

# 加载分类体系
DATA_DIR = r"C:\Users\123\Desktop\dsj\data"
cat_df = pd.read_csv(os.path.join(DATA_DIR, "categories.csv"), encoding="gbk")
cat_df["parent"] = cat_df["parent"].fillna(0).astype(int)
top_cats = cat_df[cat_df["hierarchy"] == 1].copy()
top_cat_weights = dict(zip(top_cats["category_id"], top_cats["weight"]))

# 构建父子映射
parent_map = {}
for _, row in cat_df.iterrows():
    if row["parent"] != 0:
        parent_map[row["category_id"]] = row["parent"]

def find_top(cat_id):
    d = 0
    while cat_id in parent_map and d < 10:
        cat_id = parent_map[cat_id]
        d += 1
    return cat_id

cat_to_top = {row["category_id"]: find_top(row["category_id"]) for _, row in cat_df.iterrows()}

# 整理日聚合数据
print("\n[3] 拉氏指数计算...")
daily_data = defaultdict(list)
for line in daily_rows.split("\n"):
    if line:
        parts = line.split("\t")
        daily_data[parts[0]].append((int(parts[1]), float(parts[2])))

all_dates = sorted(daily_data.keys())
daily_overall = []

for date_str in all_dates:
    cat_ratios = {}
    for cat_id, avg_price in daily_data[date_str]:
        if cat_id in base_prices and base_prices[cat_id] > 0:
            cat_ratios[cat_id] = avg_price / base_prices[cat_id]
    
    top_ratios = defaultdict(list)
    for cat_id, ratio in cat_ratios.items():
        top_cat = cat_to_top.get(cat_id, cat_id)
        top_ratios[top_cat].append(ratio)
    
    weighted_sum = 0.0
    weight_total = 0.0
    for top_cat, ratios in top_ratios.items():
        mean_ratio = sum(ratios) / len(ratios) if ratios else 1.0
        w = top_cat_weights.get(top_cat, 0)
        weighted_sum += mean_ratio * w
        weight_total += w
    
    cpi = (weighted_sum / weight_total) * 100 if weight_total > 0 else 100.0
    daily_overall.append(cpi)

print(f"  计算完成，共 {len(all_dates)} 天")
print(f"  最终 CPI: {daily_overall[-1]:.2f}")
print(f"  最高 CPI: {max(daily_overall):.2f}")
print(f"  最低 CPI: {min(daily_overall):.2f}")

# 可视化
OUTPUT_DIR = r"C:\Users\123\Desktop\dsj\project_output\output"
plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False

dates = pd.to_datetime(all_dates)

fig, ax = plt.subplots(figsize=(14, 6))
ax.plot(dates, daily_overall, color="#2196F3", linewidth=1.2, alpha=0.9)
ax.axhline(y=100, color="red", linestyle="--", linewidth=0.8, alpha=0.5, label="基期线 (100)")
ax.set_title("电商高频CPI — ClickHouse云端计算", fontsize=16)
ax.set_ylabel("价格指数 (基期=100)")
ax.legend(loc="upper left")
ax.grid(True, alpha=0.3)
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
plt.setp(ax.xaxis.get_majorticklabels(), rotation=45)
plt.tight_layout()
plt.savefig(os.path.join(OUTPUT_DIR, "cpi_clickhouse.png"), dpi=150)
plt.close()
print("\n  已保存: cpi_clickhouse.png")

# 保存 CSV
ts_df = pd.DataFrame({"date": dates, "cpi": daily_overall})
ts_df.to_csv(os.path.join(OUTPUT_DIR, "cpi_clickhouse_series.csv"), index=False, encoding="utf-8-sig")
print("  已保存: cpi_clickhouse_series.csv")
print("\n=== DONE! ===")
print("架构: OSS存储 + ClickHouse聚合 + Python可视化")
