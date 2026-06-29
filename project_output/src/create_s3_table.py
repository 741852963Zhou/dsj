import requests, yaml

with open("config.yaml", "r", encoding="utf-8") as f:
    cfg = yaml.safe_load(f)

ck = cfg["clickhouse"]
oss_cfg = cfg["aliyun"]["oss"]
base = f'http://{ck["host"]}:8123/'
auth = (ck["user"], ck["password"])

def q(sql, label=""):
    r = requests.post(base, auth=auth, data=sql.encode())
    if r.status_code == 200:
        txt = r.text.strip()[:200]
        print(f"[{label}] OK:", txt if txt else "(empty)")
    else:
        print(f"[{label}] ERR:", r.text[:300])
    return r

ak = cfg["aliyun"]["access_key_id"]
sk = cfg["aliyun"]["access_key_secret"]
bucket = oss_cfg["bucket_name"]
ep = oss_cfg["endpoint"].replace("https://", "")

sql = f"""
CREATE TABLE IF NOT EXISTS cpi_db.daily_price_oss
(
    product_id   Int64,
    category_id  Int64,
    name         String,
    price        Float64,
    change_date  Date
)
ENGINE = S3(
    'https://{bucket}.{ep}/cpi-data/daily_price/daily_prices_*.csv',
    '{ak}',
    '{sk}',
    'CSVWithNames'
)
SETTINGS input_format_csv_allow_variable_number_of_columns=1
"""
print("=== 建 S3 外表 ===")
q(sql, "create_s3")

print("\n=== 验证行数 ===")
q("SELECT count() FROM cpi_db.daily_price_oss", "count")
