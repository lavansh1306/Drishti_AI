import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, Optional, Union

import importlib

utils_module = importlib.import_module("src.1_preprocessing.utils")
ensure_dir = utils_module.ensure_dir
to_relative_path = utils_module.to_relative_path

from .feature_extractor import FeatureExtractor
from .audio_scene_analyzer import AudioSceneAnalyzer

logger = logging.getLogger(__name__)


class Stage2Pipeline:
    """
    Step 2 Video & Audio Scene Description Pipeline.
    
    Consumes Step 1 preprocessed outputs (sampled frames, normalized video, extracted audio),
    extracts object-level features via YOLOv8, classifies semantic visual scene context,
    renders object detection videos, performs comprehensive acoustic scene classification,
    computes STFT spectrograms & spectral telemetry, and exports structured scene descriptions.
    """

    def __init__(self, output_root: Union[str, Path] = "output"):
        self.output_root = Path(output_root).resolve()

    def run(
        self,
        stage1_input: Union[str, Path, Dict[str, Any]],
        use_yolo: bool = True,
        yolo_model: str = "yolov8n.pt",
        yolo_conf: float = 0.25,
        overwrite: bool = False,
    ) -> Dict[str, Any]:
        """
        Execute Step 2 Scene Description (Visual and Audio).

        Args:
            stage1_input: Path to Stage 1 metadata JSON file OR Stage 1 output dict.
            use_yolo: Whether to enable YOLO object level and semantic scene analysis.
            yolo_model: Model name/weights for YOLO object detection (e.g. 'yolov8n.pt').
            yolo_conf: Confidence threshold for YOLO detections [0.0 - 1.0].
            overwrite: Whether to overwrite existing stage 2 outputs.

        Returns:
            Dict containing Step 2 execution metrics, frame object counts, YOLO scene analysis,
            and acoustic scene descriptions.
        """
        start_time = time.time()

        # Step 1: Load and parse Stage 1 output metadata
        if isinstance(stage1_input, (str, Path)):
            stage1_path = Path(stage1_input).resolve()
            if not stage1_path.exists():
                raise FileNotFoundError(f"Stage 1 metadata file not found: {stage1_path}")
            with open(stage1_path, "r", encoding="utf-8") as f:
                stage1_data = json.load(f)
        elif isinstance(stage1_input, dict):
            stage1_data = stage1_input
        else:
            raise ValueError("stage1_input must be a valid file path or dictionary.")

        source_info = stage1_data.get("source_video", {})
        video_name = source_info.get("file_name", "unknown_video")
        video_stem = Path(video_name).stem

        target_dir = ensure_dir(self.output_root / video_stem)
        metadata_file = target_dir / "stage2_metadata.json"

        if not overwrite and metadata_file.exists() and metadata_file.stat().st_size > 0:
            logger.info(f"Stage 2 metadata already exists at {to_relative_path(metadata_file)}. Loading existing output.")
            with open(metadata_file, "r", encoding="utf-8") as f:
                return json.load(f)

        logger.info(f"--- Starting Step 2 Scene Description (Visual & Audio) for: {video_name} ---")

        # Step 2: Resolve input paths from Stage 1 outputs
        video_outputs = stage1_data.get("outputs", {}).get("video", {})
        frames_info = video_outputs.get("frames", {})

        frames_dir_rel = frames_info.get("frames_dir")
        if not frames_dir_rel:
            raise ValueError(f"No frames directory found in Stage 1 metadata for {video_name}")

        frames_dir = self.output_root.parent / frames_dir_rel if not Path(frames_dir_rel).is_absolute() else Path(frames_dir_rel)
        if not frames_dir.exists():
            frames_dir = self.output_root / video_stem / "video" / "frames"

        fps = frames_info.get("fps_sampled") or source_info.get("video_streams", [{}])[0].get("fps", 1.0)
        if not fps or fps <= 0:
            fps = 1.0

        # Step 3: Feature Extraction & YOLO Visual Scene Analysis
        feature_extractor = FeatureExtractor(
            use_yolo=use_yolo,
            yolo_model=yolo_model,
            yolo_conf=yolo_conf,
        )
        extraction_results = feature_extractor.extract_visual_features(frames_dir)
        visual_features = extraction_results["features"]
        yolo_summary = extraction_results["yolo_sequence_summary"]

        # Step 4: Render YOLO Detection Output Video & Export Text Report
        yolo_video_path_rel = None
        txt_report_path_rel = None

        if use_yolo and feature_extractor.yolo_analyzer and feature_extractor.yolo_analyzer.is_available():
            image_files = sorted([f for f in frames_dir.iterdir() if f.suffix.lower() in [".jpg", ".jpeg", ".png"]])
            
            video_out_dir = ensure_dir(target_dir / "video")
            yolo_video_file = video_out_dir / f"{video_stem}_yolo_detections.mp4"
            yolo_frames_dir = video_out_dir / "frames_yolo"
            
            rendered_video = feature_extractor.yolo_analyzer.render_detection_video(
                frame_paths=image_files,
                output_video_path=yolo_video_file,
                fps=fps,
                render_frames_dir=yolo_frames_dir,
            )
            if rendered_video:
                yolo_video_path_rel = to_relative_path(rendered_video)

        # Step 5: Audio Scene Analysis & Spectrogram Generation
        audio_file = None
        s1_audio = stage1_data.get("outputs", {}).get("audio", {})
        audio_path_rel = s1_audio.get("audio_path") if isinstance(s1_audio, dict) else None
        if audio_path_rel:
            candidate = self.output_root.parent / audio_path_rel if not Path(audio_path_rel).is_absolute() else Path(audio_path_rel)
            if candidate.exists():
                audio_file = candidate
        if not audio_file:
            cand_raw = target_dir / "audio" / f"{video_stem}_audio.wav"
            cand_enh = target_dir / "audio" / f"{video_stem}_audio_enhanced.wav"
            if cand_raw.exists():
                audio_file = cand_raw
            elif cand_enh.exists():
                audio_file = cand_enh

        audio_features = None
        audio_scene_analyzer = AudioSceneAnalyzer()
        audio_scene_data = audio_scene_analyzer.analyze_audio_file(
            audio_path=audio_file if audio_file else Path("non_existent.wav"),
            video_duration_sec=source_info.get("duration_seconds", len(visual_features) / fps),
        )

        # Generate Spectrogram PNG
        spectrogram_path_rel = None
        if audio_file and audio_file.exists():
            spec_file = target_dir / "audio" / f"{video_stem}_spectrogram.png"
            spec_out = audio_scene_analyzer.generate_spectrogram(
                audio_path=audio_file,
                output_png_path=spec_file,
                video_duration_sec=source_info.get("duration_seconds", len(visual_features) / fps),
                overwrite=overwrite,
            )
            if spec_out:
                spectrogram_path_rel = to_relative_path(spec_file)
                audio_scene_data["spectrogram_url"] = f"/api/audio/spectrogram/{video_stem}"

            # Extract frame-aligned audio features
            audio_features = feature_extractor.extract_audio_features(
                audio_path=audio_file,
                num_frames=len(visual_features),
                fps=fps,
            )

        # Step 6: Synthesize Multimodal Scene Description Narrative
        dominant_visual = yolo_summary.get("dominant_scene_type", "Standard Visual Environment")
        dominant_acoustic = audio_scene_data.get("acoustic_scene_type", "Ambient Audio")
        peak_persons = yolo_summary.get("max_person_count", 0)
        peak_vehicles = yolo_summary.get("max_vehicle_count", 0)

        synthesized_narrative = (
            f"Scene characterized primarily as '{dominant_visual}' with peak presence of "
            f"{peak_persons} person(s) and {peak_vehicles} vehicle(s). "
            f"Acoustic landscape identified as '{dominant_acoustic}'. "
            f"{audio_scene_data.get('scene_narrative', '')}"
        ).strip()

        elapsed_time = round(time.time() - start_time, 3)

        # Step 7: Assemble Step 2 Scene Description Metadata Report
        stage2_report = {
            "stage": 2,
            "step": 2,
            "stage_name": "Video & Audio Scene Description",
            "source_video": {
                "file_name": source_info.get("file_name"),
                "file_path": source_info.get("file_path"),
                "duration_seconds": source_info.get("duration_seconds"),
            },
            "processing_metrics": {
                "execution_time_seconds": elapsed_time,
                "fps_evaluated": fps,
                "use_yolo": use_yolo,
                "yolo_model": yolo_model,
                "yolo_conf": yolo_conf,
            },
            "scene_description_summary": {
                "dominant_visual_scene": dominant_visual,
                "dominant_acoustic_scene": dominant_acoustic,
                "synthesized_scene_narrative": synthesized_narrative,
                "num_frames_evaluated": len(visual_features),
                "peak_object_count": yolo_summary.get("peak_object_count", 0),
                "max_person_count": peak_persons,
                "max_car_count": yolo_summary.get("max_car_count", 0),
                "max_vehicle_count": peak_vehicles,
            },
            "semantic_scene_analysis": {
                "dominant_scene_type": dominant_visual,
                "max_person_count": peak_persons,
                "max_car_count": yolo_summary.get("max_car_count", 0),
                "max_vehicle_count": peak_vehicles,
                "avg_person_count": yolo_summary.get("avg_person_count", 0.0),
                "avg_car_count": yolo_summary.get("avg_car_count", 0.0),
                "avg_vehicle_count": yolo_summary.get("avg_vehicle_count", 0.0),
                "peak_object_count": yolo_summary.get("peak_object_count", 0),
                "detected_object_breakdown_max": yolo_summary.get("detected_object_breakdown_max", {}),
            },
            "audio_scene_analysis": audio_scene_data,
            "frame_object_analysis": [
                {
                    "frame_index": f["frame_index"],
                    "timestamp_seconds": round(f["frame_index"] / fps, 3),
                    "semantic_scene_analysis": f,
                }
                for f in visual_features
            ],
            "visual_features": visual_features,
            "audio_features": audio_features,
            "anomaly_events": [],  # Anomaly detection deferred to Step 4
            "outputs": {
                "yolo_detection_video": yolo_video_path_rel,
                "yolo_detection_txt": None,
                "audio_spectrogram": spectrogram_path_rel,
            },
            "input_stage1_ref": to_relative_path(target_dir / "stage1_metadata.json"),
        }

        # Export YOLO text report
        if feature_extractor.yolo_analyzer:
            txt_report_file = target_dir / "yolo_detection_results.txt"
            exported_txt = feature_extractor.yolo_analyzer.export_text_report(
                stage2_report=stage2_report,
                output_txt_path=txt_report_file,
            )
            stage2_report["outputs"]["yolo_detection_txt"] = to_relative_path(exported_txt)

        with open(metadata_file, "w", encoding="utf-8") as f:
            json.dump(stage2_report, f, indent=2)

        logger.info(f"--- Step 2 Scene Description completed in {elapsed_time}s ---")
        if yolo_video_path_rel:
            logger.info(f"YOLO detection video saved to: {yolo_video_path_rel}")
        if stage2_report["outputs"]["yolo_detection_txt"]:
            logger.info(f"YOLO text report saved to: {stage2_report['outputs']['yolo_detection_txt']}")
        if spectrogram_path_rel:
            logger.info(f"STFT Spectrogram saved to: {spectrogram_path_rel}")
        logger.info(f"Stage 2 metadata written to: {to_relative_path(metadata_file)}")

        return stage2_report


# Aliases for clear sequence naming
Step2Pipeline = Stage2Pipeline
SceneDescriptionPipeline = Stage2Pipeline
