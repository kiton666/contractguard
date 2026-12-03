# ContractGuard 多跳 Query Decomposition 评测

## 配置

- 规则识别问题中的多个方面（如自动续约 / 租赁期限 / 租金）；
- 每个方面拼上对应条款标题作为子查询，各取 Top-3，再做 RRF（k=60）；
- 子查询同样做领域同义词扩展；最终 Top-5；
- 原始多跳题 30 条，改写多跳题 10 条。

## 原始多跳题

| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|---:|
| hash 混合 + 同义词 | 100.0% | 100.0% | 1.0000 | 100.0% |
| BGE 纯向量 | 100.0% | 73.3% | 1.0000 | 87.8% |
| BGE 混合 + 同义词 | 100.0% | 100.0% | 1.0000 | 100.0% |
| 拆分 + hash 混合 | 100.0% | 100.0% | 1.0000 | 100.0% |
| 拆分 + BGE 混合 | 100.0% | 100.0% | 1.0000 | 100.0% |
| 拆分 + BGE 纯向量 | 100.0% | 70.0% | 1.0000 | 84.4% |

## 改写多跳题

| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|---:|
| hash 混合 + 同义词 | 90.0% | 0.0% | 0.6833 | 50.0% |
| BGE 纯向量 | 100.0% | 60.0% | 0.8500 | 86.7% |
| BGE 混合 + 同义词 | 100.0% | 50.0% | 0.9333 | 80.0% |
| 拆分 + hash 混合 | 100.0% | 100.0% | 0.7833 | 100.0% |
| 拆分 + BGE 混合 | 100.0% | 100.0% | 0.8833 | 100.0% |
| 拆分 + BGE 纯向量 | 100.0% | 70.0% | 0.9500 | 90.0% |

## 改写全部 30 条

| 方法 | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|
| hash 混合 + 同义词 | 40.0% | 0.5167 | 56.7% |
| BGE 纯向量 | 70.0% | 0.8233 | 85.6% |
| BGE 混合 + 同义词 | 63.3% | 0.7178 | 78.3% |
| 拆分 + hash 混合 | 76.7% | 0.5611 | 76.7% |
| 拆分 + BGE 混合 | 80.0% | 0.7056 | 85.0% |
| 拆分 + BGE 纯向量 | 73.3% | 0.8567 | 86.7% |

## 示例

### Q062

- 问题：如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？
- gold：lease_002_c09, lease_002_c02, lease_002_c03
- 识别到的方面：renewal, term, rent

| 方法 | Recall@5(all) | 首个相关排名 | top5 |
|---|---:|---:|---|
| hash 混合 + 同义词 | 否 | 1 | lease_002_c09, lease_002_c10, lease_002_c03, lease_002_c08, lease_002_c12 |
| BGE 纯向量 | 否 | 2 | lease_002_c04, lease_002_c03, lease_002_c09, lease_002_c05, lease_002_c07 |
| BGE 混合 + 同义词 | 否 | 1 | lease_002_c03, lease_002_c09, lease_002_c04, lease_002_c08, lease_002_c12 |
| 拆分 + hash 混合 | 是 | 1 | lease_002_c09, lease_002_c04, lease_002_c02, lease_002_c03, lease_002_c07 |
| 拆分 + BGE 混合 | 是 | 2 | lease_002_c04, lease_002_c09, lease_002_c03, lease_002_c02, lease_002_c07 |
| 拆分 + BGE 纯向量 | 否 | 2 | lease_002_c04, lease_002_c09, lease_002_c03, lease_002_c07 |

### Q082

- 问题：项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？
- gold：service_002_c07, service_002_c08
- 识别到的方面：confidentiality, ip

| 方法 | Recall@5(all) | 首个相关排名 | top5 |
|---|---:|---:|---|
| hash 混合 + 同义词 | 否 | 1 | service_002_c07, service_002_c05, service_002_c01, service_002_c12, service_002_c09 |
| BGE 纯向量 | 是 | 2 | service_002_c11, service_002_c08, service_002_c07, service_002_c09, service_002_c10 |
| BGE 混合 + 同义词 | 是 | 1 | service_002_c07, service_002_c11, service_002_c08, service_002_c09, service_002_c10 |
| 拆分 + hash 混合 | 是 | 1 | service_002_c07, service_002_c05, service_002_c08, service_002_c01 |
| 拆分 + BGE 混合 | 是 | 1 | service_002_c07, service_002_c08, service_002_c11 |
| 拆分 + BGE 纯向量 | 是 | 1 | service_002_c07, service_002_c08, service_002_c11 |

## 结论

- 原始多跳：拆分 + BGE 混合相对 BGE 混合 Recall@5(all) +0.0 pp，MRR +0.0000；
- 改写多跳：拆分 + BGE 混合相对 BGE 混合 Recall@5(all) +50.0 pp，MRR -0.0500；
- 改写多跳：拆分 + BGE 纯向量相对 BGE 纯向量 Recall@5(all) +10.0 pp；
- 拆分规则依赖领域词表，跨领域迁移需要替换词表；没有用 LLM 做拆分，成本和延迟更低。
