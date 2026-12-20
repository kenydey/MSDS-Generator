# -*- coding: utf-8 -*-
"""成分/配方管理弹窗：左右分栏与内嵌混合物试验数据。"""

import pytest


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class _FakeManager:
    def get_all(self):
        return []

    def add_ingredient(self, *args, **kwargs):
        return None

    def remove_ingredient(self, *args, **kwargs):
        return None

    def clear(self):
        return None


class _FakeMain:
    _ingredient_manager = _FakeManager()
    _product_name = "测试产品"
    _version = "1.0"
    _revision_date = "2026-01-01"
    _last_physical_props = []
    _last_production_process = ""

    def __init__(self):
        self._form_data = {"physical_test_data": {"flash_point_c": "10", "source": "混合物试验报告"}}
        self._last_assessment = object()
        self._assessment_review_ack = object()


def test_recipe_dialog_has_left_and_two_right_scrollable_sections(qapp):
    from PySide6.QtWidgets import QSplitter, QScrollArea
    from gui_pyside6.dialogs.ingredient_dialog import IngredientDialog
    main = _FakeMain()
    dlg = IngredientDialog(main)
    assert isinstance(dlg._body_splitter, QSplitter)
    assert isinstance(dlg._right_splitter, QSplitter)
    assert dlg._right_splitter.count() == 2
    right_top = dlg._right_splitter.widget(0)
    right_bottom = dlg._right_splitter.widget(1)
    assert isinstance(right_top, object) and right_top.isAncestorOf(dlg._physical_props_fields[0]["label"])
    assert right_bottom is dlg._physical_test_widget
    assert not dlg._body_splitter.widget(0).widget().isAncestorOf(dlg._physical_props_fields[0]["label"])
    assert isinstance(right_bottom, QScrollArea) or right_bottom.findChild(QScrollArea)
    assert dlg._physical_test_widget.get_data().get("flash_point_c") == "10"
    dlg.close()


def test_recipe_dialog_persists_embedded_mixture_data_and_invalidates_review(qapp):
    from gui_pyside6.dialogs.ingredient_dialog import IngredientDialog
    main = _FakeMain()
    dlg = IngredientDialog(main)
    dlg._physical_test_widget._widgets["flash_point_c"].setText("25")
    data = dlg._collect_physical_test_data(show_warning=False)
    assert data and data["flash_point_c"] == "25"
    dlg._store_physical_test_data_in_main(data)
    assert main._form_data["physical_test_data"]["flash_point_c"] == "25"
    assert main._last_assessment is None and main._assessment_review_ack is None
    dlg._physical_test_widget._widgets["flash_point_c"].setText("not-a-number")
    assert dlg._collect_physical_test_data(show_warning=False) is None
    # 恢复合法值，避免关闭时触发面向用户的校验提示模态框。
    dlg._physical_test_widget._widgets["flash_point_c"].setText("25")
    dlg.close()


def test_formula_database_round_trips_mixture_test_data(tmp_path):
    from src.formula_database import FormulaDatabase
    db = FormulaDatabase(tmp_path)
    db.add_record({
        "公司名称": "测试公司", "产品名称": "测试产品", "版本号": "1.0",
        "成分列表": [], "理化性质": [], "生产工艺": "测试",
        "混合物试验数据": {"flash_point_c": "25", "source": "试验报告"},
    })
    rows = db.get_by_company_product("测试公司", "测试产品")
    assert rows and rows[0]["混合物试验数据"]["flash_point_c"] == "25"
    assert rows[0]["混合物试验数据"]["source"] == "试验报告"


def test_recipe_dialog_default_size_fits_both_columns(qapp):
    from gui_pyside6.dialogs.ingredient_dialog import IngredientDialog
    screen = qapp.primaryScreen()
    avail = screen.availableGeometry() if screen is not None else None
    main = _FakeMain()
    dlg = IngredientDialog(main)
    dlg.show()
    qapp.processEvents()
    dlg._apply_default_split_sizes()
    qapp.processEvents()
    if avail is not None and avail.width() > 0:
        assert dlg.width() <= avail.width()
        assert dlg.height() <= avail.height()
    left_scroll = dlg._body_splitter.widget(0)
    right_panel = dlg._body_splitter.widget(1)
    if avail is None or avail.width() >= 1400:
        assert left_scroll.viewport().width() >= left_scroll.widget().minimumSizeHint().width()
        assert right_panel.width() >= right_panel.sizeHint().width()
    assert dlg._right_splitter.count() == 2
    dlg.close()


def test_recipe_table_refresh_does_not_leave_stale_delete_buttons(qapp):
    from PySide6.QtWidgets import QPushButton
    from types import SimpleNamespace
    from gui_pyside6.dialogs.ingredient_dialog import (
        IngredientDialog, _INGREDIENT_TABLE_OPERATION_COL,
    )
    main = _FakeMain()
    holder = {"rows": []}
    main._ingredient_manager = SimpleNamespace(
        get_all=lambda: holder["rows"], add_ingredient=lambda *a, **k: None,
    )
    dlg = IngredientDialog(main)
    dlg.show()
    qapp.processEvents()
    for n in (3, 1, 2):
        holder["rows"] = [
            {"chinese_name": f"X{i}", "concentration": "100%", "cas_number": "1"}
            for i in range(n)
        ]
        dlg._refresh_table()
        qapp.processEvents()
        visible = [b for b in dlg._table.findChildren(QPushButton) if b.isVisible()]
        assert len(visible) == n
        for row in range(n):
            assert dlg._table.cellWidget(row, _INGREDIENT_TABLE_OPERATION_COL) is not None
        for b in visible:
            idx = dlg._table.indexAt(b.mapTo(dlg._table.viewport(), b.rect().center()))
            assert idx.column() == _INGREDIENT_TABLE_OPERATION_COL
    dlg.close()


def test_recipe_load_formula_replaces_physical_rows_without_stacking(qapp):
    from PySide6.QtWidgets import QFrame
    from types import SimpleNamespace
    from gui_pyside6.dialogs.ingredient_dialog import IngredientDialog
    main = _FakeMain()
    holder = {"rows": []}
    main._ingredient_manager = SimpleNamespace(
        get_all=lambda: holder["rows"],
        set_all=lambda rows: holder.__setitem__("rows", list(rows)),
        add_ingredient=lambda *a, **k: None,
    )
    dlg = IngredientDialog(main)
    dlg.show()
    qapp.processEvents()
    old_rows = [e["row_widget"] for e in dlg._physical_props_fields]
    content = dlg._phys_grid.parentWidget()
    rec = {
        "产品名称": "测试产品", "版本号": "1.0", "修订日期": "2026-01-01",
        "成分列表": [
            {"chinese_name": "X", "concentration": "100%", "cas_number": "1"},
        ],
        "理化性质": [
            ["外观", "无色液体"], ["气味", "无气味"], ["pH值", "7"],
            ["熔点", "不适用"], ["沸点", "不适用"], ["闪点", "不适用"],
            ["密度", "1.0"], ["溶解性", "完全水溶"],
        ],
    }
    dlg.load_formula_data(rec)
    for _ in range(5):
        qapp.processEvents()
    assert all(not w.isVisible() for w in old_rows)
    assert all(w not in content.findChildren(QFrame) for w in old_rows)
    rows = dlg._physical_props_fields
    assert len(rows) == 8
    assert [e["value"].text() for e in rows] == [v for _, v in rec["理化性质"]]
    geoms = [e["row_widget"].geometry() for e in rows]
    for prev, nxt in zip(geoms, geoms[1:]):
        assert nxt.top() >= prev.bottom()
    dlg.close()


def test_auto_retrieve_full_fill_covers_company_product_physical_and_all_sections(qapp):
    from types import SimpleNamespace
    from gui_pyside6.dialogs.ingredient_dialog import IngredientDialog
    main = _FakeMain()
    holder = {"rows": [{
        "chinese_name": "丙酮", "english_name": "Acetone", "cas_number": "67-64-1",
        "concentration": "100%", "hazard_status": "危险化学品",
    }]}
    main._ingredient_manager = SimpleNamespace(
        get_all=lambda: holder["rows"], save=lambda: None,
        add_ingredient=lambda *a, **k: None,
    )
    main._sections = []
    for _ in range(16):
        sec = SimpleNamespace(values={})
        sec._type_combo = SimpleNamespace(findText=lambda t: 1, setCurrentIndex=lambda i: None)
        main._sections.append(sec)
    main._fill_field_by_label = lambda sec, label, value: sec.values.__setitem__(label, value)
    main._fill_section2_pictograms = lambda paths: None
    main._check_concentration_sum_100 = lambda ings: True
    main._concentration_to_fuzzy_range = lambda s: s
    main._get_section3_rows = lambda: []
    rows3 = []
    main._add_section3_row = lambda ch, en, cas, conc: rows3.append((ch, en, cas, conc))
    main.set_product_name = lambda name: setattr(main, "_product_name", name)
    main.collect_form_data = lambda: {"sections": {}}
    main._last_assessment = None
    main._assessment_review_ack = object()
    main._form_data = {"physical_test_data": {"flash_point_c": "10", "source": "试验报告"}}
    dlg = IngredientDialog(main)
    dlg.show()
    qapp.processEvents()
    dlg._product_edit.setText("测试产品")
    dlg._physical_props_fields[0]["label"].setText("外观")
    dlg._physical_props_fields[0]["value"].setText("无色液体")
    called = []
    dlg._apply_company_info_to_main = lambda: called.append("company") or True
    valid_oel = {
        "组分名称": "丙酮", "CAS No.": "67-64-1", "标准来源": "ACGIH TLV",
        "区域": "美国", "标准版本": "ACGIH TLV", "类型": "TWA", "限值": "500 ppm",
        "临界效应": "刺激", "备注": "",
    }
    placeholder_oel = {
        "组分名称": "去离子水", "CAS No.": "7732-18-5", "标准来源": "",
        "区域": "", "标准版本": "", "类型": "", "限值": "无资料",
        "临界效应": "", "备注": "",
    }
    result = {
        "ingredients": holder["rows"], "per_ingredient_data": [{"raw": {}}],
        "oel_rows": [valid_oel, placeholder_oel], "exposure_rows": [],
        "h_codes": ["H319"], "p_codes": [], "mixture_h_codes": ["H319"], "mixture_p_codes": [],
        "ghs_classification": [], "ghs_pictogram_paths": [], "ghs_pictogram_codes": [],
        "tox_detail": {}, "eco_detail": {}, "transport_info": {"状态": "not_regulated"},
        "assessment": None,
    }
    ok, msg = dlg.fill_all_msds_from_retrieval(result)
    assert ok, msg
    assert called == ["company"]
    assert main._sections[0].values.get("产品名称") == "测试产品"
    assert main._sections[8].values.get("外观") == "无色液体"
    oel_text = main._sections[7].values.get("职业接触限值", "")
    assert "丙酮" in oel_text and "500 ppm" in oel_text
    assert "去离子水" not in oel_text and "无资料" not in oel_text
    assert rows3 and rows3[0][0] == "丙酮"
    assert main._last_assessment is None
    assert main._assessment_review_ack is None
    # 检索生成部分（2/4/5/6/7/10/11/12/13/14/15/16）至少均有内容写入。
    for idx in (1, 3, 4, 5, 6, 9, 10, 11, 12, 13, 14, 15):
        assert main._sections[idx].values, idx
    dlg.close()
