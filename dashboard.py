import asyncio
from datetime import datetime
import importlib
import json
import logging
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import dotenv
import uvicorn
from fastapi import BackgroundTasks, Body, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse, Response

WORKSPACE_ROOT = Path(__file__).parent.resolve()

try:
    stage1_module = importlib.import_module("src.1_preprocessing")
    Stage1Pipeline = stage1_module.Stage1Pipeline
    MediaQualityAnalyzer = stage1_module.MediaQualityAnalyzer
    KeyframeExtractor = getattr(stage1_module, "KeyframeExtractor", None)
    get_video_metadata = getattr(stage1_module, "get_video_metadata", None)
except Exception as e:
    Stage1Pipeline = None
    MediaQualityAnalyzer = None
    KeyframeExtractor = None
    get_video_metadata = None

try:
    stage2_module = importlib.import_module("src.2_scene_description")
    Stage2Pipeline = stage2_module.Stage2Pipeline
    AudioSceneAnalyzer = stage2_module.AudioSceneAnalyzer
except Exception as e:
    Stage2Pipeline = None
    AudioSceneAnalyzer = None

try:
    stage3_module = importlib.import_module("src.3_vision_reasoning")
    Stage3Pipeline = stage3_module.Stage3Pipeline
except Exception as e:
    Stage3Pipeline = None

try:
    stage4_module = importlib.import_module("src.4_anomaly_detection")
    Stage4Pipeline = stage4_module.Stage4Pipeline
    AnomalyDetector = stage4_module.AnomalyDetector
except Exception as e:
    Stage4Pipeline = None
    AnomalyDetector = None

# Explicitly load environment variables from .env in project root
env_path = WORKSPACE_ROOT / ".env"
if env_path.exists():
    dotenv.load_dotenv(dotenv_path=env_path, override=True)
else:
    dotenv.load_dotenv(override=True)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s - %(message)s")
logger = logging.getLogger("dashboard")

app = FastAPI(
    title="DRISHTI AI (Digital Repository Intelligence for Scene understanding, Holistic Threat detection and Identification using AI)",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

OUTPUT_DIR = WORKSPACE_ROOT / "output"
TEST_DATA_DIR = WORKSPACE_ROOT / "test_data"
SAMPLE_DATA_DIR = WORKSPACE_ROOT / "sample_data"
UPLOADS_DIR = WORKSPACE_ROOT / "uploads"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
TEST_DATA_DIR.mkdir(parents=True, exist_ok=True)

# In-memory storage for active and completed background analysis jobs
active_jobs: Dict[str, Dict[str, Any]] = {}


def get_video_info(file_path: Path) -> Dict[str, Any]:
    """Extract comprehensive video metadata using ffmpeg probe or cv2 fallback."""
    import cv2
    size_mb = round(file_path.stat().st_size / (1024 * 1024), 2)
    duration_sec = 0.0
    width, height, fps = 0, 0, 0
    total_frames = 0
    video_codec = "h264"
    audio_codec = None
    sample_rate = None
    channels = 0
    channel_layout = None
    has_audio = False
    has_video = True
    format_name = file_path.suffix.lstrip(".").lower()
    bit_rate = 0
    pix_fmt = None

    if get_video_metadata:
        try:
            meta = get_video_metadata(file_path)
            duration_sec = round(float(meta.get("duration_seconds") or 0.0), 2)
            format_name = meta.get("format_name") or format_name
            bit_rate = int(meta.get("bit_rate") or 0)
            has_audio = bool(meta.get("has_audio"))
            has_video = bool(meta.get("has_video"))
            v_streams = meta.get("video_streams", [])
            if v_streams:
                v0 = v_streams[0]
                width = int(v0.get("width") or 0)
                height = int(v0.get("height") or 0)
                fps = round(float(v0.get("fps") or 0.0), 2)
                video_codec = v0.get("codec") or "h264"
                pix_fmt = v0.get("pix_fmt")
                total_frames = int(v0.get("total_frames") or 0)
            a_streams = meta.get("audio_streams", [])
            if a_streams:
                a0 = a_streams[0]
                audio_codec = a0.get("codec")
                sample_rate = a0.get("sample_rate")
                channels = a0.get("channels") or 0
                channel_layout = a0.get("channel_layout")
        except Exception:
            pass

    if width == 0 or height == 0:
        try:
            cap = cv2.VideoCapture(str(file_path))
            if cap.isOpened():
                if fps == 0:
                    fps = cap.get(cv2.CAP_PROP_FPS) or 0
                frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
                if total_frames == 0 and frame_count > 0:
                    total_frames = int(frame_count)
                if duration_sec == 0.0 and fps > 0 and frame_count > 0:
                    duration_sec = round(frame_count / fps, 2)
            cap.release()
        except Exception:
            pass

    aspect_ratio = f"{round(width / max(height, 1), 2)}:1" if height > 0 else "16:9"

    return {
        "file_name": file_path.name,
        "stem": file_path.stem,
        "rel_path": str(file_path.relative_to(WORKSPACE_ROOT)),
        "size_mb": size_mb,
        "file_size_bytes": file_path.stat().st_size,
        "duration_sec": duration_sec,
        "resolution": f"{width}x{height}" if width and height else "Unknown",
        "width": width,
        "height": height,
        "fps": round(fps, 1),
        "total_frames": total_frames,
        "aspect_ratio": aspect_ratio,
        "video_codec": video_codec,
        "pix_fmt": pix_fmt,
        "audio_codec": audio_codec,
        "sample_rate": sample_rate,
        "channels": channels,
        "channel_layout": channel_layout,
        "has_audio": has_audio,
        "has_video": has_video,
        "format_name": format_name,
        "bit_rate": bit_rate,
    }


def scan_all_videos() -> List[Dict[str, Any]]:
    """Scan test_data, sample_data, uploads, and output directories for videos and analysis status."""
    videos = {}
    extensions = {".mp4", ".avi", ".mov", ".mkv", ".webm"}

    # 1. Scan raw video source directories
    for src_dir in [TEST_DATA_DIR, SAMPLE_DATA_DIR, UPLOADS_DIR]:
        if src_dir.exists():
            for f in sorted(src_dir.iterdir()):
                if f.is_file() and f.suffix.lower() in extensions:
                    v_info = get_video_info(f)
                    stem = f.stem
                    videos[stem] = {
                        **v_info,
                        "file_size_mb": v_info.get("size_mb", 0.0),
                        "source_location": src_dir.name,
                        "has_stage1": False,
                        "has_stage2": False,
                        "has_stage3": False,
                        "has_stage4": False,
                        "has_enhancement": False,
                        "vlm_providers_available": [],
                    }

    # 2. Check output directory for processed projects
    if OUTPUT_DIR.exists():
        for out_subdir in sorted(OUTPUT_DIR.iterdir()):
            if out_subdir.is_dir():
                stem = out_subdir.name
                s1_file = out_subdir / "stage1_metadata.json"
                s2_file = out_subdir / "stage2_metadata.json"
                s3_file = out_subdir / "stage3_metadata.json"
                s4_file = out_subdir / "stage4_metadata.json"

                has_s1 = s1_file.exists()
                has_s2 = s2_file.exists()
                has_s3 = s3_file.exists()
                has_s4 = s4_file.exists()

                has_enh = False
                if has_s1:
                    try:
                        with open(s1_file, "r", encoding="utf-8") as f:
                            s1_json = json.load(f)
                            pm = s1_json.get("processing_metrics", {})
                            enh = s1_json.get("enhancements", {})
                            v_trig = bool(pm.get("video_enhancement_triggered", False))
                            a_trig = bool(pm.get("audio_enhancement_triggered", False))
                            v_enh = enh.get("video_enhancement") if isinstance(enh, dict) else None
                            a_enh = enh.get("audio_enhancement") if isinstance(enh, dict) else None
                            has_v = bool(v_enh and v_enh.get("enhanced", True))
                            has_a = bool(a_enh and a_enh.get("enhanced", True))
                            mode = pm.get("selected_preprocess_mode")
                            has_enh = bool((v_trig or a_trig or has_v or has_a) and (mode != "skip"))
                    except Exception:
                        pass

                vlm_providers = []
                if (out_subdir / "stage3_metadata_local_vlm.json").exists() or (out_subdir / "vision_reasoning_report_local_vlm.md").exists():
                    vlm_providers.append("local_vlm")
                if (out_subdir / "stage3_metadata_gemini.json").exists() or (out_subdir / "vision_reasoning_report_gemini.md").exists():
                    vlm_providers.append("gemini")
                if (out_subdir / "stage3_metadata_builtin.json").exists() or (out_subdir / "vision_reasoning_report_builtin.md").exists():
                    vlm_providers.append("builtin")
                if has_s3 and not vlm_providers:
                    vlm_providers.append("latest")

                if not (has_s1 or has_s2 or has_s3 or has_s4) and stem not in videos:
                    continue

                if stem not in videos:
                    videos[stem] = {
                        "file_name": f"{stem}.mp4",
                        "stem": stem,
                        "rel_path": f"output/{stem}",
                        "size_mb": 0.0,
                        "duration_sec": 0.0,
                        "resolution": "Processed Output",
                        "fps": 0,
                        "source_location": "output",
                        "has_stage1": has_s1,
                        "has_stage2": has_s2,
                        "has_stage3": has_s3,
                        "has_stage4": has_s4,
                        "has_enhancement": has_enh,
                        "vlm_providers_available": vlm_providers,
                    }
                else:
                    videos[stem]["has_stage1"] = has_s1
                    videos[stem]["has_stage2"] = has_s2
                    videos[stem]["has_stage3"] = has_s3
                    videos[stem]["has_stage4"] = has_s4
                    videos[stem]["has_enhancement"] = has_enh
                    videos[stem]["vlm_providers_available"] = vlm_providers

    return list(videos.values())


def load_project_metadata(video_stem: str) -> Dict[str, Any]:
    """Assemble all metadata, reports, media URLs and screenshots for a video project."""
    target_dir = OUTPUT_DIR / video_stem
    if not target_dir.exists():
        raise HTTPException(status_code=404, detail=f"No output found for video '{video_stem}'")

    response: Dict[str, Any] = {
        "video_stem": video_stem,
        "stage1": None,
        "stage2": None,
        "stage3": {},
        "stage4": None,
        "available_providers": [],
        "media_urls": {},
        "yolo_text_report": None,
    }


    # 1. Stage 1 Metadata & Media
    s1_path = target_dir / "stage1_metadata.json"
    if s1_path.exists():
        try:
            with open(s1_path, "r", encoding="utf-8") as f:
                response["stage1"] = json.load(f)
        except Exception as e:
            logger.error(f"Error reading Stage 1 metadata: {e}")

    has_enh = False
    if response["stage1"]:
        s1_json = response["stage1"]
        pm = s1_json.get("processing_metrics", {})
        enh = s1_json.get("enhancements", {})
        v_trig = bool(pm.get("video_enhancement_triggered", False))
        a_trig = bool(pm.get("audio_enhancement_triggered", False))
        v_enh = enh.get("video_enhancement") if isinstance(enh, dict) else None
        a_enh = enh.get("audio_enhancement") if isinstance(enh, dict) else None
        has_v = bool(v_enh and v_enh.get("enhanced", True))
        has_a = bool(a_enh and a_enh.get("enhanced", True))
        mode = pm.get("selected_preprocess_mode")
        has_enh = bool((v_trig or a_trig or has_v or has_a) and (mode != "skip"))
    response["has_enhancement"] = has_enh

    norm_video = target_dir / "video" / f"{video_stem}_normalized.mp4"
    if norm_video.exists():
        response["media_urls"]["normalized_video"] = f"/api/media/output/{video_stem}/video/{video_stem}_normalized.mp4"

    enh_video = target_dir / "video" / f"{video_stem}_video_enhanced.mp4"
    if enh_video.exists():
        response["media_urls"]["enhanced_video"] = f"/api/media/output/{video_stem}/video/{video_stem}_video_enhanced.mp4"
    elif norm_video.exists():
        response["media_urls"]["enhanced_video"] = f"/api/media/output/{video_stem}/video/{video_stem}_normalized.mp4"

    raw_audio = target_dir / "audio" / f"{video_stem}_audio.wav"
    if raw_audio.exists():
        response["media_urls"]["raw_audio"] = f"/api/media/output/{video_stem}/audio/{video_stem}_audio.wav"

    enhanced_audio = target_dir / "audio" / f"{video_stem}_audio_enhanced.wav"
    if enhanced_audio.exists():
        response["media_urls"]["enhanced_audio"] = f"/api/media/output/{video_stem}/audio/{video_stem}_audio_enhanced.wav"

    spectrogram_file = target_dir / "audio" / f"{video_stem}_spectrogram.png"
    if spectrogram_file.exists() or raw_audio.exists() or enhanced_audio.exists():
        response["media_urls"]["audio_spectrogram"] = f"/api/audio/spectrogram/{video_stem}"

    frames_dir = target_dir / "video" / "frames"
    if frames_dir.exists():
        frame_files = sorted([f.name for f in frames_dir.iterdir() if f.suffix.lower() in [".jpg", ".png"]])
        sample_step = max(1, len(frame_files) // 6)
        response["media_urls"]["sampled_frames"] = [
            f"/api/media/output/{video_stem}/video/frames/{frame_files[i]}"
            for i in range(0, len(frame_files), sample_step)
        ]

    # 2. Stage 2 Metadata & YOLO Detection Video
    s2_path = target_dir / "stage2_metadata.json"
    if s2_path.exists():
        try:
            with open(s2_path, "r", encoding="utf-8") as f:
                s2_data = json.load(f)
                
                # Synthesize object_summary shortcut for UI
                sem = s2_data.get("semantic_scene_analysis") or {}
                desc = s2_data.get("scene_description_summary") or {}
                obj_breakdown = sem.get("detected_object_breakdown_max") or {}
                unique_labels = list(obj_breakdown.keys())
                frame_objs = s2_data.get("frame_object_analysis", [])
                total_dets = sum(len(fo.get("detections", [])) for fo in frame_objs) if frame_objs else sem.get("peak_object_count", 0)

                s2_data["object_summary"] = {
                    "person_count": sem.get("max_person_count", desc.get("max_person_count", 0)),
                    "vehicle_count": sem.get("max_vehicle_count", desc.get("max_vehicle_count", 0)),
                    "unique_labels": unique_labels,
                    "total_detections": total_dets or sem.get("peak_object_count", 0),
                }

                # Synthesize audio_scene shortcut for UI
                if "audio_scene_analysis" in s2_data and "audio_scene" not in s2_data:
                    asa = s2_data["audio_scene_analysis"]
                    convo = asa.get("conversation_analysis", {})
                    transcription_list = convo.get("whisper_segments") or convo.get("transcript_segments") or []
                    s2_data["audio_scene"] = {
                        "transcription": transcription_list,
                        "transcript": convo.get("transcript", ""),
                        "summary": asa.get("acoustic_scene_description", ""),
                        "conversation_summary": convo.get("conversation_summary", ""),
                        "what_happened_summary": convo.get("what_happened_summary", ""),
                        "conversation_description": convo.get("conversation_description", ""),
                        "acoustic_scene_type": asa.get("acoustic_scene_type", ""),
                        "metrics": asa.get("metrics", {}),
                        "events": [
                            {
                                "label": a.get("anomaly_type", "Audio Anomaly"),
                                "confidence": a.get("confidence", 0.8),
                                "timestamp": a.get("start_time_seconds", 0),
                            }
                            for a in asa.get("acoustic_anomalies", [])
                        ],
                    }

                response["stage2"] = s2_data
        except Exception as e:
            logger.error(f"Error reading Stage 2 metadata: {e}")

    yolo_video = target_dir / "video" / f"{video_stem}_yolo_detections.mp4"
    if yolo_video.exists():
        response["media_urls"]["yolo_detection_video"] = f"/api/media/output/{video_stem}/video/{video_stem}_yolo_detections.mp4"

    yolo_txt = target_dir / "yolo_detection_results.txt"
    if yolo_txt.exists():
        try:
            with open(yolo_txt, "r", encoding="utf-8") as f:
                response["yolo_text_report"] = f.read()
        except Exception:
            pass

    # 3. Stage 3 Metadata & Reports for all providers
    providers = ["local_vlm", "gemini", "builtin"]
    available_providers = []

    for prov in providers:
        prov_meta_file = target_dir / f"stage3_metadata_{prov}.json"
        prov_md_file = target_dir / f"vision_reasoning_report_{prov}.md"
        prov_incidents_dir = target_dir / f"incidents_{prov}"

        if prov_meta_file.exists() or prov_md_file.exists():
            available_providers.append(prov)
            prov_data: Dict[str, Any] = {"metadata": None, "markdown_report": None, "report_markdown": None, "incidents": []}

            if prov_meta_file.exists():
                try:
                    with open(prov_meta_file, "r", encoding="utf-8") as f:
                        meta = json.load(f)
                        prov_data["metadata"] = meta
                        for inc in meta.get("flagged_incidents", []):
                            sc_file = inc.get("screenshot_file")
                            if sc_file:
                                inc["screenshot_url"] = f"/api/media/{sc_file}"
                        prov_data["incidents"] = meta.get("flagged_incidents", [])
                except Exception as e:
                    logger.error(f"Error reading Stage 3 {prov} metadata: {e}")

            if prov_md_file.exists():
                try:
                    with open(prov_md_file, "r", encoding="utf-8") as f:
                        md_content = f.read()
                        md_content = re.sub(r"file://.*?/output/", "/api/media/output/", md_content)
                        prov_data["markdown_report"] = md_content
                        prov_data["report_markdown"] = md_content
                except Exception:
                    pass

            response["stage3"][prov] = prov_data

    # Default / latest Stage 3 metadata
    s3_latest = target_dir / "stage3_metadata.json"
    s3_md_latest = target_dir / "vision_reasoning_report.md"
    if s3_latest.exists():
        if "latest" not in available_providers and not available_providers:
            available_providers.append("latest")
        prov_data = {"metadata": None, "markdown_report": None, "report_markdown": None, "incidents": []}
        try:
            with open(s3_latest, "r", encoding="utf-8") as f:
                meta = json.load(f)
                prov_data["metadata"] = meta
                for inc in meta.get("flagged_incidents", []):
                    sc_file = inc.get("screenshot_file")
                    if sc_file:
                        inc["screenshot_url"] = f"/api/media/{sc_file}"
                prov_data["incidents"] = meta.get("flagged_incidents", [])
        except Exception:
            pass

        if s3_md_latest.exists():
            try:
                with open(s3_md_latest, "r", encoding="utf-8") as f:
                    md_content = f.read()
                    md_content = re.sub(r"file://.*?/output/", "/api/media/output/", md_content)
                    prov_data["markdown_report"] = md_content
                    prov_data["report_markdown"] = md_content
            except Exception:
                pass

        response["stage3"]["latest"] = prov_data

    # 3.5 Stage 4 Anomaly Detection Metadata & Report
    s4_path = target_dir / "stage4_metadata.json"
    response["stage4"] = None
    if s4_path.exists():
        try:
            with open(s4_path, "r", encoding="utf-8") as f:
                s4_data = json.load(f)
                for ev in s4_data.get("anomaly_events", []):
                    sc = ev.get("screenshot_file")
                    if sc:
                        ev["screenshot_url"] = f"/api/media/{sc}"

                # Load Stage 4 markdown report
                s4_rep = target_dir / "anomaly_detection_report.md"
                if s4_rep.exists():
                    try:
                        with open(s4_rep, "r", encoding="utf-8") as rf:
                            s4_md = rf.read()
                            s4_md = re.sub(r"file://.*?/output/", "/api/media/output/", s4_md)
                            s4_data["report_markdown"] = s4_md
                            s4_data["markdown_report"] = s4_md
                    except Exception:
                        pass

                response["stage4"] = s4_data
        except Exception as e:
            logger.error(f"Error reading Stage 4 metadata: {e}")

    # Load persistent triage records if available
    triage_log_file = target_dir / "triage_log.json"
    response["triage_log"] = {}
    if triage_log_file.exists():
        try:
            with open(triage_log_file, "r", encoding="utf-8") as f:
                raw_log = json.load(f)
                if isinstance(raw_log, dict):
                    response["triage_log"] = raw_log
                elif isinstance(raw_log, list):
                    converted = {}
                    for item in raw_log:
                        k = str(item.get("incident_id") or item.get("incident_index") or len(converted))
                        converted[k] = item
                    response["triage_log"] = converted
        except Exception as e:
            logger.error(f"Error loading triage log: {e}")

    # Check for original raw source video
    for s_dir in [TEST_DATA_DIR, SAMPLE_DATA_DIR, UPLOADS_DIR]:
        if s_dir.exists():
            for ext in [".mp4", ".avi", ".mov", ".mkv", ".webm"]:
                candidate = s_dir / f"{video_stem}{ext}"
                if candidate.exists():
                    response["media_urls"]["raw_video"] = f"/api/media/{candidate.relative_to(WORKSPACE_ROOT)}"
                    break
            if "raw_video" in response["media_urls"]:
                break

    # 4. Synthesize / Attach Audio Scene Analysis if available
    audio_path = target_dir / "audio" / f"{video_stem}_audio.wav"
    if not audio_path.exists():
        audio_path = target_dir / "audio" / f"{video_stem}_audio_enhanced.wav"

    audio_scene = None
    dur = 0.0
    if response.get("stage1") and response["stage1"].get("source_video"):
        dur = response["stage1"]["source_video"].get("duration_seconds", 0.0)

    if response.get("stage2") and response["stage2"].get("audio_scene_analysis"):
        audio_scene = response["stage2"]["audio_scene_analysis"]
        if audio_scene and ("waveform_data" not in audio_scene or "energy_envelope" not in audio_scene or "spectral_centroid_hz" not in audio_scene.get("metrics", {})) and audio_path.exists() and AudioSceneAnalyzer:
            try:
                analyzer = AudioSceneAnalyzer()
                fresh = analyzer.analyze_audio_file(audio_path, video_duration_sec=dur)
                if fresh.get("has_audio"):
                    audio_scene.setdefault("metrics", {}).update(fresh.get("metrics", {}))
                    audio_scene["spectrogram_url"] = fresh.get("spectrogram_url")
                    audio_scene["spectrogram_bounds"] = fresh.get("spectrogram_bounds")
                    if fresh.get("energy_envelope"):
                        audio_scene["energy_envelope"] = fresh["energy_envelope"]
                    if fresh.get("waveform_data"):
                        audio_scene["waveform_data"] = fresh["waveform_data"]
                    if fresh.get("conversation_analysis"):
                        audio_scene["conversation_analysis"] = fresh["conversation_analysis"]
            except Exception as e:
                logger.warning(f"Error backfilling spectral metrics for {video_stem}: {e}")
    elif audio_path.exists() and AudioSceneAnalyzer:
        try:
            analyzer = AudioSceneAnalyzer()
            audio_scene = analyzer.analyze_audio_file(audio_path, video_duration_sec=dur)
            if response.get("stage2"):
                response["stage2"]["audio_scene_analysis"] = audio_scene
        except Exception as e:
            logger.error(f"Error analyzing audio scene for {video_stem}: {e}")

    # Ensure conversation analysis is loaded and scene description updated
    if audio_scene:
        conv_file = target_dir / "audio" / f"{video_stem}_audio_conversation.json"
        if not conv_file.exists():
            stem_simple = video_stem.split("_")[0]
            cand = target_dir / "audio" / f"{stem_simple}_audio_conversation.json"
            if cand.exists():
                conv_file = cand
        if conv_file.exists():
            try:
                with open(conv_file, "r", encoding="utf-8") as f:
                    audio_scene["conversation_analysis"] = json.load(f)
            except Exception as e:
                logger.warning(f"Could not load conversation file {conv_file}: {e}")
        elif "conversation_analysis" not in audio_scene and audio_path.exists() and AudioSceneAnalyzer:
            try:
                analyzer = AudioSceneAnalyzer()
                audio_scene["conversation_analysis"] = analyzer.analyze_conversation_content(audio_path, video_duration_sec=dur)
            except Exception as e:
                logger.warning(f"Could not analyze conversation for {video_stem}: {e}")

        conv_info = audio_scene.get("conversation_analysis") or {}
        if conv_info:
            if conv_info.get("has_conversation"):
                audio_scene["acoustic_scene_type"] = "Spoken Dialogue / Conversation Detected"
                audio_scene["acoustic_scene_description"] = conv_info.get("conversation_description") or (
                    f"Spoken conversation detected: {conv_info.get('conversation_summary', '')}"
                )
            elif conv_info.get("is_music_only") or conv_info.get("category") == "music_only":
                audio_scene["acoustic_scene_type"] = "Music Only (No Conversation)"
                notes = conv_info.get("music_notes") or "Background music track detected without speech or conversation."
                audio_scene["acoustic_scene_description"] = f"The audio track contains background music only. Conversation description and dialogue summarization are omitted since no spoken dialogue is present. {notes}"
            elif conv_info.get("category") == "silent":
                audio_scene["acoustic_scene_type"] = "Silent Audio Track"
                audio_scene["acoustic_scene_description"] = "The surveillance audio track is silent with no audible dialogue or background sound."
            else:
                audio_scene["acoustic_scene_type"] = "Environmental Ambient Sounds (No Conversation)"
                audio_scene["acoustic_scene_description"] = "Ambient acoustic environment detected without spoken dialogue. Conversation description is omitted."

        # Synthesize complete audio shortcut with full Whisper segments & conversation telemetry
        transcription_list = (
            conv_info.get("whisper_segments")
            or conv_info.get("transcript_segments")
            or []
        )
        audio_shortcut = {
            "transcription": transcription_list,
            "transcript": conv_info.get("transcript") or (
                " ".join(seg.get("text", "") for seg in transcription_list) if transcription_list else ""
            ),
            "summary": audio_scene.get("acoustic_scene_description") or "",
            "conversation_summary": conv_info.get("conversation_summary") or "",
            "what_happened_summary": conv_info.get("what_happened_summary") or "",
            "conversation_description": conv_info.get("conversation_description") or "",
            "acoustic_scene_type": audio_scene.get("acoustic_scene_type") or "Ambient Audio Track",
            "category": conv_info.get("category") or ("conversation" if conv_info.get("has_conversation") else "ambient"),
            "has_conversation": bool(conv_info.get("has_conversation")),
            "music_notes": conv_info.get("music_notes"),
            "key_dialogue_quotes": conv_info.get("key_dialogue_quotes") or [],
            "asr_engine": conv_info.get("asr_engine") or "Whisper (base)",
            "whisper_language": conv_info.get("whisper_language") or "en",
            "metrics": audio_scene.get("metrics") or {},
            "spectrogram_url": audio_scene.get("spectrogram_url"),
            "energy_envelope": audio_scene.get("energy_envelope"),
            "waveform_data": audio_scene.get("waveform_data"),
            "events": [
                {
                    "label": a.get("anomaly_type", "Audio Anomaly"),
                    "confidence": a.get("confidence", 0.8),
                    "timestamp": a.get("start_time_seconds", 0),
                }
                for a in audio_scene.get("acoustic_anomalies", [])
            ],
        }

        response["audio_scene"] = audio_shortcut
        if response.get("stage2"):
            response["stage2"]["audio_scene"] = audio_shortcut
            response["stage2"]["audio_scene_analysis"] = audio_scene
    else:
        response["audio_scene"] = None

    # 5. Build Unified Multimodal Anomalies List
    unified_anomalies = []

    # Priority 1: Direct Step 4 Anomaly Detection report if available
    if response.get("stage4") and response["stage4"].get("anomaly_events"):
        for a in response["stage4"]["anomaly_events"]:
            sc = a.get("screenshot_file")
            sc_url = a.get("screenshot_url") or (f"/api/media/{sc}" if sc else None)
            unified_anomalies.append({
                "source_stage": 4,
                "anomaly_id": a.get("anomaly_id", "ANOM_00"),
                "timestamp_seconds": a.get("start_time_seconds", 0.0),
                "end_time_seconds": a.get("end_time_seconds", 0.0),
                "duration_seconds": a.get("duration_seconds", 0.0),
                "severity": a.get("severity", "Warning"),
                "anomaly_type": a.get("anomaly_type", "kinematic_motion_anomaly"),
                "title": a.get("title") or a.get("anomaly_type", "Flagged Anomaly").replace("_", " ").title(),
                "description": a.get("description", "Surveillance anomaly detected."),
                "confidence": a.get("confidence", 0.8),
                "screenshot_url": sc_url,
                "xai_trace": a.get("xai_trace", {}),
            })
    else:
        # Fallback to synthesizing from Stage 2 & Stage 3 for legacy runs
        if response.get("stage2"):
            for a in response["stage2"].get("anomaly_events", []):
                unified_anomalies.append({
                    "source_stage": 2,
                    "anomaly_id": a.get("anomaly_id", "ANOM_00"),
                    "timestamp_seconds": a.get("start_time_seconds", 0.0),
                    "end_time_seconds": a.get("end_time_seconds", 0.0),
                    "duration_seconds": a.get("duration_seconds", 0.0),
                    "severity": "Critical" if a.get("peak_score", 0) > 0.75 else ("Warning" if a.get("peak_score", 0) > 0.55 else "Low"),
                    "anomaly_type": a.get("anomaly_type", "kinematic_motion_anomaly"),
                    "title": a.get("anomaly_type", "Kinematic Variance").replace("_", " ").title(),
                    "description": f"Anomaly event ({a.get('anomaly_type')}) detected with peak score {a.get('peak_score', 0.0)}.",
                    "confidence": a.get("confidence", 0.7),
                })
            if audio_scene:
                for aa in audio_scene.get("acoustic_anomalies", []):
                    unified_anomalies.append({
                        "source_stage": 2,
                        "anomaly_id": aa.get("anomaly_id", "AUDIO_00"),
                        "timestamp_seconds": aa.get("start_time_seconds", 0.0),
                        "end_time_seconds": aa.get("end_time_seconds", 0.0),
                        "duration_seconds": aa.get("duration_seconds", 0.0),
                        "severity": aa.get("severity", "Warning"),
                        "anomaly_type": aa.get("anomaly_type", "acoustic_energy_surge"),
                        "title": aa.get("anomaly_type", "Acoustic Surge").replace("_", " ").title(),
                        "description": aa.get("description", "Acoustic energy surge detected."),
                        "confidence": 0.85,
                    })

        s3_latest = response.get("stage3", {}).get("latest") or response.get("stage3", {}).get("local_vlm") or response.get("stage3", {}).get("gemini")
        if s3_latest and s3_latest.get("incidents"):
            for inc in s3_latest["incidents"]:
                v_title = inc.get("incident_title", "Flagged Surveillance Incident")
                v_desc_l = (inc.get("description", "") + " " + v_title).lower()
                if "fall" in v_desc_l or "man-down" in v_desc_l or "slip" in v_desc_l:
                    v_type = "person_fall_or_man_down"
                elif "theft" in v_desc_l or "snatch" in v_desc_l or "robbery" in v_desc_l:
                    v_type = "theft_or_unauthorized_taking"
                elif "restricted" in v_desc_l or "perimeter" in v_desc_l or "intrusion" in v_desc_l:
                    v_type = "restricted_zone_breach"
                elif "near-miss" in v_desc_l or "collision" in v_desc_l or "vehicle" in v_desc_l:
                    v_type = "person_vehicle_proximity_conflict"
                elif "fight" in v_desc_l or "assault" in v_desc_l or "altercation" in v_desc_l:
                    v_type = "physical_altercation"
                else:
                    v_type = "semantic_surveillance_anomaly"

                unified_anomalies.append({
                    "source_stage": 3,
                    "anomaly_id": f"INC_{int(inc.get('timestamp_seconds', 0))}",
                    "timestamp_seconds": inc.get("timestamp_seconds", 0.0),
                    "end_time_seconds": inc.get("timestamp_seconds", 0.0) + 2.0,
                    "duration_seconds": 2.0,
                    "severity": inc.get("severity", "Medium"),
                    "anomaly_type": v_type,
                    "title": v_title,
                    "description": inc.get("description", ""),
                    "screenshot_url": inc.get("screenshot_url"),
                    "confidence": 0.9,
                })

    unified_anomalies.sort(key=lambda x: x.get("timestamp_seconds", 0.0))
    response["unified_anomalies"] = unified_anomalies

    # Backwards compatibility: populate stage2 anomaly_events if empty
    if response.get("stage2") and (not response["stage2"].get("anomaly_events") or len(response["stage2"]["anomaly_events"]) == 0):
        response["stage2"]["anomaly_events"] = unified_anomalies

    # 6. Salient Keyframe Storyboard
    storyboard_data = None
    cache_file = target_dir / "video" / "keyframe_storyboard.json"
    if cache_file.exists():
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                storyboard_data = json.load(f)
        except Exception as e:
            logger.warning(f"Error loading keyframe_storyboard.json for {video_stem}: {e}")

    if not storyboard_data and KeyframeExtractor:
        try:
            extractor = KeyframeExtractor(output_root=OUTPUT_DIR)
            storyboard_data = extractor.generate_storyboard(video_stem=video_stem, target_dir=target_dir)
        except Exception as e:
            logger.warning(f"Error dynamically synthesizing keyframe storyboard for {video_stem}: {e}")

    response["keyframe_storyboard"] = storyboard_data
    response["available_providers"] = available_providers
    return response


# --- API Routes ---

@app.get("/api/videos")
def get_videos_list():
    """List all source videos and processed projects."""
    return scan_all_videos()


@app.get("/api/quality-check/{video_stem}")
@app.post("/api/quality-check/{video_stem}")
def get_quality_check(
    video_stem: str,
    video_threshold: float = Query(60.0),
    audio_threshold: float = Query(60.0),
    force_fresh: bool = Query(False),
):
    """
    Perform separate video and audio quality check for an uploaded or library video.
    Evaluates quality metrics, detects defects, and determines conditional action:
    - If good -> proceed to processing (skip preprocessing)
    - If bad -> apply preprocessing (separately for audio and video)
    """
    # 1. Locate source video
    source_video_path = None
    for src_dir in [TEST_DATA_DIR, SAMPLE_DATA_DIR, UPLOADS_DIR]:
        for ext in [".mp4", ".avi", ".mov", ".mkv", ".webm"]:
            candidate = src_dir / f"{video_stem}{ext}"
            if candidate.exists():
                source_video_path = candidate
                break
        if source_video_path:
            break

    video_info = get_video_info(source_video_path) if source_video_path else {
        "file_name": f"{video_stem}.mp4",
        "stem": video_stem,
        "size_mb": 0.0,
        "duration_sec": 0.0,
        "resolution": "Unknown",
        "fps": 0.0,
    }

    # Check if existing stage1_metadata has quality assessment with full quality_checks
    s1_file = OUTPUT_DIR / video_stem / "stage1_metadata.json"
    qa_data = None
    stage1_data = None
    if s1_file.exists():
        try:
            with open(s1_file, "r", encoding="utf-8") as f:
                s1_json = json.load(f)
                stage1_data = s1_json
                if not force_fresh:
                    cached = s1_json.get("quality_assessment")
                    if cached and cached.get("video_assessment", {}).get("quality_checks"):
                        qa_data = cached
        except Exception as e:
            logger.warning(f"Error reading stage1_metadata.json for {video_stem}: {e}")
            stage1_data = None

    if not qa_data:
        if not source_video_path or not source_video_path.exists():
            raise HTTPException(status_code=404, detail=f"Source video file for '{video_stem}' not found.")
        if not MediaQualityAnalyzer:
            raise HTTPException(status_code=500, detail="MediaQualityAnalyzer module not available.")
        
        analyzer = MediaQualityAnalyzer(video_threshold=video_threshold, audio_threshold=audio_threshold)
        qa_data = analyzer.analyze_media(
            video_path=source_video_path,
            video_threshold=video_threshold,
            audio_threshold=audio_threshold,
        )
    elif "is_music_only" not in qa_data.get("audio_assessment", {}):
        # Backfill conversation/music detection from stage2 or audio files
        s2_file = OUTPUT_DIR / video_stem / "stage2_metadata.json"
        conv = None
        if s2_file.exists():
            try:
                with open(s2_file, "r", encoding="utf-8") as f:
                    s2_json = json.load(f)
                    conv = s2_json.get("audio_scene_analysis", {}).get("conversation_analysis")
            except Exception:
                pass
        if conv:
            has_c = bool(conv.get("has_conversation", False))
            is_m = bool(conv.get("is_music_only", False) or conv.get("category") == "music_only")
            qa_data["audio_assessment"]["has_conversation"] = has_c
            qa_data["audio_assessment"]["is_music_only"] = is_m
            qa_data["audio_assessment"]["content_label"] = "Conversation" if has_c else ("Background Music" if is_m else "Ambient / Silent")
            qa_data["audio_assessment"]["acoustic_content"] = conv.get("category", "ambient")
            if is_m:
                qa_data["audio_assessment"]["requires_preprocessing"] = False
                qa_data["recommended_mode"] = "video" if qa_data.get("video_assessment", {}).get("requires_preprocessing") else "skip"
                qa_data["recommended_desc"] = "Preprocess Video Only (Background music detected: audio preprocessing bypassed)" if qa_data.get("video_assessment", {}).get("requires_preprocessing") else "Skip Preprocessing (Background music detected, video quality optimal)"

    v_qa = qa_data["video_assessment"]
    a_qa = qa_data["audio_assessment"]

    v_score = v_qa.get("quality_score", 0.0)
    v_thresh = float(v_qa.get("quality_threshold", 60.0))
    v_good = not v_qa.get("requires_preprocessing", False)

    a_has = a_qa.get("has_audio", False)
    a_score = a_qa.get("quality_score", 0.0)
    a_thresh = float(a_qa.get("quality_threshold", 60.0))
    a_good = (not a_qa.get("requires_preprocessing", False)) and a_has

    rec_mode = qa_data.get("recommended_mode", "both")
    rec_desc = qa_data.get("recommended_desc", "")

    v_action = "Quality Good -> Skip Preprocessing (Proceed to Video Processing)" if v_good else "Quality Poor -> Apply Video Preprocessing (CLAHE, Denoising, Normalization)"
    
    is_music = bool(a_qa.get("is_music_only", False))
    has_conv = bool(a_qa.get("has_conversation", False))
    content_label = a_qa.get("content_label") or ("Background Music" if is_music else ("Conversation" if has_conv else "Ambient"))

    if not a_has:
        a_action = "No Audio Track Present -> Audio Preprocessing Bypassed"
        a_status = "NO AUDIO TRACK"
    elif is_music:
        a_action = "Background Music Detected -> Skip Audio Preprocessing (Preserving music fidelity)"
        a_status = "BACKGROUND MUSIC (NO PREPROCESSING)"
        a_good = True
    elif has_conv:
        if a_qa.get("requires_preprocessing", False):
            a_action = "Conversation Detected with Defects -> Apply Audio Preprocessing (Denoising & Speech Intelligibility)"
            a_status = "CONVERSATION (PREPROCESS RECOMMENDED)"
            a_good = False
        else:
            a_action = "Clear Conversation Detected -> Skip Preprocessing (Proceed directly to Speech Processing / ASR)"
            a_status = "CLEAR CONVERSATION (PROCEED DIRECTLY)"
            a_good = True
    elif a_good:
        a_action = "Quality Good -> Skip Preprocessing (Proceed directly to Processing)"
        a_status = "QUALITY GOOD"
    else:
        a_action = "Quality Poor -> Apply Audio Preprocessing (Noise Reduction, Loudness Normalization)"
        a_status = "PREPROCESS RECOMMENDED"

    raw_metadata = None
    if get_video_metadata and source_video_path and source_video_path.exists():
        try:
            raw_metadata = get_video_metadata(source_video_path)
        except Exception as e:
            logger.warning(f"Error extracting metadata for {video_stem}: {e}")

    # Synthesize complete Preprocessing Values & Parameters
    is_executed = stage1_data is not None
    exec_metrics = stage1_data.get("processing_metrics", {}) if stage1_data else {}
    outputs = stage1_data.get("outputs", {}) if stage1_data else {}
    enhancements = stage1_data.get("enhancements", {}) if stage1_data else {}
    a_enh = enhancements.get("audio_enhancement") or {}

    fps_val = float(exec_metrics.get("fps_sampled", 1.0))
    dur = float(video_info.get("duration_sec", 0.0))
    est_frames = int(outputs.get("video", {}).get("frames", {}).get("frame_count") or max(1, round(dur * fps_val)))

    norm_path = outputs.get("video", {}).get("normalized_video", {}).get("normalized_video_path")
    if not norm_path and (OUTPUT_DIR / video_stem / "video" / f"{video_stem}_normalized.mp4").exists():
        norm_path = f"output/{video_stem}/video/{video_stem}_normalized.mp4"

    v_enh = enhancements.get("video_enhancement") or {}
    enh_video_path = v_enh.get("video_enhanced_path")
    if not enh_video_path and (OUTPUT_DIR / video_stem / "video" / f"{video_stem}_video_enhanced.mp4").exists():
        enh_video_path = f"output/{video_stem}/video/{video_stem}_video_enhanced.mp4"
    if not enh_video_path and norm_path:
        enh_video_path = norm_path

    raw_video_path = None
    if source_video_path and source_video_path.exists():
        try:
            raw_video_path = str(source_video_path.relative_to(WORKSPACE_ROOT))
        except Exception:
            raw_video_path = source_video_path.name

    raw_audio_path = outputs.get("audio", {}).get("audio_path")
    if not raw_audio_path and (OUTPUT_DIR / video_stem / "audio" / f"{video_stem}_audio.wav").exists():
        raw_audio_path = f"output/{video_stem}/audio/{video_stem}_audio.wav"

    enh_audio_path = a_enh.get("audio_enhanced_path")
    if not enh_audio_path and (OUTPUT_DIR / video_stem / "audio" / f"{video_stem}_audio_enhanced.wav").exists():
        enh_audio_path = f"output/{video_stem}/audio/{video_stem}_audio_enhanced.wav"

    sample_frames = outputs.get("video", {}).get("frames", {}).get("sample_frames") or []
    sample_frame_urls = [f"/api/media/{p}" for p in sample_frames if p]
    if not sample_frame_urls and (OUTPUT_DIR / video_stem / "video" / "frames").exists():
        found_frames = sorted(list((OUTPUT_DIR / video_stem / "video" / "frames").glob("frame_*.jpg")))[:6]
        sample_frame_urls = [f"/api/media/output/{video_stem}/video/frames/{f.name}" for f in found_frames]

    has_enh = (
        bool((exec_metrics.get("video_enhancement_triggered") or exec_metrics.get("audio_enhancement_triggered") or bool(v_enh and v_enh.get("enhanced", True)) or bool(a_enh and a_enh.get("enhanced", True))) and (exec_metrics.get("selected_preprocess_mode") != "skip"))
        if is_executed
        else False
    )

    preprocessing_values = {
        "is_executed": is_executed,
        "has_enhancement": has_enh,
        "status": "Executed & Completed" if is_executed else "Planned (Based on Quality Gate)",
        "selected_mode": exec_metrics.get("selected_preprocess_mode", rec_mode),
        "execution_time_seconds": exec_metrics.get("execution_time_seconds"),
        "fps_sampled": fps_val,
        "total_frames_sampled": est_frames,
        "target_resolution": exec_metrics.get("target_resolution") or video_info.get("resolution", "1280x720"),
        "video_pipeline": {
            "triggered": exec_metrics.get("video_enhancement_triggered", not v_good),
            "status": ("Applied" if is_executed else "Recommended") if (not v_good) else "Bypassed (Meets Quality ≥ 60.0)",
            "normalization": "libx264 (yuv420p standard container)",
            "contrast_enhancement": "CLAHE (Clip: 2.0, Grid: 8x8)" if (not v_good) else "Bypassed",
            "motion_deblurring": "Wiener & Laplacian Inverse Kernel" if (not v_good) else "Bypassed",
            "denoising": "Bilateral Spatial Filtering (d=9, σColor=75)" if (not v_good) else "Bypassed",
            "normalized_video_path": norm_path,
            "enhanced_video_path": enh_video_path,
            "raw_video_path": raw_video_path,
        },
        "audio_pipeline": {
            "has_audio": a_has,
            "triggered": exec_metrics.get("audio_enhancement_triggered", (not a_good and a_has)),
            "status": ("Applied" if is_executed else "Recommended") if (not a_good and a_has) else ("No Audio" if not a_has else "Bypassed (Meets Quality ≥ 60.0)"),
            "target_format": "44,100 Hz (44.1 kHz, 16-bit PCM Stereo WAV)",
            "sample_rate": 44100,
            "channels": 2,
            "hardware_filter": a_enh.get("hardware_correction", "85 Hz Butterworth High-Pass + 50/60 Hz Notch Cascade"),
            "denoising_algorithm": a_enh.get("denoising_algorithm", "Complex Ratio Masking (cRM) Cartesian STFT"),
            "dereverberation_algorithm": a_enh.get("dereverberation_algorithm", "Weighted Prediction Error (WPE) Linear Prediction (D=2)"),
            "bandwidth_extension": a_enh.get("bandwidth_extension", "Neural AudioSR Resynthesis (to 44.1 kHz wideband)"),
            "dynamics_processing": a_enh.get("dynamics_processing", "Adaptive AGC + EBU R128 (-23 LUFS / -1.5 dBTP Limiter)"),
            "filters_applied": a_enh.get("filters_applied", [
                "Stage 1: DC-Offset Removal, 85Hz Steep Butterworth High-Pass, 50/60Hz Multi-Harmonic Notch Cascade",
                "Stage 2: Complex-Domain DPCRN STFT Masking (Phase-Preserving Denoising) + WPE Dereverberation",
                "Stage 3: Neural Bandwidth Extension (BWE / AudioSR) Harmonic Synthesis to Wideband 44.1kHz",
                "Stage 4: Multi-Band Adaptive Gain Control (AGC) + EBU R128 / ITU-R BS.1770 Integrated Loudness Normalization"
            ] if (not a_good and a_has) else []),
            "raw_audio_path": raw_audio_path,
            "enhanced_audio_path": enh_audio_path,
        }
    }

    media_urls = {
        "raw_video": f"/api/media/{raw_video_path}" if raw_video_path else None,
        "enhanced_video": f"/api/media/{enh_video_path}" if enh_video_path else (f"/api/media/{norm_path}" if norm_path else None),
        "normalized_video": f"/api/media/{norm_path}" if norm_path else None,
        "raw_audio": f"/api/media/{raw_audio_path}" if raw_audio_path else None,
        "enhanced_audio": f"/api/media/{enh_audio_path}" if enh_audio_path else (f"/api/media/{raw_audio_path}" if raw_audio_path else None),
        "audio_spectrogram": f"/api/audio/spectrogram/{video_stem}" if (OUTPUT_DIR / video_stem / "audio").exists() else None,
        "sampled_frames": sample_frame_urls,
    }

    v_score = round(float(v_qa.get("quality_score", 0.0)), 2)
    a_score = round(float(a_qa.get("quality_score", 0.0)), 2)
    overall_score = round((v_score + (a_score if a_has else v_score)) / 2, 2)
    sys_dec = "PROCEED_AS_IS" if (v_good and (a_good or not a_has)) else "NEEDS_ENHANCEMENT"

    rms_val = float(a_qa.get("metrics", {}).get("rms_level", 0.04))
    rms_db = round(20 * math.log10(max(1e-5, rms_val)), 1) if rms_val > 0 else -60.0

    video_quality = {
        "score": v_score,
        "resolution": video_info.get("resolution") or v_qa.get("stream_info", {}).get("resolution", "1280x720"),
        "width": video_info.get("width") or v_qa.get("stream_info", {}).get("width", 1280),
        "height": video_info.get("height") or v_qa.get("stream_info", {}).get("height", 720),
        "fps": video_info.get("fps") or v_qa.get("stream_info", {}).get("fps", 30.0),
        "sharpness": round(float(v_qa.get("metrics", {}).get("sharpness_laplacian_var", 0.0)), 1),
        "noise_level": round(float(v_qa.get("metrics", {}).get("noise_estimate", 0.0)), 2),
        "contrast": round(float(v_qa.get("metrics", {}).get("contrast_std", 0.0)), 1),
        "bitrate_kbps": round(float(video_info.get("bit_rate") or 0) / 1000, 1),
        "defects": [{"code": "video_defect", "label": d, "severity": "warning"} for d in v_qa.get("identified_defects", [])],
        "quality_checks": v_qa.get("quality_checks", []),
        "metrics": v_qa.get("metrics", {}),
        "stream_info": v_qa.get("stream_info", {}),
        "is_good": v_good,
    }

    audio_quality = {
        "score": a_score,
        "has_audio": a_has,
        "has_conversation": has_conv,
        "is_music_only": is_music,
        "acoustic_content": a_qa.get("acoustic_content", "ambient"),
        "content_label": content_label,
        "recommendation_reason": a_qa.get("recommendation_reason", ""),
        "sample_rate": a_qa.get("stream_info", {}).get("sample_rate", 44100),
        "channels": a_qa.get("stream_info", {}).get("channels", 2),
        "snr_db": round(float(a_qa.get("metrics", {}).get("snr_db", 0.0)), 1),
        "volume_rms": rms_val,
        "volume_rms_db": rms_db,
        "clipping_ratio": float(a_qa.get("metrics", {}).get("clipping_pct", 0.0)) / 100.0,
        "has_hum": float(a_qa.get("metrics", {}).get("mains_hum_ratio", 0.0)) > 1.5,
        "defects": [{"code": "audio_defect", "label": d, "severity": "warning"} for d in a_qa.get("identified_defects", [])],
        "quality_checks": a_qa.get("quality_checks", []),
        "metrics": a_qa.get("metrics", {}),
        "stream_info": a_qa.get("stream_info", {}),
        "is_good": a_good,
    }

    return {
        "success": True,
        "video_stem": video_stem,
        "video_info": video_info,
        "metadata": raw_metadata or video_info,
        "overall_score": overall_score,
        "video_score": v_score,
        "audio_score": a_score,
        "system_decision": sys_dec,
        "video_quality": video_quality,
        "audio_quality": audio_quality,
        "video_assessment": {
            **v_qa,
            "is_good": v_good,
            "status_label": "QUALITY GOOD" if v_good else "PREPROCESS RECOMMENDED",
            "action_label": v_action,
        },
        "audio_assessment": {
            **a_qa,
            "is_good": a_good,
            "status_label": a_status,
            "action_label": a_action,
        },
        "recommended_mode": rec_mode,
        "recommended_desc": rec_desc,
        "decision_summary": f"Video: {'GOOD (Skip)' if v_good else 'POOR (Preprocess)'} | Audio: {'GOOD (Skip)' if a_good else ('NO AUDIO' if not a_has else 'POOR (Preprocess)')}",
        "preprocessing_values": preprocessing_values,
        "stage1": stage1_data,
        "has_stage1": is_executed,
        "has_enhancement": has_enh,
        "media_urls": media_urls,
        "has_existing_results": (OUTPUT_DIR / video_stem / "stage2_metadata.json").exists() or (OUTPUT_DIR / video_stem / "stage3_metadata.json").exists(),
    }


@app.get("/api/metadata/{video_stem}")
def get_video_metadata_endpoint(video_stem: str):
    """Retrieve complete container and stream telemetry metadata for a loaded video."""
    source_video_path = None
    for src_dir in [TEST_DATA_DIR, SAMPLE_DATA_DIR, UPLOADS_DIR]:
        for ext in [".mp4", ".avi", ".mov", ".mkv", ".webm"]:
            candidate = src_dir / f"{video_stem}{ext}"
            if candidate.exists():
                source_video_path = candidate
                break
        if source_video_path:
            break

    if not source_video_path or not source_video_path.exists():
        raise HTTPException(status_code=404, detail=f"Source video '{video_stem}' not found.")

    v_info = get_video_info(source_video_path)
    raw_metadata = None
    if get_video_metadata:
        try:
            raw_metadata = get_video_metadata(source_video_path)
        except Exception:
            raw_metadata = None

    return {
        "success": True,
        "video_stem": video_stem,
        "video_info": v_info,
        "metadata": raw_metadata or v_info,
    }


@app.post("/api/incident/triage")
async def triage_incident(payload: Dict[str, Any] = Body(...)):
    """Record triage action (acknowledge, escalate, flag_false_positive) for an incident."""
    video_stem = payload.get("video_stem")
    incident_id = str(payload.get("incident_id") or payload.get("incident_index", "0"))
    action = payload.get("action", "acknowledge")
    details = payload.get("details") or {}
    reason = payload.get("reason", details.get("root_cause", ""))
    notes = payload.get("notes", details.get("notes", details.get("correction_notes", "")))

    if not video_stem:
        raise HTTPException(status_code=400, detail="video_stem is required")

    triage_dir = OUTPUT_DIR / video_stem
    triage_dir.mkdir(parents=True, exist_ok=True)
    triage_log_file = triage_dir / "triage_log.json"

    triage_records = {}
    if triage_log_file.exists():
        try:
            with open(triage_log_file, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    triage_records = loaded
                elif isinstance(loaded, list):
                    for item in loaded:
                        k = str(item.get("incident_id") or item.get("incident_index") or len(triage_records))
                        triage_records[k] = item
        except Exception:
            triage_records = {}

    entry = {
        "incident_id": incident_id,
        "action": action,
        "reason": reason,
        "notes": notes,
        "timestamp": time.time(),
        "timestamp_iso": datetime.utcnow().isoformat() + "Z",
        "details": details,
    }
    triage_records[incident_id] = entry

    with open(triage_log_file, "w", encoding="utf-8") as f:
        json.dump(triage_records, f, indent=2)

    # If flagged as false positive, save to active learning loop
    if action == "flag_false_positive":
        al_dir = WORKSPACE_ROOT / "output" / "active_learning_dataset"
        al_dir.mkdir(parents=True, exist_ok=True)
        sample_file = al_dir / f"fp_{video_stem}_{incident_id}_{int(time.time())}.json"
        with open(sample_file, "w", encoding="utf-8") as f:
            json.dump({
                "video_stem": video_stem,
                "incident_id": incident_id,
                "action": action,
                "reason": reason,
                "notes": notes,
                "details": details,
                "timestamp": time.time(),
                "timestamp_iso": datetime.utcnow().isoformat() + "Z",
            }, f, indent=2)

    return {
        "status": "success",
        "success": True,
        "action": action,
        "incident_id": incident_id,
        "triage_entry": entry,
        "triage_records": triage_records
    }


@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...)):
    """Upload a raw video file without applying any filters or preprocessing."""
    filename = file.filename or "uploaded_video.mp4"
    dest_path = UPLOADS_DIR / filename
    
    with open(dest_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    v_info = get_video_info(dest_path)
    raw_metadata = None
    if get_video_metadata:
        try:
            raw_metadata = get_video_metadata(dest_path)
        except Exception:
            raw_metadata = None
    logger.info(f"Raw video '{filename}' uploaded successfully ({v_info.get('size_mb', 0)} MB). Metadata extracted right after loading.")

    return {
        "success": True,
        "message": f"File '{filename}' uploaded successfully. Ready to start processing.",
        "video": {
            **v_info,
            "source_location": "uploads",
            "has_stage1": False,
            "has_stage2": False,
            "has_stage3": False,
            "vlm_providers_available": [],
        },
        "metadata": raw_metadata or v_info,
    }


@app.get("/api/video/{video_stem}")
def get_video_project(video_stem: str):
    """Fetch complete multi-stage analysis data for a video."""
    return load_project_metadata(video_stem)


@app.get("/api/keyframe-storyboard/{video_stem}")
def get_keyframe_storyboard(video_stem: str):
    """Fetch or synthesize the salient keyframe storyboard for a video."""
    target_dir = OUTPUT_DIR / video_stem

    # 1. Check if cached storyboard exists
    cache_file = target_dir / "video" / "keyframe_storyboard.json"
    if cache_file.exists():
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                cached = json.load(f)
                if cached.get("keyframes") and len(cached["keyframes"]) > 0:
                    return cached
        except Exception:
            pass

    # 2. Locate source video if target_dir doesn't exist
    source_video_path = None
    for src_dir in [TEST_DATA_DIR, SAMPLE_DATA_DIR, UPLOADS_DIR]:
        for ext in [".mp4", ".avi", ".mov", ".mkv", ".webm"]:
            candidate = src_dir / f"{video_stem}{ext}"
            if candidate.exists():
                source_video_path = candidate
                break
        if source_video_path:
            break

    target_dir.mkdir(parents=True, exist_ok=True)

    if KeyframeExtractor:
        extractor = KeyframeExtractor(output_root=OUTPUT_DIR)
        return extractor.generate_storyboard(video_stem=video_stem, target_dir=target_dir, source_video_path=source_video_path)

    return {
        "video_stem": video_stem,
        "total_frames_analyzed": 0,
        "salient_keyframes_count": 0,
        "fps": 1.0,
        "duration_seconds": 0.0,
        "peak_motion_timestamp": 0.0,
        "peak_motion_value": 0.0,
        "average_sharpness": 0.0,
        "scenes_detected": 0,
        "keyframes": [],
    }


@app.api_route("/api/audio/spectrogram/{video_stem}", methods=["GET", "HEAD"])
def get_audio_spectrogram(video_stem: str, source: Optional[str] = None):
    """Serve or dynamically generate on-demand STFT spectrogram PNG for a video."""
    target_dir = OUTPUT_DIR / video_stem
    if not target_dir.exists():
        raise HTTPException(status_code=404, detail=f"Target directory for {video_stem} not found")

    audio_dir = target_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    if source == "raw":
        spec_path = audio_dir / f"{video_stem}_spectrogram_raw.png"
        audio_path = audio_dir / f"{video_stem}_audio.wav"
        if not audio_path.exists():
            # If raw wav does not exist yet, try any wav or enhanced
            wavs = list(audio_dir.glob("*.wav"))
            if wavs:
                audio_path = wavs[0]
    elif source == "enhanced":
        spec_path = audio_dir / f"{video_stem}_spectrogram_enhanced.png"
        audio_path = audio_dir / f"{video_stem}_audio_enhanced.wav"
        if not audio_path.exists():
            audio_path = audio_dir / f"{video_stem}_audio.wav"
    else:
        spec_path = audio_dir / f"{video_stem}_spectrogram.png"
        audio_path = audio_dir / f"{video_stem}_audio_enhanced.wav"
        if not audio_path.exists():
            audio_path = audio_dir / f"{video_stem}_audio.wav"

    if spec_path.exists():
        return FileResponse(str(spec_path), media_type="image/png")

    if not audio_path.exists():
        # Fall back to any audio file
        wav_matches = list(audio_dir.glob("*.wav"))
        if wav_matches:
            audio_path = wav_matches[0]
        else:
            raise HTTPException(status_code=404, detail=f"No audio file found for video {video_stem}")

    try:
        s1_path = target_dir / "stage1_metadata.json"
        duration = None
        if s1_path.exists():
            try:
                with open(s1_path, "r", encoding="utf-8") as f:
                    s1 = json.load(f)
                    duration = s1.get("source_video", {}).get("duration_seconds")
            except Exception:
                pass

        if AudioSceneAnalyzer:
            analyzer = AudioSceneAnalyzer()
            generated = analyzer.generate_spectrogram(audio_path, spec_path, video_duration_sec=duration)
            if generated and Path(generated).exists():
                return FileResponse(generated, media_type="image/png")
    except Exception as e:
        logger.error(f"Failed to generate spectrogram dynamically for {video_stem}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to generate spectrogram: {e}")

    raise HTTPException(status_code=404, detail="Spectrogram could not be generated.")


MEDIA_TYPES = {
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".avi": "video/x-msvideo",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".json": "application/json",
    ".txt": "text/plain",
    ".md": "text/markdown",
}

def get_file_media_type(path: Path) -> str:
    return MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")


@app.api_route("/api/media/{file_path:path}", methods=["GET", "HEAD"])
def stream_media(file_path: str):
    """Serve media files (videos, audios, incident images) with proper headers."""
    import urllib.parse
    decoded_path = urllib.parse.unquote(file_path).lstrip("/")
    full_path = (WORKSPACE_ROOT / decoded_path).resolve()
    try:
        full_path.relative_to(WORKSPACE_ROOT)
    except ValueError:
        raise HTTPException(status_code=403, detail="Forbidden")

    if not full_path.exists() or not full_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(str(full_path), media_type=get_file_media_type(full_path))


@app.api_route("/api/video/stream/{video_stem:path}", methods=["GET", "HEAD"])
def stream_video(video_stem: str):
    """Serve raw video stream by video stem."""
    import urllib.parse
    stem = urllib.parse.unquote(video_stem)

    for folder in [TEST_DATA_DIR, SAMPLE_DATA_DIR, UPLOADS_DIR]:
        if folder.exists():
            for ext in [".mp4", ".webm", ".avi", ".mov", ".mkv"]:
                cand = folder / f"{stem}{ext}"
                if cand.exists():
                    return FileResponse(str(cand), media_type=get_file_media_type(cand))

    out_dir = OUTPUT_DIR / stem / "video"
    if out_dir.exists():
        for cand in sorted(out_dir.glob("*.mp4")):
            return FileResponse(str(cand), media_type="video/mp4")

    raise HTTPException(status_code=404, detail=f"Video stream for '{stem}' not found.")


@app.api_route("/api/video/enhanced-stream/{video_stem:path}", methods=["GET", "HEAD"])
def stream_enhanced_video(video_stem: str):
    """Serve enhanced or normalized video stream by video stem."""
    import urllib.parse
    stem = urllib.parse.unquote(video_stem)

    out_dir = OUTPUT_DIR / stem / "video"
    if out_dir.exists():
        for pat in [f"{stem}_video_enhanced.mp4", f"{stem}_normalized.mp4", f"{stem}_yolo_detections.mp4", "*.mp4"]:
            matches = sorted(out_dir.glob(pat))
            if matches:
                return FileResponse(str(matches[0]), media_type="video/mp4")

    return stream_video(video_stem)


@app.api_route("/api/video/yolo-stream/{video_stem:path}", methods=["GET", "HEAD"])
def stream_yolo_video(video_stem: str):
    """Serve YOLO detections video stream by video stem."""
    import urllib.parse
    stem = urllib.parse.unquote(video_stem)

    out_dir = OUTPUT_DIR / stem / "video"
    if out_dir.exists():
        for pat in [f"{stem}_yolo_detections.mp4", "*yolo*.mp4"]:
            matches = sorted(out_dir.glob(pat))
            if matches:
                return FileResponse(str(matches[0]), media_type="video/mp4")

    return stream_video(video_stem)


@app.api_route("/api/audio/stream/{video_stem:path}", methods=["GET", "HEAD"])
def stream_audio(video_stem: str, source: Optional[str] = None):
    """Serve enhanced or raw audio stream by video stem."""
    import urllib.parse
    stem = urllib.parse.unquote(video_stem)

    audio_dir = OUTPUT_DIR / stem / "audio"
    if audio_dir.exists():
        if source == "raw":
            patterns = [f"{stem}_audio.wav", "*.wav", "*.mp3"]
        elif source == "enhanced":
            patterns = [f"{stem}_audio_enhanced.wav", f"{stem}_audio.wav", "*.wav", "*.mp3"]
        else:
            patterns = [f"{stem}_audio_enhanced.wav", f"{stem}_audio.wav", "*.wav", "*.mp3"]

        for pat in patterns:
            matches = sorted(audio_dir.glob(pat))
            if matches:
                return FileResponse(str(matches[0]), media_type=get_file_media_type(matches[0]))

    return stream_video(video_stem)


@app.post("/api/run")
async def run_pipeline(
    video_stem: str = Form(...),
    stage: str = Form("all"),
    stage1: Optional[str] = Form(None),
    stage2: Optional[str] = Form(None),
    stage3: Optional[str] = Form(None),
    stage4: Optional[str] = Form(None),
    vlm_provider: str = Form("local"),
    vlm_model: Optional[str] = Form(None),
    preprocess_mode: str = Form("both"),
    fps: float = Form(1.0),
    yolo_model: str = Form("yolov8n.pt"),
    yolo_conf: float = Form(0.25),
    anomaly_threshold: float = Form(0.55),
    min_consecutive_frames: int = Form(2),
    overwrite: bool = Form(True),
):
    """Trigger background pipeline analysis with live logs."""
    job_id = f"job_{int(time.time())}_{video_stem}"

    # Locate source video file
    source_video_path = None
    for src_dir in [TEST_DATA_DIR, SAMPLE_DATA_DIR, UPLOADS_DIR]:
        for ext in [".mp4", ".avi", ".mov", ".mkv", ".webm"]:
            candidate = src_dir / f"{video_stem}{ext}"
            if candidate.exists():
                source_video_path = candidate
                break
        if source_video_path:
            break

    if not source_video_path:
        # Check if already in output directory as stage1_metadata.json
        s1_json = OUTPUT_DIR / video_stem / "stage1_metadata.json"
        if s1_json.exists():
            source_video_path = s1_json
        else:
            raise HTTPException(status_code=404, detail=f"Source video for '{video_stem}' not found.")

    # Re-attach to already running job for this video to avoid duplicate processes
    for existing_id, existing_job in active_jobs.items():
        if existing_job.get("video_stem") == video_stem and existing_job.get("status") == "running":
            logger.info(f"Re-attaching to existing active pipeline job {existing_id} for '{video_stem}'")
            return {"job_id": existing_id, "status": "started", "video_stem": video_stem, "attached": True}

    active_jobs[job_id] = {
        "job_id": job_id,
        "video_stem": video_stem,
        "status": "running",
        "logs": [],
        "created_at": time.time(),
        "completed_at": None,
        "error": None,
    }

    def run_worker():
        try:
            # Normalize stage argument
            stage_arg = stage
            s1_b = stage1 == "true"
            s2_b = stage2 == "true"
            s3_b = stage3 == "true"
            s4_b = stage4 == "true"
            if s1_b and not s2_b and not s3_b and not s4_b:
                stage_arg = "1"
            elif s2_b and not s1_b and not s3_b and not s4_b:
                stage_arg = "2"
            elif s3_b and not s1_b and not s2_b and not s4_b:
                stage_arg = "3"
            elif s4_b and not s1_b and not s2_b and not s3_b:
                stage_arg = "4"

            # Normalize vlm_provider argument
            vlm_arg = "local"
            if vlm_provider in ["gemini"]:
                vlm_arg = "gemini"
            elif vlm_provider in ["both"]:
                vlm_arg = "both"

            # Normalize preprocess_mode argument
            prep_mode = "both"
            if preprocess_mode in ["video"]:
                prep_mode = "video"
            elif preprocess_mode in ["audio"]:
                prep_mode = "audio"
            elif preprocess_mode in ["skip", "pass_through"]:
                prep_mode = "skip"
            elif preprocess_mode in ["auto"]:
                prep_mode = "auto"

            cmd = [
                sys.executable,
                "-u",
                str(WORKSPACE_ROOT / "main.py"),
                "--stage", stage_arg,
                "--input", str(source_video_path),
                "--vlm-provider", vlm_arg,
                "--preprocess-mode", prep_mode,
                "--fps", str(fps),
                "--yolo-model", yolo_model,
                "--yolo-conf", str(yolo_conf),
                "--anomaly-threshold", str(anomaly_threshold),
                "--min-consecutive-frames", str(min_consecutive_frames),
            ]
            if vlm_model:
                cmd.extend(["--vlm-model", vlm_model])
            if overwrite:
                cmd.append("--overwrite")

            logger.info(f"Launching pipeline job {job_id}: {' '.join(cmd)}")
            sub_env = dict(os.environ)
            sub_env["PYTHONUNBUFFERED"] = "1"
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                cwd=str(WORKSPACE_ROOT),
                env=sub_env,
                bufsize=1,
            )
            active_jobs[job_id]["process"] = process

            if process.stdout:
                for line in iter(process.stdout.readline, ""):
                    clean_line = line.strip()
                    if clean_line:
                        active_jobs[job_id]["logs"].append(clean_line)

            process.wait()
            if active_jobs[job_id].get("status") == "cancelled":
                logger.info(f"Pipeline job {job_id} was cancelled by user.")
            elif process.returncode == 0:
                active_jobs[job_id]["status"] = "completed"
                active_jobs[job_id]["logs"].append("SUCCESS: Analysis pipeline completed successfully.")
            else:
                active_jobs[job_id]["status"] = "failed"
                active_jobs[job_id]["error"] = f"Process exited with code {process.returncode}"
                active_jobs[job_id]["logs"].append(f"ERROR: Process exited with code {process.returncode}")

        except Exception as e:
            if active_jobs[job_id].get("status") != "cancelled":
                active_jobs[job_id]["status"] = "failed"
                active_jobs[job_id]["error"] = str(e)
                active_jobs[job_id]["logs"].append(f"EXCEPTION: {e}")
        finally:
            active_jobs[job_id]["completed_at"] = time.time()

    thread = threading.Thread(target=run_worker, daemon=True)
    thread.start()

    return {"job_id": job_id, "status": "started", "video_stem": video_stem}


@app.post("/api/cancel/{job_id}")
def cancel_job(job_id: str):
    """Cancel / Stop a running pipeline background job immediately."""
    job = active_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.get("status") == "running":
        job["status"] = "cancelled"
        job["completed_at"] = time.time()
        job["logs"].append("🛑 PIPELINE STOPPED: Execution was terminated by user.")
        
        proc: Optional[subprocess.Popen] = job.get("process")
        if proc and proc.poll() is None:
            try:
                logger.info(f"Terminating background pipeline job {job_id} (PID: {proc.pid})...")
                proc.terminate()
                try:
                    proc.wait(timeout=1.5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            except Exception as e:
                logger.error(f"Error terminating process for job {job_id}: {e}")

        return {"success": True, "message": f"Job {job_id} cancelled and terminated successfully."}

    return {"success": False, "message": f"Job {job_id} is in '{job.get('status')}' state."}


@app.get("/api/stream/{job_id}")
async def stream_job_logs(job_id: str, request: Request):
    """Server-Sent Events (SSE) log stream for real-time progress monitoring."""
    if job_id not in active_jobs:
        raise HTTPException(status_code=404, detail="Job not found")

    last_event_id = request.headers.get("last-event-id")
    initial_index = int(last_event_id) if last_event_id and last_event_id.isdigit() else 0

    async def event_generator():
        last_index = initial_index
        yield "retry: 1500\n\n"
        last_heartbeat = time.time()

        while True:
            if await request.is_disconnected():
                break

            job = active_jobs.get(job_id)
            if not job:
                break

            logs = job["logs"]
            while last_index < len(logs):
                line = logs[last_index]
                last_index += 1
                yield f"id: {last_index}\ndata: {json.dumps({'log': line, 'status': 'running', 'index': last_index})}\n\n"
                last_heartbeat = time.time()

            if job["status"] in ["completed", "failed", "cancelled"]:
                yield f"id: {last_index + 1}\ndata: {json.dumps({'status': job['status'], 'done': True, 'error': job.get('error')})}\n\n"
                break

            now = time.time()
            if now - last_heartbeat >= 3.0:
                # SSE keepalive comment so proxy or browser never drop idle socket during long VLM inference
                yield f": keepalive {int(now)}\n\n"
                last_heartbeat = now

            await asyncio.sleep(0.15)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/job/{job_id}")
def get_job_info(job_id: str):
    """Query current status and logs of a pipeline background job."""
    job = active_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "job_id": job["job_id"],
        "video_stem": job.get("video_stem"),
        "status": job.get("status"),
        "log_count": len(job.get("logs", [])),
        "created_at": job.get("created_at"),
        "completed_at": job.get("completed_at"),
        "error": job.get("error"),
    }


@app.get("/api/active-job/{video_stem}")
def get_active_job_for_video(video_stem: str):
    """Find any running or recently completed job for the specified video."""
    matching = [j for j in active_jobs.values() if j.get("video_stem") == video_stem]
    if not matching:
        return {"has_job": False}
    latest = sorted(matching, key=lambda x: x.get("created_at", 0), reverse=True)[0]
    return {
        "has_job": True,
        "job_id": latest["job_id"],
        "status": latest.get("status"),
        "is_running": latest.get("status") == "running",
        "log_count": len(latest.get("logs", [])),
        "created_at": latest.get("created_at"),
        "completed_at": latest.get("completed_at"),
        "error": latest.get("error"),
    }


# --- Root Status Endpoint ---


@app.get("/", response_class=JSONResponse)
def root():
    """API root status endpoint."""
    return {
        "service": "DRISHTI AI Backend API",
        "status": "online",
        "docs_url": "/docs",
        "frontend_url": "http://localhost:3000",
    }


def start_server(host: str = "0.0.0.0", port: int = 8000, reload: bool = False):
    """Run uvicorn server."""
    logger.info(f"Starting Video Intelligence API backend on http://{host}:{port} (reload={reload})")
    if reload:
        uvicorn.run("dashboard:app", host=host, port=port, reload=True)
    else:
        uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Video Intelligence Dashboard Server")
    parser.add_argument("--host", type=str, default="0.0.0.0", help="Host address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="Port number (default: 8000)")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload on code changes")
    args = parser.parse_args()
    start_server(host=args.host, port=args.port, reload=args.reload)
