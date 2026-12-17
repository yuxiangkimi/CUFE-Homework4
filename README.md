# 古诗词知识图谱智能问答与证据溯源系统

> 课程作业：知识图谱 / GraphRAG 应用
> 技术栈：TuGraph（图存储与图查询）· FastAPI（后端）· DeepSeek（检索增强生成）· 原生 HTML + SVG（前端可视化）
> 数据源：开源 Chinese Poetry 数据集（《全唐诗》《全宋词》，MIT 许可）

## 摘要

本项目基于开源 Chinese Poetry 数据集的全量唐诗、宋词文本构建古诗词知识图谱，存储在 TuGraph 中。原始 JSON 经繁简转换、分句拼接、缺失记录剔除和作者名归并后，整理成节点表与边表导入图数据库。提问进入系统后，先做实体识别，匹配作者、意象、题材、词牌等实体；再按这些实体在图谱上分别检索相关作品，去重汇总为证据集。证据连同标题、朝代、作者、诗句原文和作品 ID 拼装成上下文，交给 DeepSeek 依据证据组织回答；系统提示限定模型只能使用检索到的库内作品，不补写、不编造出处，证据为空时直接返回未检索到的话术。答案下方逐条回填来源作品的原句与作品 ID 作为溯源。前端提供问答页、作者子图可视化和作者风格相近度分析。整套回答只取自库内作品，不生成库外诗句。

---

## 1. 领域数据资源

### 1.1 数据来源

- 数据集：[chinese-poetry/chinese-poetry](https://github.com/chinese-poetry/chinese-poetry)，收录《全唐诗》《全宋词》数字化文本，MIT 开源许可。
- 本次使用：唐诗分片（`poet.tang.*.json`）、宋词分片（`ci.song.*.json`）、作者信息（`authors.tang.json`、`author.song.json`）。唐诗与宋词分片结构基本一致，宋词额外带词牌字段；作者信息分唐诗、宋词两个文件，小传字段名不同，解析时分别对齐。
- 字段说明：
  - 唐诗：`author`（作者）、`title`（标题）、`paragraphs`（分句数组）、`tags`（题材标签）、`id`。
  - 宋词在唐诗字段基础上多一个 `rhythmic`（词牌名）。
  - 作者：`name`（姓名）、`desc` / `short_description`（小传）。

### 1.2 数据规模与清洗

- 导入的是数据集全量文本：唐诗 57603 首、宋词 21050 首，共 78653 首作品；涉及作者 5118 位、题材标签 579 个、词牌 1421 个、意象 50 类。入库节点 85821 个、关系 391936 条。
- 清洗与规范化规则如下：
  1. 用 OpenCC 把繁体转简体，统一作者名和文本；作者名额外去除空白字符，避免同一人因空格被拆成多条；
  2. 把 `paragraphs` 分句拼接成完整诗句存入 `content`，空分句不参与拼接；
  3. 缺作者或缺正文的记录直接跳过，不进入点边表；
  4. 作者名规范化后归并，同一作者在图谱中只保留一条 Author 节点；
  5. 意象按固定词典匹配提取，仅保留纯汉字词，过滤标点和非实词噪声。
- 点边表生成后，按各类节点、边数量与解析统计结果逐项复核，确认入库规模与解析口径一致。

![数据资源与图谱规模统计](images/01-数据资源与规模.png)

> 截图位置：首页"图谱规模"卡片，或 `output/stats.json`、`output/analysis_result.json`。这张图对应库内实时统计，可核对各 Label 节点数、关系数与上方规模口径。

---

## 2. 图谱构建、TuGraph 存储与问题理解、图谱检索

### 2.1 图谱 Schema 设计

实体按"作者、作品、题材、词牌、意象"五类建模，关系都围绕作品展开：作者创作作品，作品归属题材、使用词牌、包含意象，作者之间只在诗题可考时建立寄赠酬答关系。节点主键取作者名和作品 ID，便于定位和去重。

**节点（Label）**

| Label | 含义 | 主要属性 | 主键 |
|---|---|---|---|
| Author | 诗人 / 词人 | name、dynasty（朝代）、desc（小传） | name |
| Poem | 作品 | pid、title、content、dynasty、author | pid |
| Tag | 题材标签 | name | name |
| Rhythmic | 词牌名 | name | name |
| Image | 意象 | name | name |

**边（Label）**

| 关系 | 起点 → 终点 | 说明 |
|---|---|---|
| CREATED | Author → Poem | 作者创作作品 |
| HAS_TAG | Poem → Tag | 作品归属题材 |
| USES_RHYTHMIC | Poem → Rhythmic | 作品使用词牌 |
| CONTAINS_IMAGE | Poem → Image | 作品包含意象 |
| EXCHANGED | Author → Author | 寄赠酬答（仅收录诗题可考者，保留 `evidence_title` 证据诗题） |

![Schema 模型定义（点类型）](images/02-schema模型定义1.png)

![Schema 概览（点/边类别与规模）](images/02-schema模型定义2.png)

### 2.2 图存储与导入（TuGraph）

- TuGraph 以 Docker 部署，HTTP 端口 7070、Bolt 端口 7687。
- 导入顺序：先建点 / 边 Label（含主键与约束），再批量写入节点；节点拿到内部 ID 后，按主键反查 ID，最后批量写入边。边依赖两端节点的内部 ID，因此必须在节点入库完成后再建边。
- 校验方式：统计各类节点、边的数量，抽查作者作品、意象 / 词牌关联是否对得上；同时核对寄赠边是否都带证据诗题，避免悬空关系。

```cypher
// 各类节点数量
MATCH (n) RETURN labels(n)[0] AS label, count(n) AS cnt ORDER BY cnt DESC;

// 各类边数量
MATCH ()-[r]->() RETURN type(r) AS type, count(r) AS cnt ORDER BY cnt DESC;
```

![TuGraph 节点数量校验](images/03-tugraph导入校验1.png)

![TuGraph 边数量校验](images/03-tugraph导入校验2.png)

### 2.3 问题理解（实体识别）

提问后先做实体识别，词表匹配再加同义词归一：

- 作者：在作者表里按姓名匹配，长名优先，避免短名误命中；
- 意象：在意象词典里匹配，如月、梅、柳、舟、酒等；口语说法先经同义词归一，如"月亮/月色"归到"明月"，"梅花"归到"梅"；
- 题材：匹配题材标签，如送别、边塞、写景、咏物；"离别"归到"别离"，"思乡"归到"故乡"；
- 词牌：匹配词牌名，如浣溪沙、菩萨蛮、蝶恋花。
- 问题中的停用词（什么、哪些、关于、相关等）不参与实体匹配，只保留有实际指向的词。

### 2.4 图谱检索

按识别出的实体分别查询：作者走 `CREATED` 边取作品，意象 / 题材 / 词牌走各自出边取关联作品。各路结果按作品 ID 去重后汇总成证据集，每类查询限量 10 条，交给后面的生成环节。

```cypher
// 某作者的作品
MATCH (a:Author)-[:CREATED]->(p:Poem)
WHERE a.name = '苏轼'
RETURN p.title, p.dynasty, p.content LIMIT 10;

// 含某意象的作品
MATCH (p:Poem)-[:CONTAINS_IMAGE]->(i:Image)
WHERE i.name = '梅'
RETURN p.title, p.author, p.content LIMIT 10;
```

![问题识别与检索证据](images/04-实体识别与检索.png)

---

## 3. GraphRAG 检索增强生成与证据溯源

### 3.1 生成流程

1. **问题解析**：识别出作者、意象、题材、词牌等实体，未命中实体则不对应查询。
2. **证据检索**：按实体在图谱上分别取作品，去重汇总为证据集；证据为空时不进入生成环节。
3. **上下文拼装**：把证据按 `《标题》朝代·作者：正文（ID:pid）` 的格式拼成上下文，随问题一起交给大模型。
4. **提示词约束**：系统提示明确要求模型只依据这份证据作答：不补写、不编造库外诗句与出处；证据为空时直接回答"库内未检索到相关记录"；不做主观赏析或诗人水平评价。
5. **生成**：调用 DeepSeek 组织答案；若未配置 Key 或调用失败，自动回退到规则模板按证据拼接，保证系统可演示。
6. **回填溯源**：答案下方逐条列出来源作品，字段包含作品 ID（`pid`）、标题（`title`）、作者（`author`）、朝代（`dynasty`）、诗句原文（`content`）。

不让模型脱离证据自由生成，是因为库外诗句无法在本图谱中溯源，也无法核对出处；提示词把回答范围限定在检索结果内，证据不足时走兜底话术，而不是强行补全。

### 3.2 溯源示例

![问答答案与溯源卡片](images/05-问答溯源示例.png)

### 3.3 无证据兜底

库里没有直接记录的问题，系统返回"库内未检索到相关记录"，不臆测补充；溯源条数为 0，答案不附任何来源作品。

![无证据兜底示例](images/06-无证据兜底.png)

---

## 4. 前后端应用

### 4.1 功能界面

Web 应用跑在本地 `http://127.0.0.1:8000`，前后端通过 FastAPI 接口交互：

- 问答区：前端把问题提交到 `/api/ask`，后端完成实体识别、图谱检索和生成后，返回答案与溯源卡片；
- 图谱规模统计：`/api/stats` 实时查询库内节点、边数量及分类标签；
- 作者子图可视化：`/api/subgraph?name=` 按作者取一跳作品和两跳题材 / 词牌 / 意象，前端渲染成网络图；
- 交游与风格圈层分析：`/api/analysis` 返回作者活跃度排行和风格相近作者对。

![应用首页全貌](images/07-应用首页全貌.png)

### 4.2 图谱可视化

子图以作者为中心，向外展开其作品和关联意象、题材、词牌。节点分三色：蓝色为作者，橙色为作品，绿色为题材 / 词牌 / 意象。图内支持滚轮缩放、拖拽平移、点击节点查看详情。为避免节点过密，子图只取有限数量的一跳作品和两跳标签；宋词原始数据缺标题时，作品节点用"词牌·正文开头"兜底显示。

![作者子图可视化](images/08-子图可视化.png)

### 4.3 圈层分析结果

风格相近作者对按共享意象计算：先在 Python 侧汇总每位作者的意象集合，再对作品数达到阈值的作者两两计算 Jaccard 相似度，即共享意象数除以双方意象并集；共享意象达到一定数量才纳入候选对，结果按共享意象数和相似度排序。该结果只反映意象风格上的接近，不等同于真实历史交游；直接交游关系仅收录诗题可考者。

![交游与风格圈层分析](images/09-圈层分析.png)

---

## 5. 代码组织与运行方式

### 5.1 目录结构

```
poetry-kg/
├── .env                  # 本地私有配置（LLM Key、TuGraph 连接），不提交 Git
├── .gitignore
├── README.md
├── report/               # 本报告与截图
│   ├── 报告.md
│   └── images/
├── scripts/
│   ├── config.py         # .env 读取
│   ├── tugraph_client.py # TuGraph 登录 / Cypher / 检索封装
│   ├── llm_client.py     # LLM 可插拔调用 + 规则兜底 + 溯源组织
│   ├── rag_retriever.py  # 实体识别 → 图谱检索 → 证据汇总
│   ├── parse_clean.py    # 原始 JSON 解析、繁简转换、清洗、点边表生成
│   ├── download_data.py  # 从 GitHub API 下载唐诗 / 宋词分片
│   ├── create_schema.py  # 建立 TuGraph 点边 Label
│   ├── import_tugraph.py # 批量导入点、边
│   ├── verify_graph.py   # 图谱校验查询
│   ├── analyze_network.py # 交游 / 活跃度 / 风格圈层分析
│   ├── app.py            # FastAPI 后端与接口
│   └── static/index.html # 前端单页
├── data/                 # 原始 JSON（本地）
└── output/               # 点表 / 边表 / 分析结果（本地）
```

各脚本职责：`download_data.py` 拉取分片，`parse_clean.py` 解析清洗并生成点边表，`create_schema.py` 建 Label，`import_tugraph.py` 批量导入点边，`verify_graph.py` 做计数与抽查校验，`analyze_network.py` 汇总活跃度与风格相近对，`app.py` 提供后端接口，`static/index.html` 为前端页面。

### 5.2 运行步骤

1. 启动 TuGraph 容器：
   ```bash
   docker start tugraph
   ```
2. 安装依赖（已具备 requests、fastapi、uvicorn；繁简转换：`pip install opencc-python-reimplemented`）。后端运行在 8000 端口，TuGraph 占用 7070（HTTP）和 7687（Bolt），注意避免端口占用。
3. （可选）重新拉取全量数据：`python scripts/download_data.py`。
4. 解析清洗：`python scripts/parse_clean.py`
5. 建 Schema 并导入：
   ```bash
   python scripts/create_schema.py
   python scripts/import_tugraph.py
   ```
6. 启动 Web 应用：
   ```bash
   python scripts/app.py
   ```
   浏览器访问 http://127.0.0.1:8000

启动顺序上，先确认 TuGraph 容器在运行，再执行解析、建库、导入，最后启动后端；数据和图谱已入库时，可直接从启动 Web 应用这一步开始。

### 5.3 常用 Cypher

```cypher
// 寄赠酬答关系（带证据诗题）
MATCH (a:Author)-[e:EXCHANGED]->(b:Author)
RETURN a.name, b.name, e.evidence_title;

// 某词牌下的作品
MATCH (p:Poem)-[:USES_RHYTHMIC]->(r:Rhythmic)
WHERE r.name = '浣溪沙'
RETURN p.title, p.author LIMIT 10;
```

---



## 6. 总结与说明

这套系统把数据解析、图谱入库、问题检索、生成溯源和前后端界面串了起来。导入的是《全唐诗》《全宋词》全量文本：唐诗 57603 首、宋词 21050 首，共 78653 首；入库节点 85821 个、关系 391936 条。问答、子图和圈层分析都跑在这张图上，答案只取库内作品，附原句和作品 ID。

目前还有几处不足。实体识别只靠作者名精确或包含匹配，作者的别号、字号、别称没有单独归并。检索走词表最长匹配，没接分词或向量召回，生僻意象和题材标签召回有限。大图查询靠 `LIMIT` 截断各路结果，没再做索引优化。前端子图是固定环形布局，节点数量有限，只能看局部。模型虽被提示词限制在证据内，仍可能改写证据表述，证据不足时由兜底话术接住。另外部分宋词原始数据缺标题，界面用词牌加正文开头兜底；相近作者对基于共享意象的 Jaccard 相似度，只作风格参考，不等同真实交游，直接交游只收录诗题可考者。


