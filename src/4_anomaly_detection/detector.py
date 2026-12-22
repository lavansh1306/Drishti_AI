import logging
from typing import Any, Dict, List, Optional
import numpy as np

logger = logging.getLogger(__name__)


class AnomalyDetector:
    """
    Step 4 Anomaly Detector.
    
    Synthesizes frame-level visual kinematics, acoustic telemetry, and Step 3 LLM/VLM semantic
    incident intelligence to compute calibrated anomaly scores, identify temporal anomaly boundaries,
    and generate unified operational triage records with multi-tier explainability.
    """

    def __init__(
        self,
        sensitivity_threshold: float = 0.55,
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

    def detect_multimodal_anomalies(
        self,
        visual_features: List[Dict[str, Any]],
        audio_features: Optional[List[Dict[str, Any]]] = None,
        audio_scene_data: Optional[Dict[str, Any]] = None,
        stage3_data: Optional[Dict[str, Any]] = None,
        fps: float = 1.0,
    ) -> Dict[str, Any]:
        """
        Detect anomalies across the video sequence by fusing Step 2 scene metrics and Step 3 VLM intelligence.

        Args:
            visual_features: List of visual features extracted per frame in Step 2.
            audio_features: Optional list of frame-aligned audio features from Step 2.
            audio_scene_data: Optional audio scene analysis from Step 2.
            stage3_data: Optional Step 3 LLM & VLM intelligence report.
            fps: Frame sampling rate for timestamps.

        Returns:
            Dict containing frame scores, anomaly events, and detection summary statistics.
        """
        if not visual_features:
            return {
                "num_frames_evaluated": 0,
                "anomalies_detected_count": 0,
                "anomaly_events": [],
                "frame_scores": [],
                "detection_summary": {
                    "total_anomalies_detected": 0,
                    "critical_severity_count": 0,
                    "warning_severity_count": 0,
                    "low_severity_count": 0,
                },
            }

        num_frames = len(visual_features)
        frame_duration = 1.0 / (fps if fps and fps > 0 else 1.0)

        # 1. Collect raw metrics arrays
        motion_diffs = np.array([f.get("motion_mean_diff", 0.0) for f in visual_features], dtype=np.float32)
        brightness_means = np.array([f.get("brightness_mean", 0.0) for f in visual_features], dtype=np.float32)
        
        brightness_diffs = np.zeros_like(brightness_means)
        if num_frames > 1:
            brightness_diffs[1:] = np.abs(np.diff(brightness_means))

        if audio_features and len(audio_features) == num_frames:
            audio_rms = np.array([af.get("audio_rms_energy", 0.0) for af in audio_features], dtype=np.float32)
        else:
            audio_rms = np.zeros(num_frames, dtype=np.float32)

        # 2. Robust normalization [0.0 - 1.0]
        def normalize_score(arr: np.ndarray) -> np.ndarray:
            if len(arr) == 0 or np.max(arr) == np.min(arr):
                return np.zeros_like(arr)
            p95 = np.percentile(arr, 95)
            denom = p95 if p95 > 0 else np.max(arr)
            scaled = arr / (denom + 1e-6)
            return np.clip(scaled, 0.0, 1.0)

        norm_motion = normalize_score(motion_diffs)
        norm_bright = normalize_score(brightness_diffs)
        norm_audio = normalize_score(audio_rms)

        if np.any(audio_rms > 0):
            raw_scores = 0.5 * norm_motion + 0.3 * norm_bright + 0.2 * norm_audio
        else:
            raw_scores = 0.65 * norm_motion + 0.35 * norm_bright

        # 3. Temporal Modeling: Sliding Window Smoothing
        kernel = np.ones(self.window_size) / self.window_size
        smoothed_scores = np.convolve(raw_scores, kernel, mode="same")
        smoothed_scores = np.clip(smoothed_scores, 0.0, 1.0)

        # 4. Thresholding & Consecutive Frame Filtering
        is_candidate = smoothed_scores >= self.sensitivity_threshold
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

        # Extract Step 3 VLM incidents and reasoning if available
        vlm_incidents = []
        contextual_reasoning = {}
        if stage3_data:
            vlm_incidents = stage3_data.get("flagged_incidents", [])
            contextual_reasoning = stage3_data.get("contextual_reasoning", {})

        # 5. Format Statistical Anomaly Events and Correlate with Step 3 VLM Intelligence
        anomaly_events = []
        matched_vlm_indices = set()

        for idx, (start_idx, end_idx) in enumerate(events, 1):
            segment_scores = smoothed_scores[start_idx : end_idx + 1]
            start_sec = round(start_idx * frame_duration, 2)
            end_sec = round((end_idx + 1) * frame_duration, 2)
            peak_val = round(float(np.max(segment_scores)), 3)
            mean_val = round(float(np.mean(segment_scores)), 3)

            motion_contrib = float(np.mean(norm_motion[start_idx : end_idx + 1]))
            bright_contrib = float(np.mean(norm_bright[start_idx : end_idx + 1]))
            audio_contrib = float(np.mean(norm_audio[start_idx : end_idx + 1]))

            segment_features = visual_features[start_idx : end_idx + 1]
            peak_persons = max([f.get("person_count", 0) for f in segment_features], default=0)
            peak_cars = max([f.get("car_count", 0) for f in segment_features], default=0)
            peak_vehicles = max([f.get("vehicle_count", 0) for f in segment_features], default=0)
            has_man_down = any(f.get("man_down_detected") for f in segment_features)
            has_near_miss = any(f.get("machinery_proximity_risk") for f in segment_features)

            event_object_breakdown: Dict[str, int] = {}
            for f in segment_features:
                for cls_name, cnt in f.get("object_counts", {}).items():
                    event_object_breakdown[cls_name] = max(event_object_breakdown.get(cls_name, 0), cnt)

            scene_contexts = [f.get("scene_context", "") for f in segment_features if f.get("scene_context")]
            event_scene_context = scene_contexts[0] if scene_contexts else "Surveillance Scene"

            # Determine anomaly classification
            if has_man_down:
                anomaly_type = "person_fall_or_man_down"
                title = "Person Fall / Prone Posture Detected"
            elif has_near_miss and peak_persons > 0 and peak_vehicles > 0:
                anomaly_type = "person_vehicle_proximity_conflict"
                title = "Person-Vehicle Close Proximity / Near-Miss"
            elif audio_contrib > 0.4 and audio_contrib >= motion_contrib:
                audio_scene_type = (audio_scene_data or {}).get("acoustic_scene_type", "")
                if "hiss" in audio_scene_type.lower():
                    anomaly_type = "high_frequency_acoustic_hiss"
                    title = "High-Frequency Acoustic Transient / Hiss"
                else:
                    anomaly_type = "acoustic_energy_surge"
                    title = "Sudden Acoustic Impact / Energy Surge"
            elif bright_contrib > motion_contrib and bright_contrib > 0.4:
                anomaly_type = "sudden_illumination_flash"
                title = "Sudden Illumination / Flash Optical Surge"
            elif peak_persons >= 5 and motion_contrib > 0.3:
                anomaly_type = "crowd_rapid_displacement"
                title = "Crowd Surge / Rapid Displacement"
            else:
                anomaly_type = "kinematic_motion_anomaly"
                title = "Sudden Motion & Kinematic Anomaly"

            # Check for overlapping Step 3 VLM flagged incident
            vlm_match = None
            for v_idx, v_inc in enumerate(vlm_incidents):
                try:
                    v_time = float(v_inc.get("timestamp_seconds", 0.0))
                except Exception:
                    v_time = 0.0
                if (start_sec - 2.5) <= v_time <= (end_sec + 2.5):
                    vlm_match = v_inc
                    matched_vlm_indices.add(v_idx)
                    break

            # If VLM matched, enrich with semantic intelligence
            screenshot_file = None
            screenshot_abs_path = None
            vlm_severity = None
            description = f"Anomaly event ({anomaly_type}) detected with peak anomaly score {peak_val}."

            if vlm_match:
                title = vlm_match.get("incident_title") or title
                description = vlm_match.get("description") or description
                vlm_severity = vlm_match.get("severity")
                screenshot_file = vlm_match.get("screenshot_file")
                screenshot_abs_path = vlm_match.get("screenshot_abs_path")

            # Determine severity
            if vlm_severity:
                sev_lower = str(vlm_severity).lower()
                if "crit" in sev_lower or "high" in sev_lower:
                    severity = "Critical"
                elif "warn" in sev_lower or "med" in sev_lower:
                    severity = "Warning"
                else:
                    severity = "Low"
            else:
                if has_man_down or peak_val >= 0.75:
                    severity = "Critical"
                elif has_near_miss or peak_val >= 0.55:
                    severity = "Warning"
                else:
                    severity = "Low"

            # Multi-Tier Cognitive Explainability (XAI Trace)
            xai_trace = {
                "tier1_sensor_baseline": {
                    "motion_contribution": round(motion_contrib, 3),
                    "brightness_delta": round(bright_contrib, 3),
                    "audio_rms_level": round(audio_contrib, 3),
                },
                "tier2_scene_grounding": {
                    "peak_persons": peak_persons,
                    "peak_vehicles": peak_vehicles,
                    "scene_context": event_scene_context,
                    "man_down_detected": has_man_down,
                    "proximity_risk": has_near_miss,
                    "object_breakdown": event_object_breakdown,
                },
                "tier3_llm_reasoning": {
                    "vlm_corroborated": bool(vlm_match),
                    "threat_assessment": contextual_reasoning.get("safety_and_risk_evaluation", "Assessed via multimodal sensor telemetry & behavioral heuristics"),
                    "causal_dynamics": contextual_reasoning.get("causal_dynamics", "Kinematic variance detected in monitored scene"),
                },
            }

            anomaly_events.append({
                "anomaly_id": f"ANOM_{len(anomaly_events) + 1:03d}",
                "title": title,
                "anomaly_type": anomaly_type,
                "severity": severity,
                "start_frame": start_idx,
                "end_frame": end_idx,
                "start_time_seconds": start_sec,
                "end_time_seconds": end_sec,
                "duration_seconds": round(end_sec - start_sec, 2),
                "peak_score": peak_val,
                "mean_score": mean_val,
                "confidence": round(min(1.0, peak_val * 1.15), 2),
                "description": description,
                "screenshot_file": screenshot_file,
                "screenshot_abs_path": screenshot_abs_path,
                "source_stage": 4,
                "object_analysis": {
                    "peak_person_count": peak_persons,
                    "peak_car_count": peak_cars,
                    "peak_vehicle_count": peak_vehicles,
                    "event_scene_context": event_scene_context,
                    "object_breakdown": event_object_breakdown,
                },
                "xai_trace": xai_trace,
            })

        # 6. Add non-motion Step 3 VLM Flagged Incidents to Unified Anomaly Sequence
        for v_idx, v_inc in enumerate(vlm_incidents):
            if v_idx not in matched_vlm_indices:
                try:
                    t_sec = round(float(v_inc.get("timestamp_seconds", 0.0)), 2)
                except Exception:
                    t_sec = 0.0

                frame_idx = min(num_frames - 1, max(0, int(round(t_sec * fps))))
                v_sev = v_inc.get("severity", "Medium")
                sev_lower = str(v_sev).lower()
                if "crit" in sev_lower or "high" in sev_lower:
                    severity = "Critical"
                    score_estimate = 0.85
                elif "warn" in sev_lower or "med" in sev_lower:
                    severity = "Warning"
                    score_estimate = 0.65
                else:
                    severity = "Low"
                    score_estimate = 0.45

                xai_trace = {
                    "tier1_sensor_baseline": {
                        "motion_contribution": round(float(norm_motion[frame_idx]), 3) if frame_idx < len(norm_motion) else 0.0,
                        "brightness_delta": round(float(norm_bright[frame_idx]), 3) if frame_idx < len(norm_bright) else 0.0,
                        "audio_rms_level": round(float(norm_audio[frame_idx]), 3) if frame_idx < len(norm_audio) else 0.0,
                    },
                    "tier2_scene_grounding": {
                        "scene_context": visual_features[frame_idx].get("scene_context", "Semantic Incident"),
                        "object_counts": visual_features[frame_idx].get("object_counts", {}),
                    },
                    "tier3_llm_reasoning": {
                        "vlm_corroborated": True,
                        "threat_assessment": contextual_reasoning.get("safety_and_risk_evaluation", v_inc.get("description", "")),
                        "causal_dynamics": contextual_reasoning.get("causal_dynamics", "Semantic observation flagged by VLM"),
                    },
                }

                v_title = v_inc.get("incident_title", "Flagged Surveillance Anomaly")
                v_desc_lower = (v_inc.get("description", "") + " " + v_title).lower()
                if "fall" in v_desc_lower or "man-down" in v_desc_lower or "slip" in v_desc_lower or "collapse" in v_desc_lower:
                    v_type = "person_fall_or_man_down"
                elif "theft" in v_desc_lower or "snatch" in v_desc_lower or "robbery" in v_desc_lower or "steal" in v_desc_lower:
                    v_type = "theft_or_unauthorized_taking"
                elif "restricted" in v_desc_lower or "perimeter" in v_desc_lower or "boundary" in v_desc_lower or "intrusion" in v_desc_lower:
                    v_type = "restricted_zone_breach"
                elif "near-miss" in v_desc_lower or "crash" in v_desc_lower or "collision" in v_desc_lower or "vehicle" in v_desc_lower:
                    v_type = "person_vehicle_proximity_conflict"
                elif "fight" in v_desc_lower or "assault" in v_desc_lower or "altercation" in v_desc_lower:
                    v_type = "physical_altercation"
                else:
                    v_type = "semantic_surveillance_anomaly"

                anomaly_events.append({
                    "anomaly_id": f"ANOM_{len(anomaly_events) + 1:03d}",
                    "title": v_title,
                    "anomaly_type": v_type,
                    "severity": severity,
                    "start_frame": frame_idx,
                    "end_frame": min(num_frames - 1, frame_idx + int(round(fps * 2.0))),
                    "start_time_seconds": t_sec,
                    "end_time_seconds": round(t_sec + 2.0, 2),
                    "duration_seconds": 2.0,
                    "peak_score": score_estimate,
                    "mean_score": score_estimate,
                    "confidence": 0.88,
                    "description": v_inc.get("description", "Identified by Step 3 VLM Reasoning Engine."),
                    "screenshot_file": v_inc.get("screenshot_file"),
                    "screenshot_abs_path": v_inc.get("screenshot_abs_path"),
                    "source_stage": 4,
                    "object_analysis": {
                        "peak_person_count": visual_features[frame_idx].get("person_count", 0),
                        "peak_car_count": visual_features[frame_idx].get("car_count", 0),
                        "peak_vehicle_count": visual_features[frame_idx].get("vehicle_count", 0),
                        "event_scene_context": visual_features[frame_idx].get("scene_context", "Flagged Event"),
                        "object_breakdown": visual_features[frame_idx].get("object_counts", {}),
                    },
                    "xai_trace": xai_trace,
                })

        # Sort anomaly events chronologically
        anomaly_events.sort(key=lambda x: x.get("start_time_seconds", 0.0))

        # Re-index anomaly IDs cleanly
        for i, ev in enumerate(anomaly_events, 1):
            ev["anomaly_id"] = f"ANOM_{i:03d}"

        # 7. Build Frame-by-Frame Scores List
        frame_scores_list = []
        for i in range(num_frames):
            vf = visual_features[i] if i < len(visual_features) else {}
            is_anom = any(e["start_frame"] <= i <= e["end_frame"] for e in anomaly_events)
            frame_scores_list.append({
                "frame_index": i,
                "timestamp_seconds": round(i * frame_duration, 2),
                "anomaly_score": round(float(smoothed_scores[i]), 3),
                "is_anomalous": is_anom,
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

        crit_count = sum(1 for e in anomaly_events if e["severity"] == "Critical")
        warn_count = sum(1 for e in anomaly_events if e["severity"] == "Warning")
        low_count = sum(1 for e in anomaly_events if e["severity"] == "Low")

        detection_summary = {
            "total_anomalies_detected": len(anomaly_events),
            "critical_severity_count": crit_count,
            "warning_severity_count": warn_count,
            "low_severity_count": low_count,
            "num_frames_evaluated": num_frames,
            "sensitivity_threshold": self.sensitivity_threshold,
            "min_consecutive_frames": self.min_consecutive_frames,
        }

        logger.info(f"Step 4 Anomaly Detection: Flagged {len(anomaly_events)} anomaly events "
                    f"({crit_count} Critical, {warn_count} Warning, {low_count} Low).")

        return {
            "num_frames_evaluated": num_frames,
            "anomalies_detected_count": len(anomaly_events),
            "detection_summary": detection_summary,
            "anomaly_events": anomaly_events,
            "frame_scores": frame_scores_list,
        }

    # Backward compatibility method alias
    detect_anomalies = detect_multimodal_anomalies
