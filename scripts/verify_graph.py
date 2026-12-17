# -*- coding: utf-8 -*-
"""校验 poetry_kg 图谱：点边计数 + 典型查询，结果打印供报告截图。"""
import json
import urllib.request

BASE = "http://localhost:7070"
GRAPH = "poetry_kg"


def login():
    req = urllib.request.Request(BASE + "/login", data=json.dumps({"user": "admin", "password": "Gjx@1234"}).encode(),
                                method="POST")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())["jwt"]


def cypher(token, script):
    req = urllib.request.Request(BASE + "/cypher", data=json.dumps({"graph": GRAPH, "script": script}).encode(),
                                 method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def show(title, res):
    print("\n== " + title + " ==")
    print("header:", [h["name"] for h in res.get("header", [])])
    for row in res.get("result", [])[:10]:
        print(row)


def main():
    token = login()
    show("各类点数量", cypher(token, "MATCH (n) RETURN labels(n)[0] AS label, count(n) AS cnt ORDER BY cnt DESC"))
    show("各类边数量", cypher(token, "MATCH ()-[r]->() RETURN type(r) AS type, count(r) AS cnt ORDER BY cnt DESC"))
    show("作品总数", cypher(token, "MATCH (p:Poem) RETURN count(p) AS poems"))
    show("作者作品数 Top5", cypher(token, "MATCH (a:Author)-[:CREATED]->(p:Poem) RETURN a.name AS author, count(p) AS n ORDER BY n DESC LIMIT 5"))
    show("某作者的作品样例", cypher(token, "MATCH (a:Author)-[:CREATED]->(p:Poem) WHERE a.name='太宗皇帝' RETURN p.title AS title, p.dynasty AS dynasty LIMIT 5"))
    show("含意象'月'的作品样例", cypher(token, "MATCH (p:Poem)-[:CONTAINS_IMAGE]->(i:Image) WHERE i.name='月' RETURN p.title AS title, p.author AS author LIMIT 5"))
    show("寄赠酬答关系", cypher(token, "MATCH (a:Author)-[r:EXCHANGED]->(b:Author) RETURN a.name AS src, b.name AS dst, r.evidence_title AS evidence"))
    show("某词牌下的作品", cypher(token, "MATCH (p:Poem)-[:USES_RHYTHMIC]->(r:Rhythmic) RETURN r.name AS rhythmic, count(p) AS n ORDER BY n DESC LIMIT 5"))


if __name__ == "__main__":
    main()
