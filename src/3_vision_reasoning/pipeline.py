import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, Optional, Union

import importlib

utils_module = importlib.import_module("src.1_preprocessing.utils")
ensure_dir = utils_module.ensure_dir
to_relative_path = utils_module.to_relative_path

from .tracker import EntityTracker
from .vision_engine import VisionReasoningEngine

logger = logging.getLogger(__name__)


class Stage3Pipeline:
    """
    Stage 3 Vision Model Analysis, Tracking, Summarization & Reasoning Pipeline.
    
    Consumes outputs from Stage 1 & Stage 2, performs entity detection, recognition,
    tracking, action understanding, video summarization, and deep contextual reasoning.
    """

    def __init__(self, output_root: Union[str, Path] = "output"):
        self.output_root = Path(output_root).resolve()

    def run(
        self,
        stage1_input: Union[str, Path, Dict[str, Any]],
        stage2_input: Optional[Union[str, Path, Dict[str, Any]]] = None,
        vlm_provider: str = "local",
        vlm_model: Optional[str] = None,
        vlm_api_key: Optional[str] = None,
        yolo_model: str = "yolov8n.pt",
        yolo_conf: float = 0.25,
        overwrite: bool = False,
    ) -> Dict[str, Any]:
        """
        Execute Stage 3 Vision Model Pipeline.
        """
        start_time = time.time()

        # Load Stage 1 Metadata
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

        # Separate output files for each VLM provider (Gemini API vs Local VLM)
        prov_raw = (vlm_provider or "gemini").lower().replace("-", "_")
        if prov_raw in ["local", "smolvlm", "hf", "huggingface"]:
            provider_suffix = "local_vlm"
        elif prov_raw == "gemini":
            provider_suffix = "gemini"
        else:
            provider_suffix = prov_raw

        provider_metadata_file = target_dir / f"stage3_metadata_{provider_suffix}.json"
        provider_report_md_file = target_dir / f"vision_reasoning_report_{provider_suffix}.md"
        default_metadata_file = target_dir / "stage3_metadata.json"
        default_report_md_file = target_dir / "vision_reasoning_report.md"

        if not overwrite and provider_metadata_file.exists() and provider_metadata_file.stat().st_size > 0:
            logger.info(f"Stage 3 ({provider_suffix}) metadata already exists at {to_relative_path(provider_metadata_file)}. Loading existing output.")
            with open(provider_metadata_file, "r", encoding="utf-8") as f:
                return json.load(f)

        # Load Stage 2 Metadata if available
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

        logger.info(f"--- Starting Stage 3 Vision Model Analysis & Reasoning ({provider_suffix}) for: {video_name} ---")

        # Resolve Video File Path & Frames Path
        norm_video_path = self.output_root / video_stem / "video" / f"{video_stem}_normalized.mp4"
        if not norm_video_path.exists():
            norm_video_path = Path(source_info.get("file_path", video_name))

        frames_dir = self.output_root / video_stem / "video" / "frames"
        fps = stage1_data.get("processing_metrics", {}).get("fps_sampled", 1.0)

        # 1. Detect & Track Entities
        tracker = EntityTracker(model_name=yolo_model, conf_threshold=yolo_conf)
        tracking_result = tracker.track_video(
            video_path=norm_video_path,
            frames_dir=frames_dir,
            fps=fps,
        )

        # 3. Understand, Summarize & Reason
        vision_engine = VisionReasoningEngine(provider=vlm_provider, model_name=vlm_model, api_key=vlm_api_key)
        reasoning_result = vision_engine.analyze_and_reason(
            tracking_result=tracking_result,
            stage1_metadata=stage1_data,
            stage2_metadata=stage2_data,
        )

        # 3b. Extract & Annotate Incident Screenshots
        incidents_dir = target_dir / f"incidents_{provider_suffix}"
        flagged_incidents = self._extract_incident_screenshots(
            incidents=reasoning_result.get("flagged_incidents", []),
            video_path=norm_video_path,
            frames_dir=frames_dir,
            incidents_output_dir=incidents_dir,
            fps=fps,
        )

        elapsed_time = round(time.time() - start_time, 3)

        # 4. Assemble Stage 3 Output Report
        stage3_report = {
            "stage": 3,
            "step": 3,
            "stage_name": "LLM & VLM Description of the Source",
            "provider_tag": provider_suffix,
            "source_video": {
                "file_name": source_info.get("file_name"),
                "duration_seconds": source_info.get("duration_seconds"),
            },
            "processing_metrics": {
                "execution_time_seconds": elapsed_time,
                "vlm_provider": reasoning_result["vlm_provider"],
                "fps_evaluated": fps,
            },
            "executive_summary": reasoning_result["executive_summary"],
            "flagged_incidents": flagged_incidents,
            "tracking_summary": tracking_result["tracking_summary"],
            "tracked_entities": tracking_result["tracked_entities"],
            "entity_recognition_table": reasoning_result["entity_recognition_table"],
            "action_and_interactions": reasoning_result["action_and_interactions"],
            "chronological_timeline": reasoning_result["chronological_timeline"],
            "contextual_reasoning": reasoning_result["contextual_reasoning"],
            "outputs": {
                "stage3_metadata_json": to_relative_path(default_metadata_file),
                "stage3_provider_metadata_json": to_relative_path(provider_metadata_file),
                "vision_reasoning_report_md": to_relative_path(default_report_md_file),
                "vision_reasoning_provider_report_md": to_relative_path(provider_report_md_file),
                "incidents_dir": to_relative_path(incidents_dir),
            },
        }

        # 4. Export Markdown Vision Reasoning Reports (Both specific and default latest)
        self._export_markdown_report(stage3_report, provider_report_md_file)
        self._export_markdown_report(stage3_report, default_report_md_file)

        # 5. Export JSON Metadata (Both specific and default latest)
        with open(provider_metadata_file, "w", encoding="utf-8") as f:
            json.dump(stage3_report, f, indent=2)

        with open(default_metadata_file, "w", encoding="utf-8") as f:
            json.dump(stage3_report, f, indent=2)

        logger.info(f"--- Stage 3 Vision Model Analysis ({provider_suffix}) completed in {elapsed_time}s ---")
        logger.info(f"Provider metadata saved to: {to_relative_path(provider_metadata_file)}")
        logger.info(f"Provider report saved to: {to_relative_path(provider_report_md_file)}")
        logger.info(f"Latest Stage 3 metadata updated at: {to_relative_path(default_metadata_file)}")
        logger.info(f"Latest Vision Reasoning report updated at: {to_relative_path(default_report_md_file)}")

        return stage3_report

    def _extract_incident_screenshots(
        self,
        incidents: list,
        video_path: Path,
        frames_dir: Path,
        incidents_output_dir: Path,
        fps: float = 1.0,
    ) -> list:
        """Extract and draw banner callouts on keyframe screenshots for flagged incidents."""
        import cv2

        ensure_dir(incidents_output_dir)
        processed_incidents = []

        for idx, inc in enumerate(incidents, start=1):
            try:
                t_sec = float(inc.get("timestamp_seconds", 0.0))
            except Exception:
                t_sec = 0.0

            title = inc.get("incident_title", f"Incident Event #{idx}")
            severity = inc.get("severity", "Medium")
            desc = inc.get("description", "")

            # Locate frame file or extract from video
            frame_idx = max(1, int(round(t_sec * fps)))
            frame_file = frames_dir / f"frame_{frame_idx:05d}.jpg"
            img = None

            if frame_file.exists():
                img = cv2.imread(str(frame_file))

            if img is None and video_path.exists():
                cap = cv2.VideoCapture(str(video_path))
                v_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
                target_frame = int(round(t_sec * v_fps))
                cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
                ret, frame = cap.read()
                if ret and frame is not None:
                    img = frame
                cap.release()

            if img is not None:
                h, w = img.shape[:2]
                banner_height = max(35, int(h * 0.07))
                overlay = img.copy()

                sev_lower = str(severity).lower()
                if "high" in sev_lower or "critical" in sev_lower:
                    bg_color = (0, 0, 210)      # Red
                elif "medium" in sev_lower or "warn" in sev_lower:
                    bg_color = (0, 130, 255)    # Orange
                else:
                    bg_color = (180, 100, 0)    # Blue/Cyan

                cv2.rectangle(overlay, (0, 0), (w, banner_height), bg_color, -1)
                cv2.addWeighted(overlay, 0.8, img, 0.2, 0, img)

                text_str = f"FLAGGED INCIDENT #{idx} [@ {t_sec:.1f}s] - {title} ({str(severity).upper()})"
                font_scale = max(0.45, w / 1400.0)
                thickness = max(1, int(font_scale * 2))
                cv2.putText(
                    img, text_str, (12, int(banner_height * 0.65)),
                    cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 255), thickness, cv2.LINE_AA
                )

                screenshot_file = incidents_output_dir / f"incident_{idx:02d}_t{t_sec:.1f}s.jpg"
                cv2.imwrite(str(screenshot_file), img)

                inc_entry = dict(inc)
                inc_entry["screenshot_file"] = to_relative_path(screenshot_file)
                inc_entry["screenshot_abs_path"] = str(screenshot_file.resolve())
                processed_incidents.append(inc_entry)
            else:
                inc_entry = dict(inc)
                inc_entry["screenshot_file"] = None
                processed_incidents.append(inc_entry)

        return processed_incidents

    def _export_markdown_report(self, report: Dict[str, Any], output_md_path: Path) -> None:
        """Generate formatted Markdown Vision Reasoning Report with rich detail."""
        md = []
        source = report["source_video"]
        metrics = report["processing_metrics"]
        summary = report["executive_summary"]
        incidents = report.get("flagged_incidents", [])
        table = report.get("entity_recognition_table", [])
        timeline = report.get("chronological_timeline", [])
        interactions = report.get("action_and_interactions", [])
        reasoning = report.get("contextual_reasoning", {})

        md.append(f"# Multimodal Video Surveillance & Forensic Reasoning Report")
        md.append(f"**Video Source**: `{source.get('file_name')}` | **Duration**: {source.get('duration_seconds')}s | **VLM Reasoning Engine**: `{metrics.get('vlm_provider')}`")
        md.append("")
        md.append("---")
        md.append("## 1. Executive Summary")
        md.append("")
        md.append(summary)
        md.append("")

        md.append("---")
        md.append("## 2. Flagged Incidents & Evidence Keyframes")
        if incidents:
            for idx, inc in enumerate(incidents, start=1):
                t_sec = inc.get("timestamp_seconds", 0.0)
                title = inc.get("incident_title", "Flagged Incident")
                severity = inc.get("severity", "Medium")
                desc = inc.get("description", "")
                img_abs = inc.get("screenshot_abs_path") or inc.get("screenshot_file")

                sev_badge = f"`{str(severity).upper()}`"
                md.append(f"### Incident #{idx} (Timestamp: {t_sec:.1f}s) — {title}")
                md.append(f"**Severity**: {sev_badge} | **Timestamp**: `{t_sec:.1f}s`")
                md.append("")
                md.append(f"> **Forensic Narrative**: {desc}")
                md.append("")
                if img_abs:
                    md.append(f"![Incident #{idx}: {title}](file://{img_abs})")
                md.append("")
        else:
            md.append("*No critical incidents flagged.*")
        md.append("")

        if interactions:
            md.append("---")
            md.append("## 3. Entity Interactions & Spatial Kinematics")
            for act in interactions:
                md.append(f"- {act}")
            md.append("")

        md.append("---")
        md.append("## 4. Entity Tracking Report")
        if table:
            md.append("| Entity ID | Category | First Seen | Last Seen | Duration | Movement Trajectory & Activity | Confidence |")
            md.append("|:---|:---|:---|:---|:---|:---|:---|")
            for row in table:
                md.append(
                    f"| **{row['entity_id']}** | `{row['class_category']}` | {row['first_seen']} | {row['last_seen']} | {row['duration']} | {row['trajectory']} | {row['confidence']} |"
                )
        else:
            md.append("*No prominent entities tracked in scene.*")
        md.append("")

        md.append("---")
        md.append("## 5. Chronological Event Sequence")
        for item in timeline:
            md.append(f"- **{item['event_description']}**")
        md.append("")

        md.append("---")
        md.append("## 6. Deep Contextual Reasoning")
        md.append("")
        md.append("### Scene Layout & Geometry")
        md.append(f"{reasoning.get('scene_understanding', 'N/A')}")
        md.append("")
        md.append("### Subject Behavior & Movement Dynamics")
        md.append(f"{reasoning.get('intent_and_behavior_reasoning', 'N/A')}")
        md.append("")
        md.append("### Causal Progression & Dynamics")
        md.append(f"{reasoning.get('causal_dynamics', 'N/A')}")
        md.append("")
        md.append("### Risk Evaluation & Response Recommendations")
        md.append(f"{reasoning.get('safety_and_risk_evaluation', 'N/A')}")
        md.append("")

        with open(output_md_path, "w", encoding="utf-8") as f:
            f.write("\n".join(md))


# Aliases for explicit 4-step sequence
Step3Pipeline = Stage3Pipeline
VLMDescriptionPipeline = Stage3Pipeline


