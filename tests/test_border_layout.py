# -*- coding: utf-8 -*-
"""border_layout 与 template_serializer 单元测试。"""

import sys

import pytest

from gui_pyside6.label_designer.border_layout import (
    COMPACT_TEXT_ROLES,
    CONTENT_PADDING_MM,
    ALIGN_MARGIN_MM,
    clamp_content_size_mm,
    compute_alignment_x_px,
    compute_centered_position_mm,
    compute_clamp_delta,
    infer_layout_mode,
    inner_width_mm,
)


def test_compute_centered_position_mm():
    left, top = compute_centered_position_mm(210, 148, 180, 120)
    assert abs(left - 15.0) < 0.001
    assert abs(top - 14.0) < 0.001


def test_clamp_content_size_to_canvas():
    w, h = clamp_content_size_mm(300, 200, 210, 148)
    assert w == 210
    assert h == 148


def test_clamp_content_size_min():
    w, h = clamp_content_size_mm(10, 10, 210, 148, min_mm=20.0)
    assert w == 20.0
    assert h == 20.0


def test_inner_width_mm():
    assert inner_width_mm(100, CONTENT_PADDING_MM) == 90.0


def test_compute_clamp_delta_left_top():
    dx, dy = compute_clamp_delta(0, 0, 10, 10, 5, 5, 95, 95)
    assert dx == 5
    assert dy == 5


def test_compute_clamp_delta_right_bottom():
    dx, dy = compute_clamp_delta(90, 90, 100, 100, 5, 5, 95, 95)
    assert dx == -5
    assert dy == -5


def test_compute_clamp_delta_inside():
    dx, dy = compute_clamp_delta(10, 10, 20, 20, 5, 5, 95, 95)
    assert dx == 0
    assert dy == 0


def test_infer_layout_mode_compact_roles():
    for role in COMPACT_TEXT_ROLES:
        assert infer_layout_mode(role) == "compact"
    assert infer_layout_mode("h_statement") == "full"


def test_compute_alignment_x_px_right():
    mm_to_px = 3.78
    inner_left = 50.0
    inner_w = 700.0
    text_w = 120.0
    x = compute_alignment_x_px(
        inner_left, inner_w, text_w, "居右(靠右边框5mm)", ALIGN_MARGIN_MM, mm_to_px
    )
    margin_px = ALIGN_MARGIN_MM * mm_to_px
    expected = inner_left + inner_w - margin_px - text_w
    assert abs(x - expected) < 0.01


def test_compute_alignment_x_px_right_stays_inside():
    mm_to_px = 3.78
    inner_left = 0.0
    inner_w = 200.0
    text_w = 500.0
    x = compute_alignment_x_px(
        inner_left, inner_w, text_w, "居右(靠右边框5mm)", ALIGN_MARGIN_MM, mm_to_px
    )
    assert x >= inner_left


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_reflow_preserves_compact_text_width(qapp):
    from gui_pyside6.label_designer.border_layout import (
        reflow_scene_after_border_change,
        reflow_border_only,
        inner_content_rect_scene,
    )
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.items import GHSTextItem, GHSBorderItem
    from PySide6.QtCore import QRectF

    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    mm = scene.mm_to_px
    border = GHSBorderItem(QRectF(0, 0, 180 * mm, 120 * mm), content_width_mm=180, content_height_mm=120)
    scene.addItem(border)
    item = GHSTextItem(role="production_batch")
    item.setPlainText("BATCH-123")
    scene.addItem(item)
    reflow_border_only(scene)
    inner = inner_content_rect_scene(scene)
    item.setTextWidth(80.0)
    item.setPos(inner.left() + 20.0, inner.top() + 20.0)
    pos_before = (item.pos().x(), item.pos().y())
    tw_before = item.textWidth()
    reflow_scene_after_border_change(scene, reflow_text_widths=True)
    assert abs(item.textWidth() - tw_before) < 0.01
    assert abs(item.pos().x() - pos_before[0]) < 0.01
    assert abs(item.pos().y() - pos_before[1]) < 0.01


def test_template_v2_roundtrip_manual_fields(qapp):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.items import GHSTextItem
    from gui_pyside6.label_designer.template_serializer import (
        TEMPLATE_VERSION,
        save_scene_to_dict,
        load_scene_from_dict,
    )

    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    item = GHSTextItem(role="production_batch")
    item._custom_content = "BATCH-001"
    item.setPlainText("BATCH-001")
    item.setTextWidth(90.0)
    item.setPos(120.0, 40.0)
    scene.addItem(item)
    scene.set_form_data({"production_batch": "BATCH-001"})

    data = save_scene_to_dict(scene)
    assert data["version"] == TEMPLATE_VERSION
    assert data["manual_fields"].get("production_batch") == "BATCH-001"

    scene2 = LabelScene(label_width_mm=210, label_height_mm=148)
    load_scene_from_dict(scene2, data)
    found = None
    for it in scene2.items():
        if isinstance(it, GHSTextItem) and it.role == "production_batch":
            found = it
            break
    assert found is not None
    assert found._custom_content == "BATCH-001"
    assert abs(found.textWidth() - 90.0) < 0.01
    assert abs(found.pos().x() - 120.0) < 0.01


def _scene_with_border(qapp):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.items import GHSBorderItem
    from PySide6.QtCore import QRectF

    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    mm = scene.mm_to_px
    border = GHSBorderItem(QRectF(0, 0, 180 * mm, 120 * mm), content_width_mm=180, content_height_mm=120)
    scene.addItem(border)
    from gui_pyside6.label_designer.border_layout import reflow_border_only
    reflow_border_only(scene)
    return scene


def test_prepare_scene_export_preserves_compact_positions(qapp):
    from gui_pyside6.label_designer.border_layout import prepare_scene_for_export
    from gui_pyside6.label_designer.items import GHSTextItem

    scene = _scene_with_border(qapp)
    sig = GHSTextItem(role="signal_word")
    sig.setPlainText("【信号词】危险")
    sig.setPos(26.35, 112.17)
    scene.addItem(sig)
    shelf = GHSTextItem(role="shelf_life")
    shelf.setPlainText("【保质期】一年")
    shelf.setPos(353.35, 109.61)
    scene.addItem(shelf)

    metrics = prepare_scene_for_export(scene)
    sig_m = metrics[id(sig)]
    shelf_m = metrics[id(shelf)]
    assert abs(sig_m["x_px"] - 26.35) < 0.01
    assert abs(shelf_m["x_px"] - 353.35) < 0.01
    assert sig_m["x_px"] != shelf_m["x_px"]


def test_prepare_scene_export_net_gross_same_row(qapp):
    from gui_pyside6.label_designer.border_layout import prepare_scene_for_export
    from gui_pyside6.label_designer.items import GHSTextItem

    scene = _scene_with_border(qapp)
    net = GHSTextItem(role="net_weight")
    net.setPlainText("【净重】25kg")
    net.setPos(26.35, 428.42)
    scene.addItem(net)
    gross = GHSTextItem(role="gross_weight")
    gross.setPlainText("【毛重】26.5kg")
    gross.setPos(352.35, 426.85)
    scene.addItem(gross)

    metrics = prepare_scene_for_export(scene)
    assert abs(metrics[id(net)]["x_px"] - 26.35) < 0.01
    assert abs(metrics[id(gross)]["x_px"] - 352.35) < 0.01
    assert metrics[id(net)]["x_px"] != metrics[id(gross)]["x_px"]


def test_pictogram_sync_horizontal_extension(qapp):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.items import GHSPictogramItem
    from gui_pyside6.label_designer.ghs_layout import sync_pictogram_items_to_scene, pictogram_step_px

    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    mm = scene.mm_to_px
    step = pictogram_step_px(mm)
    y = 169.0
    for idx, code in enumerate(["GHS05", "GHS06", "GHS03"]):
        pic = GHSPictogramItem(code)
        pic.setPos(410.0 + idx * step, y)
        scene.addItem(pic)

    sync_pictogram_items_to_scene(
        scene,
        ["GHS05", "GHS06", "GHS03", "GHS07"],
        target_visible=True,
    )
    pics = [i for i in scene.items() if isinstance(i, GHSPictogramItem)]
    pics.sort(key=lambda it: float(it.pos().x()))
    assert len(pics) == 4
    ys = [float(p.pos().y()) for p in pics]
    assert max(ys) - min(ys) < 1.0
    xs = [float(p.pos().x()) for p in pics]
    for i in range(1, len(xs)):
        assert xs[i] > xs[i - 1]


def test_production_batch_export_uses_left_align(qapp):
    from gui_pyside6.label_designer.border_layout import prepare_scene_for_export
    from gui_pyside6.label_designer.items import GHSTextItem
    from gui_pyside6.label_designer.scene_reportlab_exporter import _get_paragraph_alignment
    from reportlab.lib.enums import TA_LEFT, TA_RIGHT

    scene = _scene_with_border(qapp)
    batch = GHSTextItem(role="production_batch")
    batch.setPlainText("【生产批号】R260603003")
    batch.set_text_pos_align("居右(靠右边框5mm)")
    batch.setTextWidth(400.0)
    batch.setPos(352.35, 76.31)
    scene.addItem(batch)

    metrics = prepare_scene_for_export(scene)
    m = metrics[id(batch)]
    assert abs(m["x_px"] - 352.35) < 0.01
    assert _get_paragraph_alignment(batch) == TA_LEFT
    assert _get_paragraph_alignment(batch) != TA_RIGHT


def test_full_text_allows_horizontal_drag(qapp):
    from gui_pyside6.label_designer.border_layout import (
        inner_content_rect_scene,
        reflow_border_only,
        clamp_item_to_border,
    )
    from gui_pyside6.label_designer.canvas import LabelScene, LabelView
    from gui_pyside6.label_designer.items import GHSTextItem, GHSBorderItem
    from PySide6.QtCore import QPointF, QRectF, Qt, QPoint
    from PySide6.QtTest import QTest

    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    mm = scene.mm_to_px
    border = GHSBorderItem(QRectF(0, 0, 180 * mm, 120 * mm), content_width_mm=180, content_height_mm=120)
    scene.addItem(border)
    reflow_border_only(scene)
    inner = inner_content_rect_scene(scene)

    item = GHSTextItem(role="h_statement")
    item.setPlainText("H290 可能腐蚀金属\nH302 吞咽有害")
    item.setTextWidth(inner.width())
    scene.addItem(item)
    item.setPos(inner.left(), inner.top() + 100)
    start = item.pos()

    view = LabelView(scene)
    view.resize(900, 700)
    view.show()
    QTest.qWaitForWindowExposed(view)
    scene.clearSelection()
    item.setSelected(True)
    vp = view.mapFromScene(item.sceneBoundingRect().center())
    start_pt = QPoint(int(vp.x()), int(vp.y()))
    end_pt = QPoint(int(vp.x() + 40), int(vp.y()))
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start_pt)
    QTest.mouseMove(view.viewport(), end_pt)
    QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end_pt)
    qapp.processEvents()

    assert item.pos().x() - start.x() > 30
    assert abs(item.pos().y() - start.y()) < 0.01

    item.setPos(start.x(), start.y() + 25)
    clamp_item_to_border(item)
    assert item.pos().y() - start.y() > 20


def test_default_layout_pictograms_horizontal(qapp):
    from gui_pyside6.label_designer.canvas import LabelScene
    from gui_pyside6.label_designer.items import GHSPictogramItem
    from gui_pyside6.label_designer.ghs_layout import apply_default_layout

    scene = LabelScene(label_width_mm=210, label_height_mm=148)
    form_data = {
        "productName": "测试产品",
        "sections": {
            "section2": [
                {"label": "GHS象形图", "value": "GHS05 GHS06 GHS03"},
                {"label": "信号词", "value": "危险"},
            ],
        },
    }
    apply_default_layout(scene, form_data)
    pics = [i for i in scene.items() if isinstance(i, GHSPictogramItem)]
    assert len(pics) >= 3
    ys = [float(p.pos().y()) for p in pics]
    assert max(ys) - min(ys) < 1.0
    xs = sorted(float(p.pos().x()) for p in pics)
    for i in range(1, len(xs)):
        assert xs[i] > xs[i - 1]
