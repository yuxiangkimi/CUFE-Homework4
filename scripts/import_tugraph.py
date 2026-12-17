# -*- coding: utf-8 -*-
"""
把 output/vertices.jsonl、edges.jsonl 批量导入 TuGraph 的 poetry_kg 图。
流程：登录 -> 分批建点(REST /node) -> 索引反查主键 vid -> 分批建边(REST /relationship)。
重复运行前如需清空，可先在 Browser 或 Cypher 中 DETACH DELETE。
"""
import json
import os
import time
import urllib.request
import urllib.parse

BASE = "http://localhost:7070"
GRAPH = "poetry_kg"
USER = "admin"
PASSWORD = "Gjx@1234"
BATCH = 500

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE_DIR, "output")


def _req(method, path, body=None, token=None):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json; charset=UTF-8")
    req.add_header("Accept", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            txt = resp.read().decode("utf-8")
            return resp.status, json.loads(txt) if txt.strip() else {}
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")


def login():
    _, txt = _req("POST", "/login", {"user": USER, "password": PASSWORD})
    return txt["jwt"]


def read_jsonl(name):
    with open(os.path.join(OUT, name), encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# 各点 Label 的字段顺序（与建 Schema 一致）
VERTEX_FIELDS = {
    "Author": ["name", "dynasty", "desc"],
    "Poem": ["pid", "title", "content", "dynasty", "author"],
    "Tag": ["name"],
    "Rhythmic": ["name"],
    "Image": ["name"],
}
PRIMARY = {"Author": "name", "Poem": "pid", "Tag": "name", "Rhythmic": "name", "Image": "name"}


def batch(nodes, token):
    """按 label 分组批量建点，返回 {(label, primary): vid}"""
    vid_map = {}
    by_label = {}
    for n in nodes:
        by_label.setdefault(n["label"], []).append(n)
    for label, items in by_label.items():
        fields = VERTEX_FIELDS[label]
        for i in range(0, len(items), BATCH):
            chunk = items[i:i + BATCH]
            values = [[it["props"].get(k, "") for k in fields] for it in chunk]
            body = {"label": label, "fields": fields, "values": values}
            code, resp = _req("POST", f"/db/{GRAPH}/node", body, token)
            if code != 200:
                print(f"  建点失败 {label}: {code} {str(resp)[:200]}")
                continue
            vids = resp if isinstance(resp, list) else resp.get("vids", [])
            for it, vid in zip(chunk, vids):
                key = it["props"][PRIMARY[label]]
                vid_map[(label, key)] = vid
            print(f"  {label} 批次 {i//BATCH+1}: +{len(chunk)} 点")
    return vid_map


def lookup_vid(label, primary, token, cache):
    if (label, primary) in cache:
        return cache[(label, primary)]
    enc = urllib.parse.quote(str(primary), safe="")
    code, resp = _req("GET", f"/db/{GRAPH}/index/{label}/?field={PRIMARY[label]}&value={enc}", token=token)
    vids = resp if isinstance(resp, list) else []
    vid = vids[0] if vids else None
    cache[(label, primary)] = vid
    return vid


def main():
    token = login()
    vertices = read_jsonl("vertices.jsonl")
    edges = read_jsonl("edges.jsonl")
    print(f"读取点 {len(vertices)}，边 {len(edges)}")

    print("== 建点 ==")
    vid_map = batch(vertices, token)
    print(f"点入库完成，映射 {len(vid_map)} 条")

    print("== 建边 ==")
    # 按边类型分组批量
    by_type = {}
    for e in edges:
        by_type.setdefault(e["type"], []).append(e)

    edge_ok = edge_fail = 0
    for etype, items in by_type.items():
        # 解析每条边的两端 vid（优先用建点留存的映射，缺失再索引反查）
        resolved = []
        for e in items:
            svid = lookup_vid(e["src_label"], e["src"], token, vid_map)
            dvid = lookup_vid(e["dst_label"], e["dst"], token, vid_map)
            if svid is None or dvid is None:
                edge_fail += 1
                continue
            resolved.append((svid, dvid, e.get("props", {})))
        # 边属性字段
        if etype == "EXCHANGED":
            fields = ["evidence_title", "pid"]
        else:
            fields = []
        for i in range(0, len(resolved), BATCH):
            chunk = resolved[i:i + BATCH]
            edge_body = [
                {"source": s, "destination": d,
                 "values": [p.get(k, "") for k in fields]}
                for s, d, p in chunk
            ]
            body = {"label": etype, "fields": fields, "edge": edge_body}
            code, resp = _req("POST", f"/db/{GRAPH}/relationship", body, token)
            if code != 200:
                print(f"  建边失败 {etype}: {code} {str(resp)[:200]}")
                edge_fail += len(chunk)
            else:
                edge_ok += len(chunk)
        print(f"  {etype}: 解析 {len(resolved)} 条，累计成功 {edge_ok}")

    print(f"== 完成：成功边 {edge_ok}，失败边 {edge_fail} ==")


if __name__ == "__main__":
    main()
