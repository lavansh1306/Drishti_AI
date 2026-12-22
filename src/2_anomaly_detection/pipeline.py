"""
Backward compatibility facade for Stage2Pipeline.
Directs to `src.2_scene_description.Stage2Pipeline` and provides optional anomaly detection bridging.
"""

import importlib
from pathlib import Path
from typing import Any, Dict, Optional, Union

_s2_module = importlib.import_module("src.2_scene_description")
_s4_module = importlib.import_module("src.4_anomaly_detection")


class Stage2Pipeline:
    """Legacy Stage 2 Pipeline that runs Step 2 Scene Description and can bridge Step 4 Anomaly Detection."""

    def __init__(self, output_root: Union[str, Path] = "output"):
        self.output_root = Path(output_root).resolve()
        self.scene_pipeline = _s2_module.Stage2Pipeline(output_root=self.output_root)
        self.anomaly_pipeline = _s4_module.Stage4Pipeline(output_root=self.output_root)

    def run(
        self,
        stage1_input: Union[str, Path, Dict[str, Any]],
        use_yolo: bool = True,
        yolo_model: str = "yolov8n.pt",
        yolo_conf: float = 0.25,
        overwrite: bool = False,
        detect_anomalies: bool = True,
    ) -> Dict[str, Any]:
        # 1. Run Step 2 Scene Description
        s2_report = self.scene_pipeline.run(
            stage1_input=stage1_input,
            use_yolo=use_yolo,
            yolo_model=yolo_model,
            yolo_conf=yolo_conf,
            overwrite=overwrite,
        )

        # 2. If legacy caller expects anomaly events directly inside Stage 2
        if detect_anomalies:
            try:
                s4_report = self.anomaly_pipeline.run(
                    stage1_input=stage1_input,
                    stage2_input=s2_report,
                    overwrite=overwrite,
                )
                s2_report["anomaly_events"] = s4_report.get("anomaly_events", [])
                s2_report["frame_scores"] = s4_report.get("frame_scores", [])
                s2_report["detection_summary"] = {
                    "num_frames_evaluated": len(s2_report.get("frame_object_analysis", [])),
                    "anomalies_detected_count": len(s4_report.get("anomaly_events", [])),
                }
            except Exception:
                pass

        return s2_report
