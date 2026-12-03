# ContractGuard 改写题集评测

## 配置

- 30 条改写问题：事实型 / 对比型 / 多跳型各 10 条；
- 保留原 gold 条款，只去掉条款标题词、改成业务口语；
- scoped 检索，同一套 360 条条款索引；
- 选择性路由：对比题走 CE+RRF，其余走混合+同义词；
- 运行时间：46.4 秒（CPU）。

## 主结果

| 方法 | 原题 Recall@5(all) | 改写 Recall@5(all) | Δ | 原题 MRR | 改写 MRR | Δ |
|---|---:|---:|---:|---:|---:|---:|
| BM25 | 96.7% | 26.7% | -70.0 pp | 0.9500 | 0.4639 | -0.4861 |
| BM25 + 同义词 | 100.0% | 26.7% | -73.3 pp | 0.9667 | 0.4722 | -0.4945 |
| 混合 RRF | 93.3% | 40.0% | -53.3 pp | 0.9667 | 0.4889 | -0.4778 |
| 混合 + 同义词 | 96.7% | 40.0% | -56.7 pp | 1.0000 | 0.5167 | -0.4833 |
| 选择性路由（CE） | 100.0% | 40.0% | -60.0 pp | 1.0000 | 0.5883 | -0.4117 |

## 按问题类型

| 方法 | 类型 | 原题 Recall@5(all) | 改写 Recall@5(all) | 原题 MRR | 改写 MRR |
|---|---|---:|---:|---:|---:|
| BM25 + 同义词 | 事实型 | 100.0% | 50.0% | 0.9000 | 0.4500 |
| BM25 + 同义词 | 对比型 | 100.0% | 30.0% | 1.0000 | 0.3000 |
| BM25 + 同义词 | 多跳型 | 100.0% | 0.0% | 1.0000 | 0.6667 |
| 混合 + 同义词 | 事实型 | 100.0% | 70.0% | 1.0000 | 0.4833 |
| 混合 + 同义词 | 对比型 | 90.0% | 50.0% | 1.0000 | 0.3833 |
| 混合 + 同义词 | 多跳型 | 100.0% | 0.0% | 1.0000 | 0.6833 |
| 选择性路由（CE） | 事实型 | 100.0% | 70.0% | 1.0000 | 0.4833 |
| 选择性路由（CE） | 对比型 | 100.0% | 50.0% | 1.0000 | 0.5983 |
| 选择性路由（CE） | 多跳型 | 100.0% | 0.0% | 1.0000 | 0.6833 |

## 改写后失效的问题

| 方法 | 原问题 | 改写 | gold | 改写 top5 |
|---|---|---|---|---|
| BM25 | Q002 | 我每个月要付给房东多少钱？ | lease_002_c03 | lease_002_c02 |
| BM25 | Q004 | 房租最晚每个月几号交？ | lease_004_c03 | lease_004_c02 |
| BM25 | Q018 | 如果这批货被别的公司告侵权，谁来担责？ | procurement_008_c09 | procurement_008_c02, procurement_008_c04, procurement_008_c11, procurement_008_c01, procurement_008_c05 |
| BM25 | Q026 | 做出来的方案和代码最后归谁？ | service_006_c07 |  |
| BM25 | Q031 | lease_001 和 lease_002 每个月各交多少钱、最晚几号交？ | lease_001_c03, lease_002_c03 | lease_002_c02, lease_001_c02, lease_002_c09, lease_002_c12, lease_001_c12 |
| BM25 | Q035 | 如果一方没按约定做，最多要赔多少，lease_005 和 lease_006 一样吗？ | lease_005_c07, lease_006_c07 | lease_006_c08, lease_005_c08, lease_006_c05, lease_005_c05, lease_005_c09 |
| BM25 | Q038 | lease_008 和 lease_009 对合作结束后资料多久不能外传，要求一样吗？ | lease_008_c10, lease_009_c10 | lease_008_c02, lease_009_c02, lease_008_c09, lease_009_c06, lease_008_c12 |
| BM25 | Q041 | procurement_001 和 procurement_002 的货款怎么付、先付多少，有什么不同？ | procurement_001_c03, procurement_002_c03 | procurement_002_c08, procurement_001_c08, procurement_002_c09, procurement_001_c09, procurement_002_c02 |
| BM25 | Q048 | procurement_008 和 procurement_009 对合作结束后资料多久不能外传，要求一样吗？ | procurement_008_c10, procurement_009_c10 | procurement_008_c05, procurement_009_c05, procurement_008_c09, procurement_009_c09, procurement_008_c02 |
| BM25 | Q051 | service_001 和 service_002 各自负责做哪些事？ | service_001_c01, service_002_c01 | service_002_c03, service_002_c02, service_001_c03, service_001_c02, service_002_c11 |
| BM25 | Q057 | service_007 和 service_008 对合作结束后资料多久不能外传，要求一样吗？ | service_007_c08, service_008_c08 | service_008_c03, service_008_c02, service_007_c03, service_007_c02, service_008_c11 |
| BM25 | Q061 | 如果租客拖着不交房租，合同规定要承担什么后果？房东在哪些情况下能把合同收回去？ | lease_001_c07, lease_001_c08 | lease_001_c10, lease_001_c06, lease_001_c08, lease_001_c12, lease_001_c09 |
| BM25 | Q062 | 如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？ | lease_002_c09, lease_002_c02, lease_002_c03 | lease_002_c03, lease_002_c09, lease_002_c12, lease_002_c10, lease_002_c08 |
| BM25 | Q068 | 如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？ | lease_008_c09, lease_008_c02, lease_008_c03 | lease_008_c03, lease_008_c09, lease_008_c08, lease_008_c12, lease_008_c10 |
| BM25 | Q071 | 如果送来的货不合格，买方可以怎么处理？卖方要不要为此担责？ | procurement_001_c05, procurement_001_c07 | procurement_001_c08, procurement_001_c09, procurement_001_c05, procurement_001_c06, procurement_001_c03 |
| BM25 | Q072 | 如果卖方晚送到，要承担什么后果？什么情况下买方可以终止合同？ | procurement_002_c04, procurement_002_c07, procurement_002_c08 | procurement_002_c10, procurement_002_c08, procurement_002_c02, procurement_002_c11, procurement_002_c03 |
| BM25 | Q073 | 如果这批货被别的公司告侵权，卖方要承担什么责任？ | procurement_003_c09, procurement_003_c07 | procurement_003_c10, procurement_003_c07, procurement_003_c02, procurement_003_c04, procurement_003_c11 |
| BM25 | Q081 | 如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？ | service_001_c05, service_001_c09, service_001_c10 | service_001_c08, service_001_c05, service_001_c03, service_001_c02, service_001_c01 |
| BM25 | Q082 | 项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？ | service_002_c07, service_002_c08 | service_002_c07 |
| BM25 | Q087 | 如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？ | service_007_c05, service_007_c09, service_007_c10 | service_007_c08, service_007_c03, service_007_c02, service_007_c05, service_007_c01 |
| BM25 | Q090 | 项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？ | service_010_c07, service_010_c08 | service_010_c07 |
| BM25 + 同义词 | Q002 | 我每个月要付给房东多少钱？ | lease_002_c03 | lease_002_c02 |
| BM25 + 同义词 | Q004 | 房租最晚每个月几号交？ | lease_004_c03 | lease_004_c02 |
| BM25 + 同义词 | Q013 | 下单后多久能把货送到？ | procurement_003_c04 |  |
| BM25 + 同义词 | Q018 | 如果这批货被别的公司告侵权，谁来担责？ | procurement_008_c09 | procurement_008_c02, procurement_008_c04, procurement_008_c11, procurement_008_c01, procurement_008_c05 |
| BM25 + 同义词 | Q026 | 做出来的方案和代码最后归谁？ | service_006_c07 |  |
| BM25 + 同义词 | Q031 | lease_001 和 lease_002 每个月各交多少钱、最晚几号交？ | lease_001_c03, lease_002_c03 | lease_002_c02, lease_001_c02, lease_002_c09, lease_002_c12, lease_001_c12 |
| BM25 + 同义词 | Q035 | 如果一方没按约定做，最多要赔多少，lease_005 和 lease_006 一样吗？ | lease_005_c07, lease_006_c07 | lease_006_c08, lease_005_c08, lease_006_c05, lease_005_c05, lease_005_c09 |
| BM25 + 同义词 | Q038 | lease_008 和 lease_009 对合作结束后资料多久不能外传，要求一样吗？ | lease_008_c10, lease_009_c10 | lease_008_c02, lease_009_c02, lease_008_c09, lease_009_c06, lease_008_c12 |
| BM25 + 同义词 | Q041 | procurement_001 和 procurement_002 的货款怎么付、先付多少，有什么不同？ | procurement_001_c03, procurement_002_c03 | procurement_002_c08, procurement_001_c08, procurement_002_c09, procurement_001_c09, procurement_002_c02 |
| BM25 + 同义词 | Q048 | procurement_008 和 procurement_009 对合作结束后资料多久不能外传，要求一样吗？ | procurement_008_c10, procurement_009_c10 | procurement_008_c05, procurement_009_c05, procurement_008_c09, procurement_009_c09, procurement_008_c02 |
| BM25 + 同义词 | Q051 | service_001 和 service_002 各自负责做哪些事？ | service_001_c01, service_002_c01 | service_002_c03, service_002_c02, service_001_c03, service_001_c02, service_002_c11 |
| BM25 + 同义词 | Q057 | service_007 和 service_008 对合作结束后资料多久不能外传，要求一样吗？ | service_007_c08, service_008_c08 | service_008_c03, service_008_c02, service_007_c03, service_007_c02, service_008_c11 |
| BM25 + 同义词 | Q061 | 如果租客拖着不交房租，合同规定要承担什么后果？房东在哪些情况下能把合同收回去？ | lease_001_c07, lease_001_c08 | lease_001_c10, lease_001_c06, lease_001_c08, lease_001_c12, lease_001_c09 |
| BM25 + 同义词 | Q062 | 如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？ | lease_002_c09, lease_002_c02, lease_002_c03 | lease_002_c03, lease_002_c09, lease_002_c12, lease_002_c10, lease_002_c08 |
| BM25 + 同义词 | Q068 | 如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？ | lease_008_c09, lease_008_c02, lease_008_c03 | lease_008_c03, lease_008_c09, lease_008_c08, lease_008_c12, lease_008_c10 |
| BM25 + 同义词 | Q071 | 如果送来的货不合格，买方可以怎么处理？卖方要不要为此担责？ | procurement_001_c05, procurement_001_c07 | procurement_001_c08, procurement_001_c09, procurement_001_c05, procurement_001_c06, procurement_001_c03 |
| BM25 + 同义词 | Q072 | 如果卖方晚送到，要承担什么后果？什么情况下买方可以终止合同？ | procurement_002_c04, procurement_002_c07, procurement_002_c08 | procurement_002_c10, procurement_002_c08, procurement_002_c02, procurement_002_c11, procurement_002_c03 |
| BM25 + 同义词 | Q073 | 如果这批货被别的公司告侵权，卖方要承担什么责任？ | procurement_003_c09, procurement_003_c07 | procurement_003_c10, procurement_003_c07, procurement_003_c02, procurement_003_c04, procurement_003_c11 |
| BM25 + 同义词 | Q081 | 如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？ | service_001_c05, service_001_c09, service_001_c10 | service_001_c08, service_001_c10, service_001_c05, service_001_c03, service_001_c02 |
| BM25 + 同义词 | Q082 | 项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？ | service_002_c07, service_002_c08 | service_002_c07 |
| BM25 + 同义词 | Q087 | 如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？ | service_007_c05, service_007_c09, service_007_c10 | service_007_c08, service_007_c10, service_007_c03, service_007_c02, service_007_c05 |
| BM25 + 同义词 | Q090 | 项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？ | service_010_c07, service_010_c08 | service_010_c07 |
| 混合 RRF | Q018 | 如果这批货被别的公司告侵权，谁来担责？ | procurement_008_c09 | procurement_008_c04, procurement_008_c02, procurement_008_c11, procurement_008_c05, procurement_008_c01 |
| 混合 RRF | Q026 | 做出来的方案和代码最后归谁？ | service_006_c07 | service_006_c12, service_006_c05, service_006_c04, service_006_c03, service_006_c01 |
| 混合 RRF | Q038 | lease_008 和 lease_009 对合作结束后资料多久不能外传，要求一样吗？ | lease_008_c10, lease_009_c10 | lease_008_c02, lease_009_c02, lease_009_c06, lease_009_c09, lease_008_c09 |
| 混合 RRF | Q041 | procurement_001 和 procurement_002 的货款怎么付、先付多少，有什么不同？ | procurement_001_c03, procurement_002_c03 | procurement_001_c08, procurement_002_c08, procurement_001_c11, procurement_002_c11, procurement_002_c04 |
| 混合 RRF | Q048 | procurement_008 和 procurement_009 对合作结束后资料多久不能外传，要求一样吗？ | procurement_008_c10, procurement_009_c10 | procurement_009_c11, procurement_009_c05, procurement_009_c02, procurement_008_c02, procurement_009_c04 |
| 混合 RRF | Q051 | service_001 和 service_002 各自负责做哪些事？ | service_001_c01, service_002_c01 | service_002_c03, service_002_c02, service_001_c03, service_001_c02, service_002_c04 |
| 混合 RRF | Q061 | 如果租客拖着不交房租，合同规定要承担什么后果？房东在哪些情况下能把合同收回去？ | lease_001_c07, lease_001_c08 | lease_001_c10, lease_001_c12, lease_001_c08, lease_001_c06, lease_001_c09 |
| 混合 RRF | Q062 | 如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？ | lease_002_c09, lease_002_c02, lease_002_c03 | lease_002_c09, lease_002_c10, lease_002_c03, lease_002_c08, lease_002_c12 |
| 混合 RRF | Q068 | 如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？ | lease_008_c09, lease_008_c02, lease_008_c03 | lease_008_c08, lease_008_c09, lease_008_c03, lease_008_c10, lease_008_c12 |
| 混合 RRF | Q071 | 如果送来的货不合格，买方可以怎么处理？卖方要不要为此担责？ | procurement_001_c05, procurement_001_c07 | procurement_001_c08, procurement_001_c05, procurement_001_c06, procurement_001_c09, procurement_001_c03 |
| 混合 RRF | Q072 | 如果卖方晚送到，要承担什么后果？什么情况下买方可以终止合同？ | procurement_002_c04, procurement_002_c07, procurement_002_c08 | procurement_002_c10, procurement_002_c02, procurement_002_c08, procurement_002_c03, procurement_002_c11 |
| 混合 RRF | Q073 | 如果这批货被别的公司告侵权，卖方要承担什么责任？ | procurement_003_c09, procurement_003_c07 | procurement_003_c10, procurement_003_c01, procurement_003_c04, procurement_003_c02, procurement_003_c11 |
| 混合 RRF | Q081 | 如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？ | service_001_c05, service_001_c09, service_001_c10 | service_001_c05, service_001_c08, service_001_c02, service_001_c03, service_001_c04 |
| 混合 RRF | Q082 | 项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？ | service_002_c07, service_002_c08 | service_002_c07, service_002_c05, service_002_c01, service_002_c12, service_002_c09 |
| 混合 RRF | Q087 | 如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？ | service_007_c05, service_007_c09, service_007_c10 | service_007_c02, service_007_c03, service_007_c05, service_007_c08, service_007_c04 |
| 混合 RRF | Q090 | 项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？ | service_010_c07, service_010_c08 | service_010_c07, service_010_c05, service_010_c01, service_010_c12, service_010_c04 |
| 混合 + 同义词 | Q013 | 下单后多久能把货送到？ | procurement_003_c04 | procurement_003_c09, procurement_003_c08, procurement_003_c03, procurement_003_c12, procurement_003_c05 |
| 混合 + 同义词 | Q018 | 如果这批货被别的公司告侵权，谁来担责？ | procurement_008_c09 | procurement_008_c04, procurement_008_c02, procurement_008_c11, procurement_008_c05, procurement_008_c01 |
| 混合 + 同义词 | Q026 | 做出来的方案和代码最后归谁？ | service_006_c07 | service_006_c12, service_006_c05, service_006_c04, service_006_c03, service_006_c01 |
| 混合 + 同义词 | Q038 | lease_008 和 lease_009 对合作结束后资料多久不能外传，要求一样吗？ | lease_008_c10, lease_009_c10 | lease_008_c02, lease_009_c02, lease_009_c06, lease_009_c09, lease_008_c09 |
| 混合 + 同义词 | Q041 | procurement_001 和 procurement_002 的货款怎么付、先付多少，有什么不同？ | procurement_001_c03, procurement_002_c03 | procurement_001_c08, procurement_002_c08, procurement_001_c11, procurement_002_c11, procurement_002_c04 |
| 混合 + 同义词 | Q048 | procurement_008 和 procurement_009 对合作结束后资料多久不能外传，要求一样吗？ | procurement_008_c10, procurement_009_c10 | procurement_009_c11, procurement_009_c05, procurement_009_c02, procurement_008_c02, procurement_009_c04 |
| 混合 + 同义词 | Q051 | service_001 和 service_002 各自负责做哪些事？ | service_001_c01, service_002_c01 | service_002_c03, service_002_c02, service_001_c03, service_001_c02, service_002_c04 |
| 混合 + 同义词 | Q061 | 如果租客拖着不交房租，合同规定要承担什么后果？房东在哪些情况下能把合同收回去？ | lease_001_c07, lease_001_c08 | lease_001_c10, lease_001_c12, lease_001_c08, lease_001_c06, lease_001_c09 |
| 混合 + 同义词 | Q062 | 如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？ | lease_002_c09, lease_002_c02, lease_002_c03 | lease_002_c09, lease_002_c10, lease_002_c03, lease_002_c08, lease_002_c12 |
| 混合 + 同义词 | Q068 | 如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？ | lease_008_c09, lease_008_c02, lease_008_c03 | lease_008_c08, lease_008_c09, lease_008_c03, lease_008_c10, lease_008_c12 |
| 混合 + 同义词 | Q071 | 如果送来的货不合格，买方可以怎么处理？卖方要不要为此担责？ | procurement_001_c05, procurement_001_c07 | procurement_001_c08, procurement_001_c05, procurement_001_c06, procurement_001_c09, procurement_001_c03 |
| 混合 + 同义词 | Q072 | 如果卖方晚送到，要承担什么后果？什么情况下买方可以终止合同？ | procurement_002_c04, procurement_002_c07, procurement_002_c08 | procurement_002_c08, procurement_002_c10, procurement_002_c02, procurement_002_c03, procurement_002_c11 |
| 混合 + 同义词 | Q073 | 如果这批货被别的公司告侵权，卖方要承担什么责任？ | procurement_003_c09, procurement_003_c07 | procurement_003_c10, procurement_003_c01, procurement_003_c04, procurement_003_c02, procurement_003_c11 |
| 混合 + 同义词 | Q081 | 如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？ | service_001_c05, service_001_c09, service_001_c10 | service_001_c05, service_001_c08, service_001_c10, service_001_c02, service_001_c04 |
| 混合 + 同义词 | Q082 | 项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？ | service_002_c07, service_002_c08 | service_002_c07, service_002_c05, service_002_c01, service_002_c12, service_002_c09 |
| 混合 + 同义词 | Q087 | 如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？ | service_007_c05, service_007_c09, service_007_c10 | service_007_c02, service_007_c05, service_007_c03, service_007_c08, service_007_c10 |
| 混合 + 同义词 | Q090 | 项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？ | service_010_c07, service_010_c08 | service_010_c07, service_010_c05, service_010_c01, service_010_c12, service_010_c04 |
| 选择性路由（CE） | Q013 | 下单后多久能把货送到？ | procurement_003_c04 | procurement_003_c09, procurement_003_c08, procurement_003_c03, procurement_003_c12, procurement_003_c05 |
| 选择性路由（CE） | Q018 | 如果这批货被别的公司告侵权，谁来担责？ | procurement_008_c09 | procurement_008_c04, procurement_008_c02, procurement_008_c11, procurement_008_c05, procurement_008_c01 |
| 选择性路由（CE） | Q026 | 做出来的方案和代码最后归谁？ | service_006_c07 | service_006_c12, service_006_c05, service_006_c04, service_006_c03, service_006_c01 |
| 选择性路由（CE） | Q038 | lease_008 和 lease_009 对合作结束后资料多久不能外传，要求一样吗？ | lease_008_c10, lease_009_c10 | lease_008_c02, lease_009_c02, lease_009_c09, lease_008_c10, lease_008_c09 |
| 选择性路由（CE） | Q041 | procurement_001 和 procurement_002 的货款怎么付、先付多少，有什么不同？ | procurement_001_c03, procurement_002_c03 | procurement_001_c02, procurement_002_c04, procurement_001_c11, procurement_002_c02, procurement_002_c03 |
| 选择性路由（CE） | Q048 | procurement_008 和 procurement_009 对合作结束后资料多久不能外传，要求一样吗？ | procurement_008_c10, procurement_009_c10 | procurement_009_c04, procurement_009_c05, procurement_009_c10, procurement_009_c09, procurement_008_c04 |
| 选择性路由（CE） | Q051 | service_001 和 service_002 各自负责做哪些事？ | service_001_c01, service_002_c01 | service_002_c06, service_002_c01, service_002_c02, service_001_c02, service_001_c06 |
| 选择性路由（CE） | Q057 | service_007 和 service_008 对合作结束后资料多久不能外传，要求一样吗？ | service_007_c08, service_008_c08 | service_008_c02, service_007_c02, service_008_c11, service_007_c11, service_008_c08 |
| 选择性路由（CE） | Q061 | 如果租客拖着不交房租，合同规定要承担什么后果？房东在哪些情况下能把合同收回去？ | lease_001_c07, lease_001_c08 | lease_001_c10, lease_001_c12, lease_001_c08, lease_001_c06, lease_001_c09 |
| 选择性路由（CE） | Q062 | 如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？ | lease_002_c09, lease_002_c02, lease_002_c03 | lease_002_c09, lease_002_c10, lease_002_c03, lease_002_c08, lease_002_c12 |
| 选择性路由（CE） | Q068 | 如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？ | lease_008_c09, lease_008_c02, lease_008_c03 | lease_008_c08, lease_008_c09, lease_008_c03, lease_008_c10, lease_008_c12 |
| 选择性路由（CE） | Q071 | 如果送来的货不合格，买方可以怎么处理？卖方要不要为此担责？ | procurement_001_c05, procurement_001_c07 | procurement_001_c08, procurement_001_c05, procurement_001_c06, procurement_001_c09, procurement_001_c03 |
| 选择性路由（CE） | Q072 | 如果卖方晚送到，要承担什么后果？什么情况下买方可以终止合同？ | procurement_002_c04, procurement_002_c07, procurement_002_c08 | procurement_002_c08, procurement_002_c10, procurement_002_c02, procurement_002_c03, procurement_002_c11 |
| 选择性路由（CE） | Q073 | 如果这批货被别的公司告侵权，卖方要承担什么责任？ | procurement_003_c09, procurement_003_c07 | procurement_003_c10, procurement_003_c01, procurement_003_c04, procurement_003_c02, procurement_003_c11 |
| 选择性路由（CE） | Q081 | 如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？ | service_001_c05, service_001_c09, service_001_c10 | service_001_c05, service_001_c08, service_001_c10, service_001_c02, service_001_c04 |
| 选择性路由（CE） | Q082 | 项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？ | service_002_c07, service_002_c08 | service_002_c07, service_002_c05, service_002_c01, service_002_c12, service_002_c09 |
| 选择性路由（CE） | Q087 | 如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？ | service_007_c05, service_007_c09, service_007_c10 | service_007_c02, service_007_c05, service_007_c03, service_007_c08, service_007_c10 |
| 选择性路由（CE） | Q090 | 项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？ | service_010_c07, service_010_c08 | service_010_c07, service_010_c05, service_010_c01, service_010_c12, service_010_c04 |

## 示例

### Q002

- 原问题：每月租金是多少？
- 改写：我每个月要付给房东多少钱？
- gold：lease_002_c03

| 方法 | Recall@5(all) | gold 排名 | top5 |
|---|---:|---:|---|
| BM25 | 否 | - | lease_002_c02 |
| BM25 + 同义词 | 否 | - | lease_002_c02 |
| 混合 + 同义词 | 是 | 4 | lease_002_c02, lease_002_c04, lease_002_c01, lease_002_c03, lease_002_c05 |
| 选择性路由（CE） | 是 | 4 | lease_002_c02, lease_002_c04, lease_002_c01, lease_002_c03, lease_002_c05 |

### Q013

- 原问题：交货周期是多少天？
- 改写：下单后多久能把货送到？
- gold：procurement_003_c04

| 方法 | Recall@5(all) | gold 排名 | top5 |
|---|---:|---:|---|
| BM25 | 否 | - |  |
| BM25 + 同义词 | 否 | - |  |
| 混合 + 同义词 | 否 | - | procurement_003_c09, procurement_003_c08, procurement_003_c03, procurement_003_c12, procurement_003_c05 |
| 选择性路由（CE） | 否 | - | procurement_003_c09, procurement_003_c08, procurement_003_c03, procurement_003_c12, procurement_003_c05 |

### Q057

- 原问题：对比 service_007 和 service_008 在「保密期限」上的约定有什么差异？
- 改写：service_007 和 service_008 对合作结束后资料多久不能外传，要求一样吗？
- gold：service_007_c08, service_008_c08

| 方法 | Recall@5(all) | gold 排名 | top5 |
|---|---:|---:|---|
| BM25 | 否 | - | service_008_c03, service_008_c02, service_007_c03, service_007_c02, service_008_c11 |
| BM25 + 同义词 | 否 | - | service_008_c03, service_008_c02, service_007_c03, service_007_c02, service_008_c11 |
| 混合 + 同义词 | 否 | - | service_008_c03, service_008_c02, service_008_c11, service_007_c02, service_008_c04 |
| 选择性路由（CE） | 否 | 5 | service_008_c02, service_007_c02, service_008_c11, service_007_c11, service_008_c08 |

## 结论

- BM25+同义词在改写集上 Recall@5(all) 变化 -73.3 pp，混合+同义词 -56.7 pp，选择性路由 -60.0 pp；
- 原题高分有一部分来自问题复用了条款标题词，改写集给出了更接近真实用户问法的估计；
- 改写集规模只有 30 条，结论用于方向判断，不替代更大规模的人工评测。
