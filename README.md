# ContractGuard

**合同条款审查 RAG：可溯源引用、页码定位、三门槛拒答，以及 367 题真实 PDF 评测。**

[![CI](https://github.com/kiton666/contractguard/actions/workflows/ci.yml/badge.svg)](https://github.com/kiton666/contractguard/actions)
[![Python](https://img.shields.io/badge/Python-3.12-blue)]()
[![Tests](https://img.shields.io/badge/tests-158%20passed-brightgreen)]()
[![License](https://img.shields.io/badge/license-MIT-green)]()

在线 Demo：https://contractguard-s4gf.onrender.com （默认 hash 模式，无需 GPU；免费实例首次访问可能要等 30–60 秒）
完整实验记录与实现细节：[docs/README_FULL.md](docs/README_FULL.md)

## 它解决什么问题

上传合同 PDF → 解析条款（含表格 / 扫描件 OCR）→ 检索相关条款 → 抽取式回答并引用整条条款与页码 → 无依据时拒答。

**核心设计：不做自由生成。** 回答逐字来自条款原文，引用可点回页码；检索不到、槽位类型不对、事项属性词缺失时直接拒答，降低「有引用但答错」。

## 关键结果

| 指标 | 结果 |
|---|---|
| 真实 PDF 主集 | **367 题**（15 份公开合同，货物/服务/租赁/工程，含 3 份中等城市） |
| hash 链路 | 条款命中 **100%**、页码命中 **100%**、事实覆盖 **99.6%**、引用精确 98.3% / 召回 98.8% |
| BGE + CE | 条款/页码 **99.0%**、事实覆盖 **99.0%**、误拒 0 |
| OCR 专项 | 1 份 6 页扫描件 **51 题**（34 可答 + 12 无答案），条款/页码/事实 100%、拒答 12/12 |
| 改写对比题 | 同标题对齐后 hash 90% → **100%**（BGE 95%，剩 1 条检索未召回） |
| 多跳题 | 前提剪枝后引用准确率 94.4% → **100%**，召回不降 |
| 测试 | **158 passed**，ruff + 数据/文档一致性测试 |

> 所有数字来自 `data/*_eval*.json`；重跑脚本会覆写报告，最新结果以 JSON 为准。
> 合成合同、公司名、金额均为构造数据；真实合同来自公开政府采购公告，仅用于工程验证，本项目不提供法律意见。

## 界面

| 首页 | 回答 + 条款引用 | 无依据时拒答 |
|---|---|---|
| ![首页](docs/images/home.png) | ![回答与引用](docs/images/citation.png) | ![拒答](docs/images/refusal.png) |
## 架构

```mermaid
flowchart LR
  PDF[合同 PDF] --> P[解析<br/>按页 / 条款 / 表格 / OCR]
  P --> I[索引<br/>BM25 + 向量]
  Q[问题] --> R[scoped 混合检索<br/>RRF + CE 重排]
  I --> R
  R --> A[抽取式回答<br/>整条引用 + 页码]
  A --> G{拒答三门槛}
  G -->|通过| ANS[回答 + 引用]
  G -->|不通过| REF[拒答 / 要求补充]
```

## 30 秒启动

```bash
git clone https://github.com/kiton666/contractguard.git && cd contractguard
docker compose up --build
# http://127.0.0.1:8080  Swagger: /docs
# 上传 PDF 或直接问合成合同
```

本地开发：

```bash
pip install -r requirements-app.txt
python app/main.py --port 8000
python -m pytest -q          # 158 passed
python scripts/evaluate_pdf_qa.py --mode hash --gate   # 367 题门禁
```

## 目录

```
src/          # 解析、检索、重排、回答、拒答、评测
app/          # FastAPI 服务与页面
data/         # 30 份合成合同 + 15 份真实 PDF + 评测集/报告
scripts/      # 建库、评测、门禁、出题
tests/        # 158 条测试
```

## 文档

- [完整实验记录（原 README）](docs/README_FULL.md)
- [评测文件索引](docs/README_FULL.md#评测文件索引)（数据集 → 脚本 → 报告）
- [真实 PDF 页码评测（367 题）](docs/README_FULL.md#真实-pdf-页码评测367-题截至-2026-11-29)
- [扫描件 OCR 专项（51 题，单列）](docs/README_FULL.md#扫描件-ocr-专项51-题单列)
- [已知局限](docs/README_FULL.md#已知局限)
- [版本记录](CHANGELOG.md)

## 已知边界

- 合成合同是构造数据；真实合同来自公开政府采购公告，仅工程验证，不构成法律意见；
- 只做条款审查问答，不做合同起草/风险打分；
- 扫描件 OCR 只有 1 份 6 页样本，题目避开了被 OCR 破坏的大写金额/签署日期/当事人；
- 双栏只支持「两栏、每栏左对齐、无跨栏块」；三栏/跨栏标题仍按单栏处理。

## License

MIT
