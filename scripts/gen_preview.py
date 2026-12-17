# -*- coding: utf-8 -*-
"""把 report/报告.md 渲染成本地预览 HTML（仅本地预览，不提交 Git）。"""
import os
import markdown

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT = os.path.join(BASE, "report")
candidates = ["README.md", "报告.md"]
md_path = next((os.path.join(REPORT, n) for n in candidates if os.path.exists(os.path.join(REPORT, n))),
               os.path.join(REPORT, "README.md"))
out_path = os.path.join(REPORT, "_preview.html")

with open(md_path, encoding="utf-8") as f:
    md_text = f.read()

body = markdown.markdown(
    md_text,
    extensions=["tables", "fenced_code", "sane_lists"],
)

css = """
:root{--txt:#1f2328;--sub:#57606a;--line:#d0d7de;--bg:#fff;--code:#f6f8fa;--head:#24292f;}
*{box-sizing:border-box;}
body{margin:0;background:#f6f8fa;color:var(--txt);font-family:-apple-system,"Microsoft YaHei","PingFang SC",sans-serif;line-height:1.7;}
.wrap{max-width:920px;margin:0 auto;padding:40px 48px;background:var(--bg);min-height:100vh;}
h1{font-size:26px;border-bottom:1px solid var(--line);padding-bottom:12px;color:var(--head);}
h2{font-size:20px;margin-top:32px;border-bottom:1px solid var(--line);padding-bottom:8px;color:var(--head);}
h3{font-size:16px;margin-top:24px;color:var(--head);}
blockquote{margin:12px 0;padding:8px 16px;border-left:4px solid var(--line);color:var(--sub);background:var(--code);}
table{border-collapse:collapse;width:100%;margin:14px 0;font-size:14px;}
th,td{border:1px solid var(--line);padding:8px 12px;}
th{background:var(--code);}
code{background:var(--code);padding:2px 6px;border-radius:5px;font-size:13px;}
pre{background:var(--code);padding:14px;border-radius:8px;overflow:auto;}
pre code{background:none;padding:0;}
img{max-width:100%;border:1px solid var(--line);border-radius:8px;margin:10px 0;}
ul,ol{padding-left:26px;}
li{margin:4px 0;}
a{color:#0969da;}
"""

html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>报告预览</title><style>{css}</style></head>
<body><div class="wrap">{body}</div></body></html>"""

with open(out_path, "w", encoding="utf-8") as f:
    f.write(html)
print("预览已生成:", out_path)
