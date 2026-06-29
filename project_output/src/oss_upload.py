# -*- coding: utf-8 -*-
"""
OSS 数据上传脚本
功能：将本地 CSV 数据批量上传至阿里云 OSS Bucket (zhiguangproj)

用法：python oss_upload.py
"""
import os, sys, yaml
import oss2

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.yaml")
if not os.path.exists(CONFIG_PATH):
    print("错误: 请先创建 config.yaml")
    sys.exit(1)

with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    config = yaml.safe_load(f)

aliyun_cfg = config["aliyun"]
auth = oss2.Auth(aliyun_cfg["access_key_id"], aliyun_cfg["access_key_secret"])
bucket = oss2.Bucket(auth, aliyun_cfg["oss"]["endpoint"], aliyun_cfg["oss"]["bucket_name"])

DATA_DIR = r"C:\Users\123\Desktop\dsj\data"
DAILY_PRICE_DIR = os.path.join(DATA_DIR, "daily_price")

# ============================================================
# 上传 categories.csv
# ============================================================
print("=" * 60)
print("  上传 OSS: categories.csv")
bucket.put_object_from_file("cpi-data/categories.csv", os.path.join(DATA_DIR, "categories.csv"))
print("  OK")

# ============================================================
# 上传 products.csv
# ============================================================
print("=" * 60)
print("  上传 OSS: products.csv")
bucket.put_object_from_file("cpi-data/products.csv", os.path.join(DATA_DIR, "products.csv"))
print("  OK")

# ============================================================
# 上传 daily_price/*.csv
# ============================================================
print("=" * 60)
print("  上传 OSS: daily_price/*.csv")
daily_files = sorted(os.listdir(DAILY_PRICE_DIR))
for i, fname in enumerate(daily_files):
    local_path = os.path.join(DAILY_PRICE_DIR, fname)
    oss_path = f"cpi-data/daily_price/{fname}"
    bucket.put_object_from_file(oss_path, local_path)
    if (i + 1) % 100 == 0:
        print(f"  {i+1}/{len(daily_files)}")

print(f"  全部完成! 共 {len(daily_files)} 个文件")
print(f"\n  Bucket: {aliyun_cfg['oss']['bucket_name']}")
print(f"  endPoint: {aliyun_cfg['oss']['endpoint']}")
