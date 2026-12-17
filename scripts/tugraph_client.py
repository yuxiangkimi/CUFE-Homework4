# -*- coding: utf-8 -*-
"""TuGraph 连接与 Cypher 查询封装（供检索层、Web 后端复用）。"""
import json
import time
import urllib.request

import config

BASE = config.get("TUGRAPH_BASE", "http://localhost:7070")
GRAPH = config.get("TUGRAPH_GRAPH", "poetry_kg")
USER = config.get("TUGRAPH_USER", "admin")
PASSWORD = config.get("TUGRAPH_PASSWORD", "Gjx@1234")


def _esc(s: str) -> str:
    """Cypher 字符串字面量转义。"""
    return (s or "").replace("\\", "\\\\").replace("'", "\\'")


class TuGraph:
    def __init__(self, base=BASE, graph=GRAPH, user=USER, password=PASSWORD):
        self.base = base.rstrip("/")
        self.graph = graph
        self.user = user
        self.password = password
        self._token = None
        self._token_ts = 0

    def _login(self):
        req = urllib.request.Request(
            self.base + "/login",
            data=json.dumps({"user": self.user, "password": self.password}).encode("utf-8"),
            method="POST",
        )
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=10) as r:
            self._token = json.loads(r.read())["jwt"]
        self._token_ts = time.time()

    def _headers(self):
        if not self._token or time.time() - self._token_ts > 3000:
            self._login()
        return {"Content-Type": "application/json", "Authorization": "Bearer " + self._token}

    def cypher(self, script: str, parameters: dict | None = None) -> list[list]:
        body = {"graph": self.graph, "script": script}
        if parameters:
            body["parameters"] = parameters
        req = urllib.request.Request(
            self.base + "/cypher",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"), method="POST",
        )
        for k, v in self._headers().items():
            req.add_header(k, v)
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.loads(r.read())
        return res.get("result", [])

    # ---- 常用检索封装（LIMIT 用整数字面量；文本走 $ 参数绑定）----
    def find_author(self, name: str) -> list[dict]:
        rows = self.cypher(
            "MATCH (a:Author) WHERE a.name = $name RETURN a.name, a.dynasty, a.desc LIMIT 5",
            {"$name": name},
        )
        return [{"name": x[0], "dynasty": x[1], "desc": x[2]} for x in rows]

    def poems_by_author(self, name: str, limit: int = 10) -> list[dict]:
        rows = self.cypher(
            "MATCH (a:Author)-[:CREATED]->(p:Poem) WHERE a.name = $name "
            "RETURN p.pid, p.title, p.content, p.dynasty ORDER BY p.title LIMIT " + str(int(limit)),
            {"$name": name},
        )
        return [{"pid": x[0], "title": x[1], "content": x[2], "dynasty": x[3], "author": name} for x in rows]

    def poems_by_image(self, image: str, limit: int = 10) -> list[dict]:
        rows = self.cypher(
            "MATCH (p:Poem)-[:CONTAINS_IMAGE]->(i:Image) WHERE i.name = $name "
            "RETURN p.pid, p.title, p.content, p.author, p.dynasty LIMIT " + str(int(limit)),
            {"$name": image},
        )
        return [{"pid": x[0], "title": x[1], "content": x[2], "author": x[3], "dynasty": x[4]} for x in rows]

    def poems_by_tag(self, tag: str, limit: int = 10) -> list[dict]:
        rows = self.cypher(
            "MATCH (p:Poem)-[:HAS_TAG]->(t:Tag) WHERE t.name = $name "
            "RETURN p.pid, p.title, p.content, p.author, p.dynasty LIMIT " + str(int(limit)),
            {"$name": tag},
        )
        return [{"pid": x[0], "title": x[1], "content": x[2], "author": x[3], "dynasty": x[4]} for x in rows]

    def poems_by_rhythmic(self, rhythmic: str, limit: int = 10) -> list[dict]:
        rows = self.cypher(
            "MATCH (p:Poem)-[:USES_RHYTHMIC]->(r:Rhythmic) WHERE r.name = $name "
            "RETURN p.pid, p.title, p.content, p.author, p.dynasty LIMIT " + str(int(limit)),
            {"$name": rhythmic},
        )
        return [{"pid": x[0], "title": x[1], "content": x[2], "author": x[3], "dynasty": x[4]} for x in rows]

    def author_neighbors(self, name: str) -> list[dict]:
        rows = self.cypher(
            "MATCH (a:Author)-[r:EXCHANGED]->(b:Author) WHERE a.name = $name "
            "RETURN b.name, r.evidence_title, r.pid",
            {"$name": name},
        )
        return [{"neighbor": x[0], "evidence": x[1], "pid": x[2]} for x in rows]

    def author_subgraph(self, name: str) -> dict:
        """以作者为中心的小子图（一跳作品 + 两跳题材/词牌/意象），供前端可视化。
        节点带稳定 uid，边用 uid 连接，避免标题为空导致连线匹配失败。"""
        nodes, edges, ids = {}, [], {}
        uid = 0

        def add_node(label, props):
            key = (label, props.get("pid") or props.get("name") or props.get("title"))
            if key in ids:
                return ids[key]
            nonlocal uid
            uid += 1
            ids[key] = str(uid)
            nodes[str(uid)] = {"uid": str(uid), "label": label, "props": props}
            return str(uid)

        author_uid = add_node("Author", {"name": name})

        # 一跳：作者 -> 作品
        poems = self.cypher(
            "MATCH (a:Author)-[:CREATED]->(p:Poem) WHERE a.name = $name "
            "RETURN properties(p) AS pp LIMIT 60",
            {"$name": name},
        )
        poem_pids = []
        for (pp,) in poems:
            if isinstance(pp, str):
                pp = json.loads(pp)
            pk = add_node("Poem", pp)
            poem_pids.append(pp.get("pid"))
            edges.append({"src": author_uid, "dst": pk, "rel": "CREATED"})

        # 两跳：作品 -> 题材 / 词牌 / 意象
        poem_to_rhythmic = {}
        for rel, label, prop in [
            ("HAS_TAG", "Tag", "name"),
            ("USES_RHYTHMIC", "Rhythmic", "name"),
            ("CONTAINS_IMAGE", "Image", "name"),
        ]:
            rows = self.cypher(
                f"MATCH (a:Author)-[:CREATED]->(p:Poem)-[:{rel}]->(x) WHERE a.name = $name "
                f"RETURN p.pid AS pid, x.{prop} AS xname LIMIT 60",
                {"$name": name},
            )
            for pid, xname in rows:
                if not xname:
                    continue
                # 作品节点 uid：用 pid 回查已登记的作品节点
                p_uid = None
                for n in nodes.values():
                    if n["label"] == "Poem" and n["props"].get("pid") == pid:
                        p_uid = n["uid"]
                        break
                if p_uid is None:
                    continue
                xk = add_node(label, {prop: xname})
                edges.append({"src": p_uid, "dst": xk, "rel": rel})
                if rel == "USES_RHYTHMIC":
                    poem_to_rhythmic.setdefault(pid, xname)

        # 作品标题为空时补兜底标签：词牌 + 正文前 6 字
        for n in nodes.values():
            if n["label"] != "Poem":
                continue
            props = n["props"]
            if not (props.get("title") or "").strip():
                rid = props.get("pid")
                rh = poem_to_rhythmic.get(rid, "")
                head = (props.get("content") or "")[:6]
                props["fallback_label"] = f"{rh + '·' if rh else ''}{head}"

        return {"nodes": list(nodes.values()), "edges": edges}


if __name__ == "__main__":
    db = TuGraph()
    print("作者检索 苏轼：", db.find_author("苏轼")[:1])
    print("作品样例：", db.poems_by_author("苏轼", 2))
