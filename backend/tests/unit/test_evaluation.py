import pytest

from medvision.domain.services.evaluation import dice, evaluate_boxes, intersection_area, iou
from medvision.domain.value_objects import BoundingBox


def test_identical_boxes_score_perfectly() -> None:
    box = BoundingBox(0.2, 0.2, 0.3, 0.3)
    assert iou(box, box) == pytest.approx(1.0)
    assert dice(box, box) == pytest.approx(1.0)


def test_disjoint_boxes_score_zero() -> None:
    first = BoundingBox(0.1, 0.1, 0.2, 0.2)
    second = BoundingBox(0.7, 0.7, 0.2, 0.2)
    assert iou(first, second) == 0.0
    assert dice(first, second) == 0.0
    assert intersection_area(first, second) == 0.0


def test_partial_overlap_matches_hand_computed_iou() -> None:
    first = BoundingBox(0.0, 0.0, 0.5, 0.5)
    second = BoundingBox(0.25, 0.25, 0.5, 0.5)
    # Intersection 0.25 * 0.25 = 0.0625, union 0.25 + 0.25 - 0.0625 = 0.4375
    assert iou(first, second) == pytest.approx(0.0625 / 0.4375)
    assert dice(first, second) == pytest.approx(2 * 0.0625 / 0.5)


def test_evaluate_boxes_reports_detection_metrics() -> None:
    predictions = {
        0: BoundingBox(0.1, 0.1, 0.2, 0.2),
        1: BoundingBox(0.1, 0.1, 0.2, 0.2),
        2: BoundingBox(0.1, 0.1, 0.2, 0.2),
    }
    ground_truth = {
        0: BoundingBox(0.1, 0.1, 0.2, 0.2),
        1: BoundingBox(0.5, 0.5, 0.2, 0.2),
        3: BoundingBox(0.1, 0.1, 0.2, 0.2),
    }

    report = evaluate_boxes(predictions, ground_truth)

    assert report.matched_frames == 2
    assert report.iou == pytest.approx(0.5)
    assert report.precision == pytest.approx(1 / 3)
    assert report.recall == pytest.approx(1 / 3)
    assert report.f1 == pytest.approx(1 / 3)
    assert report.predicted_frames == 3
    assert report.ground_truth_frames == 3


def test_evaluate_boxes_without_common_frames() -> None:
    report = evaluate_boxes(
        {0: BoundingBox(0.1, 0.1, 0.2, 0.2)}, {5: BoundingBox(0.1, 0.1, 0.2, 0.2)}
    )
    assert report.matched_frames == 0
    assert report.iou == 0.0
    assert report.recall == 0.0


def test_threshold_is_validated() -> None:
    with pytest.raises(ValueError):
        evaluate_boxes({}, {}, iou_threshold=0.0)
