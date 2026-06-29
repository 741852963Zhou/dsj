"""
CSV 编码转换工具：GBK → UTF-8
用于在导入 ClickHouse 之前将数据文件转换为 UTF-8 编码

用法:
    python convert_encoding.py              # 转换所有文件
    python convert_encoding.py --dry-run    # 仅检测编码
"""
import csv
import os
import sys
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
OUTPUT_DIR = Path(__file__).parent / "data_utf8"


def detect_encoding(file_path: Path) -> str:
    """检测文件编码"""
    with open(file_path, "rb") as f:
        raw = f.read(4)
    # GBK 中文特征：字节范围 0x81-0xFE + 0x40-0xFE
    if any(0x81 <= b <= 0xFE for b in raw):
        return "gbk"
    # UTF-8 BOM
    if raw[:3] == b"\xef\xbb\xbf":
        return "utf-8-sig"
    return "utf-8"


def convert_file(src: Path, dst: Path) -> None:
    """将 GBK CSV 转换为 UTF-8 CSV"""
    dst.parent.mkdir(parents=True, exist_ok=True)

    with open(src, "r", encoding="gbk", errors="replace") as fin:
        with open(dst, "w", encoding="utf-8", newline="") as fout:
            reader = csv.reader(fin)
            writer = csv.writer(fout)
            for row in reader:
                writer.writerow(row)

    print(f"  ✓ {src.name} → {dst}")


def main():
    dry_run = "--dry-run" in sys.argv

    if not DATA_DIR.exists():
        print(f"数据目录不存在: {DATA_DIR}")
        sys.exit(1)

    print("检测文件编码..." if dry_run else "开始转换 GBK → UTF-8...\n")

    files = [DATA_DIR / "categories.csv", DATA_DIR / "products.csv"]
    files += sorted((DATA_DIR / "daily_price").glob("daily_prices_*.csv"))

    for f in files:
        if not f.exists():
            print(f"  ✗ 文件不存在: {f}")
            continue
        encoding = detect_encoding(f)
        print(f"  {f.name}: {encoding}")

        if not dry_run:
            rel = f.relative_to(DATA_DIR)
            convert_file(f, OUTPUT_DIR / rel)

    if dry_run:
        print("\n运行 `python convert_encoding.py` 执行转换")
    else:
        print(f"\n转换完成！UTF-8 文件在: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
