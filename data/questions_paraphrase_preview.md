# ContractGuard 改写问题集

30 条问题保留原 gold 条款，去掉条款标题词，改用业务口语问法。

| ID | 原问题 | 改写 | 类型 | gold |
|---|---|---|---|---|
| P001 | 每月租金是多少？ | 我每个月要付给房东多少钱？ | factoid | lease_002_c03 |
| P002 | 租金应在每月几日前支付？ | 房租最晚每个月几号交？ | factoid | lease_004_c03 |
| P003 | 提前解除合同需要提前多少天通知？ | 如果我想提前退租，要提前多久跟对方打招呼？ | factoid | lease_007_c08 |
| P004 | 保密义务持续多久？ | 合作结束后，对方的内部资料还得继续不外传多久？ | factoid | lease_009_c10 |
| P005 | 预付款比例是多少？ | 签完合同先付总价的百分之几？ | factoid | procurement_002_c03 |
| P006 | 交货周期是多少天？ | 下单后多久能把货送到？ | factoid | procurement_003_c04 |
| P007 | 质保期是多长时间？ | 东西坏了，对方免费修多久？ | factoid | procurement_005_c06 |
| P008 | 货物侵犯第三方知识产权时由谁承担责任？ | 如果这批货被别的公司告侵权，谁来担责？ | factoid | procurement_008_c09 |
| P009 | 每月服务费是多少？ | 每个月要给服务商多少钱？ | factoid | service_003_c03 |
| P010 | 交付成果的知识产权归谁？ | 做出来的方案和代码最后归谁？ | factoid | service_006_c07 |
| P011 | 对比 lease_001 和 lease_002 在「租金及支付方式」上的约定有什么差异？ | lease_001 和 lease_002 每个月各交多少钱、最晚几号交？ | comparison | lease_001_c03, lease_002_c03 |
| P012 | 对比 lease_005 和 lease_006 在「违约责任与赔偿上限」上的约定有什么差异？ | 如果一方没按约定做，最多要赔多少，lease_005 和 lease_006 一样吗？ | comparison | lease_005_c07, lease_006_c07 |
| P013 | 对比 lease_008 和 lease_009 在「保密期限」上的约定有什么差异？ | lease_008 和 lease_009 对合作结束后资料多久不能外传，要求一样吗？ | comparison | lease_008_c10, lease_009_c10 |
| P014 | 对比 procurement_001 和 procurement_002 在「付款方式」上的约定有什么差异？ | procurement_001 和 procurement_002 的货款怎么付、先付多少，有什么不同？ | comparison | procurement_001_c03, procurement_002_c03 |
| P015 | 对比 procurement_004 和 procurement_005 在「质保期」上的约定有什么差异？ | procurement_004 和 procurement_005 对东西坏了免费修多久，约定有什么不同？ | comparison | procurement_004_c06, procurement_005_c06 |
| P016 | 对比 procurement_008 和 procurement_009 在「保密期限」上的约定有什么差异？ | procurement_008 和 procurement_009 对合作结束后资料多久不能外传，要求一样吗？ | comparison | procurement_008_c10, procurement_009_c10 |
| P017 | 对比 service_001 和 service_002 在「服务范围」上的约定有什么差异？ | service_001 和 service_002 各自负责做哪些事？ | comparison | service_001_c01, service_002_c01 |
| P018 | 对比 service_004 和 service_005 在「付款账期」上的约定有什么差异？ | service_004 和 service_005 收到发票后多久必须打款？ | comparison | service_004_c04, service_005_c04 |
| P019 | 对比 service_007 和 service_008 在「保密期限」上的约定有什么差异？ | service_007 和 service_008 对合作结束后资料多久不能外传，要求一样吗？ | comparison | service_007_c08, service_008_c08 |
| P020 | 对比 service_009 和 service_010 在「合同解除条件」上的约定有什么差异？ | service_009 和 service_010 在什么情况下可以提前结束合作？ | comparison | service_009_c10, service_010_c10 |
| P021 | 如果乙方逾期支付租金，合同约定的违约责任是什么？甲方在什么情况下可以解除合同？ | 如果租客拖着不交房租，合同规定要承担什么后果？房东在哪些情况下能把合同收回去？ | multi_hop | lease_001_c07, lease_001_c08 |
| P022 | 如果合同自动续约，续约后的期限和租金如何确定？ | 如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？ | multi_hop | lease_002_c09, lease_002_c02, lease_002_c03 |
| P023 | 如果合同自动续约，续约后的期限和租金如何确定？ | 如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？ | multi_hop | lease_008_c09, lease_008_c02, lease_008_c03 |
| P024 | 如果货物验收不合格，甲方可以采取哪些措施？乙方是否承担违约责任？ | 如果送来的货不合格，买方可以怎么处理？卖方要不要为此担责？ | multi_hop | procurement_001_c05, procurement_001_c07 |
| P025 | 如果乙方逾期交货，违约责任是什么？合同解除条款如何约定？ | 如果卖方晚送到，要承担什么后果？什么情况下买方可以终止合同？ | multi_hop | procurement_002_c04, procurement_002_c07, procurement_002_c08 |
| P026 | 如果货物侵犯第三方知识产权，乙方需要承担什么责任？ | 如果这批货被别的公司告侵权，卖方要承担什么责任？ | multi_hop | procurement_003_c09, procurement_003_c07 |
| P027 | 如果服务未达到 SLA，乙方承担什么责任？合同解除条款如何约定？ | 如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？ | multi_hop | service_001_c05, service_001_c09, service_001_c10 |
| P028 | 乙方为项目开发的交付成果知识产权归谁？保密义务是否继续有效？ | 项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？ | multi_hop | service_002_c07, service_002_c08 |
| P029 | 如果服务未达到 SLA，乙方承担什么责任？合同解除条款如何约定？ | 如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？ | multi_hop | service_007_c05, service_007_c09, service_007_c10 |
| P030 | 乙方为项目开发的交付成果知识产权归谁？保密义务是否继续有效？ | 项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？ | multi_hop | service_010_c07, service_010_c08 |
