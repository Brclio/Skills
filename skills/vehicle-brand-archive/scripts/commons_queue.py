"""List directly categorized Wikimedia Commons photographs and illustrations, preserving file provenance."""
from argparse import ArgumentParser
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urlencode, urljoin
import json
import sys

from public_io import by_id, public_get, read_rows, write_rows

API = "https://commons.wikimedia.org/w/api.php"
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif", "image/tiff", "image/avif"}


class ExtractCredit(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = []
        self.feed(html or "")
        self.close()

    def handle_data(self, value):
        self.parts.append(value)

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        url = dict(attrs).get("href")
        if url:
            url = urljoin("https://commons.wikimedia.org", url)
            if url.startswith(("https://", "http://")) and url not in self.links:
                self.links.append(url)

    def text(self):
        return " ".join(" ".join(self.parts).split())


def query(**parameters):
    url = API + "?" + urlencode(dict(action="query", format="json", formatversion=2, **parameters))
    with public_get(url) as response:
        payload = json.load(response)
    if "error" in payload:
        raise ValueError(str(payload["error"]))
    return payload


def photo_row(page, category, width):
    info = (page.get("imageinfo") or [{}])[0]
    if info.get("mime") not in IMAGE_TYPES or not info.get("url") or not info.get("descriptionurl"):
        return None
    metadata = {key: val.get("value") for key, val in (info.get("extmetadata") or {}).items() if isinstance(val, dict)}
    artist = ExtractCredit(metadata.get("Artist"))
    credit = ExtractCredit(metadata.get("Credit"))
    selected = info.get("thumburl") if width and info.get("width", 0) > width else None
    return dict(id="commons-" + str(page["pageid"]), kind="image", title=page["title"].removeprefix("File:"),
                source_url=info["descriptionurl"], original_url=info["url"], download_url=selected or info["url"],
                version="publisher preview" if selected else "published original", credit=artist.text(),
                rights=ExtractCredit(metadata.get("LicenseShortName") or metadata.get("UsageTerms")).text(),
                license_url=metadata.get("LicenseUrl") or "", attribution_raw=metadata, source_credit=credit.text(),
                upstream_urls=list(dict.fromkeys(credit.links + artist.links)), commons_categories=[category],
                published_width=info.get("width"), published_height=info.get("height"))


def enumerate_category(category, args, queue):
    label = category if category.startswith("Category:") else "Category:" + category
    source_url = "https://commons.wikimedia.org/wiki/" + quote(label.replace(" ", "_"), safe=":()")
    audit = dict(scope=label + " / 直接归类的图片", source_url=source_url, date=date.today().isoformat(),
                 status="partial", enumerated_files=0, eligible_files=0, expected_files=None)
    try:
        page = query(titles=label, redirects=1, prop="categoryinfo")["query"]["pages"][0]
        if "missing" in page and not page.get("categoryinfo"):
            raise ValueError("分类不存在")
        canonical = page.get("title", label)
        audit["expected_files"] = page.get("categoryinfo", {}).get("files")
        continuation = {}
        members = set()
        while True:
            params = dict(generator="categorymembers", gcmtitle=canonical, gcmtype="file", gcmlimit=50,
                          prop="imageinfo", iiprop="url|size|mime|extmetadata", **continuation)
            if args.width:
                params["iiurlwidth"] = args.width
            result = query(**params)
            for page in result.get("query", {}).get("pages", []):
                if page["pageid"] in members:
                    continue
                members.add(page["pageid"])
                audit["enumerated_files"] += 1
                row = photo_row(page, canonical, args.width)
                if row:
                    if args.limit and audit["eligible_files"] >= args.limit:
                        audit["note"] = "达到本次取样上限，可取消 --limit 继续完整枚举"
                        return audit
                    audit["eligible_files"] += 1
                    previous = queue.get(row["id"], {})
                    row["commons_categories"] = sorted(set(previous.get("commons_categories", [])) | {canonical})
                    queue[row["id"]] = {**previous, **row}
            if not result.get("continue"):
                break
            if args.limit and audit["eligible_files"] >= args.limit:
                audit["note"] = "达到本次取样上限，来源还有下一页"
                return audit
            continuation = result["continue"]
        total = audit["expected_files"]
        if total is None or total == audit["enumerated_files"]:
            audit["status"] = "complete"
            audit["note"] = "直接文件已枚举；仅支持的栅格图片进入候选队列，子分类另查"
        else:
            audit["note"] = f"采集时分类计数 {total} 与枚举数不一致，请复核"
    except (OSError, KeyError, ValueError) as exc:
        audit.update(status="partial" if audit["enumerated_files"] else "unavailable", note=str(exc))
    return audit


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("queue", type=Path)
    p.add_argument("--category", action="append", required=True)
    p.add_argument("--width", type=int, default=960, help="preferred preview width; 0 selects originals")
    p.add_argument("--limit", type=int, help="maximum eligible files per category")
    args = p.parse_args()
    if args.width < 0 or (args.limit is not None and args.limit < 1):
        p.error("宽度须非负；取样上限须为正整数")
    if args.queue.name in {"records.jsonl","assets.jsonl","links.jsonl","coverage.jsonl"}:
        p.error("为候选图片使用独立队列文件")
    queue = by_id(read_rows(args.queue))
    audit_file = args.queue.with_name(args.queue.name + ".coverage.jsonl")
    audits = {r["source_url"]:r for r in read_rows(audit_file)}
    failed = False
    for category in dict.fromkeys(args.category):
        audit = enumerate_category(category.strip(), args, queue)
        audits[audit["source_url"]] = audit
        write_rows(args.queue, queue.values())
        write_rows(audit_file, audits.values())
        print(json.dumps(audit, ensure_ascii=False), flush=True)
        if audit["status"] != "complete" and "取样上限" not in audit.get("note", ""):
            failed = True
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
