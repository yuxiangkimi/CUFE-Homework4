# -*- coding: utf-8 -*-
"""
GraphRAG 检索层：问题理解（实体识别）→ 图谱检索 → 证据汇总去重。
不依赖 LLM 做检索，保证可溯源、可复现；LLM 只负责基于证据组织语言。
"""
import re

from tugraph_client import TuGraph
import llm_client

db = TuGraph()

# 同义词归一：用户口语 -> 库内标签/意象
IMAGE_SYN = {
    "月亮": "明月", "月色": "明月", "明月": "明月", "月": "月",
    "梅花": "梅", "柳树": "柳", "燕子": "燕", "大雁": "雁", "菊花": "菊",
    "莲花": "荷", "荷花": "荷", "小船": "舟", "船": "船", "江水": "江",
    "江水": "江", "江水": "江", "饮酒": "酒", "喝酒": "酒",
}
TAG_SYN = {
    "送别": "送别", "离别": "别离", "边塞": "边塞", "思乡": "故乡",
    "怀古": "咏史怀古", "写景": "写景", "抒情": "借景抒情", "冬天": "冬天",
    "雪": "写雪", "雨": "写雨", "风": "写风", "友情": "友情", "励志": "励志",
}
STOP = {"什么", "哪些", "有哪些", "请问", "一下", "帮我", "查询", "查找", "介绍", "作品", "诗句", "诗", "词", "的", "了", "呢", "啊", "吗", "在", "里", "中", "和", "与", "及", "关于", "相关"}


def _vocab_match(question: str, kind: str) -> list[str]:
    """从库里取对应词表，按最长匹配在问题中识别实体。"""
    if kind == "image":
        rows = db.cypher("MATCH (i:Image) RETURN i.name AS n")
        vocab = [r[0] for r in rows]
    elif kind == "tag":
        rows = db.cypher("MATCH (t:Tag) RETURN t.name AS n")
        vocab = [r[0] for r in rows]
    else:
        rows = db.cypher("MATCH (r:Rhythmic) RETURN r.name AS n")
        vocab = [r[0] for r in rows]
    hits = []
    for w in sorted(vocab, key=len, reverse=True):
        if w and w in question and w not in hits:
            hits.append(w)
    return hits


def recognize(question: str) -> dict:
    """实体识别：作者 / 意象 / 词牌 / 题材。"""
    q = question.strip()
    # 作者：先在库里精确/包含匹配
    authors = [r[0] for r in db.cypher("MATCH (a:Author) RETURN a.name AS n")]
    author_hit = None
    for a in sorted(authors, key=len, reverse=True):
        if a and a in q:
            author_hit = a
            break

    images = _vocab_match(q, "image")
    # 同义词归一
    images = [IMAGE_SYN.get(x, x) for x in images]
    tags = [TAG_SYN.get(x, x) for x in _vocab_match(q, "tag")]
    rhythmics = _vocab_match(q, "rhythmic")

    return {"author": author_hit, "images": images, "tags": tags, "rhythmics": rhythmics}


def retrieve(question: str, limit: int = 10) -> tuple[list[dict], dict]:
    ent = recognize(question)
    evidence: dict[str, dict] = {}

    def add(poems: list[dict]):
        for p in poems:
            evidence[p["pid"]] = p

    if ent["author"]:
        add(db.poems_by_author(ent["author"], limit=limit))
    for img in ent["images"]:
        add(db.poems_by_image(img, limit=limit))
    for tag in ent["tags"]:
        add(db.poems_by_tag(tag, limit=limit))
    for rh in ent["rhythmics"]:
        add(db.poems_by_rhythmic(rh, limit=limit))

    poems = list(evidence.values())[:limit]
    return poems, ent


def ask(question: str) -> dict:
    poems, ent = retrieve(question)
    result = llm_client.answer(question, poems)
    result["entities"] = ent
    result["question"] = question
    return result


if __name__ == "__main__":
    import sys
    q = sys.argv[1] if len(sys.argv) > 1 else "苏轼写了哪些词？"
    res = ask(q)
    print("识别实体:", res["entities"])
    print("使用LLM:", res["llm_used"])
    print("答案:\n", res["answer"])
    print("溯源数:", len(res["sources"]))
    for s in res["sources"][:3]:
        print(" -", s["title"], s["author"], s["pid"])
