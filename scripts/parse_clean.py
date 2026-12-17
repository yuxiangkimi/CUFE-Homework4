# -*- coding: utf-8 -*-
"""
解析 chinese-poetry 原始 JSON，清洗规范化后产出 TuGraph 可导入的点表/边表。
输出到 output/：
  vertices.jsonl  点（author / poem / tag / rhythmic / image）
  edges.jsonl     边（创作 / 属于题材 / 使用词牌 / 包含意象 / 寄赠酬答）
  stats.json      规模统计，供报告与截图使用
"""
import json
import os
import re
import glob
from collections import defaultdict

try:
    from opencc import OpenCC
    _cc = OpenCC("t2s")
    def t2s(s: str) -> str:
        return _cc.convert(s) if s else s
except Exception:
    def t2s(s: str) -> str:
        return s

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, "data")
OUT = os.path.join(BASE, "output")
os.makedirs(OUT, exist_ok=True)

# 常见意象词典（可解释、可溯源；后续可扩充）
IMAGE_DICT = [
    "月", "明月", "落日", "夕阳", "云", "雨", "雪", "霜", "风", "露", "烟",
    "梅", "兰", "竹", "菊", "柳", "松", "桃", "花", "草", "荷", "梧桐",
    "山", "水", "江", "河", "湖", "海", "舟", "船", "帆", "桥", "亭", "台",
    "酒", "茶", "笛", "琴", "雁", "燕", "莺", "马", "猿", "蝉", "相思",
    "故乡", "归乡", "送别", "登高", "边塞", "明月",
]
# 寄赠/酬答关系规则：诗题中出现这些字，且能拆出对象
SEND_WORDS = ["赠", "寄", "送", "答", "和", "酬", "别", "酬答"]


def load_json(name: str):
    p = os.path.join(DATA, name)
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def norm_name(name: str) -> str:
    return re.sub(r"\s+", "", t2s(name or "")).strip()


def parse_authors_tang():
    m = {}
    for a in load_json("authors.tang.json"):
        name = norm_name(a.get("name", ""))
        if name:
            m[name] = t2s(a.get("desc", ""))
    return m


def parse_authors_song():
    m = {}
    for a in load_json("author.song.json"):
        name = norm_name(a.get("name", ""))
        if name:
            m[name] = t2s(a.get("short_description") or a.get("description", ""))
    return m


def extract_images(text: str) -> list[str]:
    hits = []
    for w in IMAGE_DICT:
        # 仅保留纯汉字意象词，过滤标点/符号噪声
        if w in text and w not in hits and re.fullmatch(r"[一-龥]+", w):
            hits.append(w)
    return hits


def extract_addressee(title: str) -> str | None:
    """从诗题里粗略抽取寄赠对象；抽不出返回 None。"""
    for w in SEND_WORDS:
        idx = title.find(w)
        if idx >= 0:
            tail = title[idx + len(w):].strip("·、，, ：:")
            tail = re.split(r"[ ]", tail)[0]
            if 1 < len(tail) <= 8:
                return tail
    return None


def main():
    tang_desc = parse_authors_tang()
    song_desc = parse_authors_song()

    authors, poems, tags, rhythmics, images = {}, set(), set(), set(), set()
    edges = []
    poem_records = []
    skipped = 0

    def add_author(name, dynasty, desc=""):
        name = norm_name(name)
        if not name:
            return None
        if name not in authors:
            authors[name] = {"name": name, "dynasty": dynasty, "desc": desc}
        return name

    # ---- 唐诗 ----
    for fp in sorted(glob.glob(os.path.join(DATA, "poet.tang.*.json"))):
        for rec in load_json(os.path.basename(fp)):
            author = add_author(rec.get("author", ""), "唐", tang_desc.get(norm_name(rec.get("author", "")), ""))
            title = t2s(rec.get("title", "")).strip()
            paragraphs = [t2s(x) for x in rec.get("paragraphs", []) if x]
            content = "".join(paragraphs)
            if not author or not content:
                skipped += 1
                continue
            pid = rec.get("id") or f"tang-{author}-{title}-{len(poem_records)}"
            tags_raw = [t2s(t) for t in rec.get("tags", [])]
            poem_records.append({
                "pid": pid, "author": author, "title": title,
                "content": content, "dynasty": "唐",
                "rhythmic": "", "tags": tags_raw,
            })
            for t in tags_raw:
                if t:
                    tags.add(t)
            for img in extract_images(title + content):
                images.add(img)

    # ---- 宋词 ----
    for fp in sorted(glob.glob(os.path.join(DATA, "ci.song.*.json"))):
        for rec in load_json(os.path.basename(fp)):
            author = add_author(rec.get("author", ""), "宋", song_desc.get(norm_name(rec.get("author", "")), ""))
            title = t2s(rec.get("title", "")).strip()
            paragraphs = [t2s(x) for x in rec.get("paragraphs", []) if x]
            content = "".join(paragraphs)
            if not author or not content:
                skipped += 1
                continue
            rhythmic = t2s(rec.get("rhythmic", "")).strip()
            pid = rec.get("id") or f"song-{author}-{title}-{len(poem_records)}"
            poem_records.append({
                "pid": pid, "author": author, "title": title,
                "content": content, "dynasty": "宋",
                "rhythmic": rhythmic, "tags": [],
            })
            if rhythmic:
                rhythmics.add(rhythmic)
            for img in extract_images(title + content):
                images.add(img)

    # ---- 组装边 ----
    author_poem = defaultdict(list)
    for p in poem_records:
        edges.append({"src": p["author"], "src_label": "Author",
                      "dst": p["pid"], "dst_label": "Poem", "type": "CREATED",
                      "props": {}})
        author_poem[p["author"]].append(p)
        for t in p["tags"]:
            edges.append({"src": p["pid"], "src_label": "Poem", "dst": t,
                          "dst_label": "Tag", "type": "HAS_TAG", "props": {}})
        if p["rhythmic"]:
            edges.append({"src": p["pid"], "src_label": "Poem", "dst": p["rhythmic"],
                          "dst_label": "Rhythmic", "type": "USES_RHYTHMIC", "props": {}})
        for img in extract_images(p["title"] + p["content"]):
            edges.append({"src": p["pid"], "src_label": "Poem", "dst": img,
                          "dst_label": "Image", "type": "CONTAINS_IMAGE", "props": {}})

    # 寄赠酬答：诗题对象能在作者集合里找到才建边，否则不连（保留证据诗题）
    author_set = set(authors.keys())
    gift_edges = 0
    for p in poem_records:
        target = extract_addressee(p["title"])
        if target and target in author_set and target != p["author"]:
            edges.append({"src": p["author"], "src_label": "Author", "dst": target,
                          "dst_label": "Author", "type": "EXCHANGED",
                          "props": {"evidence_title": p["title"], "pid": p["pid"]}})
            gift_edges += 1

    # ---- 写出点表 ----
    with open(os.path.join(OUT, "vertices.jsonl"), "w", encoding="utf-8") as f:
        for name, a in authors.items():
            f.write(json.dumps({"label": "Author", "props": a}, ensure_ascii=False) + "\n")
        for p in poem_records:
            f.write(json.dumps({"label": "Poem", "props": {
                "pid": p["pid"], "title": p["title"], "content": p["content"],
                "dynasty": p["dynasty"], "author": p["author"]}}, ensure_ascii=False) + "\n")
        for t in tags:
            f.write(json.dumps({"label": "Tag", "props": {"name": t}}, ensure_ascii=False) + "\n")
        for r in rhythmics:
            f.write(json.dumps({"label": "Rhythmic", "props": {"name": r}}, ensure_ascii=False) + "\n")
        for i in images:
            f.write(json.dumps({"label": "Image", "props": {"name": i}}, ensure_ascii=False) + "\n")

    with open(os.path.join(OUT, "edges.jsonl"), "w", encoding="utf-8") as f:
        for e in edges:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")

    stats = {
        "authors": len(authors), "poems": len(poem_records),
        "tags": len(tags), "rhythmics": len(rhythmics), "images": len(images),
        "edges": len(edges), "gift_edges": gift_edges, "skipped": skipped,
        "tang_poems": sum(1 for p in poem_records if p["dynasty"] == "唐"),
        "song_poems": sum(1 for p in poem_records if p["dynasty"] == "宋"),
    }
    with open(os.path.join(OUT, "stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
