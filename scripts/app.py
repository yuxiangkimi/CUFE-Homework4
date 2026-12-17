# -*- coding: utf-8 -*-
"""
前后端一体化后端（FastAPI + uvicorn）：
  GET  /api/stats            图谱规模统计
  POST /api/ask             GraphRAG 问答（问题 -> 答案 + 溯源）
  GET  /api/subgraph?name=  作者为中心的子图（可视化）
  GET  /                     前端页面
"""
import os
import sys

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tugraph_client import TuGraph
import rag_retriever

app = FastAPI(title="古诗词知识图谱问答")
db = TuGraph()

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
REPORT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "report")
app.mount("/images", StaticFiles(directory=os.path.join(REPORT_DIR, "images")), name="report_images")


@app.get("/api/stats")
def stats():
    labels = db.cypher("MATCH (n) RETURN labels(n)[0] AS l, count(n) AS c ORDER BY c DESC")
    rels = db.cypher("MATCH ()-[r]->() RETURN type(r) AS t, count(r) AS c ORDER BY c DESC")
    return {
        "vertices": {r[0]: r[1] for r in labels},
        "edges": {r[0]: r[1] for r in rels},
        "total_vertices": sum(r[1] for r in labels),
        "total_edges": sum(r[1] for r in rels),
    }


@app.post("/api/ask")
async def ask(request: Request):
    body = await request.json()
    q = (body or {}).get("question", "").strip()
    if not q:
        return {"answer": "请输入问题。", "sources": [], "entities": {}}
    return rag_retriever.ask(q)


@app.get("/api/subgraph")
def subgraph(name: str = ""):
    if not name:
        return {"nodes": [], "edges": []}
    return db.author_subgraph(name)


@app.get("/api/analysis")
def analysis():
    """交游/圈层分析结果（复用分析脚本的统计逻辑）。"""
    import analyze_network as an
    exchanged, active, pairs, result = an.run()
    return {
        "exchanged": exchanged,
        "active_top": active,
        "similar_pairs": pairs[:15],
        "note": result["note"],
    }


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/preview")
def preview():
    return FileResponse(os.path.join(REPORT_DIR, "_preview.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
