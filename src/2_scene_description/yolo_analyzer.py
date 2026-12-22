import datetime
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import cv2
import numpy as np

logger = logging.getLogger(__name__)


class YOLOAnalyzer:
    """
    Surveillance & Scene Understanding YOLO Analyzer for Stage 2.
    
    Uses Ultralytics YOLO to detect persons and vehicles, compute spatial kinematics
    (posture aspect ratios, person-vehicle proximity checks), synthesize semantic scene contexts,
    render annotated detection videos, and export telemetry reports.
    """

    # Primary COCO vehicle categories
    VEHICLE_CLASSES = {"car", "bus", "truck", "motorcycle", "bicycle"}

    def __init__(
        self,
        model_name: str = "yolov8n.pt",
        conf_threshold: float = 0.25,
        enabled: bool = True,
    ):
        """
        Args:
            model_name: YOLO model file or identifier (e.g. 'yolov8n.pt', 'yolov8s.pt').
            conf_threshold: Minimum confidence score threshold for object detections [0.0 - 1.0].
            enabled: Whether to attempt initializing YOLO model.
        """
        self.model_name = model_name
        self.conf_threshold = conf_threshold
        self.enabled = enabled
        self.model = None
        self._is_initialized = False

        if self.enabled:
            self._initialize_model()

    def _initialize_model(self) -> None:
        """Attempt to load Ultralytics YOLO model with fallback handling."""
        try:
            from ultralytics import YOLO

            logger.info(f"Loading YOLO model '{self.model_name}' for Stage 2 object & semantic scene analysis...")
            self.model = YOLO(self.model_name)
            self._is_initialized = True
            logger.info("YOLO model loaded successfully.")
        except Exception as e:
            logger.warning(f"Could not initialize YOLO model ({e}). Stage 2 will proceed with default semantic fallback.")
            self.model = None
            self._is_initialized = False

    def is_available(self) -> bool:
        """Check if YOLO analyzer is initialized and available."""
        return self._is_initialized and self.model is not None

    def analyze_frame(self, frame_input: Union[str, Path, np.ndarray]) -> Dict[str, Any]:
        """
        Perform object detection, spatial kinematics, and semantic scene analysis on a single frame.

        Args:
            frame_input: Path to frame image file or numpy RGB array.

        Returns:
            Dict containing object counts, detected classes, bounding box summaries,
            posture analysis, proximity warnings, and semantic scene context.
        """
        default_analysis = {
            "object_counts": {"person": 0, "car": 0},
            "total_objects": 0,
            "person_count": 0,
            "car_count": 0,
            "vehicle_count": 0,
            "detected_classes": [],
            "pedestrian_density": "None",
            "worker_density": "None",
            "vehicle_density": "None",
            "machinery_density": "None",
            "man_down_detected": False,
            "machinery_proximity_risk": False,
            "hazard_flags": [],
            "safety_status": "NOMINAL",
            "scene_context": "Unanalyzed / Model Unavailable",
            "detections": [],
        }

        if not self.is_available():
            return default_analysis

        try:
            # Run YOLO inference
            results = self.model.predict(
                source=frame_input,
                conf=self.conf_threshold,
                verbose=False,
            )

            if not results or len(results) == 0:
                return default_analysis

            result = results[0]
            boxes = result.boxes

            object_counts: Dict[str, int] = {}
            detections: List[Dict[str, Any]] = []

            person_count = 0
            car_count = 0
            vehicle_count = 0
            person_boxes = []
            vehicle_boxes = []
            man_down_detected = False

            if boxes is not None and len(boxes) > 0:
                for box in boxes:
                    cls_id = int(box.cls[0].item())
                    cls_name = str(result.names.get(cls_id, f"class_{cls_id}")).lower()
                    conf = float(box.conf[0].item())
                    xyxy = [round(float(coord), 1) for coord in box.xyxy[0].tolist()]

                    object_counts[cls_name] = object_counts.get(cls_name, 0) + 1

                    w = max(1.0, xyxy[2] - xyxy[0])
                    h = max(1.0, xyxy[3] - xyxy[1])
                    aspect_ratio = round(h / w, 2)

                    det_entry = {
                        "class": cls_name,
                        "confidence": round(conf, 3),
                        "bbox": xyxy,
                        "aspect_ratio": aspect_ratio,
                    }

                    if cls_name == "person":
                        person_count += 1
                        # Kinematic posture check: normal standing/walking AR >= 1.0.
                        # Prone/fallen person has horizontal profile: AR < 0.75
                        is_prone = bool(aspect_ratio < 0.75 and conf >= 0.35)
                        det_entry["posture"] = "horizontal_or_fallen" if is_prone else "upright"
                        det_entry["man_down_candidate"] = is_prone
                        if is_prone:
                            man_down_detected = True
                        person_boxes.append(xyxy)
                    elif cls_name == "car":
                        car_count += 1
                    
                    if cls_name in self.VEHICLE_CLASSES:
                        vehicle_count += 1
                        vehicle_boxes.append(xyxy)

                    detections.append(det_entry)

            total_objects = len(detections)
            detected_classes = sorted(list(object_counts.keys()))

            # Person-Vehicle Proximity Check
            machinery_proximity_risk = False
            if person_boxes and vehicle_boxes:
                for p_box in person_boxes:
                    p_cx, p_cy = (p_box[0] + p_box[2]) / 2.0, (p_box[1] + p_box[3]) / 2.0
                    for v_box in vehicle_boxes:
                        v_cx, v_cy = (v_box[0] + v_box[2]) / 2.0, (v_box[1] + v_box[3]) / 2.0
                        # Check bounding box intersection or close spatial distance
                        overlap_x = max(0, min(p_box[2], v_box[2]) - max(p_box[0], v_box[0]))
                        overlap_y = max(0, min(p_box[3], v_box[3]) - max(p_box[1], v_box[1]))
                        if overlap_x > 0 and overlap_y > 0:
                            machinery_proximity_risk = True
                            break
                        dist_sq = (p_cx - v_cx) ** 2 + (p_cy - v_cy) ** 2
                        # If center distance is within close proximity threshold (140 pixels)
                        if dist_sq < (140.0 ** 2):
                            machinery_proximity_risk = True
                            break
                    if machinery_proximity_risk:
                        break

            # Assemble Alert Flags & Scene Status
            hazard_flags = []
            if man_down_detected:
                hazard_flags.append("PERSON_FALLEN_DETECTED")
            if machinery_proximity_risk:
                hazard_flags.append("PERSON_VEHICLE_PROXIMITY_ALERT")
            if person_count >= 6:
                hazard_flags.append("HIGH_CROWD_DENSITY_SURGE")

            if man_down_detected or (machinery_proximity_risk and person_count > 0):
                safety_status = "CRITICAL_ALERT" if man_down_detected else "WARNING"
            elif hazard_flags:
                safety_status = "WARNING"
            else:
                safety_status = "NOMINAL"

            # Semantic Scene Density & Context Analysis
            pedestrian_density = self._classify_pedestrian_density(person_count)
            vehicle_density = self._classify_vehicle_density(vehicle_count)
            scene_context = self._generate_scene_context_description(
                person_count=person_count,
                car_count=car_count,
                vehicle_count=vehicle_count,
                object_counts=object_counts,
                total_objects=total_objects,
                man_down_detected=man_down_detected,
                machinery_proximity_risk=machinery_proximity_risk,
            )

            return {
                "object_counts": object_counts,
                "total_objects": total_objects,
                "person_count": person_count,
                "car_count": car_count,
                "vehicle_count": vehicle_count,
                "detected_classes": detected_classes,
                "pedestrian_density": pedestrian_density,
                "worker_density": pedestrian_density,
                "vehicle_density": vehicle_density,
                "machinery_density": vehicle_density,
                "man_down_detected": man_down_detected,
                "machinery_proximity_risk": machinery_proximity_risk,
                "hazard_flags": hazard_flags,
                "safety_status": safety_status,
                "scene_context": scene_context,
                "detections": detections,
            }

        except Exception as e:
            logger.error(f"Error during YOLO frame analysis: {e}")
            return default_analysis

    def analyze_sequence(self, frame_paths: List[Union[str, Path]]) -> Dict[str, Any]:
        """
        Analyze a sequence of frames and compile temporal object counts and semantic scene metrics.

        Args:
            frame_paths: List of paths to frame images in temporal order.

        Returns:
            Dict containing list of per-frame YOLO results and overall sequence object summary.
        """
        frame_analyses: List[Dict[str, Any]] = []

        if not frame_paths:
            return {
                "frame_analyses": [],
                "sequence_summary": self._empty_sequence_summary(),
            }

        logger.info(f"Running YOLO object & semantic scene analysis on {len(frame_paths)} frames...")

        for idx, fpath in enumerate(frame_paths):
            analysis = self.analyze_frame(fpath)
            analysis["frame_index"] = idx
            analysis["frame_file"] = Path(fpath).name
            frame_analyses.append(analysis)

        # Aggregate sequence-level semantic summary
        sequence_summary = self._summarize_sequence(frame_analyses)
        return {
            "frame_analyses": frame_analyses,
            "sequence_summary": sequence_summary,
        }

    def render_detection_video(
        self,
        frame_paths: List[Union[str, Path]],
        output_video_path: Union[str, Path],
        fps: float = 1.0,
        render_frames_dir: Optional[Union[str, Path]] = None,
    ) -> Optional[Path]:
        """
        Render YOLO detection bounding boxes and semantic overlay onto output video and annotated frames.

        Args:
            frame_paths: List of paths to input frame images.
            output_video_path: Destination path for rendered annotated output video (.mp4).
            fps: Frame rate for the output video.
            render_frames_dir: Optional directory to save individual annotated frame images.

        Returns:
            Path to rendered output video if successful, None otherwise.
        """
        if not self.is_available() or not frame_paths:
            logger.warning("YOLO model unavailable or no frame paths provided for video rendering.")
            return None

        output_video_path = Path(output_video_path).resolve()
        output_video_path.parent.mkdir(parents=True, exist_ok=True)
        raw_temp_path = output_video_path.with_name(f"{output_video_path.stem}_temp_raw.mp4")

        if render_frames_dir:
            render_frames_dir = Path(render_frames_dir).resolve()
            render_frames_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"Rendering YOLO detection output video to: {output_video_path} (FPS: {fps})...")

        writer = None
        frame_size = None

        try:
            for idx, fpath in enumerate(frame_paths):
                # Run YOLO inference to get plottable result
                results = self.model.predict(
                    source=fpath,
                    conf=self.conf_threshold,
                    verbose=False,
                )

                if not results or len(results) == 0:
                    img_bgr = cv2.imread(str(fpath))
                else:
                    res = results[0]
                    img_bgr = res.plot()  # Returns BGR numpy array with rendered bounding boxes & labels

                h, w = img_bgr.shape[:2]
                if frame_size is None:
                    frame_size = (w, h)
                    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                    writer = cv2.VideoWriter(str(raw_temp_path), fourcc, fps, frame_size)

                # Overlay informative top header bar with object count & alert summary
                analysis = self.analyze_frame(fpath)
                safety_tag = analysis.get("safety_status", "NOMINAL")
                flags = analysis.get("hazard_flags", [])
                flags_str = f" | ALERT: {','.join(flags)}" if flags else ""
                header_text = (
                    f"Frame {idx:04d} | Persons: {analysis['person_count']} | "
                    f"Vehicles: {analysis['vehicle_count']} | Status: {safety_tag}{flags_str}"
                )

                # Semi-transparent overlay banner
                banner_h = min(46, int(h * 0.09))
                overlay = img_bgr.copy()
                banner_color = (20, 20, 140) if safety_tag in ("CRITICAL_ALERT", "CRITICAL_HAZARD") else ((30, 100, 140) if safety_tag == "WARNING" else (30, 30, 30))
                cv2.rectangle(overlay, (0, 0), (w, banner_h), banner_color, -1)
                alpha = 0.78
                cv2.addWeighted(overlay, alpha, img_bgr, 1 - alpha, 0, img_bgr)

                # Draw header text
                font_scale = max(0.42, banner_h / 75.0)
                thickness = 1 if font_scale < 0.6 else 2
                text_color = (0, 100, 255) if safety_tag in ("CRITICAL_ALERT", "CRITICAL_HAZARD") else ((0, 220, 255) if safety_tag == "WARNING" else (240, 240, 240))
                cv2.putText(
                    img_bgr,
                    header_text,
                    (10, int(banner_h * 0.68)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    font_scale,
                    text_color,
                    thickness,
                    cv2.LINE_AA,
                )

                if writer is not None:
                    writer.write(img_bgr)

                if render_frames_dir:
                    saved_frame_path = render_frames_dir / f"frame_{idx:04d}_yolo.jpg"
                    cv2.imwrite(str(saved_frame_path), img_bgr)

            if writer is not None:
                writer.release()

            # Transcode to web browser-compliant H.264 (avc1/yuv420p) with faststart
            import subprocess
            try:
                cmd = [
                    "ffmpeg", "-y",
                    "-i", str(raw_temp_path),
                    "-c:v", "libx264",
                    "-pix_fmt", "yuv420p",
                    "-preset", "fast",
                    "-crf", "23",
                    "-movflags", "+faststart",
                    str(output_video_path),
                ]
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                raw_temp_path.unlink(missing_ok=True)
            except Exception as ff_err:
                logger.warning(f"FFmpeg H.264 transcoding failed ({ff_err}). Using raw OpenCV video output.")
                if raw_temp_path.exists():
                    raw_temp_path.replace(output_video_path)

            logger.info(f"YOLO detection video successfully rendered at: {output_video_path}")
            return output_video_path

        except Exception as e:
            logger.error(f"Failed to render YOLO detection video: {e}")
            if writer is not None:
                writer.release()
            if raw_temp_path.exists():
                raw_temp_path.unlink(missing_ok=True)
            return None

    def export_text_report(
        self,
        stage2_report: Dict[str, Any],
        output_txt_path: Union[str, Path],
    ) -> Path:
        """
        Dump the complete YOLO object analysis and semantic scene results into a human-readable text report.

        Args:
            stage2_report: The complete Stage 2 metadata report dictionary.
            output_txt_path: Destination path for the text file.

        Returns:
            Path to exported text report file.
        """
        output_txt_path = Path(output_txt_path).resolve()
        output_txt_path.parent.mkdir(parents=True, exist_ok=True)

        source_video = stage2_report.get("source_video", {})
        metrics = stage2_report.get("processing_metrics", {})
        detection_summary = stage2_report.get("detection_summary", {})
        semantic_summary = stage2_report.get("semantic_scene_analysis", {})
        anomaly_events = stage2_report.get("anomaly_events", [])
        frame_scores = stage2_report.get("frame_scores", [])

        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        lines = []
        lines.append("=" * 80)
        lines.append("STAGE 2: YOLO OBJECT DETECTION & SCENE TELEMETRY REPORT")
        lines.append("=" * 80)
        lines.append(f"Report Generated At : {now_str}")
        lines.append(f"Source Video        : {source_video.get('file_name', 'N/A')}")
        lines.append(f"Source Path         : {source_video.get('file_path', 'N/A')}")
        lines.append(f"Video Duration      : {source_video.get('duration_seconds', 'N/A')} seconds")
        lines.append(f"YOLO Model Used     : {metrics.get('yolo_model', self.model_name)}")
        lines.append(f"Confidence Threshold: {metrics.get('yolo_conf', self.conf_threshold)}")
        lines.append(f"FPS Evaluated       : {metrics.get('fps_evaluated', 1.0)}")
        lines.append(f"Execution Time      : {metrics.get('execution_time_seconds', 'N/A')} seconds")
        lines.append("")

        lines.append("-" * 80)
        lines.append("1. SCENE & OBJECT DETECTIONS SUMMARY")
        lines.append("-" * 80)
        lines.append(f"Dominant Scene Context    : {semantic_summary.get('dominant_scene_type', 'N/A')}")
        lines.append(f"Max Person Count          : {semantic_summary.get('max_person_count', 0)}")
        lines.append(f"Max Car Count             : {semantic_summary.get('max_car_count', 0)}")
        lines.append(f"Max Vehicle Count         : {semantic_summary.get('max_vehicle_count', 0)}")
        lines.append(f"Average Person Count      : {semantic_summary.get('avg_person_count', 0.0)}")
        lines.append(f"Average Vehicle Count     : {semantic_summary.get('avg_vehicle_count', 0.0)}")
        lines.append(f"Peak Total Objects        : {semantic_summary.get('peak_object_count', 0)}")
        lines.append(f"Fallen/Prone Events       : {semantic_summary.get('man_down_events_detected', 0)}")
        lines.append(f"Proximity Alerts          : {semantic_summary.get('machinery_proximity_events_detected', 0)}")
        
        breakdown = semantic_summary.get("detected_object_breakdown_max", {})
        if breakdown:
            lines.append("Peak Count per Class   :")
            for cls_name, cnt in sorted(breakdown.items(), key=lambda x: x[1], reverse=True):
                lines.append(f"  - {cls_name:<15}: {cnt}")
        else:
            lines.append("Peak Count per Class   : None detected")
        lines.append("")

        lines.append("-" * 80)
        lines.append("2. DETECTED ANOMALY EVENTS SUMMARY")
        lines.append("-" * 80)
        lines.append(f"Total Anomalies Flagged: {len(anomaly_events)}")
        if anomaly_events:
            for ev in anomaly_events:
                obj_info = ev.get("object_analysis", {})
                lines.append(f"  [{ev.get('anomaly_id')}] Type: {ev.get('anomaly_type', '').upper()}")
                lines.append(f"     Time Window : {ev.get('start_time_seconds')}s - {ev.get('end_time_seconds')}s (Duration: {ev.get('duration_seconds')}s)")
                lines.append(f"     Peak Score  : {ev.get('peak_score')} | Confidence: {ev.get('confidence')}")
                lines.append(f"     Objects     : Persons={obj_info.get('peak_person_count', 0)}, Cars={obj_info.get('peak_car_count', 0)}, Vehicles={obj_info.get('peak_vehicle_count', 0)}")
                lines.append(f"     Scene Context: {obj_info.get('event_scene_context', 'N/A')}")
                lines.append("")
        else:
            lines.append("No anomaly events detected.")
            lines.append("")

        lines.append("-" * 80)
        lines.append("3. FRAME-BY-FRAME DETAILED OBJECT & SCENE BREAKDOWN")
        lines.append("-" * 80)
        for frame in frame_scores:
            idx = frame.get("frame_index", 0)
            t_sec = frame.get("timestamp_seconds", 0.0)
            score = frame.get("anomaly_score", 0.0)
            is_anom = frame.get("is_anomalous", False)
            sem = frame.get("semantic_scene_analysis", {})

            status_str = " [ANOMALY]" if is_anom else ""
            lines.append(f"Frame #{idx:04d} | Time: {t_sec}s | Anomaly Score: {score}{status_str}")
            lines.append(f"  Pedestrian Density : {sem.get('pedestrian_density', 'None')}")
            lines.append(f"  Vehicle Density    : {sem.get('vehicle_density', 'None')}")
            lines.append(f"  Scene Context      : {sem.get('scene_context', 'N/A')}")
            lines.append(f"  Object Counts      : Persons={sem.get('person_count', 0)}, Cars={sem.get('car_count', 0)}, Total={sem.get('total_objects', 0)}")

            obj_counts = sem.get("object_counts", {})
            if obj_counts:
                counts_str = ", ".join([f"{k}:{v}" for k, v in obj_counts.items()])
                lines.append(f"  Class Breakdown    : {counts_str}")
            lines.append("")

        lines.append("=" * 80)
        lines.append("END OF REPORT")
        lines.append("=" * 80)

        with open(output_txt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        logger.info(f"YOLO detection text report exported to: {output_txt_path}")
        return output_txt_path

    @staticmethod
    def _classify_pedestrian_density(person_count: int) -> str:
        if person_count == 0:
            return "None (Zero Persons)"
        elif person_count <= 2:
            return "Low (1-2 Persons)"
        elif person_count <= 5:
            return "Moderate (3-5 Persons)"
        else:
            return "High Crowd Density (6+ Persons)"

    @staticmethod
    def _classify_vehicle_density(vehicle_count: int) -> str:
        if vehicle_count == 0:
            return "None (Zero Vehicles)"
        elif vehicle_count <= 2:
            return "Low (1-2 Vehicles)"
        elif vehicle_count <= 4:
            return "Moderate (3-4 Vehicles)"
        else:
            return "Heavy Traffic (5+ Vehicles)"

    def _generate_scene_context_description(
        self,
        person_count: int,
        car_count: int,
        vehicle_count: int,
        object_counts: Dict[str, int],
        total_objects: int,
        man_down_detected: bool = False,
        machinery_proximity_risk: bool = False,
    ) -> str:
        """Synthesize natural human-readable semantic scene context."""
        if total_objects == 0:
            return "Quiet / Empty Scene (No prominent persons or vehicles detected)"

        parts = []
        if person_count > 0:
            parts.append(f"{person_count} person(s)")
        if car_count > 0:
            parts.append(f"{car_count} car(s)")
        
        other_vehicles = vehicle_count - car_count
        if other_vehicles > 0:
            parts.append(f"{other_vehicles} other vehicle(s)")

        other_items = [
            f"{cnt} {cls_name}"
            for cls_name, cnt in object_counts.items()
            if cls_name not in {"person", "car"} and cls_name not in self.VEHICLE_CLASSES
        ]

        summary_parts = parts + other_items[:2]
        counts_str = ", ".join(summary_parts)

        if man_down_detected:
            scene_type = "CRITICAL ALERT: Person Fallen / Prone Posture Detected"
        elif machinery_proximity_risk and person_count > 0 and vehicle_count > 0:
            scene_type = "PROXIMITY ALERT: Person-Vehicle Close Interaction"
        elif person_count >= 5 and vehicle_count >= 2:
            scene_type = "Busy Mixed Pedestrian & Vehicular Street"
        elif person_count >= 5:
            scene_type = "High-Density Pedestrian / Crowd Area"
        elif vehicle_count >= 3:
            scene_type = "Active Vehicular Traffic Corridor"
        elif person_count > 0 and vehicle_count > 0:
            scene_type = "Active Pedestrian & Vehicle Scene"
        elif person_count > 0:
            scene_type = "Pedestrian Activity Zone"
        elif vehicle_count > 0:
            scene_type = "Vehicular Transit Area"
        else:
            scene_type = "General Surveillance Scene"

        return f"{scene_type} [{counts_str}]"

    def _empty_sequence_summary(self) -> Dict[str, Any]:
        return {
            "max_person_count": 0,
            "max_car_count": 0,
            "max_vehicle_count": 0,
            "avg_person_count": 0.0,
            "avg_car_count": 0.0,
            "avg_vehicle_count": 0.0,
            "peak_object_count": 0,
            "man_down_events_detected": 0,
            "machinery_proximity_events_detected": 0,
            "dominant_scene_type": "Clear / Nominal Surveillance Scene",
            "detected_object_breakdown_max": {},
        }

    def _summarize_sequence(self, frame_analyses: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not frame_analyses:
            return self._empty_sequence_summary()

        person_counts = [f["person_count"] for f in frame_analyses]
        car_counts = [f["car_count"] for f in frame_analyses]
        vehicle_counts = [f["vehicle_count"] for f in frame_analyses]
        total_objects_list = [f["total_objects"] for f in frame_analyses]
        man_down_count = sum(1 for f in frame_analyses if f.get("man_down_detected"))
        proximity_count = sum(1 for f in frame_analyses if f.get("machinery_proximity_risk"))

        max_person = max(person_counts) if person_counts else 0
        max_car = max(car_counts) if car_counts else 0
        max_vehicle = max(vehicle_counts) if vehicle_counts else 0
        peak_objects = max(total_objects_list) if total_objects_list else 0

        avg_person = float(np.mean(person_counts)) if person_counts else 0.0
        avg_car = float(np.mean(car_counts)) if car_counts else 0.0
        avg_vehicle = float(np.mean(vehicle_counts)) if vehicle_counts else 0.0

        # Maximum observed count for each object class across sequence
        object_breakdown_max: Dict[str, int] = {}
        for f in frame_analyses:
            for cls_name, cnt in f.get("object_counts", {}).items():
                object_breakdown_max[cls_name] = max(object_breakdown_max.get(cls_name, 0), cnt)

        # Classify dominant scene type across sequence
        if man_down_count > 0:
            dominant_scene = "Critical Incident Scene (Person Fallen Detected)"
        elif proximity_count > 0:
            dominant_scene = "Close Person-Vehicle Interaction Corridor"
        elif max_person >= 5 and max_vehicle >= 2:
            dominant_scene = "High-Density Mixed Pedestrian & Vehicular Zone"
        elif max_person >= 5:
            dominant_scene = "Crowded Pedestrian Scene"
        elif max_vehicle >= 2:
            dominant_scene = "Active Vehicular Traffic Area"
        elif max_person > 0 or max_vehicle > 0:
            dominant_scene = "Active Surveillance Scene"
        else:
            dominant_scene = "Clear / Nominal Surveillance Scene"

        return {
            "max_person_count": max_person,
            "max_car_count": max_car,
            "max_vehicle_count": max_vehicle,
            "avg_person_count": round(avg_person, 2),
            "avg_car_count": round(avg_car, 2),
            "avg_vehicle_count": round(avg_vehicle, 2),
            "peak_object_count": peak_objects,
            "man_down_events_detected": man_down_count,
            "machinery_proximity_events_detected": proximity_count,
            "dominant_scene_type": dominant_scene,
            "detected_object_breakdown_max": object_breakdown_max,
        }
