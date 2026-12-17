# -*- coding: utf-8 -*-
import json, glob, os, re
d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
found = []
for f in sorted(glob.glob(os.path.join(d, "ci.song.*.json"))):
    with open(f, encoding="utf-8") as fh:
        arr = json.load(fh)
    for p in arr:
        if p.get("author") == "苏轼":
            found.append(p)
print("苏轼宋词条数:", len(found))
empty_title = sum(1 for p in found if not (p.get("title") or "").strip())
print("标题为空:", empty_title, " 有标题:", len(found)-empty_title)
for p in found[:5]:
    print("title=", repr(p.get("title")), "| rhythmic=", p.get("rhythmic"), "| author=", p.get("author"))
# 全宋词标题空缺统计
tot=0; et=0
for f in sorted(glob.glob(os.path.join(d, "ci.song.*.json"))):
    arr=json.load(open(f,encoding="utf-8"))
    for p in arr:
        tot+=1
        if not (p.get("title") or "").strip(): et+=1
print("全宋词: 总数", tot, "标题空", et)
