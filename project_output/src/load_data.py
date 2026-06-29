import requests
import pandas as pd
import os

host = "cc-bp1920384z4zy0s9z.public.clickhouse.ads.aliyuncs.com"
auth = ("dsj_admin", "123456Zhou@")
DATA_DIR = r"C:\Users\123\Desktop\dsj\data"

def q(sql, label=""):
    try:
        r = requests.post(f"http://{host}:8123/", auth=auth, data=sql.encode(), timeout=30)
        if r.status_code == 200:
            t = r.text.strip()[:150]
            if t: print(f"  [{label}] {t}")
        else:
            print(f"  [{label}] ERR: {r.text[:150]}")
    except Exception as e:
        print(f"  [{label}] TIMEOUT/ERR: {str(e)[:100]}")

# 建本地 MergeTree 日价格表
print("建表 daily_price_local...")
q("""
CREATE TABLE IF NOT EXISTS cpi_db.daily_price_local
(
    product_id   Int64,
    category_id  Int64,
    name         String,
    price        Float64,
    change_date  Date
)
ENGINE = MergeTree()
ORDER BY (change_date, product_id)
""", "create")

# 批量导入（每次 10 天数据）
import time
DAILY_DIR = os.path.join(DATA_DIR, "daily_price")
files = sorted(os.listdir(DAILY_DIR))
batch_size = 20
total = len(files)

for start in range(0, total, batch_size):
    batch = files[start:start+batch_size]
    all_rows = []
    for fname in batch:
        df = pd.read_csv(os.path.join(DAILY_DIR, fname), encoding="gbk")
        df["change_date"] = fname.replace("daily_prices_", "").replace(".csv", "")
        all_rows.append(df)
    
    combined = pd.concat(all_rows, ignore_index=True)
    values_list = []
    for _, row in combined.iterrows():
        values_list.append(f"({row.product_id},{row.category_id},'{row.name}',{row.price},'{row.change_date}')")
    
    sql = f"INSERT INTO cpi_db.daily_price_local VALUES {','.join(values_list)}"
    try:
        r = requests.post(f"http://{host}:8123/", auth=auth, data=sql.encode(), timeout=60)
        if r.status_code == 200:
            pct = min(100, (start + batch_size) * 100 // total)
            print(f"  进度: {min(start+batch_size,total)}/{total} ({pct}%)")
        else:
            print(f"  错误: {r.text[:100]}")
            time.sleep(5)
    except:
        print(f"  超时，重试...")
        time.sleep(5)
        try:
            requests.post(f"http://{host}:8123/", auth=auth, data=sql.encode(), timeout=60)
        except:
            print(f"  跳过此批次")

print("\n完成!")
q("SELECT count() FROM cpi_db.daily_price_local", "total_rows")
q("SELECT min(change_date), max(change_date) FROM cpi_db.daily_price_local", "date_range")
