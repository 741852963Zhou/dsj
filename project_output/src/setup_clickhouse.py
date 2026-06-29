import requests
import pandas as pd
import os

host = "cc-bp1920384z4zy0s9z.public.clickhouse.ads.aliyuncs.com"
user = "dsj_admin"
password = "123456Zhou@"
base = f"http://{host}:8123/"
auth = (user, password)
DATA_DIR = r"C:\Users\123\Desktop\dsj\data"

def query(sql):
    r = requests.post(base, auth=auth, data=sql.encode())
    if r.status_code != 200:
        print("ERR:", r.text[:200])
    else:
        ok = r.text.strip()[:80] if r.text.strip() else "(ok)"
        print("OK:", ok)
    return r

print("建表 categories...")
query("""CREATE TABLE IF NOT EXISTS cpi_db.categories
(
    category   String,
    category_id Int64,
    hierarchy  Int32,
    weight     Float64,
    price      Nullable(Float64),
    parent     Int64
)
ENGINE = MergeTree()
ORDER BY category_id""")

print("建表 products...")
query("""CREATE TABLE IF NOT EXISTS cpi_db.products
(
    product_id   Int64,
    category_id  Int64,
    name         String,
    weight       Float64,
    price        Float64,
    change_count Int32
)
ENGINE = MergeTree()
ORDER BY product_id""")

print("导入 categories...")
cat_df = pd.read_csv(os.path.join(DATA_DIR, "categories.csv"), encoding="gbk")
cat_df["parent"] = cat_df["parent"].fillna(0).astype(int)
vals = []
for _, r in cat_df.iterrows():
    p = "NULL" if pd.isna(r["price"]) else str(r["price"])
    vals.append(f"('{r.category}',{r.category_id},{r.hierarchy},{r.weight},{p},{r.parent})")
query(f"INSERT INTO cpi_db.categories VALUES {','.join(vals)}")

print("导入 products...")
prod_df = pd.read_csv(os.path.join(DATA_DIR, "products.csv"), encoding="gbk")
for i in range(0, len(prod_df), 500):
    batch = prod_df.iloc[i:i+500]
    vals = []
    for _, r in batch.iterrows():
        vals.append(f"({r.product_id},{r.category_id},'{r.name}',{r.weight},{r.price},{r.change_count})")
    query(f"INSERT INTO cpi_db.products VALUES {','.join(vals)}")
    if i % 2000 == 0:
        print(f"  products: {i}/{len(prod_df)}")

print()
print("验证:")
r = query("SELECT count() FROM cpi_db.categories")
r = query("SELECT count() FROM cpi_db.products")
print("DONE!")
