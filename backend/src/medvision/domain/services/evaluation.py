"""Overlap and detection metrics for research evaluation.

All functions operate on normalized bounding boxes and are pure so they can
be unit-tested without any infrastructure.
"""

from dataclasses import dataclass

from medvision.domain.value_objects import BoundingBox


@dataclass(frozen=True)
class EvaluationReport:
    iou: float
    dice: float
    precision: float
    recall: float
    f1: float
    matched_frames: int
    ground_truth_frames: int
    predicted_frames: int


def intersection_area(first: BoundingBox, second: BoundingBox) -> float:
    left = max(first.x, second.x)
    top = max(first.y, second.y)
    right = min(first.x + first.width, second.x + second.width)
    bottom = min(first.y + first.height, second.y + second.height)
    return max(0.0, right - left) * max(0.0, bottom - top)


def iou(first: BoundingBox, second: BoundingBox) -> float:
    intersection = intersection_area(first, second)
    union = first.width * first.height + second.width * second.height - intersection
    if union <= 0:
        return 0.0
    return intersection / union


def dice(first: BoundingBox, second: BoundingBox) -> float:
    intersection = intersection_area(first, second)
    total = first.width * first.height + second.width * second.height
    if total <= 0:
        return 0.0
    return 2.0 * intersection / total


def evaluate_boxes(
    predictions: dict[int, BoundingBox],
    ground_truth: dict[int, BoundingBox],
    iou_threshold: float = 0.5,
) -> EvaluationReport:
    """Frame-matched box evaluation with IoU/Dice averages and detection rates."""
    if not 0 < iou_threshold <= 1:
        raise ValueError("iou_threshold must be within (0, 1]")

    common = sorted(set(predictions) & set(ground_truth))
    if not common:
        return EvaluationReport(
            iou=0.0,
            dice=0.0,
            precision=0.0 if predictions else 1.0,
            recall=0.0,
            f1=0.0,
            matched_frames=0,
            ground_truth_frames=len(ground_truth),
            predicted_frames=len(predictions),
        )

    ious = [iou(predictions[frame], ground_truth[frame]) for frame in common]
    dices = [dice(predictions[frame], ground_truth[frame]) for frame in common]
    true_positives = sum(1 for value in ious if value >= iou_threshold)

    precision = true_positives / len(predictions) if predictions else 0.0
    recall = true_positives / len(ground_truth) if ground_truth else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall > 0 else 0.0

    return EvaluationReport(
        iou=sum(ious) / len(ious),
        dice=sum(dices) / len(dices),
        precision=precision,
        recall=recall,
        f1=f1,
        matched_frames=len(common),
        ground_truth_frames=len(ground_truth),
        predicted_frames=len(predictions),
    )


__all__ = [
    "EvaluationReport",
    "dice",
    "evaluate_boxes",
    "intersection_area",
    "iou",
]
