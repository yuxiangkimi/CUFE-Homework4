# -*- coding: utf-8 -*-
"""
按规律编号从 jsDelivr CDN 下载唐诗/宋词分片（绕开 GitHub API 限流与目录接口）。
文件名编号：0, 1000, 2000, ... 探测到连续 404 即停止。
"""
import json
import os
import time
import urllib.request
import urllib.parse

REPO = "chinese-poetry/chinese-poetry"
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
UA = "Mozilla/5.0 (poetry-kg-course)"
CDN = "https://cdn.jsdelivr.net/gh"

GROUPS = [
    ("全唐诗", "poet.tang", 58),
    ("宋词", "ci.song", 23),
]
AUTHORS = [("全唐诗", "authors.tang.json"), ("宋词", "author.song.json")]


def _get(url: str, retries: int = 3) -> bytes:
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 404:
                raise
            time.sleep(8 * (attempt + 1))
    raise last


def download(dir_cn: str, name: str) -> bool:
    out = os.path.join(DATA_DIR, name)
    if os.path.exists(out) and os.path.getsize(out) > 1000:
        return True
    enc = urllib.parse.quote(dir_cn)
    url = f"{CDN}/{REPO}@master/{enc}/{urllib.parse.quote(name)}"
    try:
        raw = _get(url)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        raise
    with open(out, "wb") as f:
        f.write(raw)
    print(f"  saved {name}  {len(raw)/1024:.1f} KB")
    return True


def main() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    for dir_cn, fname in AUTHORS:
        download(dir_cn, fname)

    for dir_cn, prefix, total in GROUPS:
        miss = 0
        for i in range(total):
            name = f"{prefix}.{i*1000}.json"
            ok = download(dir_cn, name)
            if not ok:
                miss += 1
                if miss >= 3:
                    break
            else:
                miss = 0
            time.sleep(0.12)
        print(f"== {dir_cn} 完成 ==")

    print("下载完成 ->", DATA_DIR)


if __name__ == "__main__":
    main()
