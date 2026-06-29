-- ============================================================
-- 电商高频CPI系统 — ClickHouse SQL
-- 功能：从 OSS 映射数据、异常过滤、加权聚合
-- ============================================================

-- Step 1: 创建数据库
CREATE DATABASE IF NOT EXISTS cpi_db;

-- Step 2: 创建 OSS 外表映射（S3引擎直读 OSS 上的 CSV）
-- 注意：替换 <AccessKey>、<SecretKey> 和 Bucket 地址
CREATE TABLE IF NOT EXISTS cpi_db.daily_price_oss
ENGINE = S3(
    'https://<Bucket>.oss-cn-hangzhou.aliyuncs.com/daily_price/daily_prices_*.csv',
    '<AccessKey>',
    '<SecretKey>',
    'CSVWithNames'
);

-- 验证数据量
SELECT count() AS total_rows FROM cpi_db.daily_price_oss;

-- 验证最早/最晚日期
SELECT 
    min(change_date) AS first_date, 
    max(change_date) AS last_date
FROM cpi_db.daily_price_oss;

-- ============================================================
-- Step 3: 加载分类与产品元数据（本地表）
-- ============================================================

CREATE TABLE IF NOT EXISTS cpi_db.categories
(
    category   String,
    category_id Int64,
    hierarchy  Int32,
    weight     Float64,
    price      Nullable(Float64),
    parent     Int64
)
ENGINE = MergeTree()
ORDER BY category_id;

CREATE TABLE IF NOT EXISTS cpi_db.products
(
    product_id   Int64,
    category_id  Int64,
    name         String,
    weight       Float64,
    price        Float64,
    change_count Int32
)
ENGINE = MergeTree()
ORDER BY product_id;

-- ============================================================
-- Step 4: 异常处理 + 日度加权均价聚合
-- ============================================================

-- 4.1 过滤空价格和极端异常值（Z-score > 3）
WITH price_stats AS (
    SELECT 
        avg(price) AS mean_price,
        stddevPop(price) AS std_price
    FROM cpi_db.daily_price_oss
    WHERE price IS NOT NULL AND price > 0
)
SELECT 
    toDate(change_date) AS date,
    category_id,
    count() AS product_count,
    sum(price * product_weight) / sum(product_weight) AS weighted_avg_price
FROM cpi_db.daily_price_oss AS dp
INNER JOIN cpi_db.products AS p ON dp.product_id = p.product_id
CROSS JOIN price_stats
WHERE dp.price IS NOT NULL 
  AND dp.price > 0
  AND abs(dp.price - price_stats.mean_price) / price_stats.std_price < 3.0
GROUP BY date, category_id
ORDER BY date, category_id;

-- ============================================================
-- Step 5: 计算日度总体 CPI（拉氏指数）
-- 基期: 2025-05-17
-- ============================================================

WITH base_period AS (
    -- 基期各分类加权均价
    SELECT 
        category_id,
        sum(price * product_weight) / sum(product_weight) AS base_price
    FROM cpi_db.daily_price_oss AS dp
    INNER JOIN cpi_db.products AS p ON dp.product_id = p.product_id
    WHERE toDate(change_date) = '2025-05-17'
      AND dp.price IS NOT NULL AND dp.price > 0
    GROUP BY category_id
),
daily_prices AS (
    -- 每日各分类加权均价
    SELECT 
        toDate(change_date) AS date,
        category_id,
        sum(price * product_weight) / sum(product_weight) AS avg_price
    FROM cpi_db.daily_price_oss AS dp
    INNER JOIN cpi_db.products AS p ON dp.product_id = p.product_id
    WHERE dp.price IS NOT NULL AND dp.price > 0
    GROUP BY date, category_id
)
SELECT 
    d.date,
    -- 拉氏指数 = sum(当日均价/基期均价 × 基期权重) / sum(权重) × 100
    sum((d.avg_price / b.base_price) * c.weight) / sum(c.weight) * 100 AS cpi
FROM daily_prices d
INNER JOIN base_period b ON d.category_id = b.category_id
INNER JOIN cpi_db.categories c ON d.category_id = c.category_id AND c.hierarchy = 3
WHERE b.base_price > 0
GROUP BY d.date
ORDER BY d.date;
