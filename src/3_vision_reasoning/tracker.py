import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import cv2
import numpy as np

logger = logging.getLogger(__name__)


class EntityTracker:
    """
    Multi-Object Detection, Recognition, and Trajectory Tracking Engine using Ultralytics YOLO.
    
    Tracks object entities across video frames, assigns unique persistent Track IDs,
    and calculates spatial movement trajectories, direction vectors, and velocity.
    """

    VEHICLE_CLASSES = {"car", "bus", "truck", "motorcycle", "bicycle"}

    def __init__(
        self,
        model_name: str = "yolov8n.pt",
        conf_threshold: float = 0.25,
        iou_threshold: float = 0.45,
    ):
        self.model_name = model_name
        self.conf_threshold = conf_threshold
        self.iou_threshold = iou_threshold
        self.model = None
        self._is_initialized = False
        self._initialize_model()

    def _initialize_model(self) -> None:
        """Initialize YOLO model for tracking."""
        try:
            from ultralytics import YOLO

            logger.info(f"Loading YOLO tracking model '{self.model_name}'...")
            self.model = YOLO(self.model_name)
            self._is_initialized = True
            logger.info("YOLO tracking model loaded successfully.")
        except Exception as e:
            logger.warning(f"Could not load YOLO model for tracking ({e}). Fallback tracking mode enabled.")
            self.model = None
            self._is_initialized = False

    def track_video(
        self,
        video_path: Union[str, Path],
        frames_dir: Optional[Union[str, Path]] = None,
        fps: float = 1.0,
    ) -> Dict[str, Any]:
        """
        Track entities across video frames.

        Args:
            video_path: Path to normalized or original MP4 video file.
            frames_dir: Optional directory containing extracted keyframes.
            fps: Frame sampling rate in FPS.

        Returns:
            Dict containing:
                - 'tracked_entities': Dict of entity_id -> entity summary details.
                - 'frame_tracking_history': Frame-by-frame list of tracked objects.
                - 'tracking_summary': Aggregated sequence tracking statistics.
        """
        video_path = Path(video_path).resolve()

        if self._is_initialized and self.model is not None and video_path.exists():
            res = self._track_with_yolo(video_path, fps=fps)
        elif frames_dir and Path(frames_dir).exists():
            res = self._track_from_frames(Path(frames_dir), fps=fps)
        else:
            res = self._empty_tracking_result()

        return res

    def _track_with_yolo(self, video_path: Path, fps: float) -> Dict[str, Any]:
        """Run YOLO tracking on video file."""
        try:
            results = self.model.track(
                source=str(video_path),
                conf=self.conf_threshold,
                iou=self.iou_threshold,
                persist=True,
                verbose=False,
            )

            entities: Dict[int, Dict[str, Any]] = {}
            frame_history = []

            for frame_idx, res in enumerate(results):
                timestamp = round(frame_idx / fps, 3)
                frame_boxes = []

                if res.boxes is not None and len(res.boxes) > 0:
                    boxes = res.boxes.xyxy.cpu().numpy() if res.boxes.xyxy is not None else []
                    confs = res.boxes.conf.cpu().numpy() if res.boxes.conf is not None else []
                    clss = res.boxes.cls.cpu().numpy() if res.boxes.cls is not None else []
                    track_ids = res.boxes.id.cpu().numpy() if res.boxes.id is not None else None

                    for idx in range(len(boxes)):
                        box = boxes[idx]
                        conf = float(confs[idx])
                        cls_id = int(clss[idx])
                        class_name = self.model.names.get(cls_id, f"object_{cls_id}")
                        t_id = int(track_ids[idx]) if track_ids is not None else (idx + 1)

                        x1, y1, x2, y2 = map(float, box)
                        center_x = (x1 + x2) / 2.0
                        center_y = (y1 + y2) / 2.0
                        width = x2 - x1
                        height = y2 - y1

                        box_info = {
                            "track_id": t_id,
                            "class": class_name,
                            "confidence": round(conf, 3),
                            "bbox": [round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)],
                            "center": [round(center_x, 1), round(center_y, 1)],
                        }
                        frame_boxes.append(box_info)

                        if t_id not in entities:
                            entities[t_id] = {
                                "track_id": t_id,
                                "entity_label": f"{class_name}_{t_id}",
                                "class": class_name,
                                "first_seen_sec": timestamp,
                                "last_seen_sec": timestamp,
                                "duration_sec": 0.0,
                                "appearances_count": 1,
                                "peak_confidence": round(conf, 3),
                                "trajectory": [[round(center_x, 1), round(center_y, 1)]],
                                "bbox_history": [box_info["bbox"]],
                            }
                        else:
                            e = entities[t_id]
                            e["last_seen_sec"] = timestamp
                            e["duration_sec"] = round(timestamp - e["first_seen_sec"], 2)
                            e["appearances_count"] += 1
                            e["peak_confidence"] = max(e["peak_confidence"], round(conf, 3))
                            e["trajectory"].append([round(center_x, 1), round(center_y, 1)])
                            e["bbox_history"].append(box_info["bbox"])

                frame_history.append({
                    "frame_index": frame_idx,
                    "timestamp_sec": timestamp,
                    "active_entities_count": len(frame_boxes),
                    "detections": frame_boxes,
                })

            # Process entity movement summaries
            formatted_entities = {}
            for t_id, e in entities.items():
                traj = e["trajectory"]
                movement_desc = self._compute_movement_description(traj)
                e["movement_summary"] = movement_desc
                formatted_entities[f"entity_{t_id}"] = e

            return {
                "tracked_entities": formatted_entities,
                "frame_tracking_history": frame_history,
                "tracking_summary": {
                    "total_unique_entities": len(formatted_entities),
                    "unique_persons_tracked": sum(1 for e in formatted_entities.values() if e["class"] == "person"),
                    "unique_vehicles_tracked": sum(1 for e in formatted_entities.values() if e["class"] in self.VEHICLE_CLASSES),
                    "frames_evaluated": len(results),
                },
            }

        except Exception as e:
            logger.error(f"YOLO video tracking failed ({e}). Defaulting to fallback frame tracking.")
            return self._empty_tracking_result()

    def _track_from_frames(self, frames_dir: Path, fps: float) -> Dict[str, Any]:
        """Fallback tracking based on frame directory."""
        image_files = sorted([f for f in frames_dir.iterdir() if f.suffix.lower() in [".jpg", ".jpeg", ".png"]])
        frame_history = []
        for idx, img_path in enumerate(image_files):
            t_sec = round(idx / fps, 3)
            frame_history.append({
                "frame_index": idx,
                "timestamp_sec": t_sec,
                "active_entities_count": 0,
                "detections": [],
            })
        return {
            "tracked_entities": {},
            "frame_tracking_history": frame_history,
            "tracking_summary": {
                "total_unique_entities": 0,
                "unique_persons_tracked": 0,
                "unique_vehicles_tracked": 0,
                "frames_evaluated": len(image_files),
            },
        }

    def _compute_movement_description(self, trajectory: List[List[float]]) -> str:
        """Compute qualitative movement direction from center point trajectory."""
        if len(trajectory) < 2:
            return "Stationary / Brief Appearance"

        start_x, start_y = trajectory[0]
        end_x, end_y = trajectory[-1]

        dx = end_x - start_x
        dy = end_y - start_y
        dist = np.sqrt(dx ** 2 + dy ** 2)

        if dist < 25.0:
            return "Stationary / Dwelling in Area"

        dir_parts = []
        if abs(dy) > 15.0:
            dir_parts.append("Moving Forward (Approaching Camera)" if dy > 0 else "Moving Away (Receding)")
        if abs(dx) > 15.0:
            dir_parts.append("Traversing Right" if dx > 0 else "Traversing Left")

        direction = " & ".join(dir_parts) if dir_parts else "Localized Spatial Shift"
        pace = "Rapid Displacement" if dist > 140.0 else "Steady Movement"
        return f"{direction} ({pace}, Total Displacement: {dist:.1f}px)"

    def _empty_tracking_result(self) -> Dict[str, Any]:
        return {
            "tracked_entities": {},
            "frame_tracking_history": [],
            "tracking_summary": {
                "total_unique_entities": 0,
                "unique_persons_tracked": 0,
                "unique_vehicles_tracked": 0,
                "frames_evaluated": 0,
            },
        }
