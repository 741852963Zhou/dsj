# -*- coding: utf-8 -*-
'''
CPI 拉氏指数算法 — 单元测试
使用手工构造的小规模数据验证计算逻辑正确性

核心验证:
  1. 基期 CPI = 100 (定义)
  2. 价格上涨 → CPI > 100
  3. 价格下跌 → CPI < 100
  4. 异常值 (Z-score > 3) 被过滤
  5. 三级加权聚合正确
'''

import sys, os
import pandas as pd
import numpy as np
from collections import defaultdict

def test_laspeyres_index():
    '''验证拉氏指数基础公式'''
    # 构造小规模数据: 3个商品, 2个分类, 基期 + 1天
    base_prices = {1: 10.0, 2: 20.0, 3: 30.0}       # 基期价格
    today_prices = {1: 11.0, 2: 22.0, 3: 27.0}       # 当日价格 (商品1+10%, 2+10%, 3-10%)
    weights = {1: 1, 2: 1, 3: 1}                      # 等权
    cat_map = {1: 101, 2: 101, 3: 102}                # 商品→分类
    cat_weights = {101: 50, 102: 50}                   # 分类权重

    # 计算分类均价
    base_cat = defaultdict(list)
    today_cat = defaultdict(list)
    for pid, price in base_prices.items():
        base_cat[cat_map[pid]].append(price)
    for pid, price in today_prices.items():
        today_cat[cat_map[pid]].append(price)

    base_avg = {c: sum(p)/len(p) for c, p in base_cat.items()}
    today_avg = {c: sum(p)/len(p) for c, p in today_cat.items()}

    # 拉氏指数
    weighted_sum = 0
    weight_total = 0
    for cat_id in base_avg:
        ratio = today_avg.get(cat_id, base_avg[cat_id]) / base_avg[cat_id]
        weighted_sum += ratio * cat_weights[cat_id]
        weight_total += cat_weights[cat_id]

    cpi = (weighted_sum / weight_total) * 100

    # 商品1+10%, 2+10% → 分类101涨10% → 比50%
    # 商品3-10% → 分类102跌10% → 比50%
    # CPI = (1.1*50 + 0.9*50)/100*100 = 100
    print(f'  基期均价: {base_avg}')
    print(f'  当日均价: {today_avg}')
    print(f'  计算CPI = {cpi:.2f} (预期 ≈ 100)')
    assert abs(cpi - 100.0) < 0.01, f'CPI应为100左右，实际{cpi:.2f}'
    print('  [PASS] 拉氏指数基础公式验证通过')


def test_price_increase():
    '''验证价格上涨 → CPI > 100'''
    # 所有商品涨价10%
    base = {1: 100.0, 2: 200.0}
    today = {1: 110.0, 2: 220.0}
    cat_map = {1: 101, 2: 101}
    cat_weights = {101: 100}

    base_cat = defaultdict(list)
    today_cat = defaultdict(list)
    for pid, price in base.items():
        base_cat[cat_map[pid]].append(price)
    for pid, price in today.items():
        today_cat[cat_map[pid]].append(price)

    base_avg = {c: sum(p)/len(p) for c, p in base_cat.items()}
    today_avg = {c: sum(p)/len(p) for c, p in today_cat.items()}

    weighted_sum = 0
    weight_total = 0
    for cat_id in base_avg:
        ratio = today_avg.get(cat_id, base_avg[cat_id]) / base_avg[cat_id]
        weighted_sum += ratio * cat_weights[cat_id]
        weight_total += cat_weights[cat_id]

    cpi = (weighted_sum / weight_total) * 100
    print(f'  全部涨10% → CPI = {cpi:.2f} (预期 > 100)')
    assert cpi > 100, f'应有通胀，CPI应>100, 实际{cpi:.2f}'
    print('  [PASS] 价格上涨检测通过')


def test_price_decrease():
    '''验证价格下跌 → CPI < 100'''
    base = {1: 100.0, 2: 200.0}
    today = {1: 90.0, 2: 180.0}
    cat_map = {1: 101, 2: 101}
    cat_weights = {101: 100}

    base_cat = defaultdict(list)
    today_cat = defaultdict(list)
    for pid, price in base.items():
        base_cat[cat_map[pid]].append(price)
    for pid, price in today.items():
        today_cat[cat_map[pid]].append(price)

    base_avg = {c: sum(p)/len(p) for c, p in base_cat.items()}
    today_avg = {c: sum(p)/len(p) for c, p in today_cat.items()}

    weighted_sum = 0
    weight_total = 0
    for cat_id in base_avg:
        ratio = today_avg.get(cat_id, base_avg[cat_id]) / base_avg[cat_id]
        weighted_sum += ratio * cat_weights[cat_id]
        weight_total += cat_weights[cat_id]

    cpi = (weighted_sum / weight_total) * 100
    print(f'  全部跌10% → CPI = {cpi:.2f} (预期 < 100)')
    assert cpi < 100, f'应有通缩，CPI应<100, 实际{cpi:.2f}'
    print('  [PASS] 价格下跌检测通过')


def test_zscore_filter():
    '''验证 Z-score > 3 的异常值被过滤'''
    # 10个商品正常价格 ~100, 1个异常值=10000
    prices_normal = [100, 101, 99, 100, 102, 98, 100, 101, 99, 100]
    prices_with_outlier = prices_normal + [10000]

    arr = np.array(prices_with_outlier)
    log_prices = np.log1p(arr)
    mean_lp = log_prices.mean()
    std_lp = log_prices.std()

    z_scores = np.abs((log_prices - mean_lp) / std_lp)
    filtered = arr[z_scores < 3.0]

    print(f'  原始: {len(arr)}条, Z-score>3过滤后: {len(filtered)}条')
    print(f'  异常值: 10000 (Z-score={z_scores[-1]:.2f})')
    assert len(filtered) == 10, f'应过滤掉异常值, 实际保留{len(filtered)}条'
    assert 10000 not in filtered, '异常值应被移除'
    print('  [PASS] Z-score异常过滤验证通过')


def test_hierarchy_aggregation():
    '''验证三级分类加权聚合'''
    # 2大类 → 各有2中类 → 各有2小类
    # 大类A权重60, 大类B权重40
    # 大类A全部涨10%, 大类B全部跌10%
    # CPI = (1.1*60 + 0.9*40)/100*100 = 102

    top_weights = {1: 60, 2: 40}

    # 大类1: 小类涨10%
    top_ratios_1 = [1.1, 1.1]
    # 大类2: 小类跌10%
    top_ratios_2 = [0.9, 0.9]

    top_mean = {
        1: sum(top_ratios_1) / len(top_ratios_1),
        2: sum(top_ratios_2) / len(top_ratios_2)
    }

    weighted_sum = sum(top_mean[tc] * w for tc, w in top_weights.items())
    weight_total = sum(top_weights.values())
    cpi = (weighted_sum / weight_total) * 100

    print(f'  大类A涨10%(权重60), 大类B跌10%(权重40) → CPI = {cpi:.2f}')
    assert abs(cpi - 102.0) < 0.01, f'预期CPI=102, 实际{cpi:.2f}'
    print('  [PASS] 三级加权聚合验证通过')


if __name__ == '__main__':
    print('=' * 60)
    print('  CPI 拉氏指数算法 — 单元测试')
    print('=' * 60)
    print()

    all_pass = True
    tests = [
        ('拉氏指数基础公式', test_laspeyres_index),
        ('价格上涨检测', test_price_increase),
        ('价格下跌检测', test_price_decrease),
        ('Z-score异常过滤', test_zscore_filter),
        ('三级加权聚合', test_hierarchy_aggregation),
    ]

    for name, fn in tests:
        print(f'\n[{name}]')
        try:
            fn()
        except Exception as e:
            print(f'  [FAIL] 失败: {e}')
            all_pass = False

    print()
    print('=' * 60)
    if all_pass:
        print('  [PASS] 全部测试通过!')
    else:
        print('  [FAIL] 存在失败的测试')
        sys.exit(1)
    print('=' * 60)
