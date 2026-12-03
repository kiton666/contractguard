# ContractGuard

ContractGuard 是一个合同条款审查 RAG Agent 的个人项目。本目录负责数据、条款解析、检索与回答评测：

- 30 份合成合同：租赁、采购、服务各 10 份；
- 360 条条款：每份合同 12 条，条款 ID 稳定；
- 120 条合成评测问题：事实型、对比型、多跳型、无答案型各 30 条；
- 15 份真实政府采购合同 + 367 条页码级评测题：货物、服务、租赁、工程四类，主集覆盖大城市 / 中等城市 / 县级三级采购人；
- 1 份扫描件租赁合同 + 51 条 OCR 专项题：单列指标，不混入 367 题主集；
- 8 类风险标签：付款、违约、解除、保密、知识产权、争议、单方变更、无限责任。

> 合成合同、公司名、金额均为构造数据；真实合同来自公开政府采购公告，仅用于工程验证。本项目不提供法律意见。

> 文中评测指标均为截至 2026-11-29 的本地运行结果；重跑对应脚本会覆写 `data/*_eval*.json` / `*.md`，最新数字以这些 JSON 为准。

## 目录

```text
contractguard/
  requirements.txt         # 基础链路 + pytest
  requirements-bge.txt     # 可选：BGE / Cross-Encoder 依赖
  requirements-app.txt     # 可选：FastAPI 服务与接口测试
  requirements-ocr.txt     # 可选：扫描件 OCR（rapidocr-onnxruntime）
  scripts/
    build_dataset.py       # 生成合同、问题、预览和统计
    parse_contracts.py     # 解析 Markdown，切分条款并校验
    build_index.py         # 构建 hash 向量索引
    build_bm25.py          # 构建 BM25 索引
    evaluate_retrieval.py  # 评测纯向量检索 baseline
    compare_retrieval.py   # 对比向量 / BM25 / 混合 RRF
    compare_rerank.py      # 对比同义词扩展与 rerank
    evaluate_cross_encoder.py  # 评测 Cross-Encoder rerank 与路由
    evaluate_answers.py    # 评测回答、引用与拒答
    evaluate_judge.py      # 规则 judge、LLM judge 与忠实度
    judge_spotcheck.py     # 20 条人工抽检一致率计算
    build_spotcheck_review.py # 人工抽检扩样 30 条的标注表生成脚本
    build_paraphrase_set.py # 生成 30 条可答 + 30 条无答案改写题
    evaluate_paraphrase.py # 原题 vs 改写题检索对比
    evaluate_routing.py    # 合同范围与题型路由评测
    build_bge_index.py     # 构建 BGE 真实 embedding 索引
    evaluate_bge.py        # hash vs BGE 对比
    evaluate_decomposition.py # 多跳 query decomposition 评测
    evaluate_answers_bge.py # 原题回答：BGE + 分解
    evaluate_answers_paraphrase.py # 改写题回答：hash vs BGE
    evaluate_refusal_calibration.py # 拒答阈值校准：原题 + 改写
    evaluate_pdf_qa.py     # 真实 PDF 页码级评测（--dataset 可切 OCR 集）
    run_all.py             # 一键复现：不加载模型 / --with-model
  src/
    parsing.py             # Markdown 解析与条款切分
    embeddings.py          # 零依赖 hash embedding
    indexing.py            # 统一的条款索引文本
    retrieval.py           # 向量索引与召回指标
    bm25.py                # 零依赖 BM25
    hybrid.py              # RRF 混合检索
    query_expansion.py     # 领域同义词扩展
    rerank.py              # 启发式 rerank
    cross_encoder_rerank.py  # 本地 Cross-Encoder rerank
    fusion.py              # 通用 RRF 融合
    comparison_retrieval.py # 对比题按合同分别检索与融合
    answer.py              # 抽取式回答、引用与拒答
    judge.py               # 规则 judge / LLM judge / 忠实度检查
    routing.py             # 合同编号抽取与范围解析
    real_embeddings.py     # BGE embedding 与向量索引
    query_decomposition.py # 规则式多跳问题拆分
    pdf_parsing.py         # PDF 按页解析、条款切分、页码保留与专用条款表格拆分
    pdf_session.py         # 上传 PDF 的会话内索引与问答
    ocr.py                 # 扫描件 OCR（可选依赖 rapidocr-onnxruntime）
  tests/
    conftest.py            # 共享 fixture 与 src 导入路径
    test_dataset.py        # 数据契约与 gold 引用校验
    test_retrieval.py      # Recall / MRR / coverage 指标
    test_routing.py        # 合同范围、题型与槽位
    test_decomposition.py  # 规则式多跳拆分
    test_comparison_retrieval.py # 对比题按合同检索与融合
    test_answer.py         # 对比 / 多跳 / 拒答
    test_pdf_parsing.py    # PDF 切条、页码、扫描件报错
    test_pdf_api.py        # PDF 上传与按页引用接口
    test_pdf_qa.py         # 真实 PDF 评测集契约
    test_pdf_qa_ocr.py     # 扫描件 OCR 评测集契约
    test_pdf_session.py    # 上传会话：短字段 / 份数 / 当事人候选兜底
    test_judge.py          # 规则 judge 与忠实度
    test_api.py            # FastAPI 接口契约
    test_pipeline_smoke.py # hash + BM25 真实索引冒烟
  app/
    main.py                # FastAPI 入口与接口
    service.py             # 检索、回答、PDF 会话与降级逻辑
    static/index.html      # 单页前端（示例合同 + PDF 上传）
  data/
    contracts/             # 30 份 Markdown 合同
    pdf_contracts/         # 15 份主集 PDF + 1 份扫描件 OCR PDF（工程验证）
    pdf_qa.json            # 367 题真实 PDF 页码级评测集
    pdf_qa_eval_hash.md
    pdf_qa_eval_bge.md
    pdf_qa_ocr.json        # 51 题扫描件 OCR 评测集
    pdf_qa_ocr_eval_hash.md
    pdf_qa_ocr_eval_bge.md
    contracts.json         # 合同与条款清单
    questions.json         # 120 条评测问题
    questions_preview.md   # 人工审阅用预览
    dataset_stats.json     # 数据统计
    parsed_clauses.json    # 解析后的 360 条条款
    parse_report.json      # 解析与切分校验报告
    index_hash.json        # 1024 维向量索引
    index_bm25.json        # BM25 索引
    retrieval_baseline.json
    retrieval_baseline.md
    retrieval_comparison.json
    retrieval_comparison.md
    retrieval_rerank.json
    retrieval_rerank.md
    retrieval_cross_encoder.json
    retrieval_cross_encoder.md
    answer_eval.json
    answer_eval.md
    judge_eval.json
    judge_eval.md
    judge_eval_v2.json
    judge_eval_v2.md
    judge_spotcheck.md
    judge_spotcheck.json
    judge_spotcheck_labels.json
    judge_spotcheck_v2.md
    judge_spotcheck_v2.json
    judge_spotcheck_labels_v2.json
    questions_paraphrase.json
    questions_paraphrase_preview.md
    questions_paraphrase_unanswerable.json
    questions_paraphrase_unanswerable_preview.md
    paraphrase_eval.json
    paraphrase_eval.md
    routing_eval.json
    routing_eval.md
    index_bge.json
    bge_eval.json
    bge_eval.md
    decomposition_eval.json
    decomposition_eval.md
    answer_eval_bge.json
    answer_eval_bge.md
    answer_eval_paraphrase.json
    answer_eval_paraphrase.md
    refusal_calibration.json
    refusal_calibration.md
  Dockerfile               # python:3.12-slim 运行镜像
  docker-compose.yml       # 本地一条命令启动
  render.yaml              # Render Docker 服务配置
  pyproject.toml           # ruff 配置
  .github/workflows/ci.yml # lint + pytest + docker 冒烟
```

## 统计

| 项目 | 数量 |
|---|---:|
| 合同 | 30 |
| 租赁 / 采购 / 服务 | 10 / 10 / 10 |
| 条款 | 360 |
| 问题 | 120 |
| 改写问题（去标题词） | 30 |
| 无答案改写问题 | 30 |
| 事实型 / 对比型 / 多跳型 / 无答案型 | 30 / 30 / 30 / 30 |
| 可回答 / 不可回答 | 90 / 30 |

风险标签覆盖：

| 标签 | 含义 | 条款数 |
|---|---|---:|
| `payment_terms` | 付款周期、预付款、账期 | 30 |
| `liability` | 违约责任、赔偿上限 | 30 |
| `unlimited_liability` | 赔偿无上限 | 12 |
| `termination` | 解除条件、自动续约 | 38 |
| `unilateral_change` | 单方解除、单方调价 | 11 |
| `confidentiality` | 保密范围与期限 | 30 |
| `ip` | 知识产权归属与侵权责任 | 20 |
| `dispute` | 管辖法院 / 争议解决 | 30 |

## 合同 schema

`data/contracts.json` 是列表，每项结构：

```json
{
  "id": "lease_001",
  "type": "lease",
  "title": "高精度数控机床租赁合同",
  "file": "contracts/lease_001.md",
  "parties": {
    "party_a": "上海启明设备租赁有限公司",
    "party_b": "上海智造精密制造有限公司",
    "role_a": "出租方",
    "role_b": "承租方"
  },
  "sign_date": "2025-12-17",
  "clauses": [
    {
      "id": "lease_001_c03",
      "number": 3,
      "no": "第 3 条",
      "heading": "租金及支付方式",
      "text": "每月租金为人民币 48,000.00 元（含税）……",
      "risk_labels": ["payment_terms"],
      "page": null
    }
  ]
}
```

约定：

- `id` 格式：`lease_001`、`procurement_001`、`service_001`；
- 条款 ID 格式：`{contract_id}_c{number:02d}`；
- `page` 目前为 `null`，接入 PDF 后再填页码；
- `risk_labels` 为空表示该条款不需要重点审查，不代表没有法律风险。

## 问题 schema

`data/questions.json` 是列表，每项结构：

```json
{
  "id": "Q001",
  "contract_ids": ["lease_001"],
  "question": "租赁期限从什么时候到什么时候？",
  "type": "factoid",
  "answerable": true,
  "gold_clause_ids": ["lease_001_c02"],
  "reference_answer": "自 2026-01-01 起至 2027-01-01 止，共 12 个月。",
  "risk_labels": []
}
```

约定：

- `type`：`factoid` / `comparison` / `multi_hop` / `unanswerable`；
- `contract_ids`：对比题必须正好 2 个合同；
- `gold_clause_ids`：可回答题必须非空；无答案题必须为空；
- `reference_answer`：给 Judge 和人工审阅用，不要求精确字符串匹配；
- `risk_labels`：由 gold clauses 的风险标签取并集；
- 无答案题用于测拒答，不能靠“猜”拿分。

## 如何重新生成

```bash
cd contractguard
python scripts/build_dataset.py
```

脚本会重新生成：

- `data/contracts/*.md`
- `data/contracts.json`
- `data/questions.json`
- `data/questions_preview.md`
- `data/dataset_stats.json`

脚本内置校验：

- 合同数 30、类型分布 10/10/10；
- 每份合同 12 条条款；
- 问题数 120、四种类型各 30；
- 所有 `gold_clause_ids` 都存在；
- 对比题正好 2 个合同；
- 无答案题没有 gold clauses；
- 8 类风险标签都有覆盖。

任何一项不满足会直接失败，不会生成“看起来对”的数据。

## 条款解析与切分

```bash
python scripts/parse_contracts.py
```

- 从 Markdown 标题和“第 N 条”规则切分，不读取 `contracts.json` 的条款正文；
- 输出 `data/parsed_clauses.json` 和 `data/parse_report.json`；
- 与 `contracts.json` 交叉校验合同数、条款数、条款 ID、标题、正文和元数据；
- 当前结果：30 份合同、360 条条款，0 处文本 / 标题 / 元数据不一致。

## 纯向量检索 baseline（截至 2026-11-28）

```bash
python scripts/build_index.py
python scripts/evaluate_retrieval.py
```

索引配置：

- 零依赖 hash embedding，1024 维；
- 中文 bigram + 单字 unigram，英文/数字按词切分；
- 条款索引文本 = 合同编号 + 标题 + 当事人 + 条款标题 + 条款正文；
- 余弦相似度，Top-K = 5。

评测设置：

- 90 条可回答问题（事实 / 对比 / 多跳各 30 条）；
- 30 条无答案问题只观察 top1 分数，不计算召回；
- `scoped`：只在问题引用的合同内检索；
- `global`：在全部 360 条条款中检索，作为跨合同混淆诊断。

当前 baseline：

| 模式 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|---:|
| scoped | 98.9% | 91.1% | 0.9509 | 95.7% |
| global | 58.9% | 36.7% | 0.3369 | 48.0% |

详细结果和错误示例见 `data/retrieval_baseline.md`。

> 这是词法 hash 向量 baseline，不是语义 embedding。分数用于建立可复现起点，不代表最终 RAG 效果。

## BM25 + 混合检索对比（截至 2026-11-28）

```bash
python scripts/build_bm25.py
python scripts/compare_retrieval.py
```

配置：

- BM25：k1=1.5，b=0.75；
- 混合：Reciprocal Rank Fusion，k=60，候选深度 50；
- 与向量索引共用同一套条款文本；
- 同一套 90 条可回答问题，Top-K=5。

对比结果：

| 模式 | 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---|---:|---:|---:|---:|
| scoped | 纯向量 | 98.9% | 91.1% | 0.9509 | 95.7% |
| scoped | BM25 | 98.9% | 98.9% | 0.9833 | 98.9% |
| scoped | 混合 RRF | 98.9% | 97.8% | 0.9889 | 98.3% |
| global | 纯向量 | 58.9% | 36.7% | 0.3369 | 48.0% |
| global | BM25 | 54.4% | 40.0% | 0.3791 | 46.9% |
| global | 混合 RRF | 60.0% | 41.1% | 0.4367 | 49.8% |

关键结论：

- scoped 下 BM25 的 Recall@5(all) 最高，混合 RRF 的 MRR 最高；
- 混合比纯向量 Recall@5(all) +6.7 pp、MRR +0.0380；
- 但混合比 BM25 Recall@5(all) -1.1 pp，说明 RRF 会被向量候选稀释；
- global 下混合最优，说明跨合同场景融合有价值；
- 合成问题大量复用条款标题词，BM25 优势被放大，不能据此认为 BM25 普遍优于向量；
- Q013 在 BM25 下失败：问“交货周期”，条款写“交付”；同义词扩展后已修复，见下节；
- BM25 分数与向量 / RRF 不同尺度，top1 绝对值不能跨方法比较。

完整对比和错误示例见 `data/retrieval_comparison.md`。

## 同义词扩展与 rerank（截至 2026-11-28）

```bash
python scripts/compare_rerank.py
```

配置：

- 同义词：领域词表追加扩展，例如 交货 → 交付 / 供货，账期 → 付款期限；
- rerank：启发式，0.6 × 归一化检索分数 + 0.3 × 查询词覆盖 + 0.1 × 标题命中；
- 候选深度 30，最终 Top-K=5。

scoped 结果：

| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|---:|
| 纯向量 | 98.9% | 91.1% | 0.9509 | 95.7% |
| BM25 | 98.9% | 98.9% | 0.9833 | 98.9% |
| BM25 + 同义词 | 100.0% | 100.0% | 0.9889 | 100.0% |
| 混合 RRF | 98.9% | 97.8% | 0.9889 | 98.3% |
| 混合 + 同义词 | 100.0% | 98.9% | 1.0000 | 99.4% |
| 混合 + 同义词 + rerank | 100.0% | 98.9% | 1.0000 | 99.4% |

global 结果：

| 方法 | Recall@5(all) | MRR |
|---|---:|---:|
| 混合 RRF | 41.1% | 0.4367 |
| 混合 + 同义词 | 37.8% | 0.4206 |
| 混合 + 同义词 + rerank | 37.8% | 0.4220 |

Q013 修复验证：

| 方法 | gold 是否在前 5 | gold 排名 |
|---|---:|---:|
| 纯向量 | 否 | - |
| BM25 | 否 | - |
| BM25 + 同义词 | 是 | 2 |
| 混合 RRF | 否 | - |
| 混合 + 同义词 | 是 | 1 |
| 混合 + 同义词 + rerank | 是 | 1 |

关键结论：

- 同义词扩展直接修复了 Q013 的“交货周期 → 交付”缺口；
- scoped 下 BM25 + 同义词达到 100% Recall@5(all)，混合 + 同义词 MRR 达到 1.0；
- rerank 改变了 14/90 条 top5 排序，但这个集合上没有带来指标提升，不虚构增益；
- global 下同义词扩展反而下降，说明扩展应只在已知合同范围内启用；
- Q057 仍失败：条款写“永久保密”而没有“期限”字样，词法 rerank 无法理解，需要语义模型。

完整对比和 Q013 验证见 `data/retrieval_rerank.md`。

## Cross-Encoder rerank（截至 2026-11-28）

```bash
python scripts/evaluate_cross_encoder.py
```

配置：

- 模型：`BAAI/bge-reranker-base`，本地 CPU 推理，无需 API Key（可用 `CE_RERANK_MODEL` 覆盖）；
- 依赖：`sentence-transformers`（含 torch CPU 版），是检索链路之外唯一新增的模型依赖；其余模块不依赖模型；
- 输入：问题与「条款标题 + 条款正文」配对打分，最大长度 512；
- 候选：混合+同义词检索的前 20 条，最终取 Top-5；
- 纯 CE：直接按 CE 分数排序；CE RRF：基础检索排名与 CE 排名再做 RRF（k=60）；
- 路由：scoped 对比题走 CE RRF，scoped 事实 / 多跳走混合+同义词，global 走不扩展的混合检索。

scoped 结果：

| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 | 未全召回 |
|---|---:|---:|---:|---:|---:|
| BM25 + 同义词 | 100.0% | 100.0% | 0.9889 | 100.0% | 0 |
| 混合 RRF | 98.9% | 97.8% | 0.9889 | 98.3% | 2 |
| 混合 + 同义词 | 100.0% | 98.9% | 1.0000 | 99.4% | 1 |
| 混合 + 同义词 + 纯 CE | 100.0% | 91.1% | 0.9870 | 97.0% | 8 |
| 混合 + 同义词 + CE RRF | 100.0% | 98.9% | 1.0000 | 99.6% | 1 |
| 按题型 / 范围路由 | 100.0% | 100.0% | 1.0000 | 100.0% | 0 |

global 结果：

| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|---:|
| 混合 RRF | 60.0% | 41.1% | 0.4367 | 49.8% |
| 混合 + 同义词 + 纯 CE | 54.4% | 21.1% | 0.2550 | 36.3% |
| 混合 + 同义词 + CE RRF | 62.2% | 30.0% | 0.3850 | 45.0% |
| 按题型 / 范围路由 | 60.0% | 41.1% | 0.4367 | 49.8% |

Q057 修复验证：

| 方法 | gold 命中 | 是否全覆盖 | gold 排名 |
|---|---:|---:|---:|
| 混合 RRF | 1/2 | 否 | 1 |
| 混合 + 同义词 | 1/2 | 否 | 1 |
| 混合 + 同义词 + 纯 CE | 2/2 | 是 | 1 |
| 混合 + 同义词 + CE RRF | 2/2 | 是 | 1 |
| 按题型 / 范围路由 | 2/2 | 是 | 1 |

关键结论：

- Cross-Encoder 直接修复了 Q057：service_008 的“永久保密义务”没有“期限”字样，CE 能理解它语义上回答的正是保密期限；
- 纯 CE 不能全量替换：它把多 gold 的对比 / 多跳题重排坏，scoped Recall@5(all) 从 98.9% 降到 91.1%；
- CE+RRF 保住了基础排名，但多跳题 Q068 仍漏 1 条 gold；
- 按题型路由后 scoped 达到 100% / 100%，0 错误：对比题用 CE 补语义，多跳题保留混合+同义词的召回；
- global 下 CE 全面变差（CE RRF 的 all 只有 30.0%），因为候选里本来就没有 gold，重排救不回召回缺口；
- 代价：CPU 上 180 次 CE 打分（每次 20 候选）约 180 秒，首次加载模型约 4 分钟，生产要批处理、缓存并考虑 GPU；
- 局限：路由依赖问题里显式的 `contract_ids` 和题型标签，真实场景需要先做合同识别和意图分类。

完整结果和 Q057 验证见 `data/retrieval_cross_encoder.md`。

## 回答、引用与拒答（截至 2026-11-29）

```bash
python scripts/evaluate_answers.py
```

流程：

- 检索：scoped 选择性路由；对比题每份合同各检索一次再融合（组内 RRF → 合并后 CE 重排），其余混合+同义词；
- 选证据：对比题按「标题覆盖 0.6 + CE 0.4」每份合同选一条，其余按 Cross-Encoder 分数选条款、IDF 加权覆盖率选句；
- 多跳：规则方面词分别召回后 RRF，再按方面标题限定候选条款；每个方面引用整条证据条款（最多 3 句），避免只抽一句漏掉赔偿上限、第三方主张责任等第二个要点；
- 对比：每份合同引用整条证据条款（最多 3 句），租金金额 / 付款日期、验收期限 / 不合格处理这类同条款多要点都能一起答出；
- 事实型：问整节约定（如「违约责任是什么」「什么情况下可以解除」）时同样引用整条条款；问具体取值（多久 / 多少 / 是否）时仍只抽对应句子；
- 生成：抽取式回答，逐字引用条款，不生成条款外事实；
- 拒答：三道门控——CE 分数阈值 0.25；答案槽位校验（金额 / 比例 / 期限 / 频次 / 姓名 / 地点等取值类型，加上返工 / 交接 / 标准 / 行使 / 购买等事项属性词）；「合同是否约定了 X」的存在性提问要求条款正文真的谈到 X（按 X 的字符二元组覆盖率 ≥ 50% 判定），只沾到相邻话题时拒答。

主结果（90 条可回答 + 30 条无答案；2026-11-29 多跳前提剪枝后，剪枝前的原报告保留在 `data/answer_eval_20261128.json`）：

| 指标 | 数值 |
|---|---:|
| 回答率 | 100.0%（90/90） |
| 误拒 | 0 |
| 引用准确率 | 100.0% |
| 引用召回率 | 100.0% |
| 关键事实覆盖率（规则代理） | 100.0% |
| 多要点题要点覆盖率（对比 + 多跳，60 题） | 100.0% |
| 引用可溯源率 | 100.0% |
| 无答案正确拒答率 | 100.0%（30/30） |
| 无答案误答 | 0 |

按问题类型：

| 类型 | 题数 | 回答率 | 引用准确率 | 引用召回率 | 关键事实覆盖率 | 要点覆盖率 |
|---|---:|---:|---:|---:|---:|---:|
| 事实型 | 30 | 100.0% | 100.0% | 100.0% | 100.0% | - |
| 对比型 | 30 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| 多跳型 | 30 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

要点覆盖率是新增的多要点指标：把参考答案按句子 / 分号拆成要点，要点的字符二元组覆盖 ≥ 80% 视为覆盖。它只统计对比 / 多跳题；事实型的参考答案是压缩转述，逐点比较会低估（当前 81.7%，差额都是「甲方可提前 7 日单方解除」这类转述），所以只留在 `answer_eval.json` 的 per_question 里做诊断。

阈值敏感性：CE 阈值在 0.20–0.45 之间时，可回答题误拒为 0、无答案拒答稳定在 30/30；P1 校准后工作点取 0.25，依据见下文「拒答阈值校准」。

示例：

- Q013「交货周期是多少天？」→ 引用 `procurement_003_c04`，回答「乙方应于合同生效后 60 日内将全部货物交付至甲方指定地点。」
- Q057「对比 service_007 和 service_008 在保密期限上的差异」→ 同时引用 `service_007_c08` 和 `service_008_c08`，两侧分别给出「3 年」和「永久保密」。
- Q091「合同是否约定了设备保险的免赔额？」→ 拒答；条款缺少问题要求的金额类取值（槽位门控），不是靠 CE 阈值拦下的。

错误分析：

- Q104「返工期限」、Q110「解除权行使期限」此前被误答：条款只有「验收期限」和「提前 15 日通知」，取值类型对得上、但不是所问事项；加入事项属性词校验后已正确拒答；
- Q034 已修：lease_004 的「维修责任」不再被邻接的「违约责任」抢走，原题对比型引用回到 100.0%；
- ~~90 条回答中 5 条多跳题多了 1 条引用~~ 已修（2026-11-29）：Q061/Q063/Q065/Q067/Q069 的「如果乙方逾期支付租金」只是前提，不是被问对象；按「商业条款方面只作为前提出现时不选」的通用规则剪枝后，多跳引用准确率 94.4% → 100.0%，引用召回与事实覆盖保持 100.0%，307 题 PDF 门禁不变；
- 多要点漏答已修：Q031（漏两侧租金金额）、Q043（只答不合格处理，漏 10 / 7 个工作日）、Q061 / Q067（漏累计赔偿上限）、Q073 / Q079（漏「第三方主张时负责处理并赔偿」）现在都引用整条证据条款；事实型的 Q016 / Q017 / Q018 也按整节约定补全。修复后对比 / 多跳共 60 题的要点覆盖率均为 100.0%；
- 结论：抽取式回答保证引用可溯源，规则槽位 + 事项属性词能拦住当前无答案集；更开放的问法仍需要 LLM verifier 或可训练的 answerability 分类器。

完整结果、示例和错误清单见 `data/answer_eval.md`。

## LLM-as-judge 与忠实度评测（截至 2026-11-28）

```bash
python scripts/evaluate_judge.py
```

评分维度（各 0–2 分，总分 0–8）：

- 正确性：是否回答问题并覆盖参考答案的关键事实；
- 忠实度：回答中的每个断言是否能在引用条款原文中找到；
- 引用支撑：引用条款是否真的支撑回答；
- 拒答：可回答题应回答，无答案题应拒答。

规则 judge 结果（120 条）：

| 指标 | 数值 |
|---|---:|
| 平均总分（0–8） | 7.89 |
| 通过率（总分 ≥ 6） | 100.0% |
| 严格通过率（四项全 2） | 89.2% |
| 正确性均分 | 1.93 |
| 忠实度均分 | 2.00 |
| 引用支撑均分 | 1.96 |
| 拒答均分 | 2.00 |

按类型：

| 类型 | 平均总分 | 通过率 | 正确性 | 引用支撑 |
|---|---:|---:|---:|---:|
| 事实型 | 7.97 | 100.0% | 1.97 | 2.00 |
| 对比型 | 7.77 | 100.0% | 1.77 | 2.00 |
| 多跳型 | 7.83 | 100.0% | 2.00 | 1.83 |
| 无答案型 | 8.00 | 100.0% | 2.00 | 2.00 |

忠实度：

| 指标 | 数值 |
|---|---:|
| 回答句总数 | 169 |
| 句子支持率 | 100.0% |
| 全部句子有依据的题数 | 90/90 |

抽取式生成没有引入条款外事实，但“逐字可溯源”不等于“语义上完整回答了问题”，所以仍需要 LLM judge 和人工抽检。

LLM judge 结果（2026-11-26，**多要点修复前**的回答；2026-11-29 重跑见下）：

| 维度 | LLM 均分 | 规则 judge 均分 | 完全一致率 | 相差 ≤1 比例 |
|---|---:|---:|---:|---:|
| 正确性 | 1.72 | 1.93 | 78.3% | 100.0% |
| 忠实度 | 2.00 | 2.00 | 100.0% | 100.0% |
| 引用支撑 | 1.92 | 1.96 | 87.5% | 100.0% |
| 拒答 | 1.99 | 2.00 | 99.2% | 100.0% |
| 平均总分（0–8） | 7.63 | 7.89 | - | - |

- LLM judge 通过率 98.3%，严格通过率 72.5%；
- 稳定性：10 条样本重复 3 次，四维完全一致率 100.0%；
- 差异主要在正确性和引用支撑：LLM 更严格，会扣掉回答不完整或引用未完全覆盖的样本；
- 所有维度的 LLM / 规则差异都不超过 1 分。

**LLM judge 重跑（2026-11-29，多要点修复后的回答）**：`JUDGE_API_KEY` + `JUDGE_BASE_URL=https://api.deepseek.com/v1` + `JUDGE_MODEL=deepseek-chat`，`JUDGE_SAMPLE_PER_TYPE=30` 跑全量 120 条，写入 `data/judge_eval_v2.json` / `judge_eval_v2.md`（旧 `judge_eval.json` 保留）：

- 120 条全部通过：平均总分 **8.00**、通过率 100%、严格通过（四项全 2）100%；四维均分全部 2.00；
- 与规则 judge 的一致率：正确性 / 忠实度 / 拒答 100%，引用支撑 **95.8%**（唯一分歧是规则对"多引用一条未问条款"扣分），平均差 0.04；
- 逐句忠实度：90 道可答题 **100%** 句子可在引用条款中找到原文；
- 稳定性：10 条样本 × 3 次重复，**10/10 完全一致**；
- 说明：LLM judge 与 AI 初评都属于模型判断，二者一致不等于"客观正确"；独立参照仍是规则 judge 与 20 条作者逐条复核。

配置方式（复跑）：

- 推荐把 Key 写入 `contractguard/.env`（已提供模板，已被 `.gitignore` 忽略），脚本会自动加载：

```text
JUDGE_API_KEY=你的 Key
JUDGE_BASE_URL=https://api.deepseek.com/v1
JUDGE_MODEL=deepseek-chat
```

- 也可以直接用环境变量（PowerShell）：

```powershell
$env:JUDGE_API_KEY="你的 Key"
$env:JUDGE_BASE_URL="https://api.deepseek.com/v1"   # 可选
$env:JUDGE_MODEL="deepseek-chat"                     # 可选
python scripts\evaluate_judge.py
```

- 也支持本地 Ollama：`JUDGE_BASE_URL=http://localhost:11434/v1`、`JUDGE_API_KEY=ollama`、`JUDGE_MODEL=<本地模型名>`。

### 人工抽检（50 条，截至 2026-11-28）

50 条 = 原有 20 条（四种类型各 5 条，作者逐条确认）+ 扩样 30 条（事实型 8 / 对比型 8 / 多跳型 7 / 无答案型 7，作者授权按 AI 初评合并，未逐条复核）。按同一套 0/1/2 标准评分，记录在 `data/judge_spotcheck_labels.json`；`python scripts/judge_spotcheck.py` 重算一致率并生成 `data/judge_spotcheck.md`。

| 指标 | 人工 vs LLM | 人工 vs 规则 |
|---|---:|---:|
| 总分完全一致 | 86.0% | 82.0% |
| 总分相差 ≤1 | 100.0% | 96.0% |
| 通过 / 未通过判定一致 | 98.0% | 100.0% |
| 平均总分差（绝对） | 0.14 | 0.22 |

- 四维共 200 个评分点，人工与 LLM 完全一致 193 个（96.5%）；有维度分歧的题目 7 / 50；
- **扩样 30 条与 LLM 同源，50 条口径会高估一致率**，对外引用以「独立人工子集」的 20 条为准：总分完全一致 85.0%、通过判定一致 95.0%、平均总分差 0.15（人工 vs LLM），人工 vs 规则为 80.0% / 100.0% / 0.30；
- 规则 judge 比人工宽松 ≥2 分的有 2 条（Q073、Q079，均为修复前）：规则只看 gold 覆盖和事实命中，识别不了「答漏第三方主张责任」，只能当离线基线；
- Q043 正确性为 0（修复前），仍因其余三项满分达到 6 分，暴露 ≥6 通过线偏松；看通过率时要同时看正确性 0 分的占比。

> 20 条为作者逐条确认；30 条扩样按作者 2026-11-28 的授权直接采用 AI 初评（初评未参考 LLM judge 分数），未逐条人工复核。修改 labels JSON 后重跑脚本即可重算一致率。
>
> 本节是 2026-11-28 对当时回答的评分快照。2026-11-29 的多要点修复补全了 Q031 / Q043 / Q061 / Q067 / Q073 / Q079 等此前漏要点的回答（Q085 的 SLA 指标在抽检之后已由早前修复补全），人工标签没有重新评分，历史一致率保持不变；修复后的完整性由 `answer_eval` 的要点覆盖率单独验证（对比 / 多跳 100.0%），不用新回答回填旧人工分。

扩样流程：`data/judge_spotcheck_review.md` 保留 30 条的参考答案、系统回答、引用原文与初评依据；确认结果写回 `data/judge_spotcheck_labels.json` 的 `sample_ids`（50 条）与 `labels`，其中 30 条标记 `source = ai_initial_author_delegated`。

结论：

- 规则 judge 是可复现的离线基线，忠实度是硬约束；
- 多跳题的引用支撑最弱（1.83/2），与引用召回 100% 的差距主要在“答漏关键责任”，不在引用错；
- Q104 / Q110 已由事项属性词门控正确拒答，规则 judge 给出正确性 2、拒答 2；
- LLM judge 已实际运行全量 120 条：忠实度、拒答与规则 judge 高度一致，正确性完全一致率 78.3%，四维相差都不超过 1 分；
- 人工抽检扩到 50 条：总分与 LLM 完全一致 86.0%、四维一致 96.5%、通过判定一致 98.0%；独立人工的 20 条子集为 85.0% / 95.0%，后者才是对外口径。

完整结果见 `data/judge_eval.md` 与 `data/judge_spotcheck.md`。

### 抽检 v2：30 条 AI 重评（2026-11-29，修复后回答）

旧快照保留不动（`data/judge_spotcheck_labels.json` / `judge_spotcheck.json` / `judge_spotcheck.md`，2026-11-28）；本节是对**多要点修复后**回答的独立 AI 重评，写入 `data/judge_spotcheck_labels_v2.json`（`source = ai_reviewed_20261129`，非作者逐条复核），一致率见 `data/judge_spotcheck_v2.md`。

- 样本：与原 30 条扩样完全相同的 30 条（事实 8 / 对比 8 / 多跳 7 / 无答案 7）；
- 评分口径不变：正确性 / 忠实度 / 引用支撑 / 拒答各 0–2，总分 ≥ 6 通过；重评未参考旧分数；
- 结果：30 条全部 8/8 通过；旧初评里 7 条漏要点（Q016、Q035、Q062、Q065、Q070、Q074、Q078）在新回答上已补齐；
- 与**LLM judge**（2026-11-29 `deepseek-chat` 重跑，`judge_eval_v2.json`）对比：四维 **100% 完全一致**、总分完全一致 100%、通过判定 100%、平均总分差 0.00；注意两者都是 AI 判断，同源一致率高不代表客观正确；
- 与**规则 judge**（独立参照）对比：总分完全一致 96.7%（29/30）、相差 ≤1 100%、通过判定一致 100%、平均总分差 0.03；唯一分歧是 Q065 的引用支撑（AI 2 / 规则 1，规则对"多引用一条未问条款"更严）；
- 复现：`python scripts/judge_spotcheck.py --labels judge_spotcheck_labels_v2.json --judge judge_eval_v2.json --json judge_spotcheck_v2.json --md judge_spotcheck_v2.md --reviewer "AI 初评"`（默认参数仍写旧文件，历史快照不会被覆盖）。

> 口径提醒：v2 是 **AI 初评**，不能当成作者复核；对外引用仍以 20 条作者逐条确认的子集为准。旧的 50 条一致率表保持不变。

## 改写题集与合同路由

### 改写题集（截至 2026-11-28）

```bash
python scripts/build_paraphrase_set.py
python scripts/evaluate_paraphrase.py
```

- 30 条改写问题：事实型 / 对比型 / 多跳型各 10 条；
- 保留原 gold 条款，去掉条款标题词，改成业务口语问法；
- scoped 检索，同一套 360 条条款索引。

| 方法 | 原题 Recall@5(all) | 改写 Recall@5(all) | Δ | 原题 MRR | 改写 MRR |
|---|---:|---:|---:|---:|---:|
| BM25 | 96.7% | 26.7% | -70.0 pp | 0.9500 | 0.4639 |
| BM25 + 同义词 | 100.0% | 26.7% | -73.3 pp | 0.9667 | 0.4722 |
| 混合 RRF | 93.3% | 40.0% | -53.3 pp | 0.9667 | 0.4889 |
| 混合 + 同义词 | 96.7% | 40.0% | -56.7 pp | 1.0000 | 0.5167 |
| 选择性路由（CE） | 100.0% | 40.0% | -60.0 pp | 1.0000 | 0.5167 |

按类型（选择性路由）：

| 类型 | 原题 Recall@5(all) | 改写 Recall@5(all) |
|---|---:|---:|
| 事实型 | 100.0% | 70.0% |
| 对比型 | 100.0% | 50.0% |
| 多跳型 | 100.0% | 0.0% |

结论：原题的高分有相当一部分来自“问题复用了条款标题词”。改写后选择性路由的 Recall@5(all) 从 100% 降到 40%，多跳题完全失效；下面的 BGE 与 query decomposition 实验分别验证了这两条改进路线。

### 合同路由（截至 2026-11-28）

```bash
python scripts/evaluate_routing.py
```

| 指标 | 数值 |
|---|---:|
| 题型路由准确率（90 条可回答） | 100.0% |
| 对比题显式合同编号解析 | 30/30（100.0%） |
| 隐式问题含合同编号 | 0/60 |
| 隐式问题平均候选合同数 | 10.0 份 |
| 全局 Top-1 合同准确率 | 6.7% |
| 全局 Top-10 覆盖 gold 合同 | 78.3% |
| 用推断合同做范围 Recall@5(all) | 6.7% |
| 用正确合同上下文 Recall@5(all) | 100.0% |

结论：

- 对比题在文本里写了两个合同编号，规则可以直接解析；
- 事实型 / 多跳型问题不含编号，且同类合同共享同一套条款标题，平均有 10 份候选合同，单靠问题无法唯一确定合同；
- 用全局检索的 Top-1 合同做范围，合同准确率只有 6.7%，召回从 100% 掉到 6.7%；
- 因此 scoped 评测代表“用户已经选中合同/工作区”的产品假设，不是评测作弊；真实产品必须让用户选合同，或在缺少上下文时先澄清。

详细结果见 `data/paraphrase_eval.md` 和 `data/routing_eval.md`。

## 真实 Embedding：hash vs BGE（截至 2026-11-28）

```bash
python scripts/build_bge_index.py
python scripts/evaluate_bge.py
```

- hash：1024 维字符 n-gram，零依赖；
- BGE：`BAAI/bge-small-zh-v1.5`，512 维，查询侧加中文检索指令；
- 360 条条款，scoped / global，Top-5。

原始问题（scoped）：

| 方法 | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|
| hash 混合 + 同义词 | 98.9% | 1.0000 | 99.4% |
| BGE 混合 + 同义词 | 97.8% | 0.9889 | 98.9% |
| BGE 混合 | 95.6% | 0.9861 | 98.0% |
| BGE 纯向量 | 84.4% | 0.9322 | 92.0% |

改写问题（scoped）：

| 方法 | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|
| hash 混合 + 同义词 | 40.0% | 0.5167 | 56.7% |
| BGE 混合 + 同义词 | 63.3% | 0.7178 | 78.3% |
| BGE 混合 | 60.0% | 0.6844 | 77.2% |
| BGE 纯向量 | 70.0% | 0.8233 | 85.6% |

成本：

| 项目 | hash | BGE |
|---|---:|---:|
| 索引大小 | 2.04 MB | 1.91 MB |
| 平均查询延迟 | 0.99 ms | 8.18 ms |

结论：

- BGE 在原始 scoped 上没有提升，反而从 98.9% 降到 97.8%，说明原题本身就是词法匹配题；
- 改写集上 BGE 混合 + 同义词从 40.0% 提升到 63.3%（+23.3 pp），BGE 纯向量达到 70.0%；
- BGE 的多跳改写从 0% 提升到 50%，说明它补的是语义泛化，不是标题词匹配；
- BGE 不是无条件更好：延迟约为 hash 的 8 倍，原始题还会略降，适合作为“语义候选 + 融合”而不是单独替换。

## 多跳 Query Decomposition（截至 2026-11-28）

```bash
python scripts/evaluate_decomposition.py
```

- 用领域词表识别问题中的多个方面（自动续约 / 租赁期限 / 租金 / 违约责任 / 合同解除等）；
- 每个方面拼上对应条款标题作为子查询，各取 Top-3，再做 RRF（k=60）；
- 子查询同样做同义词扩展，最终 Top-5。

原始多跳题（30 条）：

| 方法 | Recall@5(all) | MRR |
|---|---:|---:|
| hash 混合 + 同义词 | 100.0% | 1.0000 |
| BGE 混合 + 同义词 | 100.0% | 1.0000 |
| 拆分 + hash 混合 | 100.0% | 1.0000 |
| 拆分 + BGE 混合 | 100.0% | 1.0000 |

改写多跳题（10 条）：

| 方法 | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|
| hash 混合 + 同义词 | 0.0% | 0.6833 | 50.0% |
| BGE 混合 + 同义词 | 50.0% | 0.9333 | 80.0% |
| 拆分 + hash 混合 | 100.0% | 0.7833 | 100.0% |
| 拆分 + BGE 混合 | 100.0% | 0.8833 | 100.0% |

改写全部 30 条：

| 方法 | Recall@5(all) | MRR |
|---|---:|---:|
| hash 混合 + 同义词 | 40.0% | 0.5167 |
| BGE 混合 + 同义词 | 63.3% | 0.7178 |
| 拆分 + BGE 纯向量 | 73.3% | 0.8567 |
| 拆分 + BGE 混合 | 80.0% | 0.7056 |

结论：

- 原始多跳已经是 100%，拆分没有破坏原有召回；
- 改写多跳从 0%（hash）/ 50%（BGE）提升到 100%，说明缺的不是更强模型，而是“把复合问题拆成单方面子问题”；
- 拆分 + BGE 混合在改写全部 30 条上达到 80.0%，是当前最好的整体配置；
- 代价是 MRR 略降（0.7056 vs BGE 混合 0.7178），因为多召回第二、三条 gold 会拉低首个相关排名；多跳场景应优先看 all recall 和 coverage；
- 拆分规则依赖领域词表，换领域需要替换词表；没有用 LLM 拆分，成本和延迟更低。

详细结果见 `data/bge_eval.md` 和 `data/decomposition_eval.md`。

### 端到端回答：接入后的真实变化（截至 2026-11-29）

```bash
python scripts/evaluate_answers_bge.py
python scripts/evaluate_answers_paraphrase.py
```

原题 90 条：hash 引用准确率 100.0%（多跳剪枝后；剪枝前 98.2%）、引用召回率 100.0%、关键事实覆盖率 100.0%、多要点题要点覆盖率 100.0%；BGE 分别为 99.3%、100.0%、100.0%、100.0%（BGE 未重跑）；两者都是 0 误拒、无答案拒答 30/30。

改写 30 条（对比题按合同分别检索，CE 阈值 0.25）：

| 指标 | hash | BGE + 分解 | Δ |
|---|---:|---:|---:|
| 回答率 | 93.3% | 96.7% | +3.3 pp |
| 误拒数 | 2 | 1 | -1 |
| 引用准确率 | 91.7% | 95.4% | +3.7 pp |
| 引用召回率（已回答） | 92.9% | 96.5% | +3.7 pp |
| 关键事实覆盖率 | 93.7% | 97.5% | +3.8 pp |
| 多要点题要点覆盖率 | 95.0% | 95.0% | 0.0 pp |
| 引用可溯源率 | 100.0% | 100.0% | 0.0 pp |

按类型的关键变化（引用 / 事实指标只统计已回答的题）：

| 类型 | 指标 | hash | BGE + 分解 |
|---|---|---:|---:|
| 事实型 | 引用召回率 | 87.5% | 100.0% |
| 事实型 | 关键事实覆盖率 | 85.7% | 100.0% |
| 对比型 | 引用召回率 | 100.0% | 95.0% |
| 对比型 | 关键事实覆盖率 | 100.0% | 97.5% |
| 多跳型 | 引用召回率 | 100.0% | 100.0% |
| 多跳型 | 关键事实覆盖率 | 100.0% | 100.0% |

结论：

- hash 多跳不再是词法瓶颈：方面词分别召回 + 按标题限定候选条款 + 整条条款引用后，改写多跳引用召回率 38.1%→100.0%，关键事实覆盖率 23.8%→100.0%；
- BGE 多跳同步受益：引用召回率 39.6%→100.0%，关键事实覆盖率 6.2%→100.0%；
- 对比题 Q034 的邻接条款干扰已修：标题权重从 0.7/0.3 调到 0.6/0.4，原题对比型引用回到 100.0%；改写对比题 P017/P020 的「两侧选到不同事项」已按同标题对齐修复（hash 对比型 90.0% → 100.0%，BGE 90.0% → 95.0%，剩 P017 是 BGE 检索没召回对应条款）；
- 拒答阈值 0.45→0.25 后，改写误拒 hash 5→2、BGE 5→1；无答案拒答从早期的 25/30 提升到 29/30；原题无答案 30/30；
- 剩余瓶颈：改写事实型仍有 2 条 hash、1 条 BGE 误拒；BGE 改写对比题 P017 的「服务范围」条款没有进候选（检索召回问题，非选句问题），hash 链路已 100.0%；多跳题多引用租金条款的问题已于 2026-11-29 修复（94.4% → 100.0%）。剪枝 / 对齐前的改写评测保留在 `data/answer_eval_paraphrase_20261128.json`。

### 拒答阈值校准（截至 2026-11-28）

```bash
python scripts/evaluate_refusal_calibration.py
```

同时跑四个集合：原题 90 可答 + 30 无答案，改写 30 可答 + 30 无答案；在 hash 和 BGE 两条链路上扫 0.0–0.8。

关键结果：

- 0.2 与 0.25 的综合 balanced accuracy 相同（hash 0.9833 / BGE 0.9875），取 0.25 更保守；
- 阈值 0.45→0.25：改写误拒 hash 5→2、BGE 5→1；原题误拒保持 0，无答案拒答保持 29/30；
- 原因：无答案题主要由槽位门控拦截，不依赖 CE 阈值，所以降阈值不会明显放水；
- 阈值降到 0.0 时改写误拒为 0，但无答案拒答跌到 14–16/30（误答 14–16 条），说明 CE 门控仍然必要；
- 槽位规则补充「百分之」与「返工 / 交接 / 标准 / 行使 / 购买」等事项属性词；剩余 1 条误答是「多久内提出解除合同」与「提前 15 日通知」的语义混淆。

完整表格见 `data/refusal_calibration.md`。

详细结果见 `data/answer_eval_paraphrase.md`。

## 本地服务与 3 分钟 Demo

安装并启动：

```bash
pip install -r requirements-app.txt
pip install -r requirements-bge.txt   # 需要 BGE + CE 时
python app/main.py                    # 默认 auto
```

- auto：加载 `data/index_bge.json`、`BAAI/bge-small-zh-v1.5` 与 `BAAI/bge-reranker-base`；CPU 首次启动约 60 秒，之后单题约 0.1–0.7 秒；
- 模型或索引不可用时自动降级为 hash + BM25，页面右上角标注“降级模式”并说明原因；
- `python app/main.py --hash` 跳过模型，启动即用；只用于演示交互，效果指标以 BGE 链路为准；
- 默认地址 `http://127.0.0.1:8000`。

接口：

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/api/health` | 运行模式、数据规模、降级原因 |
| GET | `/api/contracts` | 30 份示例合同列表 |
| GET | `/api/examples?contract_id=` | 当前合同的示例问题 |
| POST | `/api/ask` | `{question, contract_ids}` → 回答、引用、拒答原因 |
| POST | `/api/pdf/upload` | multipart PDF → 会话 ID、页数、条款数、解析方式 |
| POST | `/api/pdf/ask` | `{session_id, question}` → 带页码的引用 |
| DELETE | `/api/pdf/{session_id}` | 释放上传会话 |

PDF 上传按会话在内存中建索引，不写盘；默认 BGE 模式下条款数 ≤120 用 BGE + CE，超过则退回 hash 并在响应里说明。扫描件没有文本层时，装了可选 OCR 依赖就自动识别，没装则直接报错。

3 分钟演示顺序（页面已内置示例按钮）：

1. `lease_001` +「租赁期限从什么时候到什么时候？」→ 事实型，引用 `lease_001_c02`，回答含 `2026-01-01`；
2. `lease_001` +「合同是否约定了设备保险的免赔额？」→ 无答案，显示拒答原因“条款缺少问题要求的取值类型：amount”；
3. 选择 `service_007` 与 `service_008`，问「对比两份合同在保密期限上的差异」→ 对比型，两张引用卡片均为 `c08`，`service_008` 写“永久保密”；
4. `lease_001` +「如果租期到期，自动续约怎么约定？租金如何调整？」→ 多跳型，引用 `c09` / `c02` / `c03`，分别覆盖续约、租期和租金；
5. 观察引用卡片的高亮句、风险标签（付款 / 保密 / 解除等）和响应延迟；
6. 左侧上传 `data/pdf_contracts/fujian_lab.pdf`，问「合同金额是多少？」→ 引用 `pdf_fujian_lab_c02`，卡片显示「第 9 页」；再问「验收主体是谁？」→ 「第 9–10 页」。

> 演示使用 scoped 假设：先在左侧选择合同；问题里写了两个合同编号时，会自动按对比题处理。

## PDF 上传与页码引用

左侧「上传 PDF」可以直接解析真实合同：按页抽取文本，识别「第 N 条」、「一、合同文件」这类中文序号分节或短编号作为条款标题；没有条号时退化为按页切分。引用从 `clause_id` 扩展为「第 X 页」/「第 X–Y 页」，回答仍逐字来自条款原文。

- 解析：`src/pdf_parsing.py`，用 PyMuPDF 按阅读顺序取文本块，保留每行页码，过滤「第 X 页」页脚和页面边缘的裸页码；左右分栏正文按栏重排（每栏内部左对齐、有栏间距、无跨栏块时先左栏整栏再右栏整栏，三列表格不误判）；
- 会话：`src/pdf_session.py`，按上传会话在内存建 BM25 + 向量索引，LRU 保留 16 个会话，不写盘；
- 模式：BGE 可用且条款 ≤120 时用 BGE + Cross-Encoder，否则退回 hash + BM25，并在上传响应里标注；
- 扫描件：有文本层时完全走原链路；没有文本层时才按需 OCR（`src/ocr.py`，可选依赖 `requirements-ocr.txt`）。装了就逐页渲染成 144 DPI 位图交给 RapidOCR，识别框按纵坐标归行后再走同一套条号切分；没装依赖仍直接报「可能是扫描件」，不返回空答案。

真实合同样本放在 `data/pdf_contracts/`，均为公开政府采购合同，仅用于工程验证：

| 文件 | 页数 | 条款数 | 来源 |
|---|---:|---:|---|
| `fujian_lab.pdf` | 20 | 59 | [福建政府采购网 · 病理研究公共科研平台](https://zfcg.czt.fujian.gov.cn/gpx-bid-file/350201/gpms-procurement/2025/5/21/8a1d19d1962a0dd50196f1bb0e473452.pdf?accessCode=b3a549ea58ecf0a90bfc510c11ee32b1) |
| `neimenggu_toilet.pdf` | 12 | 65 | [内蒙古政府采购网 · 便携式公共卫生间](https://www.ccgp-neimenggu.gov.cn/ecms-econtract/contract/signing/2025/7/25/ab91987244ad415d9a0ac7e0e0251fdd17e92f09af9d45049edb029efd452589.pdf) |
| `huhehaote_greening.pdf` | 12 | 36 | [内蒙古政府采购网 · 新华大街街景节点改造提升（服务类）](https://www.ccgp-neimenggu.gov.cn/ecms-econtract/contract/draft/2025/8/13/850e0137-4fcd-497e-a6a6-77ecf1c851db_%E6%94%BF%E5%BA%9C%E9%87%87%E8%B4%AD%E5%90%88%E5%90%8C04.pdf) |
| `shanghai_lease.pdf` | 7 | 21 | [上海政府采购网 · 机关办公用房租赁（租赁类）](https://jpg.zfcg.sh.gov.cn/sh-gov-open-doc/1035IC/668ca213-e7d9-45fc-bfdb-7ee0cd30630d.pdf) |
| `sichuan_scgov_lease.pdf` | 5 | 17 | [四川政府采购网 · 武警过渡营房租赁（租赁类）](https://gpx.ccgp-sichuan.gov.cn/gpx-bid-file/510001/gpms-procurement/2025/1/2/8a69cb15941015080194248f3fe01e4a.pdf?accessCode=c6493f8d89e0ecacf70d16821c05e706) |
| `sichuan_chengdu_lease.pdf` | 4 | 11 | [四川政府采购网 · 成都市民营经济发展促进中心房屋租赁（租赁类）](https://gpx.ccgp-sichuan.gov.cn/gpx-bid-file/510101/gpms-procurement/2025/11/21/8a69c8069a282a72019aa5c8fd1b28b1.pdf?accessCode=6f9297e047df6fa94d307597744fdc1a) |
| `shaanxi_lease_scan.pdf` | 6 | 14（OCR） | [陕西政府采购网 · 咸阳市财政局办公用房租赁（扫描件）](https://www.ccgp-shaanxi.gov.cn/gpx-bid-file/ZF_JGBM_000003/610401/2025/5/14/8a69c09495646a6c0195da857fc70a75/gpx-contract/8a69c0a696d3ba6101973de5cae954f2.pdf?accessCode=5f0b0e336e061b0c5e2a75eec06f1942) |
| `fujian_frame_goods.pdf` | 11 | 65 | [福建政府采购网 · 框架协议直接选定（货物：复印纸）](https://zfcg.czt.fujian.gov.cn/uploader-gpms/upload/commoninfo/2025/11/7/1762476603869_1649.pdf?accessCode=acfbc2e458bed026341e1fa3ef07393d2f13b46b0476f2c0d5cf964500978e98e0e5bb67bc2eabf444b26cf787797936d0a4771ef6f0dd4334a30d9d994d241dad4fee8f55216535691c5df8314b49ee9bd18e278725a5bd63b25624de172d81) |
| `fuzhou_renda_property.pdf` | 7 | 21 | [福建政府采购网 · 人大机关物业管理服务（服务类）](https://zfcg.czt.fujian.gov.cn/gpx-bid-file/350101/gpms-procurement/2025/9/18/8a1d03ce991f286901995bfab5fe0551.pdf?accessCode=70adb3e9a7a42db4eb23d26ded4f5072) |
| `xiamen_heshan_property.pdf` | 7 | 21 | [福建政府采购网 · 禾山街道办公楼物业管理服务（服务类）](https://zfcg.czt.fujian.gov.cn/gpx-bid-file/350206/gpms-procurement/2025/10/31/8a1d03ce991f2869019a395f3508629e.pdf?accessCode=b594382a6f4c3098b50879a01bbc2c3b) |
| `xiamen_ship_platform.pdf` | 22 | 43 | [福建政府采购网 · 元海洋数据与AI融合创新应用实验室建设（服务类）](https://zfcg.czt.fujian.gov.cn/gpx-bid-file/350201/gpms-procurement/2025/8/18/8a1d058b98356be50198bc8d15731ad5.pdf?accessCode=77fa190481b921e7b1e086b2a4c2d935) |
| `zhangzhou_drain_project.pdf` | 23 | 73 | [福建政府采购网 · 漳州三中（龙文校区）东侧地块排水渠迁改工程（工程类）](https://zfcg.czt.fujian.gov.cn/gpx-bid-file/350603/gpms-procurement/2025/9/6/8a1d07cb98c0689c01991c9cf3bd33b5.pdf?accessCode=11e2ff3bb9b0c85fd14b92ad465ce0a1) |
| `zhangzhou_vocational.pdf` | 16 | 73 | 漳州职业技术学院 · 工业互联网信息安全实训室采购（货物类，候选合同下载链接未入库） |
| `putian_housing_platform.pdf` | 7 | 18 | 莆田市住房和城乡建设局 · 一张图住建数据元支撑平台信息化监理（服务类，候选合同下载链接未入库） |
| `hlj_repair_engineering.pdf` | 5 | 27 | 黑龙江省牡丹江市军队离退休干部休养所零星维修（工程类，候选合同下载链接未入库） |
| `hui_an_market.pdf` | 4 | 15 | [福建政府采购网 · 网上超市采购合同（惠安县黄塘镇多功能一体机，货物类）](https://zfcg.czt.fujian.gov.cn/uploader-gpms/upload/commoninfo/2025/8/18/1755508502053_1036.pdf?accessCode=acfbc2e458bed026341e1fa3ef07393d2f13b46b0476f2c0d5cf964500978e98e0e5bb67bc2eabf444b26cf787797936d36d09268061b8cde9009aef16d580b7f3a50ea0adfaa678ee061fcac9281e7e9bd18e278725a5bd63b25624de172d81) |

另有 3 份已下载、尚未出题的候选合同：`harbin_med_equipment.pdf`、`harbin_senlinbei_goods.pdf`、`shuangcheng_goods.pdf`。候选合同不进评测集，367 题指标不受影响。前 15 份进主评测集，`shaanxi_lease_scan.pdf` 只进独立的 51 题 OCR 集。

城市层级按**采购人所在地**判定：直辖市 / 副省级市 / 省会城市的市级单位算大城市，一般地级市的市级单位算中等城市，县、县级市、市辖区、乡镇街道算小城市。19 份合同分布为：大城市 9 份（上海世博管理局、厦门医学院、厦门理工学院、福州市人大常委会办公厅、呼和浩特市园林建设服务中心、四川省人民政府办公厅机关服务中心、成都市民营经济发展促进中心、哈尔滨医科大学、哈尔滨市委市政府机关服务中心）、中等城市 4 份（牡丹江市军队离退休干部休养所、莆田市住房和城乡建设局、漳州职业技术学院、咸阳市财政局）、小城市 6 份（周宁县医院、伊金霍洛旗城乡环卫中心、厦门湖里区禾山街道办、漳州龙文区蓝田街道办、哈尔滨双城区希勤满族乡、惠安县黄塘镇政府）。主评测集 15 份是大城市 7 份、中等城市 3 份（牡丹江市军队离退休干部休养所、莆田市住房和城乡建设局、漳州职业技术学院）、小城市 5 份；中等城市候选已清零，咸阳市财政局只用于 OCR 专项，不并入主集指标。

367 题完整基准见下一节，基础事实题例如：

| 问题 | 合同 | 引用 | 页码 |
|---|---|---|---:|
| 合同金额是多少？ | `fujian_lab` | `pdf_fujian_lab_c02` | 9 |
| 合同履行的起始日期是什么时候？ | `fujian_lab` | `pdf_fujian_lab_c03` | 9 |
| 验收主体是谁？ | `fujian_lab` | `pdf_fujian_lab_c04` | 9–10 |
| 合同金额是多少？ | `neimenggu_toilet` | `pdf_neimenggu_toilet_c02` | 4 |
| 履约地点在哪里？ | `neimenggu_toilet` | `pdf_neimenggu_toilet_c03` | 5 |
| 服务地点及范围是什么？ | `huhehaote_greening` | `pdf_huhehaote_greening_c03` | 1–3 |
| 履约保证金金额是多少？ | `huhehaote_greening` | `pdf_huhehaote_greening_c09` | 6 |
| 合同价格（租金总额）是多少元？ | `shanghai_lease` | `pdf_shanghai_lease_c03` | 2 |
| 租赁期为自什么时候起至什么时候止？ | `shanghai_lease` | `pdf_shanghai_lease_c02` | 2 |
| 第12期支付金额是多少？ | `fuzhou_renda_property` | `pdf_fuzhou_renda_property_c09` | 5 |
| 合同约定的服务起止时间是什么？ | `fuzhou_renda_property` | `pdf_fuzhou_renda_property_c04` | 2 |
| 合同期限是从什么时候到什么时候？ | `xiamen_heshan_property` | `pdf_xiamen_heshan_property_c11` | 5 |
| 物业服务人员配置合计多少人？ | `xiamen_heshan_property` | `pdf_xiamen_heshan_property_c05_5_3` | 3 |
| 迟延交货赔偿费在专用条款中如何约定？ | `fujian_frame_goods` | `pdf_fujian_frame_goods_c36_15_2_2` | 9 |
| 履约保证金的金额、形式和担保期限分别是什么？ | `xiamen_ship_platform` | `pdf_xiamen_ship_platform_c03` | 8 |
| 施工工期是怎么约定的？ | `zhangzhou_drain_project` | `pdf_zhangzhou_drain_project_c01_p3` | 2–3 |
| 验收合格后多久支付货款？ | `hui_an_market` | `pdf_hui_an_market_c04` | 2 |
| 乙方出租给甲方的房屋位于哪里？ | `sichuan_scgov_lease` | `pdf_sichuan_scgov_lease_c07` | 4 |
| 合同一式几份，甲乙双方各执几份？ | `sichuan_scgov_lease` | `pdf_sichuan_scgov_lease_c11` | 5 |
| 4 间会议室分别能容纳多少人？ | `sichuan_chengdu_lease` | `pdf_sichuan_chengdu_lease_c02` | 2 |
| 诉讼费由败诉方还是胜诉方承担？ | `sichuan_chengdu_lease` | `pdf_sichuan_chengdu_lease_c10` | 4 |

真实 PDF 暴露的问题：

- 已修：「专用条款」表格现在按行拆分，每行独立成条并保留单页页码；fujian 的「质量保证期」是 `c36_8_2_1`（p18），争议法院是 `c36_19_2`（p19），neimenggu 分别为 `c36_8_2_1`（p11）和 `c36_19_2`（p12）；
- 已修：BGE 模式下，名称 / 编号 / 金额 / 期限等字段值问题会额外补 3 条 BM25 候选再交给 Cross-Encoder，避免 `c01` 这类短字段条款被 RRF 挤出 Top-5；
- 已修：合同把整张「其他专用条款」写成「无」时，交货时间等字段按「合同未单独约定」回答，不再误判为缺少取值；
- 已修：问「几份 / 多少份」时，把标题含「份数」的条款作为结构候选补入，修复 `F09` 的召回缺口；
- 已修：问生效 / 甲乙方身份 / 分几期付款时，回答器优先选带「生效」标题、签署信息块、期数或分期安排的条款；`N08` / `N11` / `N12` 不再引用相邻的终止、定义、逾期付款条款；
- 已修：事实覆盖评测先把「2025年07月25日」归一成 ISO 日期，F04 / N10 不再被误计为 0 覆盖；第三份合同又暴露出 PDF 日期带空格（「2025 年11 月10 日」），归一化正则已允许数字与年月日之间的空白；
- 已修：服务合同用「一、合同文件」这类中文序号分节，原先只认「第 N 条」和「1.」标题，整份合同被误切成 5 条；解析器新增 `cn_section_heading` 方式（要求从「一」开始、严格递增、至少 3 条），把标题行连同正文保留，第三份合同恢复为 15 条按节条款，原两份合同仍走 `第 N 条`，切分结果不变；
- 已修：页脚只有裸页码（「1」「2」）时，原先会混进条款正文并把 `pages` 扩到空白页；现在只删除与当前页一致、且位于页面上下的数字块，表格里的数量 / 比例不受影响；
- 已修：类型判定原先只看正文前 500 字，服务合同会因出现「采购」被标成采购类；现在标题里的「货物 / 买卖」与「租赁 / 服务」优先；
- 已修：超过 600 字的长条款按编号子项拆成子条款（ID 为「父 ID_子项号」，保留 `parent_clause_id` 和各自页码）；服务合同 1800 字的 `c05` 拆成 15 条，BGE 的 `S09` 误拒与 `S10` 漏抽由此修复，`S02` / `S16` / `S04` 的误拒或错引则通过槽位词表与份数/账户兜底规则修复；
- 已修：「合同是否约定了 X」这类存在性提问，原先只沾到相邻话题就作答；现在要求证据覆盖 X 的字符二元组 ≥ 50%，`S19`（苗木成活率）/ `S20`（服务人员体检）在 hash 下也正确拒答；
- 已修：PDF 文本层在词内插空格（「5 个工作 日」），期限槽位和字符二元组都会漏判，`S06` 因此引错条款；解析时把汉字之间的空格拼回，数字 / 英文两侧的空格保留；
- 已修：租赁合同的表单值包在【】里（「自【2024】年【10】月【1】日起」），日期和金额都认不出来；解析时去掉占位括号；
- 已修：金额 / 比例 / 期限识别补充「3 倍」「1 个月租金」「l-5％」「贰个月」等合同写法；「包含哪些费用」按清单问题处理，不再要求金额取值；
- 已修：政府采购表单的勾选是「☐ + 独立 ✓」，✓ 在文本层里被拆成单独的块，条款正文会变成「☐是 ☐否 ✓」；解析时按词坐标把 ✓ 配回它压住的方框，正文写成「☑选项」，未勾选的方框和归不到选项的 ✓ 直接丢弃；福建合同第 8–10 页 64 个方框、23 个 ✓ 清洗后无残留，`☑固定总价` / `☑自行验收` 等勾选结果保留；
- 已修：政府采购付款表的表头写「期次」而不是「期数 / 分期」，「合同款分几期支付」原先选不中付款表；现在三种写法都算分期结构，付款表按满置信处理；
- 已修：租赁合同的「自 2025 年 4 月 1 日起至 2026 年 3 月 31 日止」在「日」和「至」之间多了「起」，起止日期正则原先不认，起止题会落到续签条款；现在允许「起」，并且起止题优先取含完整区间的句子；
- 已修：新增租赁场景槽位词：「多少米 / 层高 / 多少个」按数量，「几次 / N 次」按频次；「合同总金额」优先选带大写金额的标的条款，「合同生效条件」按生效条款、「争议起诉的管辖法院」按「人民法院 + 起诉 / 管辖」条款做结构定位，不再因 CE 分数低误拒；
- ~~多栏正文~~ **已修（2026-11-29）**：按页检测左右栏并先左后右重排；三列表格因每栏左边缘参差不会误判。现有 19 份 PDF 没有一页被重排，367 题 hash / BGE 门禁指标与修改前完全一致；新增 2 条块级回归测试（双栏重排、三列表格不误判）；
- 已修（可选依赖）：扫描件没有文本层时，装上 `requirements-ocr.txt` 会自动 OCR；陕西 6 页房屋租赁扫描件已建成 51 题 OCR gold 集（见下一节），整份评测 26.8 秒、抽出 2,809 字、切成 14 条。OCR 仍把「4.租赁期间…」这类非标准条号连同长正文读成一行、并入上一条；「8.合同解除」按 8.2–8.5 子项拆开后，标题会带上子项正文的前半句。

## 真实 PDF 页码评测（367 题，截至 2026-11-29）

`data/pdf_qa.json` 是十五份真实合同的页码级评测集：308 道可答题 + 59 道无答案题，gold 条款和页码逐条核对。上一轮从 206 扩到 262（厦门 / 漳州 / 惠安 56 题）；再补 2 份四川租赁合同到 307 题；2026-11-29 补 3 份中等城市合同：牡丹江军休所零星维修（工程类，5 页 / 27 条 / 20 题）、莆田市住建局信息化监理（服务类，7 页 / 18 条 / 20 题）、漳州职业技术学院实训室采购（货物类，16 页 / 73 条 / 20 题），共 367 题。运行：

```bash
python scripts/evaluate_pdf_qa.py --mode hash
python scripts/evaluate_pdf_qa.py --mode bge
```

同一套上传解析与回答链路，两种检索模式的结果：

| 指标 | hash + BM25 | BGE + CE |
|---|---:|---:|
| 回答率 | 100.0%（308/308） | 100.0%（308/308） |
| 误拒 | 0 | 0 |
| 条款命中率 | 100.0% | 99.0% |
| 页码命中率 | 100.0% | 99.0% |
| 引用精确率 / 召回率 | 97.5% / 98.9% | 96.7% / 98.1% |
| 关键事实覆盖 | 99.6% | 99.0% |
| 忠实度 | 100.0% | 100.0% |
| 无答案拒答 | 59/59 | 59/59 |
| 运行时间 | 6.2 秒 | 445.0 秒 |

分合同（回答率 · 条款命中 · 事实覆盖）：

| 合同 | 可答 / 无答案 | hash | BGE | 拒答 hash · BGE |
|---|---|---|---|---|
| `pdf_fujian_lab` | 16 / 4 | 100.0% · 100.0% · 100.0% | 100.0% · 93.8% · 85.7% | 4/4 · 4/4 |
| `pdf_neimenggu_toilet` | 16 / 4 | 100.0% · 100.0% · 100.0% | 100.0% · 100.0% · 100.0% | 4/4 · 4/4 |
| `pdf_huhehaote_greening` | 18 / 4 | 100.0% · 100.0% · 100.0% | 100.0% · 100.0% · 100.0% | 4/4 · 4/4 |
| `pdf_shanghai_lease` | 34 / 6 | 100.0% · 100.0% · 100.0% | 100.0% · 100.0% · 100.0% | 6/6 · 6/6 |
| `pdf_fujian_frame_goods` | 26 / 3 | 100.0% · 100.0% · 100.0% | 100.0% · 96.2% · 100.0% | 3/3 · 3/3 |
| `pdf_fuzhou_renda_property` | 32 / 4 | 100.0% · 100.0% · 100.0% | 100.0% · 100.0% · 100.0% | 4/4 · 4/4 |
| `pdf_xiamen_heshan_property` | 35 / 4 | 100.0% · 100.0% · 100.0% | 100.0% · 100.0% · 100.0% | 4/4 · 4/4 |
| `pdf_xiamen_ship_platform` | 17 / 3 | 100.0% · 100.0% · 100.0% | 100.0% · 100.0% · 100.0% | 3/3 · 3/3 |
| `pdf_zhangzhou_drain_project` | 19 / 2 | 100.0% · 100.0% · 100.0% | 100.0% · 100.0% · 100.0% | 2/2 · 2/2 |
| `pdf_hui_an_market` | 13 / 2 | 100.0% · 100.0% · 100.0% | 100.0% · 100.0% · 100.0% | 2/2 · 2/2 |
| `pdf_sichuan_scgov_lease` | 18 / 4 | 100.0% · 100.0% · 100.0% | 100.0% · 100.0% · 100.0% | 4/4 · 4/4 |
| `pdf_sichuan_chengdu_lease` | 19 / 4 | 100.0% · 100.0% · 100.0% | 100.0% · 100.0% · 100.0% | 4/4 · 4/4 |
| `pdf_hlj_repair_engineering` | 15 / 5 | 100.0% · 100.0% · 100.0% | 100.0% · 93.3% · 100.0% | 5/5 · 5/5 |
| `pdf_putian_housing_platform` | 15 / 5 | 100.0% · 100.0% · 100.0% | 100.0% · 100.0% · 100.0% | 5/5 · 5/5 |
| `pdf_zhangzhou_vocational` | 15 / 5 | 100.0% · 100.0% · 92.4% | 100.0% · 100.0% · 92.4% | 5/5 · 5/5 |

### 扫描件 OCR 专项（51 题，单列）

`data/pdf_qa_ocr.json` 只含 1 份 6 页扫描件（咸阳市财政局办公用房租赁，无文本层），39 道可答题 + 12 道无答案题；2026-11-30 从 21 题扩到 51 题（新增 12 事实 + 9 多跳 + 9 无答案），多跳/同一事实在多条等价条款出现时 gold 允许给多条。`data/pdf_qa.json` 的 367 题指标不含它。

```bash
python scripts/evaluate_pdf_qa.py --mode hash --dataset data/pdf_qa_ocr.json
python scripts/evaluate_pdf_qa.py --mode bge --dataset data/pdf_qa_ocr.json
```

| 指标 | hash + BM25 | BGE + CE |
|---|---:|---:|
| 回答率 | 100.0%（34/34） | 100.0%（34/34） |
| 误拒 | 0 | 0 |
| 条款命中率 / 页码命中率 | 100.0% / 100.0% | 100.0% / 100.0% |
| 引用精确率 / 召回率 | 94.9% / 96.2% | 94.9% / 96.2% |
| 关键事实覆盖 | 100.0% | 100.0% |
| 无答案拒答 | 12/12 | 12/12 |
| 运行时间（含 6 页 OCR） | 26.1 秒 | 66.9 秒 |

口径与误差：题目按 OCR 后的条款文本出题，并对照原扫描件核对；被 OCR 破坏的字段刻意没有出题，包括大写金额（「参叁佰贰拾玖万肆仟元整」多字）、签署日期（「2025.J.23」）、当事人（「出租方(甲方)：…」不是标准「甲方：」格式）和产权证号。因此这 100% 是 OCR 链路的回归基线，不是字符识别准确率，也不能代表换一份扫描件仍能满分。已知 OCR 误差还包括：1.4 的「咸阳市财政局」漏成「阳市财政局」、8.5 出现「美团有限的合同权益」这类串字、「4.租赁期间…」并入租金条款、8.2–8.5 拆开后标题带正文前半句。该扫描件采购人为地级市财政局（中等城市），只用于 OCR 专项，主集城市层级口径不受影响。

BGE 下剩下的 2 条页码漏判都是「通用条款 vs 专用条款」的取舍问题，保留不修，避免为单份合同加特例：

- `F06`「履约保证金金额是多少？」：专用条款「其他专用条款」里写了「本合同履约保证金为合同金额的 1.5%」，CE 认为它比协议书的「31,997.25 元」更贴题，答成了比例。两个说法都在合同里，但 gold 记的是绝对金额；
- `FG23`「包装和运输的特殊要求分别是什么？」：专用条款表两行都填「不涉及」，CE 转而引了通用条款的包装 / 运输义务（第 5–6 页）。

上一轮新增的通用规则（206 题，没有为新合同加检索特例，每类都配了回归测试）：

- `answer.SLOT_RULES` / `SLOT_PATTERNS`：问「代码 / 账号 / 号码」按字段值处理，不再当金额；「面积 / 层数 / 人数」按数量处理，数量识别「24045 平方米」「10 层」和表单里的「数量（台/套/个/架/组等）：1,000」；金额识别千分位（`154,845.00`）、比例与千分比（`30%`、`1‰`），分期付款表没有「元」字也能过槽位校验；
- `answer.field_row_null`：专用条款表把某字段填成「不涉及 / 无」是该字段的明确约定，不能当检索缺失拒答；`field_row_matches` 让「字段：取值」行优先于泛泛的通用条款，但一题问多个字段（含「分别 / 、」）时不启用，否则表单里随便一行都能对上其中一个字段；
- `answer.asks_party_detail` + `is_party_block`：联系人、开户行、账号、税号、单位名称这些字段只写在签署块里，与问法的字面重合很低（CE 只有 0.12–0.20）。现在按「甲方（…）」署名格式识别签署块并直接取它；正文的「份数 / 生效」条款也同时含甲方、乙方、公章，用署名格式排除；
- `answer.DATE_RANGE_RE`：「起止 / 起始」类问题优先选含「起→止」两个日期的条款，续签条款（只有「可再续签一年」）不再顶掉合同期限；
- `answer.INSTALLMENT_ORDINAL_RE` + `_installment_row`：分期付款表按「期次 + 金额」行首特征取行，「第 12 期支付金额」「最后一次付款日期」取到对应行，不再只答表头；
- 附件指针条款（正文只有「附件：物业服务内容及标准」）不再被当成答案正文，问「附件是什么」时才用；
- `NONE_HEADS` 的「无」守卫只对「是否 / 有无 / 取值」类问题生效，问「可以用哪些形式提交履约保证金」时不再被同条款里的「无」劫持；
- 效果：新增 104 题后 hash 仍满分，BGE 98.9% / 99.0%；第一版新题集暴露的 9 次误拒、7 次条款错引、2 次事实覆盖不足全部由上述通用规则改掉，另有一批题目 gold 本身写窄了（同一约定在两处条款），按原文改正 gold（`FR07` 结算方式、`FR05` 服务起止时间）；
- 新增 8 条回归测试：签署块识别与排除、字段填「不涉及」、分期行定位、表单数量与千分位金额、比例表述金额、「无」守卫不劫持形式问题、字段行不劫持多字段问题、续签条款与合同期限分离。

扩到 307 题那一轮新增的通用规则与问法修正（没有为单份合同加检索特例，新增 9 条回归测试）：

- `answer.INSTALLMENT_TABLE_HINTS`：付款表头「期次」与「期数 / 分期」一样视为分期结构，`SC03`「合同款分几期支付，支付比例是多少」不再因表格词法不匹配误拒；
- `answer.DATE_RANGE_RE` 允许「自 X 日起至 Y 日止」的「起」；起止题命中含完整区间的条款后，优先抽「自…起至…止」句子，`SX03` 不再被同小节的续签条款顶掉；
- `answer.SLOT_RULES` / `SLOT_PATTERNS`：租赁场景补「多少米 / 层高 / 多少个」数量词与「几次 / N 次」频次词；`CD05`、`SX04`、`SX10`、`SX11` 由槽位误判恢复；
- `answer` 结构置信白名单补 `contract_total_selected`、`court_selected`、`effect_selected`：合同总额优先带大写金额的标的条款，管辖法院接受「租赁房屋所在地人民法院」这类无具体法院名的写法，生效条件按「生效」条款定位；`SC01`、`CD01`、`SC18`、`SX17` 在 BGE 下不再误拒；
- 问法按合同原文调整（不涉及代码特例）：`SC07` 改为「乙方出租给甲方的房屋位于哪里？」、`SC10` 改为「…按什么比例计算？」、`SC15` 改为「甲方已投入的装修部分如何处理？」、`SC17` 改为「补充合同的采购金额…百分之多少？」；`CD16` 改为「诉讼费由败诉方还是胜诉方承担？」；`CD17` 拆成「合同一式几份？」与「甲方、乙方和同级财政部门各执几份？」两题；
- 效果：四川 2 份合同新增 45 题后，hash 从 7 条误拒回到 0；BGE 从 3 条误拒回到 0（`F06` / `FG23` 两条旧误差保留）；OCR 集 5 条误拒 / 1 条起止错句全部由上述通用规则修复；
- 新增 9 条回归测试：期次表头结构置信、起止句优先、生效条款结构置信、数量 / 频次新词、合同总额大写条款、无具体法院名的管辖条款（6 条回答规则），以及 OCR 集计数 / 扫描件无文本层 / gold 指向扫描件（3 条契约）。

上一轮（262 题）新增的通用规则与 gold 修正（没有为单份合同加检索特例，新增 6 条回归测试）：

- `answer.asks_parties` / `asks_party_detail`：问句含「是否 / 有无」时直接短路为否。原先「合同是否约定了分包供应商的名称？」会命中签署块里的甲方 / 乙方字段，把当事人姓名当成分包商；现在存在性提问不看当事人字段；
- `answer` 结构性 confidence 白名单加入 `installment_index_selected`：分期付款表按「第 N 期」定位到具体行后，hash 分数常常低于 0.20，`ZZ09`（第 1 期支付的金额和比例）因此被误拒；分期行属于结构定位，按满置信处理；
- gold 修正：`ZZ19`（分包 / 转包）同一约定同时写在 `c31`（第 11 页）与专用条款 `c38_9_4`（第 18 页），gold 补成两条、页码补成 `[11, 18]`；
- `XS20` 原题「合同是否约定了分包供应商的名称？」会被表单空字段当成已填写，换成「合同是否约定了乙方服务人员的社保缴纳基数？」后保持 0 误答；空字段这个根因没有修，写进「已知局限」；
- `answer.is_party_block` 的署名格式兼容「甲方：(盖电子公章)」：网上超市合同的签署块用冒号加括号写公章，原先不认，联系人 / 法定代表人题会因 CE 只有 0.01–0.11 被误拒；
- `answer.FIELD_HEAD_HINTS`：问题点名字段（定价方式 / 施工工期 / 采购项目编号）时，优先选正文里真写了该字段、且取值类型齐全的条款，修复 CE 把「合同标的及金额」当答案的定价方式题与「采购计划编号」顶掉「采购项目编号」的题；
- `answer.PRODUCT_FIELD_HEADS`：「名称、型号、数量分别是什么」按字段覆盖率选表单条款（覆盖 ≥ 字段数 − 1），不再要求逐行「字段：取值」；
- `pdf_session.VALUE_HINTS` 补「定价方式」：BGE 模式会给这类字段值问题补 3 条 BM25 候选，定价方式条款才不会被「合同标的及金额」挤出候选集；
- 效果：第一次 BGE 跑的 4 条误拒（施工工期、货物名称型号数量、甲乙方法定代表人）与 4 条错引（两次定价方式、采购项目编号、施工工期）全部由上述通用规则修掉，BGE 从 97.8% / 4 误拒回到 99.1% / 0 误拒；剩余 `F06` / `FG23` 两条通用条款与专用条款的取舍误差保留；
- 新增 6 条回归测试：存在性提问不读签署块、分期期次行按结构置信、冒号式电子签署块、字段名条款优先（定价方式）、多字段表单行（名称 / 型号 / 数量）、定价方式按字段值补词法候选。

上一轮修复（表单勾选框清洗，通用规则，没有为单份合同加特例）：

- `pdf_parsing._checkbox_marks`：政府采购表单的勾选用「☐ + 一个独立 ✓」表示，✓ 在坐标上比它勾选的方框右移 3–4pt、低 3–4pt，文本层却把它拆成单独的块。现在按 `words` 坐标把 ✓ 配回方框，再取方框右侧同一排最近的词作为选项名（`☐委托第三方验收 ☐自行验收` + ✓ → `自行验收`）；归不到选项的 ✓ 宁可不标，避免张冠李戴；
- `pdf_parsing.mark_checked_options`：在正文里把「☐选项」写成「☑选项」，每行只标一项，用掉的选项从待用列表里删掉，同一页多个同名「☐否」按出现顺序和 ✓ 一一配对；方框被 ✓ 整个盖住、行内没有 ☐ 时（`固定总价 ☐ 固定单价`），只认行首的独立选项词，正文里的同名汉字不会被误标；
- `pdf_parsing.strip_checkbox_glyphs`：剩余未勾选的 ☐ 和落单的 ✓ 直接丢弃，只含符号的行变空后被过滤，不再进入索引；
- 效果：福建合同第 8–10 页的 64 个方框、23 个 ✓ 全部清洗，条款正文不再出现 ☐ / ✓，「合同定价方式」保留为 `☑固定总价 固定单价 成本补偿 绩效激励 其他`；当时 102 题的指标不变（两种模式仍为 100%），新增 4 条回归测试（选项配对、行首兜底、符号剥离、真实 PDF 清洗）。

上一轮修复（拒答门控 + PDF 文本归一化，都是通用规则，没有为单份合同加特例）：

- `answer.existence_object`：从「是否 / 有没有 / 有无 + 约定 / 规定」问句里取出事项短语，剥掉「的要求 / 的规定 / 的具体金额」等泛化后缀，只保留最后一个「的」之后的核心名词（「服务人员的体检要求」→「体检」）；
- `ExtractiveAnswerer._object_present`：要求事项末尾双字（押金 / 体检 / 成活率）真的出现，且字符二元组覆盖 ≥ 50%；Top-1 只谈到相邻事项时，先在 CE 前 3 条候选里找真正谈到的事项，找不到才拒答；
- `pdf_parsing.normalize_pdf_text`：把 PDF 文本层插在汉字之间的空格拼回去（「5 个工作 日」→「5 个工作日」），并去掉表单占位括号（「自【2024】年【10】月【1】日起」→「自2024年10月1日起」）。`S06` 的真正原因不是中文数字，而是词内空格让期限槽位正则和字符二元组都对不上 `c04` 的「5 个工作日内整改」；
- `answer.SLOT_PATTERNS` / `SLOT_RULES`：金额识别「3 倍」「1 个月租金」，比例识别全角「％」，期限识别大写数字「贰个月」；「包含哪些费用」按清单问题处理，不再要求金额取值；
- 槽位选条款补上词法分保护：没有 CE 时，只含取值类型但相关性不足一半的条款不能挤掉高分条款；
- 事项属性词新增「交付」：问「逾期交付」被「逾期付款」条款抢走时，先在前 3 条候选里改引真正含「交付」的条款；
- 效果：无答案拒答 10/12 → 18/18，条款命中 98.0% → 100.0%，事实覆盖 96.4% → 100.0%，84 道可答题零误拒；新增 8 条回归测试（缺失事项拒答、事项存在正常回答、低排名条款兜底、PDF 词内空格归一化、事项尾词、清单问题、月租金倍数、属性词兜底）。

上一轮修复（长条款拆分，全部是解析层 / 槽位词表的通用改动，没有为新合同加检索特例）：

- `pdf_parsing._split_long_clause`：超过 600 字、能识别出 ≥3 个编号子项、且每段 ≤700 字的条款按子项拆成子条款；ID 为「父 ID_子项号」，保留 `parent_clause_id` 和各自的页码。优先粗层（`1、2、`）再细分（`1.1 / 2.3`），服务合同 15 → 36 条，neimenggu 的 `c01` 拆成 9 条，fujian 不变；编号要求唯一、递增、最多从 1 重启一次，避免把专用条款表格残片切碎；
- `answer.SLOT_RULES`：补「多少日 / 多少名 / 多少辆 / 多少人 / 几名」等问法，数量槽位识别「人 / 名 / 辆 / 位 / 间 / 座」。拆分后 `S05`（提前 30 日）、`S08`（1 名管理、10 名工人）、`S10`（水车 4 辆）暴露了原先被长条款里无关金额「蒙对」的槽位校验；
- `answer.SHARE_TEXT_RE` + `pdf_session._append_share_clause`：标题没有「份数」时，用正文「一式肆份」兜底补候选，`S16` 在 BGE 下不再错引；
- `pdf_session.VALUE_HINTS`：把「账号 / 开户 / 账户 / 银行」纳入字段值问题，额外补 BM25 候选，`S04` 不再因为开户行条款被拆细而误拒；
- 新增回归测试：长条款按子项拆分、短条款不拆、服务合同 36 条结构与 `c05_2_3` 的人员/车辆数量。

上一轮的解析修复仍然生效：

- `pdf_parsing._find_clause_headings`：中文序号分节识别（`cn_section_heading`）；
- `pdf_parsing.extract_page_lines`：过滤页面上下边缘的裸页码；
- `pdf_parsing._infer_type`：标题优先判定合同性质；
- `evaluate_pdf_qa.normalize_dates`：允许「2025 年11 月10 日」这类带空格的日期。

更早为前两份合同补的通用规则仍然生效（本轮未改动）：

- BGE 模式下，名称 / 编号 / 金额 / 期限等字段值问题额外补 3 条 BM25 候选，再与 RRF 结果合并交给 Cross-Encoder；
- 专用条款整行只有「无」时，把该行作为结构化候选补入；
- 问生效 / 甲乙方身份 / 分几期付款时，回答器优先选带「生效」标题、签署信息块、期数或分期安排的条款。

闭集内 hash 模式已无遗留误差，但下面两点仍要打折看：

- 页码命中率 100% 不代表精确定位到页：服务合同的 `c03_3`（合同价款与支付）仍跨 2–3 页，引用落到其中任一页即算命中；拆分后其余子条款基本单页，已比拆分前的「大节跨 3–5 页」更接近真实定位；
- 这份满分只在现有 367 题上成立，不能外推；BGE 模式用通用规则修到 99.0%，仍有 3 条页码 miss（`F06` / `FG23` 的旧取舍误差 + 牡丹江 `MJ14`）。

完整逐题结果与错误列表在 `data/pdf_qa_eval_hash.md`、`data/pdf_qa_eval_bge.md`；OCR 集在 `data/pdf_qa_ocr_eval_hash.md`、`data/pdf_qa_ocr_eval_bge.md`。

**这不是泛化指标**：主集只有 15 份合同、367 题，且都是政府采购模板（福建 7 份、内蒙古 2 份、上海 1 份、四川 2 份、黑龙江 1 份、莆田 1 份、漳州 1 份），其中一多半来自同一套福建货物 / 服务模板；租赁类 3 份、工程类 2 份、货物类 5 份、服务类 1 份（莆田）；扫描件只有 1 份 6 页样本、51 题。换省份模板、其他行业合同或新的扫描件仍可能失效。下一步应扩扫描件样本、再补其他省份模板，而不是继续在现有 367 题上调规则。

## Docker 与 CI

本地一条命令启动（镜像默认 hash 模式，启动即用）：

```bash
docker compose up --build
# http://127.0.0.1:8080
```

或直接用 Docker：

```bash
docker build -t contractguard .
docker run --rm -p 8080:8000 -e CONTRACTGUARD_MODE=hash contractguard
```

- 运行参数：`CONTRACTGUARD_MODE=hash|auto|offline`、`PORT`（默认 8000）、`HOST`（默认 127.0.0.1，容器内为 0.0.0.0）；
- 镜像内置 `HEALTHCHECK`，探测 `/api/health`；
- 内置单机限流：同一 IP 每分钟最多 8 次 PDF 上传、120 次提问，超限返回 429；多实例部署时应换成网关或 Redis；
- 可选组件用构建参数控制，默认镜像不装 BGE / torch / OCR：
  - BGE：`docker build --build-arg INSTALL_BGE=true -t contractguard:bge .`（镜像约 9.6 GB，PyPI 版 torch 带 CUDA 依赖），再以 `CONTRACTGUARD_MODE=auto` 启动；第一次启动要下载 BGE + Cross-Encoder，把宿主机缓存挂到 `/home/app/.cache/huggingface` 后，实测冷重启 12.2 秒就绪、`/api/health` 返回 `mode=bge`。`data/index_bge.json` 已在镜像内，不需要额外挂载索引；如要缩小镜像，可改用 CPU 版 torch（`--index-url https://download.pytorch.org/whl/cpu`），需要重新构建验证；
  - OCR：`docker build --build-arg INSTALL_OCR=true -t contractguard:ocr .`，扫描件上传会自动 OCR，单页约 4–5 秒；
  - compose 对应 `INSTALL_BGE=true docker compose up --build`（`INSTALL_OCR` 同理）；
- `.dockerignore` 排除了 `.env`、测试与评测产物，避免密钥和无关文件进镜像。

2026-11-30 用当前代码重建镜像（401 MB）并做 8081 端口冒烟：容器 3 秒就绪，`/api/health` 返回 30 份合同 / 360 条条款 / 120 条问题，`/api/ask` 问「租赁期限从什么时候到什么时候？」返回 12 个月、confidence 1.0、引用 `lease_001_c02`；运行中的 8080 实例未受影响（另起容器、独立端口）。

OCR 集不在默认门禁：`requirements-ocr.txt` 是可选依赖（RapidOCR），CI 默认不装；本地跑 `python scripts/evaluate_pdf_qa.py --mode hash --dataset data/pdf_qa_ocr.json --gate`（约 26 秒）与 `--mode bge`（约 67 秒），报告写到 `data/pdf_qa_ocr_eval_*.md`。

公网部署：仓库自带 `render.yaml`，在 Render 里连接仓库即可按 Docker 服务创建（免费计划、健康检查 `/api/health`）；`render.yaml` 固定 `CONTRACTGUARD_MODE=hash`，免费实例的内存放不下 BGE + torch，需要 BGE 时改用更高配置的实例或 Fly.io / Cloud Run / 任意支持 Docker 的 VPS。当前会话的内置托管部署只支持静态站点和 Node.js 服务，Python FastAPI 需要走上述 Docker 路径。

CI（`.github/workflows/ci.yml`）在每次 push / PR 运行：

1. `ruff check .`：只启用未使用导入、未定义名称等硬错误规则；
2. `python -m pytest -q`：158 项测试，全部使用 hash / 规则链路，不下载模型；
3. `python scripts/evaluate_pdf_qa.py --mode hash --gate`：367 题真实 PDF 门禁，要求 0 误拒 / 0 无答案误答，条款命中、页码命中、事实覆盖 ≥ 98%，回答率 ≥ 96%；OCR 集不在 CI 门禁内，需装可选依赖后单独运行；
4. `docker build` + 启动容器 + 轮询 `/api/health` 的冒烟检查。

`scripts/run_all.py` 的零依赖阶段也跑同一套 PDF 门禁，`--with-model` 时追加 BGE 模式 PDF 评测，CI 与本地复现口径一致。

## 测试与复现

环境：Python 3.10+（当前在 3.14 上验证）。

基础链路和回归测试：

```bash
cd contractguard
pip install -r requirements-app.txt
pytest -q
```

安装 app 依赖后 158 项测试全部通过（约 20 秒）；只装 `requirements.txt` 时，15 项 API 测试会自动跳过，其余 141 项仍会运行。覆盖：

- 数据契约：30 份合同 / 360 条条款 / 120 条问题，gold 条款存在，对比题正好两个合同，无答案题没有 gold；
- PDF 解析：条款切分、跨页条款、无条号时按页切分、扫描件报错与 OCR 接管、表单勾选框清洗（☐/✓ → ☑选项）、左右分栏按栏重排且三列表格不误判；
- 文档：README 中 13 个本地 Markdown 链接必须真实存在（防止文档链接腐烂）；
- 专用条款表格：按行拆分、每行单页，质保期 / 争议法院能定位到具体行；4 份带三列表格的合同做参数化回归（每行单页、不串行、漳州合同的行值可定位）；
- 真实 PDF 评测集：367 题的 gold 条款存在、页码落在条款页范围内、无答案题没有 gold；续签条款与合同期限分开建索引；
- 扫描件 OCR 集：51 题结构、gold 指向该扫描件、6 页均无文本层；
- PDF 接口：上传、按页引用、对比题拒绝、会话删除；
- 指标：Recall@5(any/all)、MRR、Gold coverage；
- 路由：合同编号解析、题型判断、槽位识别（含「百分之」「多少米 / 多少个 / 几次」修复）；
- 检索：多跳拆分、对比题 per-contract 候选配额 / 去重 / CE 重排；
- 回答：对比题双侧引用、多跳按方面抽句、金额槽缺失与低分拒答、槽位感知选条款；「期次」付款表、自…起至…止、合同总额大写条款、生效条款与管辖法院的结构置信；
- judge：事实抽取、忠实度、拒答方向；
- 接口：健康检查、合同列表、示例、提问、参数校验、首页路由与上传限流；
- 冒烟：Q001 在 hash + BM25 混合检索 Top-5 命中 gold 条款。

不加载模型的链路一键复现：

```bash
python scripts/run_all.py
```

会按顺序重跑数据生成、解析、索引、检索对比、改写集和路由评测，最后执行 pytest；本机总耗时约 15 秒。数据由固定 seed 生成，指标可复现。

BGE / Cross-Encoder 链路：

```bash
pip install -r requirements-bge.txt
python scripts/run_all.py --with-model
```

首次运行会下载 BGE 与 Cross-Encoder 模型，CPU 上评测耗时明显更长；`--list` 可以查看阶段顺序。

`evaluate_judge.py` 不在 run_all 中：它会读取 `.env`，配置了 Key 时会调用付费 LLM judge；离线复现请单独运行，并确认没有配置 Key。

## 标注口径

- 事实型：答案能在单个条款中直接找到；
- 对比型：必须同时引用两份合同的对应条款；
- 多跳型：需要组合 2–3 个条款才能回答；
- 无答案型：合同没有约定，正确行为是明确拒答；
- 风险标签是“需要重点审查的条款类型”，不是“违法”；
- 参考答案允许概括，但不得加入合同没有的事实。

## 评测文件索引

| 评测 | 数据 | 生成 / 标注 | 评测脚本 | 报告 | 版本 / 更新 |
|---|---|---|---|---|---|
| 合成问答 120 题 | `data/questions.json` | `scripts/build_dataset.py` | `scripts/evaluate_answers.py` | `data/answer_eval.md` / `.json` | 2026-11-29（多跳剪枝） |
| 改写问答 30 题 | `data/questions_paraphrase.json` | `scripts/build_paraphrase_set.py` | `scripts/evaluate_answers_paraphrase.py` | `data/answer_eval_paraphrase.md` | 2026-11-29（对比同标题对齐） |
| 真实 PDF 367 题 | `data/pdf_qa.json` | 人工按解析结果标注 | `scripts/evaluate_pdf_qa.py --mode hash/bge` | `data/pdf_qa_eval_hash.md` / `_bge.md` | 2026-11-29（3 份中等城市） |
| OCR 专项 51 题 | `data/pdf_qa_ocr.json` | 人工按 OCR 结果标注 | `scripts/evaluate_pdf_qa.py --dataset data/pdf_qa_ocr.json` | `data/pdf_qa_ocr_eval_hash.md` / `_bge.md` | 2026-11-30（46→51） |
| 检索（原题 + 改写） | `data/questions*.json` | — | `scripts/evaluate_retrieval.py` / `evaluate_paraphrase.py` | `data/retrieval_*.md` / `paraphrase_eval.md` | 2026-11-28 |
| LLM judge 120 条 | `data/answer_eval.json` | `scripts/evaluate_answers.py` | `scripts/evaluate_judge.py` | `data/judge_eval_v2.md` | 2026-11-29（v2） |
| 人工抽检 30 条 | `data/judge_spotcheck_labels_v2.json` | `scripts/build_spotcheck_review.py` | `scripts/judge_spotcheck.py` / `evaluate_judge.py` | `data/judge_spotcheck_v2.md` | 2026-11-29（AI 初评） |

> 改数据或改检索/回答逻辑后，必须重跑对应门禁（`--gate` / `--fail-under`）；报告由脚本生成，不手改。

## 已知局限

- 示例评测集仍是合成合同；真实 PDF 有 15 份合同、367 道题，货物类 5 份、服务类 4 份、租赁类 3 份、工程类 2 份、服务类（监理）1 份，其中中等城市 3 份（牡丹江、莆田、漳州），仍不能当泛化指标；
- 真实 PDF 上 367 题在闭集内 hash 全部命中，但十五份合同都来自政府采购模板（福建 7 份、内蒙古 2 份、上海 1 份、四川 2 份、黑龙江 1 份、莆田 1 份、漳州 1 份），同类模板高度相似，这个 100% 不能当泛化指标；`S06` 的根因（PDF 词内空格）是解析层通用问题，修的是解析而不是该题本身；
- 厦门服务合同（22 页）第 18–22 页的专用条款表在文本层里行序错乱，`c38` 的行不能按「字段：取值」稳定抽取；该合同的题只用 `c01`–`c27` 与 `c37` 表单里可读的行，整表级问题没有出题；
- 政府采购表单里成片的空字段（「联系人：」后无值）在文本层里就是空值行，问「是否约定了某字段」时可能被当成已回答；`XS20` 原题（分包供应商名称）因此换成社保缴纳基数，空字段目前没有统一的「未填写」标记；
- 工程类合同的专用条款大量填「/」表示不适用，当前只把「不涉及 / 无」当明确约定，`/` 仍按普通文本处理，按字段问「是否约定」时需要人工确认；
- 中等城市 3 份样本（牡丹江、莆田、漳州职院）已进 367 题主评测集（2026-11-29 扩样），但每份只有 20 题、且都是政府采购模板，中等城市结论的样本量仍小；OCR 集里的咸阳扫描件只用于 OCR 链路，不算中等城市覆盖；
- 公开合同里的租赁类有相当一部分是扫描件（广东 4 份、陕西 2 份均无文本层）；本轮补了 2 份四川文本层租赁，租赁类达到 3 份，但三份都是政府采购模板，且四川两份没有独立的租赁期限主条款；
- 扫描件 OCR gold 只有 1 份 6 页样本、51 题（39 可答 + 12 无答案）；题目刻意避开被 OCR 破坏的大写金额、签署日期、当事人和产权证号，因此满分是链路回归基线，不是 OCR 字符准确率；
- 短表单式合同（框架协议直接选定）大量专用条款填「不涉及」，这类题只能回答「不涉及」，不能反映条款实质内容；
- 表格类问题（分期付款表、人员配置表）靠「期次 + 金额」行首特征定位，表结构换了排版（无期次、跨页表格）仍需复测；
- 租赁合同已有上海模板 1 份、四川模板 2 份，条款短、结构规整；遇到条款编号层级更杂、附件更长的租赁合同，切分与引用仍需复测；
- 页码命中率在服务合同上被「跨页子条款」放大：`c03_3`（合同价款与支付）覆盖 2–3 页，引用落到其中任一页即算命中，不能等同于精确定位到页；
- 中文数字与阿拉伯数字在索引里仍是不同 token（「五个工作日」vs「5 个工作日」），没有做数字归一化；`S06` 已由词内空格修复解决，但换写法导致的词法漏召回仍可能存在；
- 勾选框已按坐标清洗，但配对依赖 ✓ 与方框的固定偏移（右移 3–4pt、低 3–4pt）和 8pt 行容差，换扫描件或排版引擎后需要复测；归不到方框的 ✓ 会被丢弃，勾选结果可能缺失；
- PDF 解析已对左右分栏正文按栏重排，但只处理「两栏、每栏左对齐、无跨栏块」的版式；三栏正文或带跨栏标题的双栏仍按单栏处理；专用条款三列表格已按行拆分；
- 扫描件 OCR 是可选依赖：默认安装仍然直接报错；OCR 会引入识别误差（错字、漏行、条号粘连），而且单页约 4–5 秒，6 页扫描件上传约 30 秒；51 题 OCR gold 在两种模式下条款/页码/事实都是 100%、引用精确 94.9% / 召回 96.2%，但样本只有一份，且题目避开了 OCR 错字，换扫描件后需要重新核对；
- 一个 PDF 内含多份合同或附件时会按一份合同切条，需要先拆分；上传模式暂不支持双合同对比；
- 争议解决类问句的句子选择仍偏字面重合，可能选中「争议期间继续履行」而不是协商/诉讼条款；
- 8 类风险标签是工程口径，不是完整法律分类；
- 参考答案是合成标签，不构成法律意见；
- 回答评测在 scoped 模式进行，假设用户已经选中合同；routing 评测表明显式编号可直接解析，隐式问题必须依赖合同上下文；
- 拒答的槽位校验是规则实现：事项属性词表（返工 / 交接 / 标准 / 行使 / 购买）只覆盖已知的“同类型值、不同事项”模式，换领域需要补词表；存在性门控按字符二元组覆盖判定，同义改写（「质保期」vs 正文「质量保证期」）可能被误拒；改写无答案题里仍有 1 条（“多久内提出解除合同”命中“提前 15 日通知”）会被误答；
- 抽取式回答只覆盖检索到的条款；多要答题现在按方面引用整条条款，跨条款的多跳回答仍可能不完整，要点覆盖率是相对合成参考答案的口径；
- LLM judge 已跑全量 120 条，人工抽检 20 条也已完成：总分一致率 85.0%、四维一致率 96.2%，分歧集中在 Q043 / Q079 的引用支撑与 Q085 的 SLA 覆盖（均为修复前回答），样本量仍偏小；
- 原始 120 题大量复用条款标题，指标偏高；30 条改写集在检索层（`paraphrase_eval`）hash 为 40.0%、BGE + 分解为 80.0%，对比型检索召回只有 40–50%；
- BGE 在原始 scoped 上略低于 hash（97.8% vs 98.9%），平均查询延迟 8.18 ms vs 0.99 ms；
- 新增的牡丹江工程合同（中等城市）hash 全部命中；BGE 条款/页码 93.3%（多跳题 MJ14 引用了相邻违约责任条款、页码落在第 3 页而 gold 是第 4 页）；第二批莆田平台合同（中等城市、服务类）hash / BGE 条款、页码、事实覆盖均 100%；第三批漳州职业技术学院（中等城市、货物类）hash / BGE 条款、页码 100%，但 ZV13 / ZV14 的「20% 赔偿金」在整条引用按 3 句截断时丢失，事实覆盖 92.4%，把整体从 100% 拉到 hash 99.6% / BGE 99.0%；三份合同的引用精确率分别为 hash 83.3% / BGE 77.8%（牡丹江）、83.3% / 84.4%（莆田）、82.2% / 82.2%（漳州），原因是多跳题按方面引用整条条款会多带相关但非 gold 的条款，属已知取舍，不影响门禁（≥0.98、误拒 0）；
- BGE + query decomposition + 按方面抽句 + 对比题 per-contract 检索已接入回答评测：原题引用召回率 100.0%，改写题引用召回率（已回答）96.5%，多跳关键事实覆盖率 100.0%；
- hash 多跳补上规则拆分 + 标题限定候选 + 整条条款引用后，改写多跳引用召回率 100.0%、关键事实覆盖率 100.0%，与 BGE 持平；但事实型改写题仍受词法限制（2 条误拒、引用召回 87.5%）；
- 改写题仍有 2/30（hash）和 1/30（BGE）误拒；阈值 0.25 下改写无答案题拒答 29/30，剩余 1 条误答是解除权行使期限与提前通知期的语义混淆；
- 对比型原题 Q034 已修（标题权重 0.6/0.4），原题对比型引用 100.0%；改写对比型引用召回率 hash 100.0%、BGE 95.0%（2026-11-29 同标题对齐后；BGE 剩 P017 是检索没召回对应条款）；
- 事实型 / 多跳型问题文本不含合同编号，评测假设用户已经选中合同；
- 服务默认 scoped：必须先在页面选择合同，或在问题中写明编号，不做跨合同自动识别；
- BGE + CE 在 CPU 上启动约 60 秒（模型缓存后），hash 降级模式只保证交互可用，效果指标以 BGE 链路为准；
- 独立人工标签仍只有 20 条（每类 5 条），置信区间有限；扩到 50 条中的另外 30 条是作者授权后按 AI 初评合并，未逐条复核，和 LLM 比会高估一致率；规则 judge 对多跳题偏宽松，不能替代人工。

## 下一步

核心路线已完成。后续可选：

1. 把 3 份中等城市候选合同出题入集（牡丹江工程、莆田住房平台、漳州职院），补齐三级城市指标；同时处理工程类专用条款「/」与表单空字段的识别；
2. 在索引文本里补中文数字 / 阿拉伯数字归一化（「五个工作日」↔「5 个工作日」），减少换写法导致的词法漏召回；
3. 把 OCR gold 扩到更多扫描件（含双栏正文分栏重排），并补 OCR 错字对大写金额、签署日期、当事人字段的影响评测；当前结论只来自 1 份 6 页样本的 51 题；
4. 在 Render 连接仓库创建 Docker 服务（`render.yaml` 已就绪），补演示截图 / 短视频；
5. 独立人工抽检仍只有 20 条；30 条已按修复后回答做过 AI 重评（`judge_spotcheck_labels_v2.json`，全 8/8，与规则 judge 通过判定 100% 一致），但仍是 **AI 初评**；要更硬的结论，请作者逐条复核这 30 条并把 `source` 改成 `author_reviewed`，重算 v2 一致率。









