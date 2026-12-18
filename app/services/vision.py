"""Load each YOLO model on first use and serialize access to its predictor."""

from threading import Lock

from app.config import ROOT

WEIGHTS = {"detection": "yolov8l.pt", "segmentation": "yolov8l-seg.pt"}
_models = {}
_locks = {task: Lock() for task in WEIGHTS}


def predict(task, path):
    with _locks[task]:
        if task not in _models:
            from ultralytics import YOLO

            _models[task] = YOLO(str(ROOT / "weights" / WEIGHTS[task]))
        return _models[task](path)
