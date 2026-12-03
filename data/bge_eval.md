# ContractGuard 真实 Embedding 对比：hash vs BGE

## 配置

- hash：1024 维字符 n-gram，零依赖；
- BGE：`BAAI/bge-small-zh-v1.5`，512 维，查询侧加中文检索指令；
- 索引：360 条条款；Top-K=5；
- 原始问题：90 条可回答；改写问题：30 条；
- scoped：只在问题引用的合同内检索；global：全部条款检索。

## 原始问题（scoped）

| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|---:|
| hash 纯向量 | 98.9% | 91.1% | 0.9509 | 95.7% |
| BGE 纯向量 | 98.9% | 84.4% | 0.9322 | 92.0% |
| hash 混合 | 98.9% | 97.8% | 0.9889 | 98.3% |
| BGE 混合 | 100.0% | 95.6% | 0.9861 | 98.0% |
| hash 混合 + 同义词 | 100.0% | 98.9% | 1.0000 | 99.4% |
| BGE 混合 + 同义词 | 100.0% | 97.8% | 0.9889 | 98.9% |

## 原始问题（global）

| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|---:|
| hash 纯向量 | 58.9% | 36.7% | 0.3369 | 48.0% |
| BGE 纯向量 | 52.2% | 30.0% | 0.3189 | 40.2% |
| hash 混合 | 60.0% | 41.1% | 0.4367 | 49.8% |
| BGE 混合 | 60.0% | 40.0% | 0.4143 | 49.4% |
| hash 混合 + 同义词 | 57.8% | 37.8% | 0.4206 | 47.0% |
| BGE 混合 + 同义词 | 61.1% | 41.1% | 0.4093 | 50.4% |

## 改写问题（scoped）

| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|---:|
| hash 纯向量 | 76.7% | 36.7% | 0.4372 | 55.0% |
| BGE 纯向量 | 96.7% | 70.0% | 0.8233 | 85.6% |
| hash 混合 | 70.0% | 40.0% | 0.4889 | 54.4% |
| BGE 混合 | 90.0% | 60.0% | 0.6844 | 77.2% |
| hash 混合 + 同义词 | 70.0% | 40.0% | 0.5167 | 56.7% |
| BGE 混合 + 同义词 | 90.0% | 63.3% | 0.7178 | 78.3% |

## 改写问题按类型（BGE 混合 + 同义词）

| 类型 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |
|---|---:|---:|---:|---:|
| 事实型 | 100.0% | 100.0% | 0.7033 | 100.0% |
| 对比型 | 70.0% | 40.0% | 0.5167 | 55.0% |
| 多跳型 | 100.0% | 50.0% | 0.9333 | 80.0% |

## 成本

| 项目 | hash | BGE |
|---|---:|---:|
| 索引大小 | 2.04 MB | 1.91 MB |
| 平均查询延迟 | 0.99 ms | 8.18 ms |

## 示例

### Q013

- 改写：下单后多久能把货送到？
- gold：procurement_003_c04

| 方法 | Recall@5(all) | gold 排名 | top5 |
|---|---:|---:|---|
| hash 混合 + 同义词 | 否 | - | procurement_003_c09, procurement_003_c08, procurement_003_c03, procurement_003_c12, procurement_003_c05 |
| BGE 混合 + 同义词 | 是 | 3 | procurement_003_c03, procurement_003_c05, procurement_003_c04, procurement_003_c06, procurement_003_c08 |

### Q057

- 改写：service_007 和 service_008 对合作结束后资料多久不能外传，要求一样吗？
- gold：service_007_c08, service_008_c08

| 方法 | Recall@5(all) | gold 排名 | top5 |
|---|---:|---:|---|
| hash 混合 + 同义词 | 否 | - | service_008_c03, service_008_c02, service_008_c11, service_007_c02, service_008_c04 |
| BGE 混合 + 同义词 | 否 | - | service_008_c02, service_008_c05, service_007_c02, service_008_c06, service_008_c11 |

### Q082

- 改写：项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？
- gold：service_002_c07, service_002_c08

| 方法 | Recall@5(all) | gold 排名 | top5 |
|---|---:|---:|---|
| hash 混合 + 同义词 | 否 | 1 | service_002_c07, service_002_c05, service_002_c01, service_002_c12, service_002_c09 |
| BGE 混合 + 同义词 | 是 | 1 | service_002_c07, service_002_c11, service_002_c08, service_002_c09, service_002_c10 |

## 结论

- 原始 scoped：BGE 混合相对 hash 混合 Recall@5(all) 变化 -2.2 pp；
- 原始 global：变化 -1.1 pp；
- 改写 scoped：变化 +23.3 pp；
- 代价：BGE 索引 1.91 MB，平均查询延迟 8.18 ms（hash 为 0.99 ms）；
- 结论以实测为准；如果 BGE 只在改写集提升，说明它补的是语义泛化，而不是原题里的标题词匹配。
