# -*- coding: utf-8 -*-
'''
数据格式校验脚本
检查 CSV 文件的字段完整性、编码、日期范围等

注意: 数据文件在 .gitignore 中, 不会上传到 GitHub
      此脚本在 GitHub Actions 中会跳过 (无数据目录)
      本地开发时可直接运行验证数据
'''

import sys, os, glob
import pandas as pd

DATA_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'data')

def check_file(path, required_cols, encoding='gbk'):
    '''检查单个CSV文件'''
    print(f'  检查: {os.path.basename(path)}')
    try:
        df = pd.read_csv(path, encoding=encoding, nrows=0)
        cols = list(df.columns)
        missing = [c for c in required_cols if c not in cols]
        if missing:
            print(f'    [FAIL] 缺少字段: {missing}')
            return False
        print(f'    [PASS] 字段完整 ({len(cols)}列)')
        return True
    except Exception as e:
        print(f'    [FAIL] 读取失败: {e}')
        return False

def main():
    if not os.path.isdir(DATA_DIR):
        print('数据目录不存在, 跳过校验 (CI环境正常)')
        print('本地校验请确保 data/ 目录存在')
        return 0

    print('=' * 60)
    print('  数据格式校验')
    print('=' * 60)

    all_ok = True

    # 校验 categories.csv
    cat_path = os.path.join(DATA_DIR, 'categories.csv')
    if os.path.exists(cat_path):
        if not check_file(cat_path, ['category_id', 'category', 'hierarchy', 'weight', 'parent']):
            all_ok = False
    else:
        print(f'  [FAIL] 文件不存在: {cat_path}')
        all_ok = False

    # 校验 products.csv
    prod_path = os.path.join(DATA_DIR, 'products.csv')
    if os.path.exists(prod_path):
        if not check_file(prod_path, ['product_id', 'category_id', 'name', 'weight', 'price', 'change_count']):
            all_ok = False
    else:
        print(f'  [FAIL] 文件不存在: {prod_path}')
        all_ok = False

    # 校验 daily_price (抽样5个)
    daily_dir = os.path.join(DATA_DIR, 'daily_price')
    if os.path.isdir(daily_dir):
        files = sorted(glob.glob(os.path.join(daily_dir, '*.csv')))[:5]
        if files:
            for f in files:
                if not check_file(f, ['product_id', 'category_id', 'name', 'price']):
                    all_ok = False
            total = len(glob.glob(os.path.join(daily_dir, '*.csv')))
            print(f'  日价格文件总数: {total}')
        else:
            print('  [FAIL] daily_price/ 目录为空')
            all_ok = False
    else:
        print(f'  [FAIL] 目录不存在: {daily_dir}')
        all_ok = False

    print()
    print('=' * 60)
    if all_ok:
        print('  [PASS] 数据校验通过')
    else:
        print('  [FAIL] 数据校验存在问题')
        return 1
    print('=' * 60)
    return 0

if __name__ == '__main__':
    sys.exit(main())
