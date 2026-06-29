import requests
host = "cc-bp1920384z4zy0s9z.public.clickhouse.ads.aliyuncs.com"
base = f"http://{host}:8123/"
auth = ("dsj_admin", "123456Zhou@")

r = requests.post(base, auth=auth,
    data="SELECT count() FROM cpi_db.daily_price_oss".encode(),
    timeout=120)
print("总行数:", r.text.strip())
