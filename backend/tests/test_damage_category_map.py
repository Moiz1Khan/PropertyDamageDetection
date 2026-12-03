"""YOLO label → app category mapping (YOLO11 unified classes)."""

from app.services.damage_inference import YOLO_TO_CATEGORY


def test_yolo11_unified_classes_map():
    for raw in (
        "crack",
        "structural",
        "water_damage",
        "mold",
        "peeling_paint",
        "building_damage",
    ):
        assert YOLO_TO_CATEGORY[raw] == raw


def test_legacy_roboflow_aliases():
    assert YOLO_TO_CATEGORY["stain"] == "water_damage"
    assert YOLO_TO_CATEGORY["stairstep_crack"] == "structural"