# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tugraph_client import TuGraph
db = TuGraph()
rows = db.cypher("MATCH (a:Author)-[:CREATED]->(p:Poem) WHERE a.name=$name RETURN p.title AS t, p.pid AS pid LIMIT 15", {"$name": "苏轼"})
for t, p in rows:
    print(repr(t), p)
