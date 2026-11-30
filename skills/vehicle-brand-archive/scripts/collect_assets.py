"""Download a JSONL queue into an existing archive with resumable, attributed assets."""
import argparse
import hashlib
import json
import os
import re
import sys
from contextlib import contextmanager
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from public_io import by_id, check_url, public_get, read_rows, write_rows

FOLDERS = {"image": "media", "pdf": "documents", "document": "documents", "text": "texts", "snapshot": "raw"}
FILE_KEYS = {"path", "sha256", "status", "bytes", "height_px", "width_px", "content_type", "retrieved_url", "download_error"}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


@contextmanager
def writer_lock(root):
    # A kernel-managed lock is released even if the process is interrupted.
    with (root / ".asset-writer.lock").open("a+b") as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0, 2)
            if f.tell() == 0:
                f.write(b"0")
                f.flush()
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def archive_path(root, value):
    p = Path(value)
    if not value or p.is_absolute() or ".." in p.parts:
        raise ValueError(f"资源路径须在档案目录内：{value}")
    out = root / p
    if not out.resolve().is_relative_to(root):
        raise ValueError(f"资源路径越界：{value}")
    return out


def describe_file(path, row, mime):
    kind = row["kind"]
    if path.stat().st_size == 0:
        raise ValueError("文件为空")
    with path.open("rb") as f:
        prefix = f.read(1024)
    html = mime == "text/html" or re.match(br"\s*(<!doctype html|<html\b)", prefix, re.I)
    if html and kind != "snapshot":
        raise ValueError("该下载地址返回 HTML 页面")
    if kind == "image":
        from PIL import Image
        with Image.open(path) as image:
            for frame in range(getattr(image, "n_frames", 1)):
                image.seek(frame)
                image.load()
            dims = {"width_px": image.width, "height_px": image.height}
            ext = {"JPEG": "jpg", "JPEG2000": "jp2", "TIFF": "tif"}.get(image.format, image.format.lower())
            return ext, dims
    if kind == "pdf":
        if b"%PDF-" not in prefix:
            raise ValueError("未取得 PDF 文件头")
        return "pdf", {}
    if kind == "text":
        with path.open(encoding=row.get("encoding") or "utf-8") as f:
            for _ in f:
                pass
        return "txt", {}
    if html:
        return "html", {}
    extension = Path(urlsplit(row.get("download_url") or row["original_url"]).path).suffix.lower().lstrip(".")
    return extension if re.fullmatch(r"[a-z0-9]{1,8}", extension) else "bin", {}


def fetch(root, row):
    url = row.get("download_url") or row["original_url"]
    folder = archive_path(root, FOLDERS[row["kind"]])
    folder.mkdir(exist_ok=True)
    with NamedTemporaryFile(dir=folder, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        with public_get(url) as response, path.open("wb") as dest:
            mime = response.headers.get_content_type()
            received = response.geturl()
            for chunk in iter(lambda: response.read(256 * 1024), b""):
                dest.write(chunk)
            expected = response.headers.get("Content-Length")
            if expected is not None and dest.tell() != int(expected):
                raise OSError("下载字节数与响应长度不一致")
        ext, properties = describe_file(path, row, mime)
        checksum = digest(path)
        target = archive_path(root, str(Path(FOLDERS[row["kind"]]) / (checksum + "." + ext)))
        if not target.exists() or digest(target) != checksum:
            path.replace(target)
        return dict(status="saved", path=target.relative_to(root).as_posix(), sha256=checksum, bytes=target.stat().st_size,
                    retrieved_url=received, content_type=mime, **properties)
    finally:
        path.unlink(missing_ok=True)


def collect(root, queue, checkpoint):
    manifest = root / "assets.jsonl"
    previous = by_id(read_rows(manifest))
    if any(r.get("kind") == "image" for r in queue.values()):
        try:
            import PIL.Image
        except ImportError as exc:
            raise ValueError("此队列有图片，请使用已安装 Pillow 的 Python") from exc
    for key, row in queue.items():
        if row.get("kind") not in FOLDERS:
            raise ValueError(f"{key}: 未知资源类型")
        check_url(row.get("source_url"))
        for field in ("original_url", "download_url"):
            if row.get(field):
                check_url(row[field])
        old = previous.get(key)
        if old and any(old.get(k) != row.get(k) for k in ("kind", "source_url")):
            raise ValueError(f"{key}: ID 已用于另一来源或类型；为不同证据使用另一个 ID")
        if old and old.get("status") == "saved":
            for field in ("original_url", "download_url"):
                if row.get(field) and old.get(field) and row[field] != old[field]:
                    raise ValueError(f"{key}: 已保存的资源网址发生变化；另建 ID 可保留历史版本")
    counts = {"downloaded": 0, "reused": 0, "link_only": 0, "unavailable": 0}
    dirty = False
    try:
        for n, (key, row) in enumerate(queue.items(), 1):
            old = previous.get(key, {})
            combined = {**old, **{k:v for k,v in row.items() if k not in FILE_KEYS}}
            if old.get("status") == "saved" and old.get("path"):
                file = archive_path(root, old["path"])
                if file.is_file() and digest(file) == old.get("sha256"):
                    previous[key] = combined
                    dirty = True
                    counts["reused"] += 1
                    continue
            entry = {k:v for k,v in combined.items() if k not in FILE_KEYS}
            if not entry.get("download_url") and not entry.get("original_url"):
                entry["status"] = "link_only"
                counts["link_only"] += 1
            else:
                try:
                    entry.update(fetch(root, entry))
                    counts["downloaded"] += 1
                except (OSError, ValueError, SyntaxError, HTTPException) as exc:
                    entry.update(status="unavailable", download_error=str(exc))
                    counts["unavailable"] += 1
                    print(f"{key}: {exc}", file=sys.stderr)
            previous[key] = entry
            dirty = True
            if n % checkpoint == 0:
                write_rows(manifest, previous.values())
                dirty = False
    finally:
        if dirty:
            write_rows(manifest, previous.values())
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("queue", type=Path)
    parser.add_argument("--checkpoint", type=int, default=25)
    args = parser.parse_args()
    if not (args.archive / "archive.json").is_file() or not args.queue.is_file() or args.checkpoint < 1:
        parser.error("需要有效档案、队列文件及正整数 checkpoint")
    if args.queue.resolve() == (args.archive / "assets.jsonl").resolve():
        parser.error("输入队列应与 assets.jsonl 分开保存")
    try:
        with writer_lock(args.archive):
            counts = collect(args.archive.resolve(), by_id(read_rows(args.queue)), args.checkpoint)
    except (ValueError, OSError) as exc:
        parser.exit(1, str(exc) + "\n")
    print(json.dumps(counts))
    return 2 if counts["unavailable"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
