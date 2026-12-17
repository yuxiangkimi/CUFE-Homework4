# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tugraph_client import TuGraph

db = TuGraph()
print("== 题材标签 ==")
for r in db.cypher("MATCH (t:Tag) RETURN t.name AS n ORDER BY n LIMIT 60"):
    print(r[0], end=" ")
print("\n== 意象 ==")
for r in db.cypher("MATCH (i:Image) RETURN i.name AS n ORDER BY n"):
    print(r[0], end=" ")
print("\n== 词牌 Top20 ==")
for r in db.cypher("MATCH (p:Poem)-[:USES_RHYTHMIC]->(r:Rhythmic) RETURN r.name AS n, count(p) AS c ORDER BY c DESC LIMIT 20"):
    print(f"{r[0]}({r[1]})", end=" ")
print()
