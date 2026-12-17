# -*- coding: utf-8 -*-
"""
通过 TuGraph REST API 为 poetry_kg 创建 Schema（点 Label / 边 Label）。
幂等：重复运行不会重复建 Label（已存在会忽略错误）。
"""
import json
import urllib.request

BASE = "http://localhost:7070"
GRAPH = "poetry_kg"
USER = "admin"
PASSWORD = "Gjx@1234"


def _req(method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple[int, str]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json; charset=UTF-8")
    req.add_header("Accept", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")


def login() -> str:
    _, txt = _req("POST", "/login", {"user": USER, "password": PASSWORD})
    return json.loads(txt)["jwt"]


VERTEX_LABELS = [
    {
        "label": "Author",
        "fields": [
            {"name": "name", "type": "string", "optional": False},
            {"name": "dynasty", "type": "string", "optional": True},
            {"name": "desc", "type": "string", "optional": True},
        ],
        "primary": "name",
    },
    {
        "label": "Poem",
        "fields": [
            {"name": "pid", "type": "string", "optional": False},
            {"name": "title", "type": "string", "optional": True},
            {"name": "content", "type": "string", "optional": True},
            {"name": "dynasty", "type": "string", "optional": True},
            {"name": "author", "type": "string", "optional": True},
        ],
        "primary": "pid",
    },
    {
        "label": "Tag",
        "fields": [{"name": "name", "type": "string", "optional": False}],
        "primary": "name",
    },
    {
        "label": "Rhythmic",
        "fields": [{"name": "name", "type": "string", "optional": False}],
        "primary": "name",
    },
    {
        "label": "Image",
        "fields": [{"name": "name", "type": "string", "optional": False}],
        "primary": "name",
    },
]

EDGE_LABELS = [
    {"label": "CREATED", "fields": [], "constraints": [["Author", "Poem"]]},
    {"label": "HAS_TAG", "fields": [], "constraints": [["Poem", "Tag"]]},
    {"label": "USES_RHYTHMIC", "fields": [], "constraints": [["Poem", "Rhythmic"]]},
    {"label": "CONTAINS_IMAGE", "fields": [], "constraints": [["Poem", "Image"]]},
    {
        "label": "EXCHANGED",
        "fields": [
            {"name": "evidence_title", "type": "string", "optional": True},
            {"name": "pid", "type": "string", "optional": True},
        ],
        "constraints": [["Author", "Author"]],
    },
]


def main():
    token = login()
    for lab in VERTEX_LABELS:
        body = {"name": lab["label"], "fields": lab["fields"],
                "is_vertex": True, "primary": lab["primary"]}
        code, txt = _req("POST", f"/db/{GRAPH}/label", body, token)
        print(f"VERTEX {lab['label']}: {code} {txt[:120]}")
    for lab in EDGE_LABELS:
        body = {"name": lab["label"], "fields": lab.get("fields", []),
                "is_vertex": False, "constraints": lab.get("constraints", [])}
        code, txt = _req("POST", f"/db/{GRAPH}/label", body, token)
        print(f"EDGE   {lab['label']}: {code} {txt[:120]}")


if __name__ == "__main__":
    main()
