#!/usr/bin/env python3
"""Publish a matched offline HTML and editable PPTX from reviewed research."""

import argparse
from datetime import datetime
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from xml.etree import ElementTree

from build_archive import decode, encode
from design_data import normalize
from render_design_html import render_html


def node_runtime(explicit):
    # Codex workspace dependencies install Node and Python as siblings.
    bundle = Path(sys.executable).absolute().parents[2]
    sibling = bundle / "node" / "bin" / "node"
    node = explicit or os.environ.get("VEHICLE_REPORT_NODE") or (str(sibling) if sibling.is_file() else shutil.which("node"))
    if not node:
        raise ValueError("需要 Node.js；用 --node 指定工作区依赖返回的 Node 可执行文件")
    env = os.environ.copy()
    package_roots = [Path(node).absolute().parent.parent / "node_modules", bundle / "node" / "node_modules"]
    existing = env.get("NODE_PATH", "")
    env["NODE_PATH"] = os.pathsep.join([*(str(p) for p in package_roots if p.is_dir()), *([existing] if existing else [])])
    return str(node), env


def published_location(source, destination):
    # Publish the pair together; a repeat or concurrent run gets its own complete directory.
    destination.parent.mkdir(parents=True, exist_ok=True)
    version = datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = destination
    counter = 0
    while True:
        if not os.path.lexists(candidate):
            try:
                source.rename(candidate)
                return candidate
            except OSError:
                if not os.path.lexists(candidate):
                    raise
        counter += 1
        suffix = version if counter == 1 else f"{version}-{counter}"
        candidate = destination.with_name(f"{destination.name}-{suffix}")


def validate_pptx(path):
    with ZipFile(path) as package:
        bad = package.testzip()
        if bad:
            raise ValueError(f"PPTX damaged entry: {bad}")
        slides = [p for p in package.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", p)]
        if not slides:
            raise ValueError("PPTX has no slides")
        for entry in ["ppt/presentation.xml", *slides]:
            ElementTree.fromstring(package.read(entry))
    return len(slides)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path, help="verified local vehicle archive")
    cli.add_argument("research", type=Path, help="reviewed research JSON, see references/design-input.md")
    cli.add_argument("--output-dir", type=Path, help="new report directory; an existing directory is versioned")
    cli.add_argument("--legacy-db", help="archive-relative legacy SQLite with models, media and model_media")
    cli.add_argument("--node", help="Node.js executable for the editable presentation renderer")
    args = cli.parse_args()
    root = args.archive.resolve()
    # Keep the requested leaf (including a symlink) intact when versioning existing results.
    requested = args.output_dir or root / "设计DNA研究"
    target = requested.parent.resolve() / requested.name
    if not requested.name or target == root:
        cli.error("请指定独立报告目录，如 ARCHIVE/设计DNA研究")
    try:
        research = decode(args.research.read_text(encoding="utf-8-sig"))
        normalized = normalize(root, research, args.legacy_db)
        base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", normalized["brand"]).strip(" .")[:65] or "品牌"
        basename = f"{base}设计DNA与历史配色"
        node, env = node_runtime(args.node)
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".vehicle-report-", dir=target.parent) as tmp:
            staging = Path(tmp)
            output = staging / "report"
            output.mkdir()
            html = output / (basename + ".html")
            pptx = output / (basename + ".pptx")
            payload = staging / "research.json"
            payload.write_text(encode(normalized), encoding="utf-8")
            html.write_text(render_html(normalized), encoding="utf-8")
            renderer = Path(__file__).with_name("render_design_pptx.mjs")
            subprocess.run([node, str(renderer), str(payload), str(pptx)], env=env, check=True)
            pages = validate_pptx(pptx)
            folder = published_location(output, target)
        print(f"{folder / html.name}\n{folder / pptx.name}\n{len(normalized['records'])} 条来源记录，"
              f"{len(normalized['styles'])} 种风格，{len(normalized['samples'])} 张实测照片，{pages} 页 PPT")
    except (ValueError, KeyError, OSError, ImportError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        cli.exit(1, f"设计报告未发布：{exc}\n")


if __name__ == "__main__":
    main()
