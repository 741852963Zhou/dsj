import requests
import os
import sys

# 从环境变量读取敏感信息（CI/CD安全实践）
# 本地开发时: 复制 config.yaml.template → config.yaml，填入真实密钥
# CI/CD 时: 密钥通过 GitHub Secrets 注入环境变量

host = os.getenv(CK_HOST, cc-bp1920384z4zy0s9z.public.clickhouse.ads.aliyuncs.com)
base = http:// + host + :8123/
auth = (
    os.getenv(CK_USER, dsj_admin),
    os.getenv(CK_PASSWORD, 123456Zhou@)
)

oss_key = os.getenv(OSS_ACCESS_KEY, `)
oss_secret = os.getenv(OSS_ACCESS_SECRET, `)

def query(sql, desc=`):
    print(>  + desc + ...)
    r = requests.post(base, auth=auth, data=sql.encode())
    if r.status_code == 200:
        ok = r.text.strip()[:100] if r.text.strip() else (ok)
        print(  OK:  + ok)
    else:
        print(  ERR:  + r.text[:200])
    return r

if not oss_key or not oss_secret:
    print(请设置 OSS_ACCESS_KEY 和 OSS_ACCESS_SECRET 环境变量)
    sys.exit(1)

# 建 S3 外表
s3_url = https://zhiguangproj.oss-cn-hangzhou.aliyuncs.com/cpi-data/daily_price/daily_prices_*.csv
query(CREATE TABLE IF NOT EXISTS cpi_db.daily_price_oss (product_id Int64, category_id Int64, name String, price Float64, change_date String) ENGINE = S3(' + s3_url + ', ' + oss_key + ', ' + oss_secret + ', 'CSVWithNames'), 建 S3 外表)

# 测试查数据
query(SELECT count() FROM cpi_db.daily_price_oss, 查总行数)
query(SELECT min(change_date), max(change_date) FROM cpi_db.daily_price_oss, 查日期范围)
