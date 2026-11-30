"""Shared JSONL and HTTP utilities for the public source collectors."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import json
import os
import time


def check_url(value):
    parsed = urlsplit(value or "")
    if parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username is not None or parsed.password is not None:
        raise ValueError(f"仅接受无内嵌凭据的 HTTP(S) 网址：{value!r}")
    return value


class PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


opener = build_opener(PublicRedirect())
cooldowns = {}


def public_get(url):
    check_url(url)
    host = urlsplit(url).netloc
    if cooldowns.get(host, 0) > time.time():
        raise OSError(f"{host} 已告知限流，本次跳过，稍后续采")
    agent = os.environ.get("VEHICLE_ARCHIVE_USER_AGENT", "VehicleBrandArchive/1.0 (public automotive history research)")
    for attempt in range(2):
        try:
            return opener.open(Request(url, headers={"User-Agent": agent}), timeout=40)
        except HTTPError as error:
            if error.code not in (429, 503):
                raise
            signal = error.headers.get("Retry-After", "5")
            try:
                delay = max(0, int(signal))
            except ValueError:
                try:
                    delay = max(0, (parsedate_to_datetime(signal) - datetime.now(timezone.utc)).total_seconds())
                except (ValueError, TypeError):
                    delay = 5
            cooldowns[host] = time.time() + delay
            if attempt or delay > 30:
                raise
            error.close()
            time.sleep(delay + 0.1)


def read_rows(path):
    path = Path(path)
    if not path.is_file():
        return []
    rows = []
    with path.open(encoding="utf-8-sig") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError("需要 JSON 对象")
                rows.append(row)
            except ValueError as exc:
                raise ValueError(f"{path}:{n}: {exc}") from exc
    return rows


def by_id(rows):
    result = {}
    for row in rows:
        key = row.get("id")
        if not isinstance(key, str) or not key.strip() or key in result:
            raise ValueError(f"ID 为空或重复：{key!r}")
        result[key] = row
    return result


def write_rows(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
