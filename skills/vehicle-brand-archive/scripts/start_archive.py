"""Create the source manifests for a new vehicle brand archive."""
import argparse
from datetime import date
from pathlib import Path
import json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--brand", required=True)
    parser.add_argument("--scope", default="全球，在售及历史车型")
    parser.add_argument("--date", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    if not args.brand.strip() or not args.scope.strip():
        parser.error("品牌与范围不能为空")
    destination = args.archive
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        parser.error("目标目录已有内容。对现有档案直接更新清单，或指定空目录。")
    metadata = {"brand": args.brand.strip(), "date": args.date.isoformat(), "scope": args.scope.strip()}
    with (destination / "archive.json").open("x", encoding="utf-8") as file:
        json.dump(metadata, file, ensure_ascii=False, indent=2)
        file.write("\n")
    for name in ["records", "assets", "links", "coverage"]:
        (destination / (name + ".jsonl")).touch(exist_ok=False)
    print(destination.resolve())


if __name__ == "__main__":
    main()
