# -*- coding: utf-8 -*-
"""
交游/圈层分析（基于 TuGraph 真实数据，Python 侧聚合）：
1. 直接寄赠酬答关系（诗题可考，带证据）
2. 作者活跃度（作品数）
3. 意象共现网络：作者间共享意象数与 Jaccard 相似度，找风格相近圈层
输出 analysis_result.json 供报告引用。
"""
import json
import os
import sys
from itertools import combinations

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tugraph_client import TuGraph

db = TuGraph()
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "output")
os.makedirs(OUT, exist_ok=True)

# 1. 直接寄赠酬答
exchanged = [
    {"src": r[0], "dst": r[1], "evidence": r[2]}
    for r in db.cypher("MATCH (a:Author)-[r:EXCHANGED]->(b:Author) RETURN a.name, b.name, r.evidence_title")
]

# 2. 活跃度
active = [
    {"author": r[0], "poems": r[1]}
    for r in db.cypher("MATCH (a:Author)-[:CREATED]->(p:Poem) RETURN a.name, count(p) AS n ORDER BY n DESC LIMIT 15")
]

# 3. 作者 -> 意象集合（Python 侧聚合，避免数据库内笛卡尔积超时）
author_images: dict[str, set[str]] = {}
rows = db.cypher(
    "MATCH (a:Author)-[:CREATED]->(p:Poem)-[:CONTAINS_IMAGE]->(i:Image) "
    "RETURN a.name, collect(DISTINCT i.name)"
)
def _parse_list(imgs) -> list[str]:
    """collect() 在 TuGraph 里可能是 list，也可能是 '[风,花,海]' 形式的字符串。"""
    if isinstance(imgs, list):
        return imgs
    if isinstance(imgs, str):
        s = imgs.strip().strip("[]")
        return [x.strip() for x in s.split(",") if x.strip()]
    return []


def run():
    # 1. 直接寄赠酬答
    exchanged = [
        {"src": r[0], "dst": r[1], "evidence": r[2]}
        for r in db.cypher("MATCH (a:Author)-[r:EXCHANGED]->(b:Author) RETURN a.name, b.name, r.evidence_title")
    ]

    # 2. 活跃度
    active = [
        {"author": r[0], "poems": r[1]}
        for r in db.cypher("MATCH (a:Author)-[:CREATED]->(p:Poem) RETURN a.name, count(p) AS n ORDER BY n DESC LIMIT 15")
    ]

    # 3. 作者 -> 意象集合（Python 侧聚合，避免数据库内笛卡尔积超时）
    author_images: dict[str, set[str]] = {}
    rows = db.cypher(
        "MATCH (a:Author)-[:CREATED]->(p:Poem)-[:CONTAINS_IMAGE]->(i:Image) "
        "RETURN a.name, collect(DISTINCT i.name)"
    )
    for name, imgs in rows:
        if name:
            author_images[name] = {x for x in _parse_list(imgs) if x and all("一" <= c <= "龥" for c in x)}

    # 仅在作品数较多的作者间算相似度，降低噪声
    poem_count = {x["author"]: x["poems"] for x in active}
    candidates = [a for a in author_images if poem_count.get(a, 0) >= 20]

    pairs = []
    for a, b in combinations(candidates, 2):
        sa, sb = author_images[a], author_images[b]
        shared = sa & sb
        if len(shared) >= 3:
            union = sa | sb
            jacc = len(shared) / len(union) if union else 0
            pairs.append({
                "a": a, "b": b, "shared": sorted(shared),
                "shared_count": len(shared), "jaccard": round(jacc, 3),
            })
    pairs.sort(key=lambda x: (-x["shared_count"], -x["jaccard"]))

    result = {
        "exchanged": exchanged,
        "active_top": active,
        "author_image_count": {k: len(v) for k, v in author_images.items()},
        "similar_pairs": pairs[:20],
        "note": "寄赠边仅收录诗题可考的酬答关系；相似作者对基于共享意象的 Jaccard 相似度，属风格圈层参考，不等同于真实交游。",
    }

    with open(os.path.join(OUT, "analysis_result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return exchanged, active, pairs, result


if __name__ == "__main__":
    exchanged, active, pairs, result = run()
    print("寄赠酬答:", len(exchanged), "条")
    print("活跃度 Top5:", [(x["author"], x["poems"]) for x in active[:5]])
    print("参与意象分析作者:", len({x["author"] for x in active}))
    print("风格相近作者对 Top10:")
    for p in pairs[:10]:
        print(f"  {p['a']} — {p['b']}  共享意象 {p['shared_count']}  Jaccard {p['jaccard']}  {p['shared'][:5]}")
    print("\n结果已写入 output/analysis_result.json")
