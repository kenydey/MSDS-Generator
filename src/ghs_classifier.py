# -*- coding: utf-8 -*-
"""GHS 危险性分类：根据物化性质自动判定 H/P 声明"""

from __future__ import annotations

from typing import Any, Dict, List


# H/P 代码到中文描述的映射
H_CODE_DESCRIPTIONS: Dict[str, str] = {
    "H224": "极度易燃液体和蒸气",
    "H225": "高度易燃液体和蒸气",
    "H226": "易燃液体和蒸气",
    "H290": "可能腐蚀金属。",
    "H300": "吞咽致命",
    "H301": "吞咽有毒",
    "H302": "吞咽有害。",
    "H310": "皮肤接触致命",
    "H311": "皮肤接触有毒",
    "H314": "造成严重皮肤灼伤和眼损伤。",
    "H315": "引起皮肤刺激",
    "H317": "可能引起过敏反应",
    "H318": "造成严重眼损伤",
    "H319": "引起严重眼刺激",
    "H330": "吸入致命",
    "H331": "吸入有毒",
    "H335": "可能引起呼吸道刺激",
    "H336": "可能引起昏睡或眩晕",
    "H340": "可能引起遗传性缺陷",
    "H341": "怀疑引起遗传性缺陷",
    "H350": "可能致癌",
    "H351": "怀疑致癌",
    "H360": "可能损害生育能力或胎儿",
    "H361": "怀疑对生育能力和胎儿造成伤害。",
    "H370": "对器官造成损害",
    "H371": "可能对器官造成损害",
    "H372": "长期或反复接触会对器官造成损害",
    "H400": "对水生生物毒性极大",
    "H410": "对水生生物毒性极大并具有长期持续影响",
    "H411": "对水生生物有毒并具有长期持续影响",
    "H412": "对水生生物有害并具有长期持续影响",
}

P_CODE_DESCRIPTIONS: Dict[str, str] = {
    "P201": "使用前取得专用说明。",
    "P202": "在读懂所有安全防范措施之前切勿操作。",
    "P210": "远离热源、火花、明火和热表面。禁止吸烟。",
    "P233": "保持容器密闭。",
    "P240": "容器和接收设备接地/等电位连接。",
    "P241": "使用防爆电气/通风/照明设备。",
    "P242": "只能使用不产生火花的工具。",
    "P243": "采取防止静电放电的措施。",
    "P260": "不要吸入粉尘或烟雾。",
    "P261": "避免吸入粉尘/烟/气体/烟雾/蒸气/喷雾。",
    "P262": "严防进入眼中，接触皮肤或衣服。",
    "P264": "作业后彻底清洗。",
    "P270": "使用本产品时不要进食、饮水或吸烟。",
    "P271": "只能在室外或通风良好处使用。",
    "P272": "受污染的工作服不得带出工作场所。",
    "P273": "避免释放到环境中。",
    "P280": "戴防护手套/穿防护服/戴防护眼罩/戴防护面具。",
    "P301+P310": "如误吞咽：立即呼叫急救中心/医生。",
    "P301+P312": "如误吞咽：如感觉不适，呼叫急救中心/医生。",
    "P301+P330+P331": "如误吞咽：漱口。不要催吐。",
    "P302+P352": "如皮肤接触：用大量肥皂和水清洗。",
    "P303+P361+P353": "如皮肤(或头发)沾染：立即脱掉所有沾染的衣服。用水清洗皮肤或淋浴。沾染的衣服清洗后方可重新使用。",
    "P304+P340": "如误吸入：将受害人转移到空气新鲜处，保持呼吸舒适的休息姿势。",
    "P305+P351+P338": "如进入眼睛： 用水小心冲洗几分钟。如戴隐形眼镜并可方便地取出，取出隐形眼镜。继续冲洗。",
    "P308+P313": "如接触到或有疑虑：求医/就诊。",
    "P310": "立即呼叫解毒中心/医生。",
    "P312": "如感觉不适，呼叫急救中心/医生。",
    "P321": "具体治疗（见本标签上的……）。",
    "P330": "漱口。",
    "P331": "不要催吐。",
    "P332+P313": "如发生皮肤刺激：求医/就诊。",
    "P333+P313": "如发生皮肤刺激或皮疹：求医/就诊。",
    "P337+P313": "如仍觉眼刺激：求医/就诊。",
    "P342+P311": "如出现呼吸系统症状：呼叫急救中心/医生。",
    "P361": "立即脱掉所有沾染的衣服。",
    "P362": "脱掉沾染的衣服。",
    "P363": "沾染的衣服清洗后方可重新使用。",
    "P370+P378": "火灾时：使用……灭火。",
    "P391": "收集溢出物。",
    "P403+P233": "存放在通风良好的地方。保持容器密闭。",
    "P403+P235": "存放在通风良好的地方。保持干燥。",
    "P405": "存放处须加锁。",
    "P501": "按地方/国家有关规定送有资质厂处置内装物/容器。",
}


def classify_hazard(properties: Dict[str, Any]) -> Dict[str, Any]:
    """
    根据物化性质自动判定 GHS 危险性分类，生成 H/P 声明。
    
    :param properties: 包含 boiling_point, flash_point, ghs_classification 等
    :return: {
        "h_statements": List[str],  # H 代码列表
        "p_statements": List[str],   # P 代码列表
        "signal_word": str,          # "危险" 或 "警告"
        "hazard_categories": List[str],  # GHS 危险类别
    }
    """
    h_statements: List[str] = []
    p_statements: List[str] = []
    hazard_categories: List[str] = []
    signal_word = "警告"

    boiling_point = properties.get("boiling_point")
    flash_point = properties.get("flash_point")
    ghs_classification = properties.get("ghs_classification", [])

    # 1. 易燃液体判定（根据闪点和沸点）
    if flash_point is not None and boiling_point is not None:
        fp = float(flash_point)
        bp = float(boiling_point)

        # GHS 易燃液体分类标准
        if fp < 23 and bp >= 35:
            # 类别 1：极度易燃
            h_statements.append("H224")
            p_statements.extend(["P210", "P233", "P240", "P241", "P242", "P243"])
            hazard_categories.append("易燃液体 - 类别 1")
            signal_word = "危险"
        elif fp < 23 and bp < 35:
            # 类别 1：极度易燃（低沸点）
            h_statements.append("H224")
            p_statements.extend(["P210", "P233", "P240", "P241", "P242", "P243"])
            hazard_categories.append("易燃液体 - 类别 1")
            signal_word = "危险"
        elif 23 <= fp < 60:
            # 类别 2：高度易燃
            h_statements.append("H225")
            p_statements.extend(["P210", "P233", "P240", "P241", "P242"])
            hazard_categories.append("易燃液体 - 类别 2")
            signal_word = "危险"
        elif 60 <= fp <= 93:
            # 类别 3：易燃
            h_statements.append("H226")
            p_statements.extend(["P210", "P233"])
            hazard_categories.append("易燃液体 - 类别 3")
            signal_word = "警告"

    # 2. 从 PubChem GHS 分类中提取健康危害
    for ghs in ghs_classification:
        ghs_str = str(ghs).upper()
        
        # 急性毒性
        if "ACUTE TOX" in ghs_str or "ACUTETOX" in ghs_str:
            if "CATEGORY 1" in ghs_str or "CAT 1" in ghs_str:
                h_statements.extend(["H300", "H310", "H330"])
                p_statements.extend(["P264", "P270", "P280", "P301+P310", "P302+P352", "P304+P340", "P310"])
                hazard_categories.append("急性毒性 - 类别 1")
                signal_word = "危险"
            elif "CATEGORY 2" in ghs_str or "CAT 2" in ghs_str:
                h_statements.extend(["H300", "H310", "H330"])
                p_statements.extend(["P264", "P270", "P280", "P301+P310", "P302+P352", "P304+P340", "P310"])
                hazard_categories.append("急性毒性 - 类别 2")
                signal_word = "危险"
            elif "CATEGORY 3" in ghs_str or "CAT 3" in ghs_str:
                h_statements.extend(["H301", "H311", "H331"])
                p_statements.extend(["P264", "P270", "P280", "P301+P312", "P302+P352", "P304+P340", "P312"])
                hazard_categories.append("急性毒性 - 类别 3")
                signal_word = "危险"

        # 皮肤腐蚀/刺激
        if "SKIN CORR" in ghs_str or "SKINCORR" in ghs_str:
            if "CATEGORY 1" in ghs_str:
                h_statements.append("H314")
                p_statements.extend(["P260", "P264", "P280", "P301+P330+P331", "P303+P361+P353", "P304+P340", "P305+P351+P338", "P310"])
                hazard_categories.append("皮肤腐蚀/刺激 - 类别 1")
                signal_word = "危险"
        elif "SKIN IRR" in ghs_str or "SKINIRR" in ghs_str:
            h_statements.append("H315")
            p_statements.extend(["P264", "P280", "P302+P352", "P332+P313"])
            hazard_categories.append("皮肤腐蚀/刺激 - 类别 2")

        # 严重眼损伤/眼刺激
        if "EYE DAM" in ghs_str or "EYEDAM" in ghs_str:
            h_statements.append("H318")
            p_statements.extend(["P280", "P305+P351+P338", "P310"])
            hazard_categories.append("严重眼损伤/眼刺激 - 类别 1")
            signal_word = "危险"
        elif "EYE IRR" in ghs_str or "EYEIRR" in ghs_str:
            h_statements.append("H319")
            p_statements.extend(["P264", "P280", "P305+P351+P338", "P337+P313"])
            hazard_categories.append("严重眼损伤/眼刺激 - 类别 2")

        # 致癌性
        if "CARC" in ghs_str:
            if "CATEGORY 1" in ghs_str or "CAT 1" in ghs_str:
                h_statements.append("H350")
                p_statements.extend(["P201", "P202", "P280", "P308+P313", "P405", "P501"])
                hazard_categories.append("致癌性 - 类别 1A")
                signal_word = "危险"
            elif "CATEGORY 2" in ghs_str or "CAT 2" in ghs_str:
                h_statements.append("H351")
                p_statements.extend(["P201", "P280", "P308+P313"])
                hazard_categories.append("致癌性 - 类别 2")
                signal_word = "警告"

    # 去重
    h_statements = list(dict.fromkeys(h_statements))
    p_statements = list(dict.fromkeys(p_statements))
    hazard_categories = list(dict.fromkeys(hazard_categories))

    return {
        "h_statements": h_statements,
        "p_statements": p_statements,
        "signal_word": signal_word,
        "hazard_categories": hazard_categories,
    }
