"""生成 ContractGuard 合成合同与 120 条评测问题。

输出：
  data/contracts/*.md
  data/contracts.json
  data/questions.json
  data/questions_preview.md
  data/dataset_stats.json

设计原则：
1. 30 份合成合同，租赁 / 采购 / 服务各 10 份；
2. 每份合同 12 条条款，条款 ID 稳定；
3. 120 条问题，事实型 / 对比型 / 多跳型 / 无答案型各 30 条；
4. 所有 gold_clause_ids 必须指向真实条款；
5. 标签与问题只依赖合成数据，不包含任何真实企业或个人信息。
"""

from __future__ import annotations

import calendar
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CONTRACT_DIR = DATA / "contracts"
SEED = 20261123


# ---------------------------------------------------------------- 工具

def money(value: float) -> str:
    return f"{value:,.2f}"


def add_months(date_str: str, months: int) -> str:
    year, month, day = (int(item) for item in date_str.split("-"))
    total = month - 1 + months
    year += total // 12
    month = total % 12 + 1
    day = min(day, calendar.monthrange(year, month)[1])
    return f"{year:04d}-{month:02d}-{day:02d}"


def sign_date_for(index: int) -> str:
    month = (index % 12) + 1
    day = min(28, 3 + index)
    return f"2026-{month:02d}-{day:02d}"


# ---------------------------------------------------------------- 合同规格

LEASE_PARTIES_A = [
    "上海启明设备租赁有限公司",
    "上海恒达办公设备有限公司",
    "上海云帆科技有限公司",
    "上海城建机械有限公司",
    "上海视讯科技有限公司",
    "上海仓储设备有限公司",
    "上海精测仪器有限公司",
    "上海远达运输有限公司",
    "上海舒适环境工程有限公司",
    "上海康泰医疗设备有限公司",
]
LEASE_PARTIES_B = [
    "上海智造精密制造有限公司",
    "上海数联信息技术有限公司",
    "上海建工第三工程有限公司",
    "上海汇智咨询有限公司",
    "上海优品供应链有限公司",
    "上海生物医药研究院",
    "上海速达物流有限公司",
    "上海恒温仓储有限公司",
    "上海仁和医院管理有限公司",
    "上海海卓生物科技有限公司",
]

LEASE_SPECS = [
    dict(title="高精度数控机床租赁合同", equipment="高精度数控机床", model="CNC-850", qty=2,
         monthly_rent=48000, deposit=96000, months=12, pay_days=15, late_rate="万分之五",
         cap=True, unilateral=False, auto_renew=True, perpetual_conf=False, jurisdiction="甲方",
         maintenance_mode="split", start="2026-01-01", delivery_date="2025-12-25", accept_days=5,
         notice_days=30, location="上海市浦东新区张江路 88 号"),
    dict(title="办公电脑租赁合同", equipment="商用笔记本电脑", model="ThinkPad X1", qty=50,
         monthly_rent=25000, deposit=50000, months=24, pay_days=30, late_rate="万分之三",
         cap=False, unilateral=True, auto_renew=False, perpetual_conf=True, jurisdiction="甲方",
         maintenance_mode="split", start="2026-02-01", delivery_date="2026-01-25", accept_days=3,
         notice_days=30, location="上海市徐汇区漕溪北路 100 号"),
    dict(title="服务器租赁合同", equipment="机架式服务器", model="RX-730", qty=10,
         monthly_rent=36000, deposit=72000, months=12, pay_days=20, late_rate="万分之五",
         cap=True, unilateral=False, auto_renew=False, perpetual_conf=False, jurisdiction="乙方",
         maintenance_mode="lessor", start="2026-03-01", delivery_date="2026-02-20", accept_days=5,
         notice_days=60, location="上海市闵行区紫竹路 200 号"),
    dict(title="工程机械租赁合同", equipment="液压挖掘机", model="CAT-320", qty=1,
         monthly_rent=58000, deposit=116000, months=6, pay_days=10, late_rate="万分之八",
         cap=False, unilateral=True, auto_renew=False, perpetual_conf=True, jurisdiction="甲方",
         maintenance_mode="lessee", start="2026-04-01", delivery_date="2026-03-25", accept_days=3,
         notice_days=15, location="上海市宝山区沪太路 500 号"),
    dict(title="会议设备租赁合同", equipment="视频会议终端", model="MX-900", qty=5,
         monthly_rent=12000, deposit=24000, months=12, pay_days=25, late_rate="万分之三",
         cap=True, unilateral=False, auto_renew=True, perpetual_conf=False, jurisdiction="乙方",
         maintenance_mode="split", start="2026-05-01", delivery_date="2026-04-25", accept_days=3,
         notice_days=30, location="上海市静安区南京西路 300 号"),
    dict(title="仓储货架租赁合同", equipment="重型仓储货架", model="SR-200", qty=100,
         monthly_rent=18000, deposit=36000, months=24, pay_days=30, late_rate="万分之五",
         cap=True, unilateral=False, auto_renew=False, perpetual_conf=True, jurisdiction="甲方",
         maintenance_mode="lessor", start="2026-06-01", delivery_date="2026-05-25", accept_days=5,
         notice_days=60, location="上海市嘉定区胜辛路 600 号"),
    dict(title="检测仪器租赁合同", equipment="精密检测仪", model="IN-500", qty=3,
         monthly_rent=22000, deposit=44000, months=12, pay_days=15, late_rate="万分之四",
         cap=False, unilateral=True, auto_renew=True, perpetual_conf=False, jurisdiction="乙方",
         maintenance_mode="lessee", start="2026-07-01", delivery_date="2026-06-25", accept_days=5,
         notice_days=30, location="上海市松江区莘砖公路 700 号"),
    dict(title="运输车辆租赁合同", equipment="厢式运输车", model="VH-100", qty=2,
         monthly_rent=30000, deposit=60000, months=18, pay_days=20, late_rate="万分之六",
         cap=True, unilateral=False, auto_renew=False, perpetual_conf=False, jurisdiction="甲方",
         maintenance_mode="split", start="2026-08-01", delivery_date="2026-07-25", accept_days=3,
         notice_days=30, location="上海市青浦区华新镇 800 号"),
    dict(title="空调设备租赁合同", equipment="商用中央空调", model="AC-300", qty=20,
         monthly_rent=15000, deposit=30000, months=12, pay_days=25, late_rate="万分之三",
         cap=True, unilateral=False, auto_renew=True, perpetual_conf=True, jurisdiction="乙方",
         maintenance_mode="lessor", start="2026-09-01", delivery_date="2026-08-25", accept_days=5,
         notice_days=30, location="上海市杨浦区国定路 900 号"),
    dict(title="医疗设备租赁合同", equipment="医用影像设备", model="MD-200", qty=2,
         monthly_rent=45000, deposit=90000, months=12, pay_days=30, late_rate="万分之五",
         cap=False, unilateral=True, auto_renew=False, perpetual_conf=False, jurisdiction="甲方",
         maintenance_mode="split", start="2026-10-01", delivery_date="2026-09-25", accept_days=5,
         notice_days=60, location="上海市黄浦区瑞金路 1000 号"),
]

PROCUREMENT_PARTIES_A = [
    "上海云帆科技有限公司",
    "上海恒达办公家具有限公司",
    "上海数联信息技术有限公司",
    "上海优品供应链有限公司",
    "上海安视安防科技有限公司",
    "上海博远实验器材有限公司",
    "上海软信软件有限公司",
    "上海包装之家有限公司",
    "上海精工制造有限公司",
    "上海安盾劳保用品有限公司",
]
PROCUREMENT_PARTIES_B = [
    "上海智造精密制造有限公司",
    "上海汇智咨询有限公司",
    "上海建工第三工程有限公司",
    "上海生物医药研究院",
    "上海恒温仓储有限公司",
    "上海仁和医院管理有限公司",
    "上海速达物流有限公司",
    "上海联创电子有限公司",
    "上海海卓生物科技有限公司",
    "上海启明设备租赁有限公司",
]

PROCUREMENT_SPECS = [
    dict(title="工业服务器采购合同", goods="工业级服务器", model="RX-730", qty=20, unit_price=32000,
         prepay=30, pay_days=30, delivery_days=45, accept_days=10, warranty_months=36,
         late_rate="万分之三", cap=False, ip_scope="全部损失", perpetual_conf=True,
         price_change=False, jurisdiction="甲方", notice_days=30, location="上海市浦东新区张江路 88 号"),
    dict(title="办公家具采购合同", goods="人体工学办公椅", model="CH-200", qty=200, unit_price=1200,
         prepay=50, pay_days=15, delivery_days=30, accept_days=5, warranty_months=24,
         late_rate="万分之五", cap=True, ip_scope="直接损失", perpetual_conf=False,
         price_change=False, jurisdiction="乙方", notice_days=30, location="上海市徐汇区漕溪北路 100 号"),
    dict(title="网络设备采购合同", goods="万兆交换机", model="SW-800", qty=30, unit_price=8500,
         prepay=20, pay_days=45, delivery_days=60, accept_days=10, warranty_months=36,
         late_rate="万分之三", cap=True, ip_scope="直接损失", perpetual_conf=False,
         price_change=True, jurisdiction="甲方", notice_days=60, location="上海市闵行区紫竹路 200 号"),
    dict(title="原材料采购合同", goods="工业铝型材", model="AL-6063", qty=1000, unit_price=85,
         prepay=60, pay_days=30, delivery_days=20, accept_days=7, warranty_months=6,
         late_rate="万分之五", cap=False, ip_scope="全部损失", perpetual_conf=True,
         price_change=True, jurisdiction="甲方", notice_days=30, location="上海市宝山区沪太路 500 号"),
    dict(title="安防监控采购合同", goods="高清网络摄像机", model="CAM-400", qty=50, unit_price=2600,
         prepay=30, pay_days=30, delivery_days=40, accept_days=10, warranty_months=24,
         late_rate="万分之四", cap=True, ip_scope="直接损失", perpetual_conf=False,
         price_change=False, jurisdiction="乙方", notice_days=30, location="上海市静安区南京西路 300 号"),
    dict(title="实验室耗材采购合同", goods="一次性实验耗材", model="LAB-100", qty=500, unit_price=120,
         prepay=40, pay_days=20, delivery_days=15, accept_days=5, warranty_months=6,
         late_rate="万分之五", cap=True, ip_scope="直接损失", perpetual_conf=False,
         price_change=True, jurisdiction="甲方", notice_days=15, location="上海市嘉定区胜辛路 600 号"),
    dict(title="软件许可采购合同", goods="数据分析软件许可", model="DA-2026", qty=100, unit_price=1500,
         prepay=70, pay_days=20, delivery_days=10, accept_days=5, warranty_months=12,
         late_rate="万分之三", cap=False, ip_scope="全部损失", perpetual_conf=True,
         price_change=False, jurisdiction="甲方", notice_days=30, location="上海市松江区莘砖公路 700 号"),
    dict(title="包装材料采购合同", goods="环保包装纸箱", model="BOX-60", qty=10000, unit_price=3.5,
         prepay=30, pay_days=30, delivery_days=25, accept_days=7, warranty_months=6,
         late_rate="万分之四", cap=True, ip_scope="直接损失", perpetual_conf=False,
         price_change=True, jurisdiction="乙方", notice_days=30, location="上海市青浦区华新镇 800 号"),
    dict(title="生产设备采购合同", goods="自动化装配线", model="LINE-900", qty=5, unit_price=180000,
         prepay=40, pay_days=30, delivery_days=90, accept_days=15, warranty_months=36,
         late_rate="万分之三", cap=False, ip_scope="全部损失", perpetual_conf=True,
         price_change=False, jurisdiction="甲方", notice_days=60, location="上海市杨浦区国定路 900 号"),
    dict(title="劳保用品采购合同", goods="防护手套和护目镜", model="PPE-10", qty=2000, unit_price=45,
         prepay=20, pay_days=30, delivery_days=15, accept_days=5, warranty_months=6,
         late_rate="万分之五", cap=True, ip_scope="直接损失", perpetual_conf=False,
         price_change=False, jurisdiction="乙方", notice_days=15, location="上海市黄浦区瑞金路 1000 号"),
]

SERVICE_PARTIES_A = [
    "上海云帆科技有限公司",
    "上海数联信息技术有限公司",
    "上海蓝湖数据服务有限公司",
    "上海安视安全服务有限公司",
    "上海优品客服服务有限公司",
    "上海软信软件开发有限公司",
    "上海精测设备服务有限公司",
    "上海译达翻译有限公司",
    "上海会通会务有限公司",
    "上海速达物流有限公司",
]
SERVICE_PARTIES_B = [
    "上海智造精密制造有限公司",
    "上海生物医药研究院",
    "上海建工第三工程有限公司",
    "上海仁和医院管理有限公司",
    "上海优品供应链有限公司",
    "上海联创电子有限公司",
    "上海恒温仓储有限公司",
    "上海汇智咨询有限公司",
    "上海海卓生物科技有限公司",
    "上海启明新能源有限公司",
]

SERVICE_SPECS = [
    dict(title="财务系统运维服务合同", scope="财务系统日常运维、故障处理和月度巡检",
         months=12, monthly_fee=60000, pay_days=20, sla="99.9%", response_hours=4,
         cap=True, ip_owner="甲方", perpetual_conf=True, unilateral=False, auto_renew=True,
         jurisdiction="甲方", notice_days=60, location="上海市浦东新区张江路 88 号"),
    dict(title="数据标注服务合同", scope="文本分类、实体识别和图像框选标注",
         months=9, monthly_fee=45000, pay_days=30, sla="99.5%", response_hours=8,
         cap=False, ip_owner="甲方", perpetual_conf=True, unilateral=True, auto_renew=False,
         jurisdiction="乙方", notice_days=30, location="上海市徐汇区漕溪北路 100 号"),
    dict(title="云资源托管服务合同", scope="云主机、对象存储和网络托管",
         months=12, monthly_fee=80000, pay_days=15, sla="99.95%", response_hours=2,
         cap=True, ip_owner="甲方", perpetual_conf=False, unilateral=False, auto_renew=True,
         jurisdiction="甲方", notice_days=60, location="上海市闵行区紫竹路 200 号"),
    dict(title="网络安全评估服务合同", scope="渗透测试、漏洞扫描和安全整改建议",
         months=6, monthly_fee=35000, pay_days=30, sla="99.0%", response_hours=8,
         cap=False, ip_owner="甲方", perpetual_conf=True, unilateral=False, auto_renew=False,
         jurisdiction="乙方", notice_days=30, location="上海市宝山区沪太路 500 号"),
    dict(title="客服外包服务合同", scope="在线客服、工单处理和客户回访",
         months=12, monthly_fee=50000, pay_days=45, sla="99.5%", response_hours=4,
         cap=True, ip_owner="甲方", perpetual_conf=False, unilateral=True, auto_renew=False,
         jurisdiction="甲方", notice_days=30, location="上海市静安区南京西路 300 号"),
    dict(title="软件开发服务合同", scope="合同管理系统需求分析、开发和上线支持",
         months=9, monthly_fee=120000, pay_days=30, sla="99.0%", response_hours=4,
         cap=False, ip_owner="甲方", perpetual_conf=True, unilateral=False, auto_renew=False,
         jurisdiction="乙方", notice_days=60, location="上海市嘉定区胜辛路 600 号"),
    dict(title="设备维保服务合同", scope="机房空调和 UPS 的季度保养与故障维修",
         months=12, monthly_fee=28000, pay_days=20, sla="99.9%", response_hours=4,
         cap=True, ip_owner="乙方", perpetual_conf=False, unilateral=False, auto_renew=True,
         jurisdiction="甲方", notice_days=30, location="上海市松江区莘砖公路 700 号"),
    dict(title="翻译服务合同", scope="技术文档中英互译和术语校对",
         months=6, monthly_fee=20000, pay_days=30, sla="98.0%", response_hours=12,
         cap=True, ip_owner="甲方", perpetual_conf=True, unilateral=False, auto_renew=False,
         jurisdiction="乙方", notice_days=15, location="上海市青浦区华新镇 800 号"),
    dict(title="会议会务服务合同", scope="年度客户大会的场地、接待和物料服务",
         months=3, monthly_fee=40000, pay_days=15, sla="99.0%", response_hours=2,
         cap=False, ip_owner="甲方", perpetual_conf=False, unilateral=True, auto_renew=False,
         jurisdiction="甲方", notice_days=15, location="上海市杨浦区国定路 900 号"),
    dict(title="物流配送服务合同", scope="华东区域仓储到门店的日常配送",
         months=12, monthly_fee=55000, pay_days=30, sla="99.5%", response_hours=4,
         cap=True, ip_owner="乙方", perpetual_conf=False, unilateral=False, auto_renew=True,
         jurisdiction="乙方", notice_days=30, location="上海市黄浦区瑞金路 1000 号"),
]


# ---------------------------------------------------------------- 条款构建

def add_clause(clauses, contract_id, number, heading, text, risks=None):
    clauses.append({
        "id": f"{contract_id}_c{number:02d}",
        "number": number,
        "no": f"第 {number} 条",
        "heading": heading,
        "text": " ".join(text.split()),
        "risk_labels": risks or [],
        "page": None,
    })


def build_lease(index: int, spec: dict, party_a: str, party_b: str) -> dict:
    contract_id = f"lease_{index:03d}"
    clauses = []
    end = add_months(spec["start"], spec["months"])

    add_clause(clauses, contract_id, 1, "租赁标的",
               f"甲方将{spec['equipment']}（型号：{spec['model']}，数量：{spec['qty']} 台）"
               f"出租给乙方使用，交付地点为{spec['location']}。")
    add_clause(clauses, contract_id, 2, "租赁期限",
               f"租赁期限为 {spec['months']} 个月，自 {spec['start']} 起至 {end} 止。")
    add_clause(clauses, contract_id, 3, "租金及支付方式",
               f"每月租金为人民币 {money(spec['monthly_rent'])} 元（含税）。"
               f"乙方应于每月 {spec['pay_days']} 日前以银行转账方式支付当月租金。",
               ["payment_terms"])
    add_clause(clauses, contract_id, 4, "押金",
               f"乙方应于本合同签订后 5 个工作日内支付押金人民币 {money(spec['deposit'])} 元。"
               "租赁期满且无违约、无损坏的，甲方应在 15 个工作日内无息退还。")
    add_clause(clauses, contract_id, 5, "交付与验收",
               f"甲方应于 {spec['delivery_date']} 前将设备交付至约定地点。"
               f"乙方应在设备到达后 {spec['accept_days']} 个工作日内完成验收，"
               "逾期未提出书面异议视为验收合格。")

    if spec["maintenance_mode"] == "lessor":
        maintenance = "租赁期间设备的全部维修和保养由甲方负责，费用由甲方承担。"
    elif spec["maintenance_mode"] == "lessee":
        maintenance = "租赁期间设备的全部维修和保养由乙方负责，费用由乙方承担。"
    else:
        maintenance = ("租赁期间，设备的日常保养由乙方负责；"
                       "非因乙方原因产生的重大故障，由甲方负责维修并承担费用。")
    add_clause(clauses, contract_id, 6, "维修与保养", maintenance)

    cap_text = ("除故意或重大过失外，累计赔偿总额不超过本合同年度租金总额。"
                if spec["cap"] else "赔偿金额不受限制。")
    base_liability = ("任何一方违约的，应赔偿守约方因此遭受的直接损失；"
                      if spec["cap"]
                      else "任何一方违约的，应赔偿守约方因此遭受的全部损失，")
    add_clause(clauses, contract_id, 7, "违约责任",
               f"{base_liability}{cap_text}"
               f"乙方逾期支付租金的，每逾期一日按未付金额的{spec['late_rate']}支付违约金。",
               ["liability"] + ([] if spec["cap"] else ["unlimited_liability"]))

    if spec["unilateral"]:
        termination = ("甲方有权提前 7 日书面通知乙方解除本合同，无需说明理由；"
                       "乙方提前解除的，应提前 30 日书面通知并承担已发生的费用。")
    else:
        termination = (f"任何一方需提前解除本合同的，应提前 {spec['notice_days']} 日书面通知对方；"
                       "因一方违约导致合同解除的，违约方应赔偿守约方损失。")
    add_clause(clauses, contract_id, 8, "合同解除", termination,
               ["termination"] + (["unilateral_change"] if spec["unilateral"] else []))

    if spec["auto_renew"]:
        renewal = ("租赁期满前 30 日，任何一方未书面提出异议的，"
                   "本合同自动续约一年，续约条件与本合同相同。")
    else:
        renewal = "租赁期满，本合同自动终止；双方如需续租，应另行签订书面协议。"
    add_clause(clauses, contract_id, 9, "自动续约", renewal,
               ["termination"] if spec["auto_renew"] else [])

    if spec["perpetual_conf"]:
        confidential = ("双方对在履行本合同过程中知悉的对方商业秘密承担永久保密义务，"
                        "不因本合同终止而终止。")
    else:
        confidential = ("双方对在履行本合同过程中知悉的对方商业秘密承担保密义务，"
                        "保密期限为合同终止后 3 年。")
    add_clause(clauses, contract_id, 10, "保密", confidential, ["confidentiality"])

    add_clause(clauses, contract_id, 11, "争议解决",
               "因本合同引起的争议，双方应协商解决；协商不成的，"
               f"提交{spec['jurisdiction']}所在地有管辖权的人民法院诉讼解决。",
               ["dispute"])
    add_clause(clauses, contract_id, 12, "其他",
               "本合同一式两份，双方各执一份，自双方盖章之日起生效。"
               "通知地址以合同首部载明为准。")

    return {
        "id": contract_id,
        "type": "lease",
        "title": spec["title"],
        "file": f"contracts/{contract_id}.md",
        "parties": {
            "party_a": party_a,
            "party_b": party_b,
            "role_a": "出租方",
            "role_b": "承租方",
        },
        "sign_date": (date.fromisoformat(spec["start"]) - timedelta(days=15)).isoformat(),
        "clauses": clauses,
        "_spec": spec,
    }


def build_procurement(index: int, spec: dict, party_a: str, party_b: str) -> dict:
    contract_id = f"procurement_{index:03d}"
    clauses = []
    total = round(spec["qty"] * spec["unit_price"], 2)
    spec["total"] = total

    add_clause(clauses, contract_id, 1, "采购标的",
               f"甲方向乙方采购{spec['goods']}（型号：{spec['model']}），"
               f"数量 {spec['qty']}，交付地点为{spec['location']}。")
    add_clause(clauses, contract_id, 2, "合同总价",
               f"本合同总价为人民币 {money(total)} 元（含税），"
               f"单价为人民币 {money(spec['unit_price'])} 元。")
    add_clause(clauses, contract_id, 3, "付款方式",
               f"合同签订后 5 个工作日内，甲方向乙方支付合同总价的 {spec['prepay']}% 作为预付款；"
               f"货物验收合格后 {spec['pay_days']} 日内支付剩余款项。",
               ["payment_terms"])
    add_clause(clauses, contract_id, 4, "交付",
               f"乙方应于合同生效后 {spec['delivery_days']} 日内将全部货物交付至甲方指定地点。")
    add_clause(clauses, contract_id, 5, "验收",
               f"甲方应在收货后 {spec['accept_days']} 个工作日内完成验收。"
               "验收不合格的，甲方有权要求乙方更换、退货或减少价款。")
    add_clause(clauses, contract_id, 6, "质保",
               f"质保期为验收合格之日起 {spec['warranty_months']} 个月。"
               "质保期内非因甲方原因造成的质量问题，乙方负责免费维修或更换。")
    cap_text = ("除故意或重大过失外，累计赔偿总额不超过本合同总价。"
                if spec["cap"] else "赔偿金额不受限制。")
    base_liability = ("任何一方违约的，应赔偿守约方因此遭受的直接损失；"
                      if spec["cap"]
                      else "任何一方违约的，应赔偿守约方因此遭受的全部损失，")
    add_clause(clauses, contract_id, 7, "违约责任",
               f"乙方逾期交货的，每逾期一日按未交付货物金额的{spec['late_rate']}支付违约金。"
               f"{base_liability}{cap_text}",
               ["liability"] + ([] if spec["cap"] else ["unlimited_liability"]))
    add_clause(clauses, contract_id, 8, "合同解除",
               f"任何一方需提前解除本合同的，应提前 {spec['notice_days']} 日书面通知对方。"
               "乙方交付的货物连续两次验收不合格的，甲方有权解除合同。",
               ["termination"])
    add_clause(clauses, contract_id, 9, "知识产权",
               "乙方保证其交付的货物及相关技术资料不侵犯任何第三方的知识产权。"
               f"如发生第三方主张，乙方应负责处理并赔偿甲方因此遭受的{spec['ip_scope']}。",
               ["ip"])
    if spec["perpetual_conf"]:
        confidential = ("双方对在履行本合同过程中知悉的对方商业秘密承担永久保密义务，"
                        "不因本合同终止而终止。")
    else:
        confidential = ("双方对在履行本合同过程中知悉的对方商业秘密承担保密义务，"
                        "保密期限为合同终止后 3 年。")
    add_clause(clauses, contract_id, 10, "保密", confidential, ["confidentiality"])
    if spec["price_change"]:
        price = "合同履行期间，甲方有权根据市场情况提前 10 日书面通知乙方调整货物价格。"
    else:
        price = "本合同价格为固定价格，合同履行期间不因原材料、汇率等因素调整。"
    add_clause(clauses, contract_id, 11, "价格调整", price,
               ["unilateral_change"] if spec["price_change"] else [])
    add_clause(clauses, contract_id, 12, "争议解决",
               "因本合同引起的争议，双方应协商解决；协商不成的，"
               f"提交{spec['jurisdiction']}所在地有管辖权的人民法院诉讼解决。",
               ["dispute"])

    return {
        "id": contract_id,
        "type": "procurement",
        "title": spec["title"],
        "file": f"contracts/{contract_id}.md",
        "parties": {
            "party_a": party_a,
            "party_b": party_b,
            "role_a": "采购方",
            "role_b": "供应方",
        },
        "sign_date": sign_date_for(index),
        "clauses": clauses,
        "_spec": spec,
    }


def build_service(index: int, spec: dict, party_a: str, party_b: str) -> dict:
    contract_id = f"service_{index:03d}"
    clauses = []

    add_clause(clauses, contract_id, 1, "服务范围",
               f"乙方为甲方提供以下服务：{spec['scope']}。服务地点为{spec['location']}。")
    add_clause(clauses, contract_id, 2, "服务期限",
               f"服务期限为 {spec['months']} 个月，自合同生效之日起计算。")
    add_clause(clauses, contract_id, 3, "服务费用",
               f"服务费为每月人民币 {money(spec['monthly_fee'])} 元（含税）。")
    add_clause(clauses, contract_id, 4, "付款方式",
               f"服务费按月结算。甲方应在收到乙方发票后 {spec['pay_days']} 日内支付当月服务费。",
               ["payment_terms"])
    add_clause(clauses, contract_id, 5, "服务标准与 SLA",
               f"乙方应保证服务可用性不低于 {spec['sla']}；"
               f"发生服务故障的，应在 {spec['response_hours']} 小时内响应并开始处理。")
    add_clause(clauses, contract_id, 6, "人员与替换",
               "乙方应指派具备相应资质的服务人员；如需更换服务人员，"
               "应提前 5 个工作日书面通知甲方。")
    if spec["ip_owner"] == "甲方":
        ip_text = ("乙方为履行本合同专门开发的交付成果，其知识产权归甲方所有；"
                   "乙方保留其既有工具、通用组件和方法论的权利。")
    else:
        ip_text = ("乙方为履行本合同开发的交付成果，其知识产权归乙方所有；"
                   "甲方在合同期内享有非独占使用权。")
    add_clause(clauses, contract_id, 7, "知识产权", ip_text, ["ip"])
    if spec["perpetual_conf"]:
        confidential = ("双方对在履行本合同过程中知悉的对方商业秘密承担永久保密义务，"
                        "不因本合同终止而终止。")
    else:
        confidential = ("双方对在履行本合同过程中知悉的对方商业秘密承担保密义务，"
                        "保密期限为合同终止后 3 年。")
    add_clause(clauses, contract_id, 8, "保密", confidential, ["confidentiality"])
    cap_text = ("除故意或重大过失外，累计赔偿总额不超过本合同服务费总额。"
                if spec["cap"] else "赔偿金额不受限制。")
    base_liability = ("乙方未按约定提供服务或未达到 SLA 的，应赔偿甲方因此遭受的直接损失；"
                      if spec["cap"]
                      else "乙方未按约定提供服务或未达到 SLA 的，应赔偿甲方因此遭受的全部损失，")
    add_clause(clauses, contract_id, 9, "违约责任",
               f"{base_liability}{cap_text}",
               ["liability"] + ([] if spec["cap"] else ["unlimited_liability"]))
    if spec["unilateral"]:
        termination = ("甲方有权提前 7 日书面通知乙方解除本合同，无需说明理由；"
                       "乙方提前解除的，应提前 60 日书面通知并承担已发生的费用。")
    else:
        termination = (f"任何一方需提前解除本合同的，应提前 {spec['notice_days']} 日书面通知对方；"
                       "因一方违约导致合同解除的，违约方应赔偿守约方损失。")
    add_clause(clauses, contract_id, 10, "合同解除", termination,
               ["termination"] + (["unilateral_change"] if spec["unilateral"] else []))
    if spec["auto_renew"]:
        renewal = ("服务期满前 30 日，任何一方未书面提出异议的，"
                   "本合同自动续约一年，续约条件与本合同相同。")
    else:
        renewal = "服务期满，本合同自动终止；双方如需续约，应另行签订书面协议。"
    add_clause(clauses, contract_id, 11, "自动续约", renewal,
               ["termination"] if spec["auto_renew"] else [])
    add_clause(clauses, contract_id, 12, "争议解决",
               "因本合同引起的争议，双方应协商解决；协商不成的，"
               f"提交{spec['jurisdiction']}所在地有管辖权的人民法院诉讼解决。",
               ["dispute"])

    return {
        "id": contract_id,
        "type": "service",
        "title": spec["title"],
        "file": f"contracts/{contract_id}.md",
        "parties": {
            "party_a": party_a,
            "party_b": party_b,
            "role_a": "委托方",
            "role_b": "服务方",
        },
        "sign_date": sign_date_for(index),
        "clauses": clauses,
        "_spec": spec,
    }


def render_contract(contract: dict) -> str:
    parties = contract["parties"]
    type_labels = {"lease": "租赁", "procurement": "采购", "service": "服务"}
    lines = [
        f"# {contract['title']}",
        "",
        f"合同编号：{contract['id'].replace('_', '-').upper()}",
        f"甲方（{parties['role_a']}）：{parties['party_a']}",
        f"乙方（{parties['role_b']}）：{parties['party_b']}",
        f"签订日期：{contract['sign_date']}",
        f"合同类型：{type_labels[contract['type']]}",
    ]
    for clause in contract["clauses"]:
        lines.extend(["", f"## {clause['no']} {clause['heading']}", "", clause["text"]])
    return "\n".join(lines).strip() + "\n"


# ---------------------------------------------------------------- 问题生成

def maintenance_summary(spec: dict) -> str:
    if spec["maintenance_mode"] == "lessor":
        return "租赁期间设备的全部维修和保养由甲方负责，费用由甲方承担。"
    if spec["maintenance_mode"] == "lessee":
        return "租赁期间设备的全部维修和保养由乙方负责，费用由乙方承担。"
    return "日常保养由乙方负责；非乙方原因产生的重大故障由甲方负责维修并承担费用。"


def lease_liability_summary(spec: dict) -> str:
    cap = ("累计赔偿不超过年度租金总额。" if spec["cap"]
           else "赔偿全部损失，赔偿金额不受限制。")
    return f"逾期支付租金按未付金额每日{spec['late_rate']}支付违约金；{cap}"


def lease_termination_summary(spec: dict) -> str:
    if spec["unilateral"]:
        return "甲方可提前 7 日单方解除；乙方提前解除需提前 30 日通知并承担已发生费用。"
    return f"任何一方提前解除需提前 {spec['notice_days']} 日书面通知。"


def renewal_summary(spec: dict) -> str:
    if spec["auto_renew"]:
        return "期满前 30 日未书面异议则自动续约一年，续约条件相同。"
    return "期满自动终止，续租需另行签订书面协议。"


def confidentiality_summary(spec: dict) -> str:
    return "永久保密，不因合同终止而终止。" if spec["perpetual_conf"] else "合同终止后 3 年。"


def jurisdiction_summary(spec: dict) -> str:
    return f"{spec['jurisdiction']}所在地有管辖权的人民法院。"


def procurement_liability_summary(spec: dict) -> str:
    cap = ("累计赔偿不超过合同总价。" if spec["cap"]
           else "赔偿全部损失，赔偿金额不受限制。")
    return f"逾期交货按未交付货物金额每日{spec['late_rate']}支付违约金；{cap}"


def service_liability_summary(spec: dict) -> str:
    cap = ("累计赔偿不超过合同服务费总额。" if spec["cap"]
           else "赔偿全部损失，赔偿金额不受限制。")
    return f"未达到 SLA 或未按约定服务的，赔偿甲方直接损失；{cap}"


def service_termination_summary(spec: dict) -> str:
    if spec["unilateral"]:
        return "甲方可提前 7 日单方解除；乙方提前解除需提前 60 日通知并承担已发生费用。"
    return f"任何一方提前解除需提前 {spec['notice_days']} 日书面通知。"


LEASE_FACTS = [
    ("term", "租赁期限从什么时候到什么时候？", 2,
     lambda s: f"自 {s['start']} 起至 {add_months(s['start'], s['months'])} 止，共 {s['months']} 个月。"),
    ("rent", "每月租金是多少？", 3,
     lambda s: f"每月租金人民币 {money(s['monthly_rent'])} 元（含税）。"),
    ("deposit", "押金金额是多少？", 4,
     lambda s: f"押金人民币 {money(s['deposit'])} 元。"),
    ("payment_day", "租金应在每月几日前支付？", 3,
     lambda s: f"每月 {s['pay_days']} 日前支付。"),
    ("maintenance", "租赁期间的维修保养由谁负责？", 6,
     lambda s: maintenance_summary(s)),
    ("late_fee", "逾期支付租金的违约责任是什么？", 7,
     lambda s: lease_liability_summary(s)),
    ("termination", "提前解除合同需要提前多少天通知？", 8,
     lambda s: lease_termination_summary(s)),
    ("renewal", "合同是否自动续约？", 9,
     lambda s: renewal_summary(s)),
    ("confidentiality", "保密义务持续多久？", 10,
     lambda s: confidentiality_summary(s)),
    ("jurisdiction", "争议由哪里的法院管辖？", 11,
     lambda s: jurisdiction_summary(s)),
]

PROCUREMENT_FACTS = [
    ("total", "合同总价是多少？", 2,
     lambda s: f"人民币 {money(s['total'])} 元（含税）。"),
    ("prepay", "预付款比例是多少？", 3,
     lambda s: f"合同总价的 {s['prepay']}%。"),
    ("delivery", "交货周期是多少天？", 4,
     lambda s: f"合同生效后 {s['delivery_days']} 日内交付。"),
    ("acceptance", "验收期限是多少个工作日？", 5,
     lambda s: f"收货后 {s['accept_days']} 个工作日内完成验收。"),
    ("warranty", "质保期是多长时间？", 6,
     lambda s: f"验收合格之日起 {s['warranty_months']} 个月。"),
    ("late_fee", "逾期交货的违约责任是什么？", 7,
     lambda s: procurement_liability_summary(s)),
    ("termination", "甲方在什么情况下可以解除合同？", 8,
     lambda s: f"乙方连续两次验收不合格时甲方可解除；任何一方提前解除需提前 {s['notice_days']} 日通知。"),
    ("ip", "货物侵犯第三方知识产权时由谁承担责任？", 9,
     lambda s: f"乙方负责处理并赔偿甲方{spec_ip_scope(s)}。"),
    ("confidentiality", "保密义务持续多久？", 10,
     lambda s: confidentiality_summary(s)),
    ("price_adjustment", "合同价格是否固定？", 11,
     lambda s: "甲方可提前 10 日通知调整价格。" if s["price_change"]
     else "固定价格，不因原材料、汇率等因素调整。"),
]

SERVICE_FACTS = [
    ("scope", "服务范围是什么？", 1,
     lambda s: s["scope"] + "。"),
    ("term", "服务期限是多长？", 2,
     lambda s: f"{s['months']} 个月，自合同生效之日起计算。"),
    ("fee", "每月服务费是多少？", 3,
     lambda s: f"每月人民币 {money(s['monthly_fee'])} 元（含税）。"),
    ("payment_day", "服务费应在收到发票后多少天内支付？", 4,
     lambda s: f"收到发票后 {s['pay_days']} 日内支付。"),
    ("sla", "服务可用性和响应时间要求是什么？", 5,
     lambda s: f"可用性不低于 {s['sla']}，故障响应时间 {s['response_hours']} 小时。"),
    ("ip", "交付成果的知识产权归谁？", 7,
     lambda s: ("专门开发的交付成果归甲方所有，乙方保留既有工具和通用组件。"
                if s["ip_owner"] == "甲方"
                else "交付成果归乙方所有，甲方享有非独占使用权。")),
    ("confidentiality", "保密义务持续多久？", 8,
     lambda s: confidentiality_summary(s)),
    ("liability", "违约赔偿责任是否有上限？", 9,
     lambda s: service_liability_summary(s)),
    ("termination", "提前解除合同需要提前多少天通知？", 10,
     lambda s: service_termination_summary(s)),
    ("renewal", "合同是否自动续约？", 11,
     lambda s: renewal_summary(s)),
]


def spec_ip_scope(spec: dict) -> str:
    return spec["ip_scope"]


LEASE_COMPARISONS = [
    ("租金及支付方式", 3), ("押金", 4), ("租赁期限", 2), ("维修责任", 6),
    ("违约责任与赔偿上限", 7), ("提前解除通知", 8), ("自动续约", 9),
    ("保密期限", 10), ("争议管辖", 11), ("交付与验收", 5),
]

PROCUREMENT_COMPARISONS = [
    ("付款方式", 3), ("交付周期", 4), ("验收期限", 5), ("质保期", 6),
    ("违约责任与赔偿上限", 7), ("合同解除条件", 8), ("知识产权责任", 9),
    ("保密期限", 10), ("价格调整机制", 11), ("争议管辖", 12),
]

SERVICE_COMPARISONS = [
    ("服务范围", 1), ("服务期限", 2), ("服务费用", 3), ("付款账期", 4),
    ("SLA 与响应时间", 5), ("知识产权归属", 7), ("保密期限", 8),
    ("违约责任与赔偿上限", 9), ("合同解除条件", 10), ("自动续约", 11),
]

LEASE_UNANSWERABLE = [
    "合同是否约定了设备保险的免赔额？",
    "合同是否约定了设备序列号和保险单号？",
    "合同是否约定了不可抗力发生后的租金减免比例？",
    "合同是否约定了提前终止时的装修补偿金额？",
    "合同是否约定了设备搬迁费用由谁承担？",
    "合同是否约定了租赁期满后的购买价格？",
    "合同是否约定了第三方担保人的姓名？",
    "合同是否约定了设备保险的投保金额？",
    "合同是否约定了争议解决的仲裁员姓名？",
    "合同是否约定了设备日常保养的具体频次？",
]

PROCUREMENT_UNANSWERABLE = [
    "合同是否约定了原材料价格波动的调价公式？",
    "合同是否约定了货物运输保险的投保金额？",
    "合同是否约定了乙方项目负责人的姓名和联系方式？",
    "合同是否约定了验收不合格后的具体返工期限？",
    "合同是否约定了质保期后的延保费用？",
    "合同是否约定了甲方指定第三方的最终验收标准？",
    "合同是否约定了货物安装调试的具体费用？",
    "合同是否约定了乙方员工的背景调查要求？",
    "合同是否约定了争议解决的仲裁员姓名？",
    "合同是否约定了乙方逾期交货时甲方的合同解除权行使期限？",
]

SERVICE_UNANSWERABLE = [
    "合同是否约定了服务人员的具体姓名和身份证号？",
    "合同是否约定了服务中断超过 24 小时的赔偿金额？",
    "合同是否约定了服务团队的办公地点？",
    "合同是否约定了甲方数据备份的具体频率？",
    "合同是否约定了乙方分包商的名称？",
    "合同是否约定了服务期满后的交接费用？",
    "合同是否约定了服务人员的背景调查要求？",
    "合同是否约定了争议解决的仲裁员姓名？",
    "合同是否约定了服务费用的年度涨幅？",
    "合同是否约定了甲方提供的测试数据规模？",
]


def build_questions(contracts: list[dict]) -> list[dict]:
    by_id = {item["id"]: item for item in contracts}
    questions: list[dict] = []

    def clause(contract_id: str, number: int) -> dict:
        for item in by_id[contract_id]["clauses"]:
            if item["number"] == number:
                return item
        raise KeyError(f"{contract_id} 缺少第 {number} 条")

    def risks(contract_id: str, number: int) -> list[str]:
        return clause(contract_id, number)["risk_labels"]

    def add(question_type: str, contract_ids: list[str], question: str,
            gold: list[str], answer: str, answerable: bool = True,
            risk_labels: list[str] | None = None):
        questions.append({
            "id": "",
            "contract_ids": contract_ids,
            "question": question,
            "type": question_type,
            "answerable": answerable,
            "gold_clause_ids": gold,
            "reference_answer": answer,
            "risk_labels": sorted(set(risk_labels or [])),
        })

    # 1. 事实型：每份合同 1 条
    for contract in contracts:
        spec = contract["_spec"]
        if contract["type"] == "lease":
            contract_index = int(contract["id"].split("_")[1]) - 1
            field, question, number, answer_fn = LEASE_FACTS[contract_index % len(LEASE_FACTS)]
        elif contract["type"] == "procurement":
            contract_index = int(contract["id"].split("_")[1]) - 1
            field, question, number, answer_fn = PROCUREMENT_FACTS[contract_index % len(PROCUREMENT_FACTS)]
        else:
            contract_index = int(contract["id"].split("_")[1]) - 1
            field, question, number, answer_fn = SERVICE_FACTS[contract_index % len(SERVICE_FACTS)]
        add(
            "factoid",
            [contract["id"]],
            question,
            [clause(contract["id"], number)["id"]],
            answer_fn(spec),
            risk_labels=risks(contract["id"], number),
        )

    # 2. 对比型：每类 10 对，循环配对
    for contracts_of_type, dimensions in (
        ([c for c in contracts if c["type"] == "lease"], LEASE_COMPARISONS),
        ([c for c in contracts if c["type"] == "procurement"], PROCUREMENT_COMPARISONS),
        ([c for c in contracts if c["type"] == "service"], SERVICE_COMPARISONS),
    ):
        for index in range(10):
            left = contracts_of_type[index]
            right = contracts_of_type[(index + 1) % 10]
            topic, number = dimensions[index]
            gold = [clause(left["id"], number)["id"], clause(right["id"], number)["id"]]
            answer = (f"{left['id']}：{clause(left['id'], number)['text']}\n"
                      f"{right['id']}：{clause(right['id'], number)['text']}")
            add(
                "comparison",
                [left["id"], right["id"]],
                f"对比 {left['id']} 和 {right['id']} 在「{topic}」上的约定有什么差异？",
                gold,
                answer,
                risk_labels=risks(left["id"], number) + risks(right["id"], number),
            )

    # 3. 多跳型：每份合同 1 条
    for contract in contracts:
        cid = contract["id"]
        index = int(cid.split("_")[1]) - 1
        if contract["type"] == "lease":
            if index % 2 == 0:
                question = "如果乙方逾期支付租金，合同约定的违约责任是什么？甲方在什么情况下可以解除合同？"
                numbers = [7, 8]
                answer = (f"{clause(cid, 7)['text']} "
                          f"解除方面：{clause(cid, 8)['text']}")
            else:
                question = "如果合同自动续约，续约后的期限和租金如何确定？"
                numbers = [9, 2, 3]
                answer = (f"{clause(cid, 9)['text']} "
                          f"期限：{clause(cid, 2)['text']} 租金：{clause(cid, 3)['text']}")
        elif contract["type"] == "procurement":
            if index % 3 == 0:
                question = "如果货物验收不合格，甲方可以采取哪些措施？乙方是否承担违约责任？"
                numbers = [5, 7]
                answer = f"{clause(cid, 5)['text']} 违约责任：{clause(cid, 7)['text']}"
            elif index % 3 == 1:
                question = "如果乙方逾期交货，违约责任是什么？合同解除条款如何约定？"
                numbers = [4, 7, 8]
                answer = (f"{clause(cid, 4)['text']} 违约责任：{clause(cid, 7)['text']} "
                          f"解除：{clause(cid, 8)['text']}")
            else:
                question = "如果货物侵犯第三方知识产权，乙方需要承担什么责任？"
                numbers = [9, 7]
                answer = f"{clause(cid, 9)['text']} 违约责任：{clause(cid, 7)['text']}"
        else:
            if index % 2 == 0:
                question = "如果服务未达到 SLA，乙方承担什么责任？合同解除条款如何约定？"
                numbers = [5, 9, 10]
                answer = (f"{clause(cid, 5)['text']} 违约责任：{clause(cid, 9)['text']} "
                          f"解除：{clause(cid, 10)['text']}")
            else:
                question = "乙方为项目开发的交付成果知识产权归谁？保密义务是否继续有效？"
                numbers = [7, 8]
                answer = f"{clause(cid, 7)['text']} 保密：{clause(cid, 8)['text']}"
        add(
            "multi_hop",
            [cid],
            question,
            [clause(cid, number)["id"] for number in numbers],
            answer,
            risk_labels=[label for number in numbers for label in risks(cid, number)],
        )

    # 4. 无答案型：每份合同 1 条
    for contract in contracts:
        cid = contract["id"]
        index = int(cid.split("_")[1]) - 1
        if contract["type"] == "lease":
            question = LEASE_UNANSWERABLE[index % len(LEASE_UNANSWERABLE)]
        elif contract["type"] == "procurement":
            question = PROCUREMENT_UNANSWERABLE[index % len(PROCUREMENT_UNANSWERABLE)]
        else:
            question = SERVICE_UNANSWERABLE[index % len(SERVICE_UNANSWERABLE)]
        add(
            "unanswerable",
            [cid],
            question,
            [],
            "合同未约定该事项；现有条款中没有对应约定。",
            answerable=False,
        )

    for index, question in enumerate(questions, 1):
        question["id"] = f"Q{index:03d}"
    return questions


# ---------------------------------------------------------------- 校验与输出

def validate(contracts: list[dict], questions: list[dict]):
    if len(contracts) != 30:
        raise SystemExit(f"合同数量应为 30，实际 {len(contracts)}")
    type_counts = Counter(item["type"] for item in contracts)
    if type_counts != {"lease": 10, "procurement": 10, "service": 10}:
        raise SystemExit(f"合同类型分布不正确：{dict(type_counts)}")

    clause_ids = set()
    for contract in contracts:
        if len(contract["clauses"]) != 12:
            raise SystemExit(f"{contract['id']} 条款数量应为 12")
        for clause in contract["clauses"]:
            if clause["id"] in clause_ids:
                raise SystemExit(f"条款 ID 重复：{clause['id']}")
            clause_ids.add(clause["id"])

    if len(questions) != 120:
        raise SystemExit(f"问题数量应为 120，实际 {len(questions)}")
    question_type_counts = Counter(item["type"] for item in questions)
    expected_types = {"factoid": 30, "comparison": 30, "multi_hop": 30, "unanswerable": 30}
    if dict(question_type_counts) != expected_types:
        raise SystemExit(f"问题类型分布不正确：{dict(question_type_counts)}")

    question_ids = set()
    for question in questions:
        if question["id"] in question_ids:
            raise SystemExit(f"问题 ID 重复：{question['id']}")
        question_ids.add(question["id"])
        if not question["contract_ids"]:
            raise SystemExit(f"{question['id']} 缺少合同引用")
        for contract_id in question["contract_ids"]:
            if contract_id not in {item["id"] for item in contracts}:
                raise SystemExit(f"{question['id']} 引用了不存在的合同 {contract_id}")
        for clause_id in question["gold_clause_ids"]:
            if clause_id not in clause_ids:
                raise SystemExit(f"{question['id']} 引用了不存在的条款 {clause_id}")
        if question["type"] == "unanswerable":
            if question["answerable"] or question["gold_clause_ids"]:
                raise SystemExit(f"{question['id']} 无答案题不应有 gold clauses")
        else:
            if not question["answerable"] or not question["gold_clause_ids"]:
                raise SystemExit(f"{question['id']} 可回答题必须有 gold clauses")
        if question["type"] == "comparison" and len(question["contract_ids"]) != 2:
            raise SystemExit(f"{question['id']} 对比题必须引用两份合同")

    risk_coverage = Counter()
    for contract in contracts:
        for clause in contract["clauses"]:
            for label in clause["risk_labels"]:
                risk_coverage[label] += 1
    required = {
        "payment_terms", "liability", "unlimited_liability", "termination",
        "unilateral_change", "confidentiality", "ip", "dispute",
    }
    missing = required - set(risk_coverage)
    if missing:
        raise SystemExit(f"风险标签覆盖不足：{sorted(missing)}")


def question_preview(questions: list[dict], contracts: list[dict]) -> str:
    by_clause = {
        clause["id"]: (contract, clause)
        for contract in contracts
        for clause in contract["clauses"]
    }
    labels = {
        "factoid": "事实型",
        "comparison": "对比型",
        "multi_hop": "多跳型",
        "unanswerable": "无答案型",
    }
    lines = ["# ContractGuard 评测问题预览", ""]
    for question_type in ("factoid", "comparison", "multi_hop", "unanswerable"):
        lines.extend([f"## {labels[question_type]}", ""])
        for question in [item for item in questions if item["type"] == question_type]:
            lines.append(f"### {question['id']}")
            lines.append("")
            lines.append(f"- 合同：{', '.join(question['contract_ids'])}")
            lines.append(f"- 问题：{question['question']}")
            if question["gold_clause_ids"]:
                refs = []
                for clause_id in question["gold_clause_ids"]:
                    contract, clause = by_clause[clause_id]
                    refs.append(f"{clause_id}（{contract['id']} {clause['no']} {clause['heading']}）")
                lines.append(f"- 引用：{'；'.join(refs)}")
            else:
                lines.append("- 引用：无（不可回答）")
            lines.append(f"- 参考答案：{question['reference_answer']}")
            lines.append("")
    return "\n".join(lines).strip() + "\n"


def main():
    CONTRACT_DIR.mkdir(parents=True, exist_ok=True)
    contracts: list[dict] = []

    for index, spec in enumerate(LEASE_SPECS, 1):
        contracts.append(build_lease(index, spec, LEASE_PARTIES_A[index - 1], LEASE_PARTIES_B[index - 1]))
    for index, spec in enumerate(PROCUREMENT_SPECS, 1):
        contracts.append(build_procurement(index, spec, PROCUREMENT_PARTIES_A[index - 1], PROCUREMENT_PARTIES_B[index - 1]))
    for index, spec in enumerate(SERVICE_SPECS, 1):
        contracts.append(build_service(index, spec, SERVICE_PARTIES_A[index - 1], SERVICE_PARTIES_B[index - 1]))

    questions = build_questions(contracts)
    validate(contracts, questions)

    for contract in contracts:
        path = CONTRACT_DIR / f"{contract['id']}.md"
        path.write_text(render_contract(contract), encoding="utf-8")

    public_contracts = []
    for contract in contracts:
        item = {key: value for key, value in contract.items() if key != "_spec"}
        public_contracts.append(item)
    (DATA / "contracts.json").write_text(
        json.dumps(public_contracts, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (DATA / "questions.json").write_text(
        json.dumps(questions, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (DATA / "questions_preview.md").write_text(
        question_preview(questions, public_contracts), encoding="utf-8"
    )

    risk_counts = Counter(
        label
        for contract in contracts
        for clause in contract["clauses"]
        for label in clause["risk_labels"]
    )
    stats = {
        "generated_date": "2026-11-23",
        "seed": SEED,
        "contracts": len(contracts),
        "contracts_by_type": dict(Counter(item["type"] for item in contracts)),
        "clauses": sum(len(item["clauses"]) for item in contracts),
        "questions": len(questions),
        "questions_by_type": dict(Counter(item["type"] for item in questions)),
        "questions_by_contract_type": dict(Counter(
            item["contract_ids"][0].split("_")[0] for item in questions
        )),
        "answerable": sum(1 for item in questions if item["answerable"]),
        "unanswerable": sum(1 for item in questions if not item["answerable"]),
        "risk_label_counts": dict(risk_counts),
    }
    (DATA / "dataset_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print(f"\n已生成 {len(contracts)} 份合同、{len(questions)} 条问题 -> {DATA}")


if __name__ == "__main__":
    main()
