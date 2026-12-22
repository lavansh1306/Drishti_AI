import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, Optional, Union

import importlib

utils_module = importlib.import_module("src.1_preprocessing.utils")
ensure_dir = utils_module.ensure_dir
to_relative_path = utils_module.to_relative_path

from .detector import AnomalyDetector

logger = logging.getLogger(__name__)


class Stage4Pipeline:
    """
    Step 4 Multimodal Anomaly Detection Pipeline.
    
    Consumes outputs from:
    - Step 1 (preprocessed media properties & baseline quality)
    - Step 2 (visual kinematics, YOLO object analysis, acoustic scene classification)
    - Step 3 (LLM & VLM deep reasoning, narrative analysis, flagged incident events)
    
    Performs temporal sliding-window smoothing, consecutive noise filtering, and multimodal fusion
    to identify candidate anomalies, calibrate severity levels, and generate structured triage artifacts.
    """

    def __init__(self, output_root: Union[str, Path] = "output"):
        self.output_root = Path(output_root).resolve()

    def run(
        self,
        stage1_input: Union[str, Path, Dict[str, Any]],
        stage2_input: Optional[Union[str, Path, Dict[str, Any]]] = None,
        stage3_input: Optional[Union[str, Path, Dict[str, Any]]] = None,
        sensitivity_threshold: float = 0.55,
        min_consecutive_frames: int = 2,
        overwrite: bool = False,
    ) -> Dict[str, Any]:
        """
        Execute Step 4 Multimodal Anomaly Detection.

        Args:
            stage1_input: Path or dict of Step 1 metadata.
            stage2_input: Path or dict of Step 2 Scene Description metadata.
            stage3_input: Path or dict of Step 3 LLM/VLM metadata.
            sensitivity_threshold: Score threshold [0.0 - 1.0] for candidate anomalies.
            min_consecutive_frames: Min consecutive frames required to validate an event.
            overwrite: Whether to overwrite existing stage 4 outputs.

        Returns:
            Dict containing complete Step 4 anomaly detection results and triage records.
        """
        start_time = time.time()

        # Step 1: Load Step 1 metadata
        if isinstance(stage1_input, (str, Path)):
            s1_path = Path(stage1_input).resolve()
            with open(s1_path, "r", encoding="utf-8") as f:
                stage1_data = json.load(f)
        else:
            stage1_data = stage1_input

        source_info = stage1_data.get("source_video", {})
        video_name = source_info.get("file_name", "unknown_video")
        video_stem = Path(video_name).stem
        target_dir = ensure_dir(self.output_root / video_stem)

        metadata_file = target_dir / "stage4_metadata.json"
        report_md_file = target_dir / "anomaly_detection_report.md"

        if not overwrite and metadata_file.exists() and metadata_file.stat().st_size > 0:
            logger.info(f"Stage 4 metadata already exists at {to_relative_path(metadata_file)}. Loading existing output.")
            with open(metadata_file, "r", encoding="utf-8") as f:
                return json.load(f)

        logger.info(f"--- Starting Step 4 Anomaly Detection for: {video_name} ---")

        # Step 2: Load Step 2 Scene Description metadata
        stage2_data = None
        if stage2_input:
            if isinstance(stage2_input, (str, Path)):
                s2_path = Path(stage2_input).resolve()
                if s2_path.exists():
                    with open(s2_path, "r", encoding="utf-8") as f:
                        stage2_data = json.load(f)
            else:
                stage2_data = stage2_input
        else:
            s2_path = target_dir / "stage2_metadata.json"
            if s2_path.exists():
                with open(s2_path, "r", encoding="utf-8") as f:
                    stage2_data = json.load(f)

        if not stage2_data:
            raise FileNotFoundError(f"Step 2 Scene Description metadata required for Step 4 Anomaly Detection (not found at {target_dir / 'stage2_metadata.json'})")

        # Step 3: Load Step 3 LLM/VLM metadata if available
        stage3_data = None
        if stage3_input:
            if isinstance(stage3_input, (str, Path)):
                s3_path = Path(stage3_input).resolve()
                if s3_path.exists():
                    with open(s3_path, "r", encoding="utf-8") as f:
                        stage3_data = json.load(f)
            else:
                stage3_data = stage3_input
        else:
            s3_path = target_dir / "stage3_metadata.json"
            if s3_path.exists():
                with open(s3_path, "r", encoding="utf-8") as f:
                    stage3_data = json.load(f)

        # Step 4: Extract visual & audio features from Step 2
        visual_features = stage2_data.get("visual_features")
        if not visual_features:
            # Fallback to reconstructing from frame_object_analysis
            visual_features = []
            for fo in stage2_data.get("frame_object_analysis", []):
                ssa = fo.get("semantic_scene_analysis", {})
                visual_features.append(ssa)

        audio_features = stage2_data.get("audio_features")
        audio_scene_data = stage2_data.get("audio_scene_analysis")

        fps = stage2_data.get("processing_metrics", {}).get("fps_evaluated", 1.0)
        if not fps or fps <= 0:
            fps = 1.0

        # Step 5: Run Multimodal Anomaly Detection
        detector = AnomalyDetector(
            sensitivity_threshold=sensitivity_threshold,
            min_consecutive_frames=min_consecutive_frames,
        )

        anomaly_results = detector.detect_multimodal_anomalies(
            visual_features=visual_features,
            audio_features=audio_features,
            audio_scene_data=audio_scene_data,
            stage3_data=stage3_data,
            fps=fps,
        )

        elapsed_time = round(time.time() - start_time, 3)

        # Step 6: Assemble Step 4 Metadata Report
        stage4_report = {
            "stage": 4,
            "step": 4,
            "stage_name": "Multimodal Anomaly Detection & Operational Triaging",
            "source_video": {
                "file_name": source_info.get("file_name"),
                "file_path": source_info.get("file_path"),
                "duration_seconds": source_info.get("duration_seconds"),
            },
            "processing_metrics": {
                "execution_time_seconds": elapsed_time,
                "fps_evaluated": fps,
                "sensitivity_threshold": sensitivity_threshold,
                "min_consecutive_frames": min_consecutive_frames,
                "vlm_reasoning_integrated": bool(stage3_data),
            },
            "detection_summary": anomaly_results["detection_summary"],
            "anomaly_events": anomaly_results["anomaly_events"],
            "frame_scores": anomaly_results["frame_scores"],
            "outputs": {
                "stage4_metadata_json": to_relative_path(metadata_file),
                "anomaly_detection_report_md": to_relative_path(report_md_file),
            },
            "inputs_ref": {
                "stage1_ref": to_relative_path(target_dir / "stage1_metadata.json"),
                "stage2_ref": to_relative_path(target_dir / "stage2_metadata.json"),
                "stage3_ref": to_relative_path(target_dir / "stage3_metadata.json") if stage3_data else None,
            },
        }

        # Step 7: Export Markdown Anomaly Detection Report
        self._export_markdown_report(stage4_report, report_md_file)

        with open(metadata_file, "w", encoding="utf-8") as f:
            json.dump(stage4_report, f, indent=2)

        logger.info(f"--- Anomaly Detection completed in {elapsed_time}s ---")
        logger.info(f"Metadata written to: {to_relative_path(metadata_file)}")
        logger.info(f"Anomaly report written to: {to_relative_path(report_md_file)}")

        return stage4_report

    def _export_markdown_report(self, report: Dict[str, Any], output_path: Path) -> None:
        """Export Markdown formatted Anomaly Detection Report."""
        source = report["source_video"]
        metrics = report["processing_metrics"]
        summary = report["detection_summary"]
        events = report.get("anomaly_events", [])

        lines = [
            f"# Multimodal Video Anomaly Detection Report",
            f"**Video Source**: `{source.get('file_name')}` | **Duration**: {source.get('duration_seconds')}s | **Evaluated Frames**: {summary.get('num_frames_evaluated')}",
            "",
            "---",
            "## 1. Anomaly Detection Summary",
            "",
            f"- **Total Anomalies Flagged**: **{summary.get('total_anomalies_detected', 0)}**",
            f"- **Critical Severity (Immediate Action Required)**: `{summary.get('critical_severity_count', 0)}`",
            f"- **Warning / High Severity (Operator Review)**: `{summary.get('warning_severity_count', 0)}`",
            f"- **Low Severity (Audit Log)**: `{summary.get('low_severity_count', 0)}`",
            f"- **Calibrated Anomaly Threshold**: `{metrics.get('sensitivity_threshold')}`",
            f"- **VLM Multimodal Reasoning Integration**: `{'Active' if metrics.get('vlm_reasoning_integrated') else 'Disabled'}`",
            "",
            "---",
            "## 2. Chronological Anomaly Events & Forensic Trace",
            "",
        ]

        if not events:
            lines.append("> No statistical or semantic anomalies detected exceeding threshold sensitivity.")
        else:
            for ev in events:
                aid = ev.get("anomaly_id", "ANOM_XX")
                title = ev.get("title", "Anomaly Event")
                sev = ev.get("severity", "Medium")
                t_start = ev.get("start_time_seconds", 0.0)
                t_end = ev.get("end_time_seconds", 0.0)
                dur = ev.get("duration_seconds", 0.0)
                peak = ev.get("peak_score", 0.0)
                desc = ev.get("description", "")
                img = ev.get("screenshot_file")
                xai = ev.get("xai_trace", {})

                lines.append(f"### [{aid}] {title} — `{str(sev).upper()}`")
                lines.append(f"- **Time Window**: `{t_start:.1f}s` to `{t_end:.1f}s` (Duration: `{dur:.1f}s`)")
                lines.append(f"- **Peak Score**: `{peak:.3f}` | **Confidence**: `{ev.get('confidence', 0.8):.2f}`")
                lines.append(f"- **Description**: {desc}")
                if img:
                    lines.append(f"- **Keyframe Screenshot**: `{img}`")

                t1 = xai.get("tier1_sensor_baseline", {})
                t2 = xai.get("tier2_scene_grounding", {})
                t3 = xai.get("tier3_llm_reasoning", {})
                lines.append(f"- **Explainability (XAI)**:")
                lines.append(f"  - *Sensor Baseline*: Motion={t1.get('motion_contribution')}, AudioRMS={t1.get('audio_rms_level')}, BrightnessDelta={t1.get('brightness_delta')}")
                lines.append(f"  - *Scene Grounding*: Scene='{t2.get('scene_context')}', Peak Persons={t2.get('peak_persons', 0)}, Peak Vehicles={t2.get('peak_vehicles', 0)}")
                lines.append(f"  - *LLM Reasoning*: {t3.get('threat_assessment', 'N/A')}")
                lines.append("")

        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))


# Aliases for explicit 4-step sequence
Step4Pipeline = Stage4Pipeline
AnomalyDetectionPipeline = Stage4Pipeline
