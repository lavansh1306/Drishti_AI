import logging
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import numpy as np
from PIL import Image

from .yolo_analyzer import YOLOAnalyzer

logger = logging.getLogger(__name__)


class FeatureExtractor:
    """Extracts frame-level visual features, YOLO object detection metrics, and temporal motion diffs from preprocessed video frames."""

    def __init__(
        self,
        target_size: Optional[tuple[int, int]] = (160, 90),
        use_yolo: bool = True,
        yolo_model: str = "yolov8n.pt",
        yolo_conf: float = 0.25,
    ):
        """
        Args:
            target_size: Optional thumbnail size for fast frame difference computation.
            use_yolo: Whether to enable YOLO object level and semantic scene analysis.
            yolo_model: YOLO model weight file or name (e.g. 'yolov8n.pt').
            yolo_conf: YOLO detection confidence threshold.
        """
        self.target_size = target_size
        self.use_yolo = use_yolo
        self.yolo_analyzer = YOLOAnalyzer(
            model_name=yolo_model,
            conf_threshold=yolo_conf,
            enabled=use_yolo,
        ) if use_yolo else None

    def extract_visual_features(
        self,
        frames_dir: Union[str, Path],
    ) -> Dict[str, Any]:
        """
        Extract visual feature representations and YOLO object-level semantic analysis for frames in frames_dir.

        Args:
            frames_dir: Directory containing extracted frame images.

        Returns:
            Dict containing:
                - 'features': List of feature dicts per frame (brightness, motion_diff, object_counts, scene_context).
                - 'yolo_sequence_summary': Overall video object and semantic scene summary.
        """
        frames_dir = Path(frames_dir)
        if not frames_dir.exists():
            raise FileNotFoundError(f"Frames directory not found: {frames_dir}")

        image_files = sorted(
            [f for f in frames_dir.iterdir() if f.suffix.lower() in [".jpg", ".jpeg", ".png"]]
        )

        if not image_files:
            logger.warning(f"No frame images found in {frames_dir}")
            return {
                "features": [],
                "yolo_sequence_summary": self.yolo_analyzer._empty_sequence_summary() if self.yolo_analyzer else {},
            }

        logger.info(f"Extracting visual features and object analysis for {len(image_files)} frames...")

        features = []
        prev_arr = None

        # Run batch YOLO sequence analysis if available
        yolo_results = None
        if self.yolo_analyzer and self.yolo_analyzer.is_available():
            yolo_results = self.yolo_analyzer.analyze_sequence(image_files)

        for idx, img_path in enumerate(image_files):
            try:
                with Image.open(img_path) as img:
                    img_rgb = img.convert("RGB")
                    
                    if self.target_size:
                        img_resized = img_rgb.resize(self.target_size, Image.Resampling.BILINEAR)
                        arr = np.array(img_resized, dtype=np.float32)
                    else:
                        arr = np.array(img_rgb, dtype=np.float32)

                brightness_mean = float(np.mean(arr))
                brightness_std = float(np.std(arr))
                r_mean = float(np.mean(arr[:, :, 0]))
                g_mean = float(np.mean(arr[:, :, 1]))
                b_mean = float(np.mean(arr[:, :, 2]))

                # Compute motion difference against previous frame
                if prev_arr is not None:
                    diff = np.abs(arr - prev_arr)
                    motion_mean_diff = float(np.mean(diff))
                    motion_max_diff = float(np.max(diff))
                else:
                    motion_mean_diff = 0.0
                    motion_max_diff = 0.0

                prev_arr = arr

                frame_feat = {
                    "frame_index": idx,
                    "frame_file": img_path.name,
                    "brightness_mean": round(brightness_mean, 3),
                    "brightness_std": round(brightness_std, 3),
                    "color_rgb_mean": [round(r_mean, 2), round(g_mean, 2), round(b_mean, 2)],
                    "motion_mean_diff": round(motion_mean_diff, 3),
                    "motion_max_diff": round(motion_max_diff, 3),
                }

                # Attach YOLO object level & semantic scene analysis
                if yolo_results and idx < len(yolo_results["frame_analyses"]):
                    y_analysis = yolo_results["frame_analyses"][idx]
                    frame_feat.update({
                        "object_counts": y_analysis["object_counts"],
                        "total_objects": y_analysis["total_objects"],
                        "person_count": y_analysis["person_count"],
                        "car_count": y_analysis["car_count"],
                        "vehicle_count": y_analysis["vehicle_count"],
                        "detected_classes": y_analysis["detected_classes"],
                        "pedestrian_density": y_analysis["pedestrian_density"],
                        "vehicle_density": y_analysis["vehicle_density"],
                        "scene_context": y_analysis["scene_context"],
                        "detections": y_analysis["detections"],
                    })
                else:
                    frame_feat.update({
                        "object_counts": {},
                        "total_objects": 0,
                        "person_count": 0,
                        "car_count": 0,
                        "vehicle_count": 0,
                        "detected_classes": [],
                        "pedestrian_density": "None",
                        "vehicle_density": "None",
                        "scene_context": "YOLO Analysis Disabled or Unavailable",
                        "detections": [],
                    })

                features.append(frame_feat)

            except Exception as e:
                logger.error(f"Error processing frame {img_path.name}: {e}")
                features.append({
                    "frame_index": idx,
                    "frame_file": img_path.name,
                    "error": str(e),
                    "motion_mean_diff": 0.0,
                    "object_counts": {},
                    "person_count": 0,
                    "car_count": 0,
                    "scene_context": "Error during processing",
                })

        sequence_summary = (
            yolo_results["sequence_summary"]
            if yolo_results
            else (self.yolo_analyzer._empty_sequence_summary() if self.yolo_analyzer else {})
        )

        return {
            "features": features,
            "yolo_sequence_summary": sequence_summary,
        }

    def extract_audio_features(self, audio_path: Union[str, Path], num_frames: int, fps: float) -> Optional[List[Dict[str, Any]]]:
        """
        Extract frame-aligned audio energy features if audio file exists.

        Args:
            audio_path: Path to audio file (e.g. .wav).
            num_frames: Total number of video frames to align audio features with.
            fps: Frame rate of the sampled frames.

        Returns:
            List of audio energy features aligned per video frame interval.
        """
        if not audio_path:
            return None

        audio_path = Path(audio_path)
        if not audio_path.exists() or audio_path.suffix.lower() != ".wav":
            logger.info(f"Audio file {audio_path} not found or not in WAV format for feature alignment.")
            return None

        try:
            with wave.open(str(audio_path), "rb") as wf:
                sr = wf.getframerate()
                n_channels = wf.getnchannels()
                sampwidth = wf.getsampwidth()
                n_frames_audio = wf.getnframes()
                
                raw_bytes = wf.readframes(n_frames_audio)
                
                if sampwidth == 2:
                    audio_data = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32)
                elif sampwidth == 1:
                    audio_data = (np.frombuffer(raw_bytes, dtype=np.uint8).astype(np.float32) - 128)
                else:
                    audio_data = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32)

                if n_channels > 1:
                    audio_data = audio_data.reshape(-1, n_channels).mean(axis=1)

            # Calculate frame window size in audio samples
            frame_duration_sec = 1.0 / (fps if fps and fps > 0 else 1.0)
            samples_per_frame = int(sr * frame_duration_sec)

            audio_features = []
            for i in range(num_frames):
                start_sample = i * samples_per_frame
                end_sample = min((i + 1) * samples_per_frame, len(audio_data))

                if start_sample < len(audio_data):
                    segment = audio_data[start_sample:end_sample]
                    rms_energy = float(np.sqrt(np.mean(segment ** 2))) if len(segment) > 0 else 0.0
                    max_amplitude = float(np.max(np.abs(segment))) if len(segment) > 0 else 0.0
                else:
                    rms_energy = 0.0
                    max_amplitude = 0.0

                audio_features.append({
                    "frame_index": i,
                    "audio_rms_energy": round(rms_energy, 3),
                    "audio_max_amplitude": round(max_amplitude, 3),
                })

            return audio_features

        except Exception as e:
            logger.warning(f"Could not extract audio features from {audio_path}: {e}")
            return None
