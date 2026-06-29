#!/bin/bash
set -e

echo "========================================="
echo "  ClickHouse 数据初始化脚本"
echo "========================================="

# ── 等待 ClickHouse 启动 ──────────────────────────
echo ""
echo "[1/4] 等待 ClickHouse 启动..."

for i in $(seq 1 30); do
    if clickhouse-client --user default --password clickhouse123 --query "SELECT 1" &>/dev/null; then
        echo "  ✓ ClickHouse 已就绪"
        break
    fi
    if [ $i -eq 30 ]; then
        echo "  ✗ ClickHouse 启动超时"
        exit 1
    fi
    sleep 2
done

# ── 准备编码转换工具 ──────────────────────────────
echo ""
echo "[2/4] 检查编码转换工具..."

HAS_GBK_ICONV=false
if iconv -f GBK -t UTF-8 /dev/null 2>/dev/null; then
    HAS_GBK_ICONV=true
    echo "  ✓ iconv 支持 GBK→UTF-8 转换"
else
    echo "  ⚠ iconv 不支持 GBK，尝试安装..."
    if apt-get update -qq && apt-get install -y -qq gnu-libiconv 2>/dev/null; then
        HAS_GBK_ICONV=true
        echo "  ✓ 已安装 gnu-libiconv"
    elif apk add --no-cache gnu-libiconv 2>/dev/null; then
        HAS_GBK_ICONV=true
        echo "  ✓ 已安装 gnu-libiconv (apk)"
    else
        echo "  ⚠ 无法安装 GBK 转换工具"
        echo "  → 将尝试直接导入（假设文件已是 UTF-8 编码）"
    fi
fi

# 导入 CSV 的辅助函数
import_csv() {
    local file=$1
    local table=$2
    if $HAS_GBK_ICONV; then
        iconv -f GBK -t UTF-8 "$file" | \
            clickhouse-client --user default --password clickhouse123 \
                --query="INSERT INTO dsj.${table} FORMAT CSVWithNames" \
                --input_format_allow_errors_num=100 \
                --input_format_allow_errors_ratio=0.01
    else
        clickhouse-client --user default --password clickhouse123 \
            --query="INSERT INTO dsj.${table} FORMAT CSVWithNames" \
            --input_format_allow_errors_num=100 \
            --input_format_allow_errors_ratio=0.01 < "$file"
    fi
}

# ── 创建表结构 ────────────────────────────────────
echo ""
echo "[3/4] 创建数据库和表结构..."

clickhouse-client --user default --password clickhouse123 -n <<-'EOSQL'
-- ============================================
-- 商品分类表
-- ============================================
CREATE TABLE IF NOT EXISTS dsj.categories
(
    category      String COMMENT '分类名称',
    category_id   Int64  COMMENT '分类ID',
    hierarchy     Int32  COMMENT '层级',
    weight        Decimal64(6) COMMENT '权重',
    price         Nullable(Decimal64(2)) COMMENT '价格',
    parent        Nullable(Int64) COMMENT '父级分类ID'
)
ENGINE = ReplacingMergeTree
ORDER BY (category_id)
SETTINGS index_granularity = 8192
COMMENT '商品分类维度表';

-- ============================================
-- 商品信息表
-- ============================================
CREATE TABLE IF NOT EXISTS dsj.products
(
    product_id    Int64  COMMENT '商品ID',
    category_id   Int64  COMMENT '分类ID',
    name          String COMMENT '商品名称',
    weight        Decimal64(6) COMMENT '权重',
    price         Decimal64(2) COMMENT '价格',
    change_count  Int32  COMMENT '变更次数'
)
ENGINE = ReplacingMergeTree
ORDER BY (product_id)
SETTINGS index_granularity = 8192
COMMENT '商品信息维度表';

-- ============================================
-- 每日价格事实表（核心表）
-- ============================================
CREATE TABLE IF NOT EXISTS dsj.daily_prices
(
    product_id    Int64  COMMENT '商品ID',
    category_id   Int64  COMMENT '分类ID',
    name          String COMMENT '商品名称',
    price         Decimal64(2) COMMENT '当日价格',
    change_date   Date   COMMENT '日期'
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(change_date)
ORDER BY (category_id, product_id, change_date)
SETTINGS index_granularity = 8192
COMMENT '每日价格事实表，按月份分区';

-- ============================================
-- 物化视图：分类每日汇总
-- ============================================
CREATE MATERIALIZED VIEW IF NOT EXISTS dsj.category_daily_summary
ENGINE = AggregatingMergeTree
PARTITION BY toYYYYMM(change_date)
ORDER BY (category_id, change_date)
POPULATE
AS SELECT
    category_id,
    change_date,
    count()           AS product_count,
    round(avg(price), 2)  AS avg_price,
    min(price)        AS min_price,
    max(price)        AS max_price,
    round(median(price), 2)  AS median_price,
    round(stddevPop(price), 2) AS price_stddev
FROM dsj.daily_prices
GROUP BY category_id, change_date
COMMENT '按分类×日期汇总的物化视图';

-- ============================================
-- 物化视图：商品价格历史汇总
-- ============================================
CREATE MATERIALIZED VIEW IF NOT EXISTS dsj.product_price_history
ENGINE = AggregatingMergeTree
ORDER BY (product_id)
POPULATE
AS SELECT
    product_id,
    category_id,
    any(name)          AS name,
    min(price)         AS min_price,
    max(price)         AS max_price,
    round(avg(price), 2)  AS avg_price,
    min(change_date)   AS first_date,
    max(change_date)   AS last_date,
    count()            AS days_recorded
FROM dsj.daily_prices
GROUP BY product_id, category_id
COMMENT '按商品汇总历史价格';

SELECT '✓ 表结构创建完成' AS status;
EOSQL

# ── 导入数据 ──────────────────────────────────────
echo ""
echo "[4/4] 导入 CSV 数据..."

echo "  导入 categories..."
import_csv /data/categories.csv categories

echo "  导入 products..."
import_csv /data/products.csv products

echo "  导入 daily_prices..."
IMPORT_COUNT=0
IMPORT_TOTAL=$(ls /data/daily_price/daily_prices_*.csv 2>/dev/null | wc -l)

for csv_file in /data/daily_price/daily_prices_*.csv; do
    IMPORT_COUNT=$((IMPORT_COUNT + 1))
    printf "  [%3d/%3d] %s\n" $IMPORT_COUNT $IMPORT_TOTAL "$(basename $csv_file)"
    import_csv "$csv_file" daily_prices
done

# ── 验证结果 ──────────────────────────────────────
echo ""
echo "========================================="
echo "  数据导入完成 — 统计摘要"
echo "========================================="

clickhouse-client --user default --password clickhouse123 -n <<-EOSQL
SELECT 'categories'   AS 表名, count() AS 行数 FROM dsj.categories FINAL
UNION ALL
SELECT 'products'     AS 表名, count() AS 行数 FROM dsj.products FINAL
UNION ALL
SELECT 'daily_prices' AS 表名, count() AS 行数 FROM dsj.daily_prices
UNION ALL
SELECT 'category_daily_summary' AS 表名, count() AS 行数 FROM dsj.category_daily_summary
UNION ALL
SELECT 'product_price_history'  AS 表名, count() AS 行数 FROM dsj.product_price_history
FORMAT PrettyCompact;

SELECT min(change_date) AS 最早日期, max(change_date) AS 最晚日期,
       count(DISTINCT change_date) AS 天数
FROM dsj.daily_prices
FORMAT PrettyCompact;
EOSQL

echo ""
echo "========================================="
echo "  ClickHouse 初始化完成！"
echo "  连接方式："
echo "    HTTP:  http://localhost:8123/play"
echo "    CLI:   clickhouse-client --password clickhouse123"
echo "    DSN:   clickhouse://default:clickhouse123@localhost:9000/dsj"
echo "========================================="
