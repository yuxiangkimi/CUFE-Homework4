# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tugraph_client import TuGraph

db = TuGraph()
for label in ["Author", "Poem", "Tag", "Rhythmic", "Image"]:
    rows = db.cypher(f"MATCH (n:{label}) RETURN count(n)")
    print(label, rows[0][0] if rows else "?")
for rel in ["CREATED", "HAS_TAG", "USES_RHYTHMIC", "CONTAINS_IMAGE", "EXCHANGED"]:
    rows = db.cypher(f"MATCH ()-[r:{rel}]->() RETURN count(r)")
    print(rel, rows[0][0] if rows else "?")
print("李白样例:", db.find_author("李白")[:1])
print("李白作品数:", len(db.poems_by_author("李白", 500)))
print("苏轼作品数:", len(db.poems_by_author("苏轼", 500)))
