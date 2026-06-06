# -*- coding: utf-8 -*-
"""hazard_calculator 常量与正则，无 Django/文件路径依赖。"""

import re

acute_toxicity_list = [
    ("acute_hazard_oral", "oral_ld50", "oral_unknown", 2000),
    ("acute_hazard_dermal", "dermal_ld50", "dermal_unknown", 2000),
    ("acute_hazard_gases", "gases_ld50", "gases_unknown", 20000),
    ("acute_hazard_vapors", "vapors_ld50", "vapors_unknown", 20.0),
    ("acute_hazard_dusts_mists", "dusts_mists_ld50", "dusts_mists_unknown", 5.0),
]

hazard_list = [
    "skin_corrosion_hazard",
    "eye_damage_hazard",
    "germ_cell_mutagenicity_hazard",
    "carcinogenicity_hazard",
    "reproductive_hazard",
    "tost_single_hazard",
    "tost_repeat_hazard",
    "respiratory_hazard",
    "skin_sensitization_hazard",
]

cas_re = re.compile(r"\d*-\d*-\d*")
gas_re = re.compile("gas")
solution_re = re.compile("solution")
