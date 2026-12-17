# -*- coding: utf-8 -*-
"""
LLM 可插拔客户端：
- 配置 LLM_PROVIDER=deepseek 且 Key 有效时，走 DeepSeek（OpenAI 兼容接口）；
- 未配置 / 鉴权失败 / 网络异常时，自动回退到规则模板兜底，保证系统可演示。
所有生成都只允许基于检索到的图谱证据，禁止生成库外诗句。
"""
import json
import urllib.request
import urllib.error

import config


def _chat_deepseek(system: str, user: str) -> str | None:
    provider = config.get("LLM_PROVIDER", "none").lower()
    key = config.get("LLM_API_KEY", "")
    base = config.get("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/")
    model = config.get("LLM_MODEL", "deepseek-chat")
    if provider != "deepseek" or not key:
        return None
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.3,
        "max_tokens": 512,
    }
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
    )
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + key)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.loads(r.read())
        return res["choices"][0]["message"]["content"].strip()
    except (urllib.error.HTTPError, urllib.error.URLError, KeyError, TimeoutError, OSError) as e:
        print(f"[LLM] 调用失败，回退规则兜底：{repr(e)[:120]}")
        return None


SYSTEM_PROMPT = (
    "你是面向中小学古诗文学习的古诗词问答助手。要求：\n"
    "1. 只能依据下方【图谱证据】中的作品作答，禁止补写或编造库外诗句、作者与出处；\n"
    "2. 答案先给结论，再引用证据中的原句；\n"
    "3. 若证据为空，明确回答“库内未检索到相关记录”，不要臆测；\n"
    "4. 语言简洁，不要主观赏析或评价诗人水平。"
)


def answer(question: str, evidence: list[dict]) -> dict:
    """
    输入问题与检索到的证据作品列表，返回 {answer, sources, llm_used}。
    sources: 溯源列表（标题/作者/朝代/诗句/作品ID）。
    """
    sources = []
    for p in evidence:
        sources.append({
            "pid": p.get("pid", ""),
            "title": p.get("title", ""),
            "author": p.get("author", ""),
            "dynasty": p.get("dynasty", ""),
            "content": p.get("content", ""),
        })

    evidence_text = "\n".join(
        f"《{s['title']}》{s['dynasty']}·{s['author']}：{s['content']}（ID:{s['pid']}）"
        for s in sources
    ) or "（无）"

    user = f"问题：{question}\n【图谱证据】\n{evidence_text}"

    llm_text = _chat_deepseek(SYSTEM_PROMPT, user)
    if llm_text:
        return {"answer": llm_text, "sources": sources, "llm_used": True}

    # 规则模板兜底：严格基于证据组织，不生成库外内容
    if not sources:
        return {"answer": "库内未检索到相关记录（暂无直接证据）。", "sources": [], "llm_used": False}

    lines = [f"根据库内 {len(sources)} 条相关作品，检索结果如下："]
    for s in sources[:5]:
        lines.append(f"· 《{s['title']}》（{s['dynasty']}·{s['author']}）：{s['content']}")
    lines.append("以上诗句均来自本知识库，未作库外补充。")
    return {"answer": "\n".join(lines), "sources": sources, "llm_used": False}
