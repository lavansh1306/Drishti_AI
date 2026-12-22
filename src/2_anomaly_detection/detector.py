import logging
from typing import Any, Dict, List, Optional

import numpy as np

logger = logging.getLogger(__name__)


class AnomalyDetector:
    """
    Stage 2 Anomaly Detector.
    
    Processes visual and audio features over temporal sliding windows to score, threshold,
    and flag anomaly events with consecutive frame noise filtering.
    """

    def __init__(
        self,
        sensitivity_threshold: float = 0.65,
        min_consecutive_frames: int = 2,
        window_size: int = 3,
    ):
        """
        Args:
            sensitivity_threshold: Normalized threshold [0.0 - 1.0] above which frames are candidate anomalies.
            min_consecutive_frames: Number of consecutive flagged frames required to confirm an anomaly event.
            window_size: Temporal sliding window size for smoothing anomaly scores.
        """
        self.sensitivity_threshold = sensitivity_threshold
        self.min_consecutive_frames = min_consecutive_frames
        self.window_size = window_size

    def detect_anomalies(
        self,
        visual_features: List[Dict[str, Any]],
        audio_features: Optional[List[Dict[str, Any]]] = None,
        fps: float = 1.0,
    ) -> Dict[str, Any]:
        """
        Detect anomalies across the video sequence.

        Args:
            visual_features: List of visual features extracted per frame.
            audio_features: Optional list of frame-aligned audio features.
            fps: Frame rate for computing precise timestamps.

        Returns:
            Dict containing frame-by-frame anomaly scores, flagged anomalies, and summary statistics.
        """
        if not visual_features:
            return {
                "num_frames": 0,
                "anomalies_detected": 0,
                "anomaly_events": [],
                "frame_scores": [],
            }

        num_frames = len(visual_features)

        # 1. Collect raw metrics arrays
        motion_diffs = np.array([f.get("motion_mean_diff", 0.0) for f in visual_features], dtype=np.float32)
        brightness_means = np.array([f.get("brightness_mean", 0.0) for f in visual_features], dtype=np.float32)
        
        # Calculate brightness delta between consecutive frames
        brightness_diffs = np.zeros_like(brightness_means)
        if num_frames > 1:
            brightness_diffs[1:] = np.abs(np.diff(brightness_means))

        # Audio energy if available
        if audio_features and len(audio_features) == num_frames:
            audio_rms = np.array([af.get("audio_rms_energy", 0.0) for af in audio_features], dtype=np.float32)
        else:
            audio_rms = np.zeros(num_frames, dtype=np.float32)

        # 2. Normalize components to [0, 1] using robust scaling (min-max / z-score clip)
        def normalize_score(arr: np.ndarray) -> np.ndarray:
            if len(arr) == 0 or np.max(arr) == np.min(arr):
                return np.zeros_like(arr)
            # Use 95th percentile as upper cap to prevent extreme outliers from crushing scale
            p95 = np.percentile(arr, 95)
            denom = p95 if p95 > 0 else np.max(arr)
            scaled = arr / (denom + 1e-6)
            return np.clip(scaled, 0.0, 1.0)

        norm_motion = normalize_score(motion_diffs)
        norm_bright = normalize_score(brightness_diffs)
        norm_audio = normalize_score(audio_rms)

        # Combine visual and audio components into raw anomaly score per frame
        if np.any(audio_rms > 0):
            raw_scores = 0.5 * norm_motion + 0.3 * norm_bright + 0.2 * norm_audio
        else:
            raw_scores = 0.65 * norm_motion + 0.35 * norm_bright

        # 3. Temporal Modeling — Sliding Window Smoothing
        kernel = np.ones(self.window_size) / self.window_size
        smoothed_scores = np.convolve(raw_scores, kernel, mode="same")
        smoothed_scores = np.clip(smoothed_scores, 0.0, 1.0)

        # 4. Thresholding & Candidate Flagging
        is_candidate = smoothed_scores >= self.sensitivity_threshold

        # 5. Consecutive Frame Noise Filtering & Event Grouping
        events = []
        in_event = False
        event_start = 0
        consecutive_count = 0

        for i in range(num_frames):
            if is_candidate[i]:
                if not in_event:
                    in_event = True
                    event_start = i
                consecutive_count += 1
            else:
                if in_event:
                    if consecutive_count >= self.min_consecutive_frames:
                        events.append((event_start, i - 1))
                    in_event = False
                    consecutive_count = 0

        if in_event and consecutive_count >= self.min_consecutive_frames:
            events.append((event_start, num_frames - 1))

        # 6. Format Anomaly Event Summary
        frame_duration = 1.0 / (fps if fps and fps > 0 else 1.0)
        anomaly_events = []

        for idx, (start_idx, end_idx) in enumerate(events, 1):
            segment_scores = smoothed_scores[start_idx : end_idx + 1]
            start_sec = round(start_idx * frame_duration, 2)
            end_sec = round((end_idx + 1) * frame_duration, 2)

            # Determine predominant anomaly type
            motion_contrib = np.mean(norm_motion[start_idx : end_idx + 1])
            bright_contrib = np.mean(norm_bright[start_idx : end_idx + 1])
            audio_contrib = np.mean(norm_audio[start_idx : end_idx + 1])

            # Extract YOLO object analysis for event segment
            segment_features = visual_features[start_idx : end_idx + 1]
            peak_persons = max([f.get("person_count", 0) for f in segment_features], default=0)
            peak_cars = max([f.get("car_count", 0) for f in segment_features], default=0)
            peak_vehicles = max([f.get("vehicle_count", 0) for f in segment_features], default=0)

            # Aggregate object counts during event
            event_object_breakdown: Dict[str, int] = {}
            for f in segment_features:
                for cls_name, cnt in f.get("object_counts", {}).items():
                    event_object_breakdown[cls_name] = max(event_object_breakdown.get(cls_name, 0), cnt)

            # Dominant scene context during event
            scene_contexts = [f.get("scene_context", "") for f in segment_features if f.get("scene_context")]
            event_scene_context = scene_contexts[0] if scene_contexts else "Standard Activity"

            if peak_persons >= 5 and motion_contrib > 0.3:
                anomaly_type = "crowd_motion_spike"
            elif peak_cars >= 4 and motion_contrib > 0.3:
                anomaly_type = "vehicle_traffic_surge"
            elif audio_contrib > 0.4 and audio_contrib >= motion_contrib:
                anomaly_type = "audio_volume_spike"
            elif bright_contrib > motion_contrib and bright_contrib > 0.4:
                anomaly_type = "sudden_brightness_change"
            else:
                anomaly_type = "visual_motion_spike"

            anomaly_events.append({
                "anomaly_id": f"ANOM_{idx:03d}",
                "anomaly_type": anomaly_type,
                "start_frame": start_idx,
                "end_frame": end_idx,
                "start_time_seconds": start_sec,
                "end_time_seconds": end_sec,
                "duration_seconds": round(end_sec - start_sec, 2),
                "peak_score": round(float(np.max(segment_scores)), 3),
                "mean_score": round(float(np.mean(segment_scores)), 3),
                "confidence": round(min(1.0, float(np.max(segment_scores)) * 1.1), 2),
                "object_analysis": {
                    "peak_person_count": peak_persons,
                    "peak_car_count": peak_cars,
                    "peak_vehicle_count": peak_vehicles,
                    "event_scene_context": event_scene_context,
                    "object_breakdown": event_object_breakdown,
                },
            })

        # Frame level summary list
        frame_scores_list = []
        for i in range(num_frames):
            vf = visual_features[i] if i < len(visual_features) else {}
            frame_scores_list.append({
                "frame_index": i,
                "timestamp_seconds": round(i * frame_duration, 2),
                "anomaly_score": round(float(smoothed_scores[i]), 3),
                "is_anomalous": bool(any(e["start_frame"] <= i <= e["end_frame"] for e in anomaly_events)),
                "semantic_scene_analysis": {
                    "person_count": vf.get("person_count", 0),
                    "car_count": vf.get("car_count", 0),
                    "vehicle_count": vf.get("vehicle_count", 0),
                    "total_objects": vf.get("total_objects", 0),
                    "pedestrian_density": vf.get("pedestrian_density", "None"),
                    "vehicle_density": vf.get("vehicle_density", "None"),
                    "scene_context": vf.get("scene_context", "N/A"),
                    "object_counts": vf.get("object_counts", {}),
                },
                "metrics": {
                    "motion_diff": round(float(motion_diffs[i]), 3),
                    "brightness_mean": round(float(brightness_means[i]), 3),
                    "audio_rms": round(float(audio_rms[i]), 3) if np.any(audio_rms > 0) else None,
                },
            })

        logger.info(f"Stage 2 Detection: Evaluated {num_frames} frames, flagged {len(anomaly_events)} anomaly events.")

        return {
            "num_frames_evaluated": num_frames,
            "anomalies_detected_count": len(anomaly_events),
            "sensitivity_threshold": self.sensitivity_threshold,
            "min_consecutive_frames": self.min_consecutive_frames,
            "anomaly_events": anomaly_events,
            "frame_scores": frame_scores_list,
        }
