import argparse
import importlib
import logging
import os
import subprocess
import sys
from pathlib import Path

import dotenv

# Load environment variables from local .env file (prioritizing root .env)
env_path = Path(__file__).resolve().parent / ".env"
if env_path.exists():
    dotenv.load_dotenv(dotenv_path=env_path, override=True)
else:
    dotenv.load_dotenv(override=True)

Stage1Pipeline = importlib.import_module("src.1_preprocessing").Stage1Pipeline
MediaQualityAnalyzer = importlib.import_module("src.1_preprocessing").MediaQualityAnalyzer
get_video_metadata = importlib.import_module("src.1_preprocessing").get_video_metadata
Stage2Pipeline = importlib.import_module("src.2_scene_description").Stage2Pipeline
Stage3Pipeline = importlib.import_module("src.3_vision_reasoning").Stage3Pipeline
Stage4Pipeline = importlib.import_module("src.4_anomaly_detection").Stage4Pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("main")


SUPPORTED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}


def create_sample_video(output_path: Path, duration: int = 6) -> Path:
    """Generate a simple test video with visual counter and audio beep using ffmpeg."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if output_path.exists():
        return output_path

    logger.info(f"Generating synthetic test video ({duration}s) at: {output_path}")
    
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"testsrc=duration={duration}:size=1280x720:rate=30",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}",
        "-c:v", "libx264", "-c:a", "aac",
        "-pix_fmt", "yuv420p",
        str(output_path)
    ]
    
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    logger.info("Sample video created successfully.")
    return output_path


def resolve_vlm_providers(provider_arg: str) -> list[str]:
    """Resolve VLM provider(s) to execute, supporting interactive selection and 'both' mode."""
    p = (provider_arg or "interactive").lower().strip()
    
    if p == "interactive":
        if sys.stdin.isatty():
            print("\n" + "-" * 75)
            print("VISION REASONING ENGINE SELECTION (Step 3):")
            print("  [1] Google Gemini API (Gemini Vision Multimodal Cloud API - requires GEMINI_API_KEY)")
            print("  [2] Local Vision Model (Hugging Face SmolVLM-500M - Downloadable, Offline, No API key)")
            print("  [3] Both (Run Gemini API & Local Vision Model to produce separate comparison reports)")
            print("-" * 75)
            
            mode_map = {
                "1": ["gemini"],
                "2": ["local"],
                "3": ["gemini", "local"],
            }
            user_choice = input("Enter choice [1-3] (Press Enter for default [1] - Google Gemini API): ").strip()
            selected = mode_map.get(user_choice, ["gemini"])
            print(f"---> SELECTED VLM ENGINE: {', '.join(selected).upper()} <---")
            return selected
        else:
            return ["gemini"]
            
    elif p == "both":
        return ["gemini", "local"]
    else:
        return [p]


def parse_args():
    default_mode = "interactive" if sys.stdin.isatty() else "auto"
    default_vlm = "local"

    parser = argparse.ArgumentParser(
        description="DRISHTI AI: Digital Repository Intelligence for Scene understanding, Holistic Threat detection and Identification using AI - Step 1 (Adaptive Preprocessing), Step 2 (Scene Description & Kinematics), Step 3 (VLM Forensic Reasoning), Step 4 (Multimodal Anomaly Detection & Triage)"
    )
    parser.add_argument(
        "--stage",
        type=str,
        default="all",
        choices=["1", "2", "3", "4", "all"],
        help="Specify which pipeline stage to run: '1' (Preprocessing of Audio & Video), '2' (Scene Description), '3' (LLM & VLM Description of Source), '4' (Anomaly Detection), or 'all'. (default: all)",
    )
    parser.add_argument(
        "--input", "-i",
        type=str,
        default="test_data",
        help="Path to raw video file, directory containing videos (e.g. test_data), or Stage metadata JSON file. (default: test_data)",
    )
    parser.add_argument(
        "--output-dir", "-o",
        type=str,
        default="output",
        help="Root directory for saving output artifacts and metadata. (default: output)",
    )
    parser.add_argument(
        "--video-threshold",
        type=float,
        default=60.0,
        help="Video quality score threshold [0.0 - 100.0]. (default: 60.0)",
    )
    parser.add_argument(
        "--audio-threshold",
        type=float,
        default=60.0,
        help="Audio quality score threshold [0.0 - 100.0]. (default: 60.0)",
    )
    parser.add_argument(
        "--preprocess-mode",
        type=str,
        default=default_mode,
        choices=["auto", "both", "video", "audio", "skip", "interactive"],
        help="Preprocessing execution mode: 'both', 'video' (only), 'audio' (only), 'skip' (go directly to processing), 'auto', or 'interactive'.",
    )
    parser.add_argument(
        "--vlm-provider",
        type=str,
        default=default_vlm,
        choices=["interactive", "local", "smolvlm", "gemini", "both"],
        help="Vision Model Reasoning Engine provider: 'interactive' (prompt choice), 'gemini' (Google Gemini API), 'local' (downloadable SmolVLM), or 'both'. (default: interactive)",
    )
    parser.add_argument(
        "--vlm-model",
        type=str,
        default=None,
        help="Model identifier or Hugging Face repo for Vision Reasoning (e.g., 'HuggingFaceTB/SmolVLM-500M-Instruct', 'HuggingFaceTB/SmolVLM-256M-Instruct', 'gemini-flash-latest'). (default: auto for provider)",
    )
    parser.add_argument(
        "--vlm-api-key",
        type=str,
        default=None,
        help="Optional API key for external Vision Model provider (Gemini).",
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=1.0,
        help="Frame sampling rate in FPS for Stage 1. (default: 1.0)",
    )
    parser.add_argument(
        "--resolution",
        type=str,
        default=None,
        help="Target video resolution in format WIDTHxHEIGHT (e.g., 1280x720).",
    )
    parser.add_argument(
        "--audio-format",
        type=str,
        default="wav",
        choices=["wav", "mp3", "aac", "flac"],
        help="Format for extracted audio file. (default: wav)",
    )
    parser.add_argument(
        "--no-yolo",
        action="store_true",
        help="Disable YOLO object level and semantic scene analysis.",
    )
    parser.add_argument(
        "--yolo-model",
        type=str,
        default="yolov8n.pt",
        help="YOLO model identifier or weight file. (default: yolov8n.pt)",
    )
    parser.add_argument(
        "--yolo-conf",
        type=float,
        default=0.25,
        help="YOLO object detection confidence threshold [0.0 - 1.0]. (default: 0.25)",
    )
    parser.add_argument(
        "--anomaly-threshold",
        type=float,
        default=0.55,
        help="Anomaly detection sensitivity threshold [0.0 - 1.0]. (default: 0.55)",
    )
    parser.add_argument(
        "--min-consecutive-frames",
        type=int,
        default=2,
        help="Minimum consecutive flagged frames required to confirm an anomaly event. (default: 2)",
    )

    parser.add_argument(
        "--overwrite",
        action="store_true",
        default=False,
        help="Overwrite existing output files if present. (default: False - do not overwrite)",
    )
    parser.add_argument(
        "--generate-sample",
        action="store_true",
        help="Generate a sample test video for testing pipeline execution.",
    )
    parser.add_argument(
        "--dashboard",
        action="store_true",
        help="Launch the Web Frontend Dashboard UI server.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port to run the Dashboard UI server on. (default: 8000)",
    )

    return parser.parse_args()


def process_single_video(video_path: Path, args, resolution):
    video_stem = video_path.stem
    output_root = Path(args.output_dir)

    print("\n" + "=" * 75)
    print(f"LOADING FILE: {video_path.name}")
    print("=" * 75)

    # 1. Show Metadata right after loading the file
    try:
        raw_metadata = get_video_metadata(video_path)
    except Exception as e:
        logger.warning(f"Could not probe metadata: {e}")
        raw_metadata = None

    if raw_metadata:
        print("\n--- LOADED FILE METADATA ---")
        print(f"  File Name         : {raw_metadata.get('file_name', video_path.name)}")
        print(f"  File Path         : {raw_metadata.get('file_path', str(video_path))}")
        print(f"  Container Format  : {raw_metadata.get('format_name', 'Unknown')}")
        file_size = raw_metadata.get('file_size_bytes')
        if file_size:
            print(f"  File Size         : {round(float(file_size) / (1024 * 1024), 2)} MB ({file_size} bytes)")
        print(f"  Duration          : {round(float(raw_metadata.get('duration_seconds', 0.0)), 2)} seconds")
        bitrate = raw_metadata.get('bit_rate')
        if bitrate:
            print(f"  Bitrate           : {round(float(bitrate) / 1000, 1)} kbps")

        v_streams = raw_metadata.get("video_streams", [])
        if v_streams:
            v0 = v_streams[0]
            print(f"  Video Stream      : {v0.get('width')}x{v0.get('height')} @ {round(float(v0.get('fps', 0.0)), 2)} FPS")
            print(f"                      Codec: {v0.get('codec')}, PixFmt: {v0.get('pix_fmt')}, Frames: {v0.get('total_frames') or 'N/A'}")
        else:
            print(f"  Video Stream      : None")

        a_streams = raw_metadata.get("audio_streams", [])
        if a_streams:
            a0 = a_streams[0]
            print(f"  Audio Stream      : Present (Codec: {a0.get('codec')}, Rate: {a0.get('sample_rate')} Hz, Channels: {a0.get('channels')}, Layout: {a0.get('channel_layout')})")
        else:
            print(f"  Audio Stream      : None (No audio track in container)")
        print("-" * 75)

    stage1_result = None
    stage2_result = None

    # 2. Show Audio-Video Quality Check right after loading
    if args.stage in ["1", "all"]:
        analyzer = MediaQualityAnalyzer(
            video_threshold=args.video_threshold,
            audio_threshold=args.audio_threshold,
        )
        media_qa = analyzer.analyze_media(
            video_path=video_path,
            video_threshold=args.video_threshold,
            audio_threshold=args.audio_threshold,
        )

        v_qa = media_qa["video_assessment"]
        a_qa = media_qa["audio_assessment"]
        rec_mode = media_qa["recommended_mode"]
        rec_desc = media_qa["recommended_desc"]

        v_m = v_qa.get("metrics", {})
        a_m = a_qa.get("metrics", {})

        print("\n--- AUDIO-VIDEO QUALITY CHECK (RIGHT AFTER LOADING) ---")
        print("VIDEO QUALITY ASSESSMENT:")
        print(f"  Sharpness (Laplacian Var) : {v_m.get('sharpness_laplacian_var', 0.0)} (Score: {v_m.get('sharpness_score', 0.0)}/100)")
        print(f"  Contrast (Std Dev)       : {v_m.get('contrast_std', 0.0)} (Score: {v_m.get('contrast_score', 0.0)}/100)")
        print(f"  Brightness (Mean Lum)    : {v_m.get('brightness_mean', 0.0)} (Score: {v_m.get('brightness_score', 0.0)}/100)")
        print(f"  Noise Estimate           : {v_m.get('noise_estimate', 0.0)} (Score: {v_m.get('noise_score', 0.0)}/100)")
        print(f"  VIDEO QUALITY SCORE       : {v_qa.get('quality_score', 0.0)} / 100.0 (Threshold: {v_qa.get('quality_threshold', 60.0)})")
        v_status = "PREPROCESS RECOMMENDED" if v_qa.get("requires_preprocessing") else "QUALITY SATISFACTORY"
        print(f"  VIDEO STATUS              : {v_status}")
        if v_qa.get("identified_defects"):
            print(f"  Defects Detected          : {', '.join(v_qa['identified_defects'])}")

        print("\nAUDIO QUALITY ASSESSMENT:")
        if a_qa.get("has_audio"):
            print(f"  Audio Track Present       : Yes")
            print(f"  Signal-to-Noise (SNR)     : {a_m.get('snr_db', 0.0)} dB (Score: {a_m.get('snr_score', 0.0)}/100)")
            print(f"  RMS Volume Level          : {a_m.get('rms_level', 0.0)} (Score: {a_m.get('volume_score', 0.0)}/100)")
            print(f"  Clipping Rate            : {a_m.get('clipping_pct', 0.0)}% (Score: {a_m.get('clipping_score', 0.0)}/100)")
            print(f"  AUDIO QUALITY SCORE       : {a_qa.get('quality_score', 0.0)} / 100.0 (Threshold: {a_qa.get('quality_threshold', 60.0)})")
            a_status = "PREPROCESS RECOMMENDED" if a_qa.get("requires_preprocessing") else "QUALITY SATISFACTORY"
            print(f"  AUDIO STATUS              : {a_status}")
            if a_qa.get("identified_defects"):
                print(f"  Defects Detected          : {', '.join(a_qa['identified_defects'])}")
        else:
            print(f"  Audio Track Present       : No (Audio track missing in video)")

        print(f"\nSYSTEM RECOMMENDED ACTION   : {rec_desc}")
        print("-" * 75)

        selected_mode = args.preprocess_mode.lower()
        if selected_mode == "interactive":
            if sys.stdin.isatty():
                print("Select Preprocessing Action:")
                print("  [1] Preprocess Both Video & Audio")
                print("  [2] Preprocess Video Only")
                print("  [3] Preprocess Audio Only")
                print("  [4] Skip Preprocessing (Proceed directly to Video Processing)")
                
                mode_map = {"1": "both", "2": "video", "3": "audio", "4": "skip"}
                default_option = {"both": "1", "video": "2", "audio": "3", "skip": "4"}.get(rec_mode, "1")
                
                user_choice = input(f"Enter choice [1-4] (Press Enter for default [{default_option}] - {rec_desc}): ").strip()
                selected_mode = mode_map.get(user_choice, rec_mode)
            else:
                selected_mode = rec_mode

        elif selected_mode == "auto":
            selected_mode = rec_mode

        print(f"\n---> PREPROCESSING SELECTION: {selected_mode.upper()} <---")

        pipeline1 = Stage1Pipeline(output_root=output_root)
        stage1_result = pipeline1.run(
            input_video=video_path,
            extract_audio=True,
            extract_frames=True,
            extract_normalized_video=True,
            video_threshold=args.video_threshold,
            audio_threshold=args.audio_threshold,
            preprocess_mode=selected_mode,
            fps=args.fps,
            resolution=resolution,
            audio_format=args.audio_format,
            overwrite=args.overwrite,
        )

        print("\n--- STEP 1: PREPROCESSING OF BOTH AUDIO AND VIDEO COMPLETE ---")
        print(f"Source Video     : {stage1_result['source_video']['file_name']}")
        print(f"Duration         : {stage1_result['source_video']['duration_seconds']} sec")
        print(f"Execution Time   : {stage1_result['processing_metrics']['execution_time_seconds']} sec")
        print(f"Selected Mode    : {stage1_result['processing_metrics']['selected_preprocess_mode'].upper()}")

    # Step 2: Scene Description (Visual and Audio)
    if args.stage in ["2", "all"]:
        if not stage1_result:
            stage1_input = output_root / video_stem / "stage1_metadata.json"
            if not stage1_input.exists():
                logger.error(f"Cannot run Step 2 for {video_path.name}: Step 1 metadata not found at {stage1_input}")
                return
        else:
            stage1_input = stage1_result

        pipeline2 = Stage2Pipeline(output_root=output_root)
        stage2_result = pipeline2.run(
            stage1_input=stage1_input,
            use_yolo=not args.no_yolo,
            yolo_model=args.yolo_model,
            yolo_conf=args.yolo_conf,
            overwrite=args.overwrite,
        )

        print("\n--- STEP 2: SCENE DESCRIPTION (VISUAL & AUDIO) COMPLETE ---")
        s2_summary = stage2_result.get("scene_description_summary", {})

        print(f"Frames Evaluated : {s2_summary.get('num_frames_evaluated', len(stage2_result.get('frame_object_analysis', [])))}")
        print(f"Dominant Scene   : {s2_summary.get('dominant_visual_scene', 'N/A')}")
        print(f"Audio Environment: {s2_summary.get('dominant_acoustic_scene', 'N/A')}")
        print(f"Max Person Count : {s2_summary.get('max_person_count', 0)}")
        print(f"Max Car Count    : {s2_summary.get('max_car_count', 0)}")
        print(f"Max Vehicle Count: {s2_summary.get('max_vehicle_count', 0)}")
        print(f"Peak Total Objs  : {s2_summary.get('peak_object_count', 0)}")
        if s2_summary.get('synthesized_scene_narrative'):
            print(f"Scene Narrative  : {s2_summary.get('synthesized_scene_narrative')}")

    # Step 3: LLM and VLM Description of the Source
    stage3_result = None
    if args.stage in ["3", "all"]:
        if not stage1_result:
            stage1_input = output_root / video_stem / "stage1_metadata.json"
            if not stage1_input.exists():
                logger.error(f"Cannot run Step 3 for {video_path.name}: Step 1 metadata not found at {stage1_input}. Please run Step 1 first.")
                return
        else:
            stage1_input = stage1_result

        if not stage2_result:
            stage2_input = output_root / video_stem / "stage2_metadata.json"
            if not stage2_input.exists():
                logger.error(f"Cannot run Step 3 for {video_path.name}: Step 2 metadata not found at {stage2_input}. Please run Step 2 first.")
                return
        else:
            stage2_input = stage2_result

        providers_to_run = resolve_vlm_providers(args.vlm_provider)
        pipeline3 = Stage3Pipeline(output_root=output_root)

        for p_idx, vlm_p in enumerate(providers_to_run, start=1):
            stage3_result = pipeline3.run(
                stage1_input=stage1_input,
                stage2_input=stage2_input,
                vlm_provider=vlm_p,
                vlm_model=args.vlm_model,
                vlm_api_key=args.vlm_api_key,
                yolo_model=args.yolo_model,
                yolo_conf=args.yolo_conf,
                overwrite=args.overwrite,
            )

            print(f"\n--- STEP 3: LLM AND VLM DESCRIPTION OF THE SOURCE COMPLETE [{vlm_p.upper()}] ---")
            print(f"VLM Provider     : {stage3_result['processing_metrics']['vlm_provider']}")
            print(f"Unique Tracked   : {stage3_result['tracking_summary']['total_unique_entities']} entities "
                  f"({stage3_result['tracking_summary']['unique_persons_tracked']} persons, "
                  f"{stage3_result['tracking_summary']['unique_vehicles_tracked']} vehicles)")
            
            print("\n--- EXECUTIVE VIDEO SUMMARY ---")
            print(f"> {stage3_result['executive_summary']}")

            incidents = stage3_result.get("flagged_incidents", [])
            if incidents:
                print("\n--- FLAGGED INCIDENT EVENTS SEQUENCE ---")
                for idx, inc in enumerate(incidents, start=1):
                    t_sec = inc.get("timestamp_seconds", 0.0)
                    title = inc.get("incident_title", "Event")
                    sev = inc.get("severity", "Medium")
                    img_path = inc.get("screenshot_file", "")
                    print(f"  [{idx}] @ {t_sec:.1f}s ({str(sev).upper()}) : {title}")
                    print(f"      Description : {inc.get('description', '')}")
                    if img_path:
                        print(f"      Screenshot  : {img_path}")

            print("\n--- CONTEXTUAL REASONING & INSIGHTS ---")
            reasoning = stage3_result.get("contextual_reasoning", {})
            print(f"  Scene Dynamics : {reasoning.get('scene_understanding')}")
            print(f"  Behavior/Intent: {reasoning.get('intent_and_behavior_reasoning')}")
            print(f"  Causal Driver  : {reasoning.get('causal_dynamics')}")
            print(f"  Safety & Risk  : {reasoning.get('safety_and_risk_evaluation')}")

            outputs = stage3_result.get("outputs", {})
            prov_md = outputs.get("vision_reasoning_provider_report_md") or outputs.get("vision_reasoning_report_md")
            prov_json = outputs.get("stage3_provider_metadata_json") or outputs.get("stage3_metadata_json")
            print("\n--- STEP 3 OUTPUT ARTIFACTS ---")
            print(f"Provider Report  : {prov_md}")
            print(f"Provider JSON    : {prov_json}")
            print(f"Latest MD Report : {outputs.get('vision_reasoning_report_md')}")
            print(f"Latest JSON Meta : {outputs.get('stage3_metadata_json')}")
            if outputs.get("incidents_dir"):
                print(f"Incidents Dir    : {outputs.get('incidents_dir')}")

    # Step 4: Anomaly Detection
    if args.stage in ["4", "all"]:
        if not stage1_result:
            stage1_input = output_root / video_stem / "stage1_metadata.json"
            if not stage1_input.exists():
                logger.error(f"Cannot run Step 4 for {video_path.name}: Step 1 metadata not found at {stage1_input}. Please run Step 1 first.")
                return
        else:
            stage1_input = stage1_result

        if not stage2_result:
            stage2_input = output_root / video_stem / "stage2_metadata.json"
            if not stage2_input.exists():
                logger.error(f"Cannot run Step 4 for {video_path.name}: Step 2 metadata not found at {stage2_input}. Please run Step 2 first.")
                return
        else:
            stage2_input = stage2_result

        if not stage3_result:
            stage3_input = output_root / video_stem / "stage3_metadata.json"
            if not stage3_input.exists():
                logger.warning(f"Step 3 metadata not found at {stage3_input}. Proceeding with Step 4 using Step 1 and Step 2 intelligence.")
                stage3_input = None
        else:
            stage3_input = stage3_result

        pipeline4 = Stage4Pipeline(output_root=output_root)
        stage4_result = pipeline4.run(
            stage1_input=stage1_input,
            stage2_input=stage2_input,
            stage3_input=stage3_input,
            sensitivity_threshold=args.anomaly_threshold,
            min_consecutive_frames=args.min_consecutive_frames,
            overwrite=args.overwrite,
        )

        print("\n--- STEP 4: ANOMALY DETECTION COMPLETE ---")
        summary4 = stage4_result.get("detection_summary", {})
        print(f"Frames Evaluated : {summary4.get('num_frames_evaluated', 0)}")
        print(f"Total Anomalies  : {summary4.get('total_anomalies_detected', 0)} "
              f"({summary4.get('critical_severity_count', 0)} Critical, "
              f"{summary4.get('warning_severity_count', 0)} Warning, "
              f"{summary4.get('low_severity_count', 0)} Low)")

        anom_events = stage4_result.get("anomaly_events", [])
        if anom_events:
            print("\n--- FLAGGED ANOMALY EVENTS TIMELINE ---")
            for idx, ev in enumerate(anom_events, start=1):
                t_start = ev.get("start_time_seconds", 0.0)
                t_end = ev.get("end_time_seconds", 0.0)
                sev = ev.get("severity", "Medium")
                title = ev.get("title", "Anomaly")
                peak = ev.get("peak_score", 0.0)
                print(f"  [{idx}] @ {t_start:.1f}s - {t_end:.1f}s ({str(sev).upper()}) [Score: {peak:.2f}] : {title}")
                print(f"      Description: {ev.get('description', '')}")

        outputs4 = stage4_result.get("outputs", {})
        print("\n--- STEP 4 OUTPUT ARTIFACTS ---")
        print(f"Anomaly Metadata : {outputs4.get('stage4_metadata_json')}")
        print(f"Anomaly Report   : {outputs4.get('anomaly_detection_report_md')}")
        print("=" * 75)



def main():
    args = parse_args()

    if args.dashboard:
        try:
            from dashboard import start_server
            start_server(host="0.0.0.0", port=args.port)
            return
        except Exception as e:
            logger.error(f"Failed to start dashboard: {e}")
            sys.exit(1)

    resolution = None
    if args.resolution:
        try:
            w, h = map(int, args.resolution.lower().split("x"))
            resolution = (w, h)
        except Exception:
            logger.error(f"Invalid resolution format '{args.resolution}'. Use WIDTHxHEIGHT e.g., 1280x720.")
            sys.exit(1)

    input_path = Path(args.input)

    if args.generate_sample:
        sample_path = Path("sample_data/sample_input.mp4")
        create_sample_video(sample_path)
        input_path = sample_path

    videos_to_process = []

    if input_path.is_dir():
        for file in sorted(input_path.iterdir()):
            if file.suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS:
                videos_to_process.append(file)
        if not videos_to_process:
            logger.error(f"No video files found in directory: {input_path}")
            sys.exit(1)
        logger.info(f"Found {len(videos_to_process)} video file(s) in directory '{input_path}'")
    elif input_path.is_file():
        if input_path.suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS:
            videos_to_process.append(input_path)
        elif input_path.suffix.lower() == ".json":
            if args.stage == "4":
                parent = input_path.parent
                s1_p = parent / "stage1_metadata.json"
                s2_p = parent / "stage2_metadata.json"
                pipeline4 = Stage4Pipeline(output_root=args.output_dir)
                pipeline4.run(
                    stage1_input=s1_p if s1_p.exists() else input_path,
                    stage2_input=s2_p if s2_p.exists() else None,
                    stage3_input=input_path,
                    sensitivity_threshold=args.anomaly_threshold,
                    min_consecutive_frames=args.min_consecutive_frames,
                    overwrite=args.overwrite,
                )
                print("Stage 4 processing from JSON completed.")
                return

            providers_to_run = resolve_vlm_providers(args.vlm_provider)
            pipeline3 = Stage3Pipeline(output_root=args.output_dir)
            for vlm_p in providers_to_run:
                stage3_result = pipeline3.run(
                    stage1_input=input_path,
                    vlm_provider=vlm_p,
                    vlm_model=args.vlm_model,
                    vlm_api_key=args.vlm_api_key,
                    overwrite=args.overwrite,
                )
            print("Stage 3 processing from JSON completed.")
            return
        else:
            logger.error(f"Unsupported file format: {input_path}")
            sys.exit(1)
    else:
        test_data_dir = Path("test_data")
        if test_data_dir.exists() and test_data_dir.is_dir():
            for file in sorted(test_data_dir.iterdir()):
                if file.suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS:
                    videos_to_process.append(file)
        
        if not videos_to_process:
            sample_path = Path("sample_data/sample_input.mp4")
            create_sample_video(sample_path)
            videos_to_process.append(sample_path)

    for video_file in videos_to_process:
        process_single_video(video_file, args, resolution)


if __name__ == "__main__":
    main()
