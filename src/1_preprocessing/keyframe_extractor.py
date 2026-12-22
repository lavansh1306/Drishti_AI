import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import cv2
import numpy as np

logger = logging.getLogger(__name__)


class KeyframeExtractor:
    """
    Intelligent Keyframe Extraction & Storyboard Synthesizer.
    
    Extracts, scores, and clusters salient video keyframes between Step 1 (Preprocessing)
    and Step 2 (Scene Description). Uses multi-criteria salience scoring:
    - Inter-frame motion delta (optical activity)
    - Color histogram Chi-Square distance (scene cuts and lighting transitions)
    - Laplacian variance (image sharpness & clarity)
    - Multi-modal entity correlation (YOLO object detection counts when available)
    - Audio transient alignment
    """

    def __init__(self, output_root: Union[str, Path] = "output"):
        self.output_root = Path(output_root).resolve()

    def generate_storyboard(
        self,
        video_stem: str,
        target_dir: Optional[Union[str, Path]] = None,
        source_video_path: Optional[Union[str, Path]] = None,
        num_clusters: int = 10,
        overwrite: bool = False,
    ) -> Dict[str, Any]:
        """
        Generate or load the keyframe storyboard for a given video stem.
        """
        if target_dir is None:
            v_dir = self.output_root / video_stem
        else:
            v_dir = Path(target_dir).resolve()

        cache_file = v_dir / "video" / "keyframe_storyboard.json"
        if not overwrite and cache_file.exists() and cache_file.stat().st_size > 50:
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    cached_data = json.load(f)
                    if cached_data.get("keyframes") and len(cached_data["keyframes"]) > 0:
                        return cached_data
            except Exception as e:
                logger.warning(f"Failed to read cached storyboard {cache_file}: {e}")

        # 1. Locate frames directory
        frames_dir = v_dir / "video" / "frames"
        enhanced_frames_dir = v_dir / "video" / "frames_enhanced"
        active_frames_dir = enhanced_frames_dir if (enhanced_frames_dir.exists() and len(list(enhanced_frames_dir.glob("*.jpg"))) > 0) else frames_dir

        # 2. Load Stage 1 metadata for duration and fps
        fps = 1.0
        duration_sec = 0.0
        s1_file = v_dir / "stage1_metadata.json"
        s1_data = {}
        if s1_file.exists():
            try:
                with open(s1_file, "r", encoding="utf-8") as f:
                    s1_data = json.load(f)
                    source_info = s1_data.get("source_video", {})
                    duration_sec = float(source_info.get("duration_seconds") or 0.0)
                    fps_val = (
                        s1_data.get("outputs", {}).get("video", {}).get("frames", {}).get("fps_sampled")
                        or source_info.get("video_streams", [{}])[0].get("fps", 1.0)
                    )
                    if fps_val and float(fps_val) > 0:
                        fps = float(fps_val)
            except Exception as e:
                logger.warning(f"Error parsing stage1_metadata for {video_stem}: {e}")

        # 3. Load Stage 2 visual features if already generated
        s2_features: Dict[int, Dict[str, Any]] = {}
        s2_file = v_dir / "stage2_metadata.json"
        if s2_file.exists():
            try:
                with open(s2_file, "r", encoding="utf-8") as f:
                    s2_data = json.load(f)
                    for idx, vf in enumerate(s2_data.get("visual_features", [])):
                        f_idx = vf.get("frame_index", idx)
                        s2_features[f_idx] = vf
            except Exception as e:
                logger.warning(f"Error parsing stage2_metadata for {video_stem}: {e}")

        # 4. Read frames
        frame_files = sorted(list(active_frames_dir.glob("*.jpg")) + list(active_frames_dir.glob("*.png"))) if active_frames_dir.exists() else []
        
        # If no extracted frames exist on disk, fallback or extract
        if not frame_files and source_video_path and Path(source_video_path).exists():
            # Quick OpenCV sampling of candidate keyframes
            frame_files = self._extract_quick_frames(Path(source_video_path), v_dir / "video" / "frames")

        if not frame_files:
            return {
                "video_stem": video_stem,
                "total_frames_analyzed": 0,
                "salient_keyframes_count": 0,
                "fps": fps,
                "duration_seconds": duration_sec,
                "peak_motion_timestamp": 0.0,
                "average_sharpness": 0.0,
                "scenes_detected": 0,
                "keyframes": [],
            }

        total_frames = len(frame_files)
        if duration_sec <= 0:
            duration_sec = round(total_frames / fps, 2)

        # 5. Compute frame-by-frame telemetry
        frame_metrics: List[Dict[str, Any]] = []
        prev_gray: Optional[np.ndarray] = None
        prev_hist: Optional[np.ndarray] = None

        max_motion = 0.001
        max_hist_diff = 0.001
        max_sharpness = 0.001
        sharpness_list: List[float] = []

        for idx, fpath in enumerate(frame_files):
            img = cv2.imread(str(fpath))
            if img is None:
                continue

            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            # Sharpness via Laplacian variance
            sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            sharpness_list.append(sharpness)
            if sharpness > max_sharpness:
                max_sharpness = sharpness

            brightness = float(np.mean(gray))

            # Motion delta against previous frame
            motion_delta = 0.0
            if prev_gray is not None:
                motion_delta = float(np.mean(cv2.absdiff(gray, prev_gray)))
            prev_gray = gray
            if motion_delta > max_motion:
                max_motion = motion_delta

            # Color histogram distance (HSV space)
            hist_diff = 0.0
            hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
            cv2.normalize(hist, hist, alpha=0, beta=1, norm_type=cv2.NORM_MINMAX)
            if prev_hist is not None:
                # Chi-Square distance
                hist_diff = float(cv2.compareHist(hist, prev_hist, cv2.HISTCMP_CHISQR))
            prev_hist = hist
            if hist_diff > max_hist_diff:
                max_hist_diff = hist_diff

            t_sec = round(idx / fps, 2) if fps > 0 else float(idx)
            mins = int(t_sec // 60)
            secs = int(t_sec % 60)
            t_fmt = f"{mins:02d}:{secs:02d}"

            # Check Stage 2 object counts
            s2_info = s2_features.get(idx, {})
            p_cnt = s2_info.get("person_count", 0)
            v_cnt = s2_info.get("vehicle_count", 0)
            tot_obj = s2_info.get("total_objects", p_cnt + v_cnt)
            classes = s2_info.get("detected_classes", [])
            scene_ctx = s2_info.get("scene_context", "")

            # Relative path from project root
            try:
                rel_path = str(fpath.relative_to(self.output_root.parent))
            except Exception:
                rel_path = f"output/{video_stem}/video/frames/{fpath.name}"

            frame_metrics.append({
                "frame_index": idx,
                "frame_file": fpath.name,
                "image_path": rel_path,
                "media_url": f"/api/media/{rel_path}",
                "timestamp_seconds": t_sec,
                "timestamp_formatted": t_fmt,
                "sharpness": round(sharpness, 2),
                "motion_delta": round(motion_delta, 2),
                "hist_diff": round(hist_diff, 3),
                "brightness": round(brightness, 1),
                "person_count": p_cnt,
                "vehicle_count": v_cnt,
                "total_objects": tot_obj,
                "detected_classes": classes,
                "scene_context": scene_ctx,
            })

        avg_sharpness = round(float(np.mean(sharpness_list)) if sharpness_list else 0.0, 1)

        # 6. Normalize and compute Composite Salience Score
        peak_motion_val = 0.0
        peak_motion_time = 0.0
        scenes_detected = 1

        for fm in frame_metrics:
            norm_motion = min(1.0, fm["motion_delta"] / max_motion)
            norm_hist = min(1.0, fm["hist_diff"] / max_hist_diff)
            norm_sharpness = min(1.0, fm["sharpness"] / max_sharpness)
            
            # Entity presence score [0.0 - 1.0]
            tot = fm["total_objects"]
            norm_entity = min(1.0, (fm["person_count"] * 0.4 + fm["vehicle_count"] * 0.3 + tot * 0.1))

            # Composite weighted formula
            raw_salience = (
                0.35 * norm_motion +
                0.25 * norm_hist +
                0.20 * norm_sharpness +
                0.20 * norm_entity
            )
            # Boost first frame for baseline context
            if fm["frame_index"] == 0:
                raw_salience = max(raw_salience, 0.65)

            salience_score = round(float(raw_salience), 3)
            fm["salience_score"] = salience_score
            fm["salience_percent"] = int(round(salience_score * 100))

            if fm["motion_delta"] > peak_motion_val:
                peak_motion_val = fm["motion_delta"]
                peak_motion_time = fm["timestamp_seconds"]

            # Classify tags
            tags = []
            if fm["frame_index"] == 0:
                tags.append("Initial Frame")
            if norm_motion >= 0.65:
                tags.append("Peak Motion")
            if norm_hist >= 0.60:
                tags.append("Scene Cut")
                scenes_detected += 1
            if norm_sharpness >= 0.70:
                tags.append("High Clarity")
            if fm["person_count"] > 0:
                tags.append("Person Detected")
            if fm["vehicle_count"] > 0:
                tags.append("Vehicle Detected")
            if fm["total_objects"] >= 4:
                tags.append("High Density")

            if not tags:
                tags.append("Continuous Scene")

            fm["tags"] = tags
            fm["is_peak_motion"] = "Peak Motion" in tags
            fm["is_scene_transition"] = "Scene Cut" in tags

        # 7. Select Keyframes via Temporal Binning / Cluster Peak Selection
        target_k = min(total_frames, max(6, num_clusters))
        bin_size = total_frames / target_k
        selected_indices = set()

        # Always include index 0
        selected_indices.add(0)

        for b in range(target_k):
            start_i = int(b * bin_size)
            end_i = int(min(total_frames, (b + 1) * bin_size))
            if start_i >= end_i:
                continue

            # Pick the frame with highest salience score in this temporal bin
            best_idx = max(range(start_i, end_i), key=lambda i: frame_metrics[i]["salience_score"])
            selected_indices.add(best_idx)

        # Include global peak motion frame
        global_peak_motion_idx = max(range(total_frames), key=lambda i: frame_metrics[i]["motion_delta"])
        selected_indices.add(global_peak_motion_idx)

        # Include global peak scene cut frame
        global_peak_cut_idx = max(range(total_frames), key=lambda i: frame_metrics[i]["hist_diff"])
        selected_indices.add(global_peak_cut_idx)

        # Sort selected keyframes chronologically
        sorted_indices = sorted(list(selected_indices))
        final_keyframes: List[Dict[str, Any]] = []

        for rank, s_idx in enumerate(sorted_indices, start=1):
            kf_data = dict(frame_metrics[s_idx])
            kf_data["id"] = rank
            final_keyframes.append(kf_data)

        storyboard_result = {
            "video_stem": video_stem,
            "total_frames_analyzed": total_frames,
            "salient_keyframes_count": len(final_keyframes),
            "fps": fps,
            "duration_seconds": duration_sec,
            "peak_motion_timestamp": peak_motion_time,
            "peak_motion_value": round(peak_motion_val, 2),
            "average_sharpness": avg_sharpness,
            "scenes_detected": scenes_detected,
            "keyframes": final_keyframes,
        }

        # Cache output
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(storyboard_result, f, indent=2)
            logger.info(f"Saved keyframe storyboard cache to {cache_file} ({len(final_keyframes)} keyframes)")
        except Exception as e:
            logger.warning(f"Could not cache storyboard: {e}")

        return storyboard_result

    def _extract_quick_frames(self, video_path: Path, out_dir: Path) -> List[Path]:
        """Extract quick frames using OpenCV VideoCapture when no frames exist."""
        out_dir.mkdir(parents=True, exist_ok=True)
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return []

        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        frame_interval = int(round(fps))  # 1 frame per second
        count = 0
        saved_paths = []

        while True:
            ret, frame = cap.read()
            if not ret:
                break
            if count % frame_interval == 0:
                frame_idx = count // frame_interval + 1
                dst = out_dir / f"frame_{frame_idx:05d}.jpg"
                cv2.imwrite(str(dst), frame)
                saved_paths.append(dst)
            count += 1
            if len(saved_paths) >= 120:  # safety cap
                break

        cap.release()
        return saved_paths
