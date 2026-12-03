# ContractGuard 纯向量检索 Baseline

- 索引：360 条条款，hash embedding，1024 维，余弦相似度；
- 评测：90 条可回答问题（事实 / 对比 / 多跳各 30 条）；
- 无答案问题：30 条，只观察 top1 分数；
- Top-K：5；
- scoped：只在问题引用的合同内检索；global：在全部条款中检索。

## 主结果

| 模式 | 问题数 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|---:|---:|
| scoped | 90 | 98.9% | 91.1% | 0.9509 | 95.7% |
| global | 90 | 58.9% | 36.7% | 0.3369 | 48.0% |

> Recall@5(any)：前 5 条至少命中一条 gold；Recall@5(all)：前 5 条覆盖全部 gold。
> 对比题和多跳题有 2–3 条 gold，`all` 更严格。

## 按问题类型

| 模式 | 类型 | 问题数 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---|---:|---:|---:|---:|---:|
| scoped | 事实型 | 30 | 96.7% | 96.7% | 0.9667 | 96.7% |
| scoped | 对比型 | 30 | 100.0% | 93.3% | 0.8861 | 96.7% |
| scoped | 多跳型 | 30 | 100.0% | 83.3% | 1.0000 | 93.9% |
| global | 事实型 | 30 | 46.7% | 46.7% | 0.1750 | 46.7% |
| global | 对比型 | 30 | 86.7% | 63.3% | 0.6289 | 75.0% |
| global | 多跳型 | 30 | 43.3% | 0.0% | 0.2067 | 22.2% |

## 按合同类型（scoped）

| 合同类型 | 问题数 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|---:|---:|
| 租赁 | 30 | 100.0% | 90.0% | 0.9250 | 96.1% |
| 采购 | 30 | 96.7% | 86.7% | 0.9667 | 92.8% |
| 服务 | 30 | 100.0% | 96.7% | 0.9611 | 98.3% |

## 无答案问题观察

| 模式 | 数量 | top1 平均分 | top1 最高分 |
|---|---:|---:|---:|
| scoped | 30 | 0.1638 | 0.3114 |
| global | 30 | 0.1927 | 0.3126 |

## 错误示例（scoped 未全召回）

### Q013（事实型）

- 问题：交货周期是多少天？
- gold：procurement_003_c04
- top5：procurement_003_c08, procurement_003_c10, procurement_003_c09, procurement_003_c01, procurement_003_c02
- 覆盖：0.0%；首个相关排名：None

### Q038（对比型）

- 问题：对比 lease_008 和 lease_009 在「保密期限」上的约定有什么差异？
- gold：lease_008_c10, lease_009_c10
- top5：lease_008_c10, lease_008_c08, lease_008_c02, lease_009_c08, lease_008_c07
- 覆盖：50.0%；首个相关排名：1

### Q057（对比型）

- 问题：对比 service_007 和 service_008 在「保密期限」上的约定有什么差异？
- gold：service_007_c08, service_008_c08
- top5：service_007_c08, service_007_c02, service_008_c02, service_007_c01, service_007_c10
- 覆盖：50.0%；首个相关排名：1

### Q066（多跳型）

- 问题：如果合同自动续约，续约后的期限和租金如何确定？
- gold：lease_006_c09, lease_006_c02, lease_006_c03
- top5：lease_006_c09, lease_006_c07, lease_006_c08, lease_006_c03, lease_006_c10
- 覆盖：66.7%；首个相关排名：1

### Q068（多跳型）

- 问题：如果合同自动续约，续约后的期限和租金如何确定？
- gold：lease_008_c09, lease_008_c02, lease_008_c03
- top5：lease_008_c09, lease_008_c07, lease_008_c08, lease_008_c10, lease_008_c03
- 覆盖：66.7%；首个相关排名：1

### Q075（多跳型）

- 问题：如果乙方逾期交货，违约责任是什么？合同解除条款如何约定？
- gold：procurement_005_c04, procurement_005_c07, procurement_005_c08
- top5：procurement_005_c07, procurement_005_c08, procurement_005_c09, procurement_005_c03, procurement_005_c05
- 覆盖：66.7%；首个相关排名：1

### Q078（多跳型）

- 问题：如果乙方逾期交货，违约责任是什么？合同解除条款如何约定？
- gold：procurement_008_c04, procurement_008_c07, procurement_008_c08
- top5：procurement_008_c07, procurement_008_c08, procurement_008_c09, procurement_008_c03, procurement_008_c11
- 覆盖：66.7%；首个相关排名：1

### Q079（多跳型）

- 问题：如果货物侵犯第三方知识产权，乙方需要承担什么责任？
- gold：procurement_009_c09, procurement_009_c07
- top5：procurement_009_c09, procurement_009_c08, procurement_009_c10, procurement_009_c01, procurement_009_c03
- 覆盖：50.0%；首个相关排名：1


## 解读

- 这是词法 hash 向量 baseline，不是语义 embedding；分数用于建立可复现起点，不是最终效果。
- scoped 比 global 高是预期的：真实合同审查通常已知合同范围，global 用来观察跨合同混淆。
- 下一步加 BM25 混合检索和 rerank；如果 gold coverage 仍不足，优先检查条款切分和 query 改写。
