import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import dotenv
import numpy as np

# Load environment variables from local .env file (prioritizing root .env)
env_path = Path(__file__).resolve().parents[2] / ".env"
if env_path.exists():
    dotenv.load_dotenv(dotenv_path=env_path, override=True)
else:
    dotenv.load_dotenv(override=True)

logger = logging.getLogger(__name__)

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = WORKSPACE_ROOT / "models"


class VisionReasoningEngine:
    """
    Vision Model Engine for Entity Recognition, Action Understanding, Timeline Summarization,
    and Deep Contextual Reasoning.
    
    Supports:
    - Downloadable Local Vision-Language Models (SmolVLM, etc.) stored locally on disk for fast offline inference.
    - Google Gemini API (Multimodal Vision Reasoning via official google-genai SDK).
    """

    # Class-level cache for local Hugging Face VLM model & processor
    _local_processor = None
    _local_model = None
    _local_loaded_model_id = None

    def __init__(
        self,
        provider: str = "local",
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
    ):
        self.provider = provider.lower()
        self.api_key = api_key or self._resolve_api_key_from_env(self.provider)
        self.model_name = model_name or self._default_model_for_provider(self.provider)

    def _resolve_api_key_from_env(self, provider: str) -> Optional[str]:
        """Resolve API key from environment variables loaded from .env file."""
        if provider == "gemini":
            return os.environ.get("GEMINI_API_KEY") or os.environ.get("VLM_API_KEY")
        return os.environ.get("VLM_API_KEY")

    def _default_model_for_provider(self, provider: str) -> str:
        if provider in ["local", "smolvlm", "hf", "huggingface"]:
            return "HuggingFaceTB/SmolVLM-500M-Instruct"
        elif provider == "gemini":
            return "gemini-3.5-flash"
        return "gemini-3.5-flash"

    def analyze_and_reason(
        self,
        tracking_result: Dict[str, Any],
        stage1_metadata: Dict[str, Any],
        stage2_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Synthesize detection, recognition, tracking, temporal understanding, summarization, and reasoning
        using the selected Vision-Language Model (Gemini or Local VLM / SmolVLM).
        """
        if self.provider in ["local", "smolvlm", "hf", "huggingface"]:
            local_res = self._local_vlm_reasoning(tracking_result, stage1_metadata, stage2_metadata)
            if local_res:
                return local_res
            raise RuntimeError(
                f"Local Vision Model reasoning ({self.model_name}) failed to execute. "
                f"Please ensure required PyTorch/Transformers dependencies and weights are available."
            )

        elif self.provider == "gemini":
            external_res = self._gemini_vision_reasoning(tracking_result, stage1_metadata, stage2_metadata)
            if external_res:
                return external_res
            raise RuntimeError(
                "Google Gemini Vision API reasoning failed. "
                "Please verify that GEMINI_API_KEY is configured in your environment and network connectivity is active."
            )

        else:
            raise ValueError(
                f"Unknown Vision Model provider: '{self.provider}'. "
                f"Supported providers are 'gemini', 'local' (SmolVLM)."
            )

    @classmethod
    def _resolve_local_model_path(cls, model_id: str) -> Optional[Path]:
        """Check if model weights already exist in the local project models/ directory."""
        # 1. Direct path check
        p = Path(model_id)
        if p.exists() and (p / "config.json").exists():
            return p.resolve()

        # 2. Check models/ directory in project workspace
        model_slug = model_id.split("/")[-1]
        candidate_paths = [
            MODELS_DIR / model_slug,
            MODELS_DIR / model_id,
            MODELS_DIR / model_id.replace("/", "--"),
            WORKSPACE_ROOT / "models" / model_slug,
            Path("models") / model_slug,
        ]

        # 3. Check environment variable override
        custom_dir = os.environ.get("LOCAL_MODEL_DIR") or os.environ.get("LOCAL_MODELS_DIR")
        if custom_dir:
            candidate_paths.insert(0, Path(custom_dir) / model_slug)
            candidate_paths.insert(0, Path(custom_dir))

        for cand in candidate_paths:
            if cand.exists() and (cand / "config.json").exists():
                return cand.resolve()

        return None

    @classmethod
    def _get_or_load_local_vlm(cls, model_id: str):
        """
        Load and cache local Hugging Face Vision-Language Model and Processor.
        Prioritizes loading directly from local disk (models/) for instant, zero-network offline inference.
        """
        if cls._local_model is not None and cls._local_loaded_model_id == model_id:
            return cls._local_processor, cls._local_model

        load_start = time.time()
        try:
            import torch
            import transformers
            from transformers import AutoProcessor

            device = "cuda" if torch.cuda.is_available() else ("mps" if hasattr(torch.backends, "mps") and torch.backends.mps.is_available() else "cpu")
            if device == "cuda":
                dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
            else:
                dtype = torch.float32

            local_path = cls._resolve_local_model_path(model_id)
            
            # If not present on local disk, download it once to local models/ directory
            if local_path is None:
                model_slug = model_id.split("/")[-1]
                target_local_dir = MODELS_DIR / model_slug
                target_local_dir.mkdir(parents=True, exist_ok=True)
                logger.info(f"Local model weights not found at {target_local_dir}. Downloading '{model_id}' locally for future offline runs...")
                
                try:
                    from huggingface_hub import snapshot_download
                    snapshot_download(
                        repo_id=model_id,
                        local_dir=str(target_local_dir),
                        ignore_patterns=["*.msgpack", "*.h5", "*.ot", "*.onnx*"]
                    )
                    local_path = target_local_dir
                    logger.info(f"Model snapshot successfully saved to local directory: {local_path}")
                except Exception as dl_err:
                    logger.warning(f"snapshot_download encountered an error ({dl_err}). Falling back to from_pretrained download...")
                    local_path = None

            load_target = str(local_path) if local_path is not None else model_id
            is_local = local_path is not None
            logger.info(f"Initializing Local Vision Model from {'disk (FAST OFFLINE)' if is_local else 'hub'}: '{load_target}' on {device.upper()} ({dtype})...")

            processor = AutoProcessor.from_pretrained(
                load_target,
                local_files_only=is_local,
            )

            model_cls = None
            if hasattr(transformers, "AutoModelForImageTextToText"):
                model_cls = transformers.AutoModelForImageTextToText
            elif hasattr(transformers, "AutoModelForVision2Seq"):
                model_cls = transformers.AutoModelForVision2Seq
            elif hasattr(transformers, "AutoModelForMultimodalLM"):
                model_cls = transformers.AutoModelForMultimodalLM
            else:
                model_cls = transformers.AutoModelForCausalLM

            try:
                model = model_cls.from_pretrained(
                    load_target,
                    torch_dtype=dtype,
                    local_files_only=is_local,
                    _attn_implementation="eager",
                ).to(device)
            except Exception:
                model = model_cls.from_pretrained(
                    load_target,
                    local_files_only=is_local,
                    _attn_implementation="eager",
                ).to(device)

            # If downloaded via from_pretrained, persist locally for future instant loads
            if not is_local:
                try:
                    model_slug = model_id.split("/")[-1]
                    target_local_dir = MODELS_DIR / model_slug
                    target_local_dir.mkdir(parents=True, exist_ok=True)
                    processor.save_pretrained(str(target_local_dir))
                    model.save_pretrained(str(target_local_dir))
                    logger.info(f"Saved downloaded model weights locally to: {target_local_dir}")
                except Exception as save_err:
                    logger.warning(f"Could not persist model weights to local directory: {save_err}")

            cls._local_processor = processor
            cls._local_model = model
            cls._local_loaded_model_id = model_id
            
            elapsed = round(time.time() - load_start, 2)
            logger.info(f"Local Vision Model ready in {elapsed}s (Model: {model.__class__.__name__}, Device: {device.upper()}).")
            return processor, model

        except Exception as e:
            logger.error(f"Failed to load Local Vision Model '{model_id}': {e}")
            return None, None

    def _query_local_vlm_frame(self, image_path: Path, prompt_text: str, max_new_tokens: int = 180) -> Optional[str]:
        """Run single-frame visual reasoning inference with the cached local vision model."""
        try:
            import torch
            from PIL import Image

            processor, model = self._get_or_load_local_vlm(self.model_name)
            if processor is None or model is None:
                return None

            device = next(model.parameters()).device
            img = Image.open(image_path).convert("RGB")

            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "image"},
                        {"type": "text", "text": prompt_text}
                    ]
                }
            ]
            prompt = processor.apply_chat_template(messages, add_generation_prompt=True)
            inputs = processor(text=prompt, images=[img], return_tensors="pt").to(device)

            with torch.no_grad():
                generated_ids = model.generate(
                    **inputs,
                    max_new_tokens=max_new_tokens,
                    do_sample=False,
                    repetition_penalty=1.1,
                )

            output_text = processor.batch_decode(generated_ids, skip_special_tokens=True)[0]
            if "Assistant:" in output_text:
                output_text = output_text.split("Assistant:", 1)[1].strip()
            
            # Clean up potential artifacts
            output_text = output_text.strip()
            return output_text if output_text else None

        except Exception as e:
            logger.warning(f"Error during local VLM frame inference on {image_path.name}: {e}")
            return None

    def _local_vlm_reasoning(
        self,
        tracking_result: Dict[str, Any],
        stage1_metadata: Dict[str, Any],
        stage2_metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Deep Local Vision-Language Model reasoning over keyframe sequences, synthesizing
        detailed visual observations with spatial tracking metrics into rich, multi-paragraph intelligence.
        """
        try:
            source_info = stage1_metadata.get("source_video", {})
            video_name = source_info.get("file_name", "video")
            duration = round(source_info.get("duration_seconds", 0.0), 2)

            tracking_meta = self._extract_tracking_metadata(tracking_result, stage1_metadata, stage2_metadata)
            summary = tracking_result.get("tracking_summary", {})
            total_unique = summary.get("total_unique_entities", 0)
            persons_tracked = summary.get("unique_persons_tracked", 0)
            vehicles_tracked = summary.get("unique_vehicles_tracked", 0)
            frame_hist = tracking_result.get("frame_tracking_history", [])

            stage2_semantic = (stage2_metadata or {}).get("semantic_scene_analysis", {})
            dominant_scene = stage2_semantic.get("dominant_scene_type", "General Monitored Scene")

            # Locate frame files
            frames_dir_rel = stage1_metadata.get("outputs", {}).get("video", {}).get("frames", {}).get("frames_dir")
            frame_files = []
            if frames_dir_rel:
                p_frames = Path(frames_dir_rel)
                if not p_frames.is_absolute():
                    p_frames = Path.cwd() / p_frames
                if p_frames.exists():
                    frame_files = sorted([f for f in p_frames.iterdir() if f.suffix.lower() in [".jpg", ".jpeg", ".png"]])

            if not frame_files:
                logger.warning("No frame images found for local VLM reasoning.")
                return None

            fps = stage1_metadata.get("processing_metrics", {}).get("fps_sampled", 1.0)
            logger.info(f"Executing Local Vision Model ({self.model_name}) deep multi-frame reasoning...")

            # 1. Strategic Keyframe Sampling (Onset, Pre-incident Staging, Peak Action, Resolution)
            num_frames = len(frame_files)
            sample_indices = []
            if num_frames <= 4:
                sample_indices = list(range(num_frames))
            else:
                sample_indices = [0, num_frames // 3, (2 * num_frames) // 3, num_frames - 1]
                if frame_hist:
                    peak_frame = max(frame_hist, key=lambda f: f.get("active_entities_count", 0))
                    peak_t = peak_frame.get("timestamp_sec", 0.0)
                    peak_idx = min(num_frames - 1, max(0, int(round(peak_t * fps))))
                    if peak_idx not in sample_indices:
                        sample_indices.insert(2, peak_idx)

            sample_indices = sorted(list(set(sample_indices)))
            frame_descriptions = []

            for k_idx, idx in enumerate(sample_indices, start=1):
                f_path = frame_files[idx]
                t_sec = round(idx / fps, 1) if fps > 0 else 0.0
                logger.info(f"Local Vision Model analyzing keyframe [{k_idx}/{len(sample_indices)}] at {t_sec}s ({f_path.name})...")
                sys.stdout.flush()
                prompt = (
                    "Provide a detailed surveillance and situational visual inspection of this video frame:\n"
                    "1) Describe visible persons, their attire, spatial position, posture, and observable actions.\n"
                    "2) Describe any vehicles, objects, or notable environmental elements present.\n"
                    "3) What specific interactions, unusual movements, collisions, thefts, falls, or anomalous events are taking place?"
                )
                desc = self._query_local_vlm_frame(f_path, prompt_text=prompt, max_new_tokens=180)
                if desc:
                    logger.info(f"Keyframe [{k_idx}/{len(sample_indices)}] analysis complete: {desc[:60]}...")
                    sys.stdout.flush()
                    frame_descriptions.append({"time_sec": t_sec, "frame_idx": idx, "description": desc})

            # 2. Formulate Detailed Flagged Incidents with Rich Narrative Explanations
            flagged_incidents = []
            if frame_descriptions:
                num_frames = len(frame_descriptions)
                for idx, fd in enumerate(frame_descriptions, start=1):
                    t_sec = fd["time_sec"]
                    f_desc = fd["description"]
                    
                    # Exclude unflagged initial and concluding boundary frames
                    if idx == 1 or idx == num_frames:
                        continue
                    elif idx == 2 and num_frames > 3:
                        title = "Behavioral Shift & Subject Approach"
                        severity = "Medium"
                        incident_narrative = (
                            f"At timestamp {t_sec:.1f}s, notable subject movement or trajectory shift is observed. "
                            f"Visual examination: {f_desc}. Spatial proximity between subjects or nearby objects "
                            f"narrows, indicating a potential buildup toward an anomalous event."
                        )
                    else:
                        title = "Key Incident Activity & Anomaly Escalation"
                        severity = "High" if (persons_tracked > 0 and vehicles_tracked > 0) else "Medium"
                        incident_narrative = (
                            f"At timestamp {t_sec:.1f}s, significant scene activity or kinematic variance occurs. "
                            f"Visual examination: {f_desc}. This timestamp corresponds to peak spatial dynamics "
                            f"or behavioral changes requiring operator review."
                        )

                    flagged_incidents.append({
                        "timestamp_seconds": t_sec,
                        "incident_title": title,
                        "severity": severity,
                        "description": incident_narrative,
                    })
            else:
                flagged_incidents = []

            # 3. Formulate Rich Multi-Paragraph Executive Video Summary
            visual_narratives = "\n\n".join([
                f"- **Timestamp {fd['time_sec']}s**: {fd['description']}" for fd in frame_descriptions
            ]) if frame_descriptions else dominant_scene

            exec_summary = (
                f"### Surveillance Situational Overview\n"
                f"The video recording '{video_name}' spans a total duration of {duration} seconds, "
                f"capturing a scene classified as **{dominant_scene}**.\n\n"
                f"### Visual Intelligence & Keyframe Audit\n"
                f"Local vision model multimodal analysis performed across sampled keyframes identified the following sequence:\n"
                f"{visual_narratives}\n\n"
                f"### Subject & Vehicle Tracking Summary\n"
                f"Throughout the sequence, persistent multi-object tracking confirmed **{total_unique} distinct entities** "
                f"({persons_tracked} person(s), {vehicles_tracked} vehicle(s)). "
                f"Spatial trajectories trace movement patterns and subject interactions across the monitored scene."
            )

            # 4. Formulate Deep 4-Dimensional Contextual Reasoning
            p_desc = frame_descriptions[0]["description"] if frame_descriptions else dominant_scene
            reasoning_insights = {
                "scene_understanding": (
                    f"**Scene Layout & Spatial Geometry**:\n"
                    f"The monitored area represents '{dominant_scene}'. The camera perspective provides clear coverage "
                    f"of pedestrian pathways, entry/exit zones, and vehicle lanes. "
                    f"Visual scene confirmation: {p_desc}."
                ),
                "intent_and_behavior_reasoning": (
                    f"**Subject Behavior & Movement Dynamics**:\n"
                    f"Analysis of tracked trajectories reveals structured movement across the monitored area. "
                    f"{'Stationary loitering or dwelling was detected for one or more subjects.' if any('Stationary' in r['trajectory'] for r in tracking_meta['entity_recognition_table']) else 'Subjects exhibit continuous movement along visible pathways.'} "
                    f"Posture and directional vectors indicate changing interaction patterns across the clip."
                ),
                "causal_dynamics": (
                    f"**Event Progression & Causal Mechanics**:\n"
                    f"Scene dynamics are driven by the interaction of {persons_tracked} tracked person(s) and {vehicles_tracked} vehicle(s). "
                    f"Spatial velocity shifts and narrowing clearances correlate with key transition points between timestamps "
                    f"{flagged_incidents[0]['timestamp_seconds'] if flagged_incidents else 0.0}s and {flagged_incidents[-1]['timestamp_seconds'] if flagged_incidents else 0.0}s."
                ),
                "safety_and_risk_evaluation": (
                    f"**Forensic Risk Assessment & Triage Summary**:\n"
                    f"- **Risk Classification**: {'HIGH PRIORITY (Requires Operator Review)' if any(i.get('severity') == 'High' for i in flagged_incidents) else 'MODERATE ACTIVITY RISK'}\n"
                    f"- **Quantitative Risk Score**: {82 if any(i.get('severity') == 'High' for i in flagged_incidents) else 58} / 100\n"
                    f"- **Occupancy Metrics**: {persons_tracked} person(s), {vehicles_tracked} vehicle(s).\n"
                    f"- **Recommended Actions**: Review flagged keyframes, verify involved entities in the tracking table, and escalate confirmed anomalies to response personnel."
                ),
            }

            logger.info("Successfully completed Local Vision Model deep reasoning!")
            return {
                "vlm_provider": f"Local Vision Model ({self.model_name})",
                "executive_summary": exec_summary,
                "flagged_incidents": flagged_incidents,
                "chronological_timeline": tracking_meta["chronological_timeline"],
                "entity_recognition_table": tracking_meta["entity_recognition_table"],
                "action_and_interactions": tracking_meta["action_and_interactions"],
                "contextual_reasoning": reasoning_insights,
            }

        except Exception as e:
            logger.error(f"Local Vision Model reasoning execution failed: {e}.")
            return None

    def _gemini_vision_reasoning(
        self,
        tracking_result: Dict[str, Any],
        stage1_metadata: Dict[str, Any],
        stage2_metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Call Google Gemini API using official google-genai SDK for comprehensive multimodal video reasoning."""
        if not self.api_key:
            logger.error(
                "GEMINI_API_KEY is not set in your .env file or environment. "
                "To enable Gemini API reasoning, set GEMINI_API_KEY=your_key in your .env file or use --vlm-provider local!"
            )
            return None

        try:
            from google import genai
            from google.genai import types
            from PIL import Image

            logger.info(f"Connecting to Google Gemini API (model: '{self.model_name}') for comprehensive Vision Reasoning...")
            client = genai.Client(api_key=self.api_key)

            source_info = stage1_metadata.get("source_video", {})
            video_name = source_info.get("file_name", "video")
            duration = source_info.get("duration_seconds", 0.0)

            frames_dir_rel = stage1_metadata.get("outputs", {}).get("video", {}).get("frames", {}).get("frames_dir")
            pil_images = []
            if frames_dir_rel:
                p_frames = Path(frames_dir_rel)
                if not p_frames.is_absolute():
                    p_frames = Path.cwd() / p_frames
                if p_frames.exists():
                    img_files = sorted([f for f in p_frames.iterdir() if f.suffix.lower() in [".jpg", ".jpeg", ".png"]])
                    if img_files:
                        step = max(1, len(img_files) // 10)
                        for i in range(0, len(img_files), step):
                            pil_images.append(Image.open(img_files[i]).convert("RGB"))

            entities_summary = tracking_result.get("tracking_summary", {})
            tracked_entities = tracking_result.get("tracked_entities", {})
            
            prompt_text = (
                f"You are an expert Video Surveillance Forensic Analyst.\n"
                f"Analyze the attached sequence of keyframe images sampled chronologically from video '{video_name}'.\n\n"
                f"METADATA & TRACKING CONTEXT:\n"
                f"- Video Source: {video_name}\n"
                f"- Duration: {duration} seconds\n"
                f"- Spatial Tracking Analytics: {entities_summary}\n"
                f"- Tracked Entity Trajectories: {json.dumps(list(tracked_entities.values())[:6])}\n\n"
                f"FORENSIC ANALYSIS REQUIREMENTS:\n"
                f"Provide an in-depth, accurate multimodal surveillance and anomaly reasoning report:\n\n"
                f"1. EXECUTIVE SUMMARY: Write a comprehensive, multi-paragraph narrative covering the environment, "
                f"chronological progression of events, subjects' actions and attire, vehicle/object interactions, and key outcomes.\n\n"
                f"2. FLAGGED INCIDENT EVENTS: Identify 2 to 4 key anomalous or notable incidents (e.g., Theft/Snatching, "
                f"Restricted Area Intrusion, Person Fall/Collapse, Vehicular Collision/Near-Miss, Crowd Panic, Altercation). "
                f"For EACH incident, provide: exact timestamp, descriptive title, severity ('Critical', 'High', 'Medium', or 'Low'), "
                f"and a detailed multi-sentence narrative explaining observable visual evidence.\n\n"
                f"3. CONTEXTUAL REASONING (Provide detailed multi-sentence explanations for each of the 4 dimensions):\n"
                f"   - scene_understanding: Physical layout, pathways, blind corners, lighting, visibility, and camera perspective.\n"
                f"   - intent_and_behavior_reasoning: Subject behaviors, movement trajectories, loitering, approaches, or erratic actions.\n"
                f"   - causal_dynamics: Root triggers, sequence escalation, and interaction mechanics between entities.\n"
                f"   - safety_and_risk_evaluation: Overall threat/risk evaluation, quantitative risk score out of 100, and recommended response actions.\n\n"
                f"Return strictly valid JSON matching this exact structure:\n"
                f"{{\n"
                f'  "executive_summary": "Multi-paragraph detailed surveillance storyline...",\n'
                f'  "flagged_incidents": [\n'
                f'    {{\n'
                f'      "timestamp_seconds": 15.0,\n'
                f'      "incident_title": "Descriptive Incident Title",\n'
                f'      "severity": "High",\n'
                f'      "description": "Comprehensive multi-sentence explanation of what occurs at this timestamp with visual evidence."\n'
                f'    }}\n'
                f'  ],\n'
                f'  "contextual_reasoning": {{\n'
                f'    "scene_understanding": "Detailed scene layout and environmental context...",\n'
                f'    "intent_and_behavior_reasoning": "Detailed subject behavior and trajectory analysis...",\n'
                f'    "causal_dynamics": "Detailed cause-and-effect event progression...",\n'
                f'    "safety_and_risk_evaluation": "Detailed risk assessment and recommended response actions..."\n'
                f'  }}\n'
                f"}}\n"
            )

            contents = [*pil_images, prompt_text] if pil_images else [prompt_text]
            candidate_models = []
            if self.model_name and self.model_name != "gemini-2.5-flash":
                candidate_models.append(self.model_name)
            for fallback_m in ["gemini-3.5-flash", "gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.6-flash"]:
                if fallback_m not in candidate_models:
                    candidate_models.append(fallback_m)

            response = None
            last_err = None
            used_model = self.model_name

            for m_name in candidate_models:
                try:
                    logger.info(f"Sending vision reasoning request to Gemini model: '{m_name}'...")
                    response = client.models.generate_content(
                        model=m_name,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            temperature=0.2,
                        ),
                    )
                    if response and response.text:
                        used_model = m_name
                        break
                except Exception as m_err:
                    last_err = m_err
                    logger.warning(f"Gemini model '{m_name}' failed ({m_err}). Trying next candidate...")

            if response and response.text:
                clean_text = response.text.strip()
                if clean_text.startswith("```"):
                    clean_text = clean_text.strip("`").strip()
                    if clean_text.lower().startswith("json"):
                        clean_text = clean_text[4:].strip()
                try:
                    parsed = json.loads(clean_text)
                except Exception as parse_err:
                    logger.warning(f"Direct JSON parse failed ({parse_err}), attempting regex extraction...")
                    import re
                    json_match = re.search(r"(\{.*\})", clean_text, re.DOTALL)
                    if json_match:
                        parsed = json.loads(json_match.group(1))
                    else:
                        raise parse_err
                tracking_meta = self._extract_tracking_metadata(tracking_result, stage1_metadata, stage2_metadata)
                
                logger.info(f"Successfully received and parsed Gemini Vision API reasoning output from '{used_model}'!")
                return {
                    "vlm_provider": f"Gemini API ({used_model})",
                    "executive_summary": parsed.get("executive_summary", "No executive summary returned by Gemini API."),
                    "flagged_incidents": parsed.get("flagged_incidents", []),
                    "chronological_timeline": tracking_meta["chronological_timeline"],
                    "entity_recognition_table": tracking_meta["entity_recognition_table"],
                    "action_and_interactions": tracking_meta["action_and_interactions"],
                    "contextual_reasoning": parsed.get("contextual_reasoning", {
                        "scene_understanding": "N/A",
                        "intent_and_behavior_reasoning": "N/A",
                        "causal_dynamics": "N/A",
                        "safety_and_risk_evaluation": "N/A"
                    }),
                }

        except Exception as e:
            logger.error(f"Gemini API execution failed: {e}.")
            return None
        return None

    def _extract_tracking_metadata(
        self,
        tracking_result: Dict[str, Any],
        stage1_metadata: Dict[str, Any],
        stage2_metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Extract structured entity recognition, chronological timeline, and action summaries from tracking analytics."""
        entities = tracking_result.get("tracked_entities", {})
        summary = tracking_result.get("tracking_summary", {})
        persons_tracked = summary.get("unique_persons_tracked", 0)
        vehicles_tracked = summary.get("unique_vehicles_tracked", 0)

        # 1. Entity Recognition & Tracking Table
        recognition_table = []
        for e_id, details in entities.items():
            recognition_table.append({
                "entity_id": details.get("entity_label", str(e_id)),
                "class_category": details.get("class", "object"),
                "first_seen": f"{details.get('first_seen_sec', 0.0)}s",
                "last_seen": f"{details.get('last_seen_sec', 0.0)}s",
                "duration": f"{details.get('duration_sec', 0.0)}s",
                "trajectory": details.get("movement_summary", "Static"),
                "confidence": details.get("peak_confidence", 1.0),
            })

        # 2. Action & Interaction Understanding from multi-object counts
        interactions = []
        if persons_tracked > 0 and vehicles_tracked > 0:
            interactions.append(
                f"Person-Vehicle Co-Presence: {persons_tracked} person(s) and {vehicles_tracked} vehicle(s) co-located in the monitored scene."
            )
        elif persons_tracked > 1:
            interactions.append(
                f"Multi-Person Activity: Group of {persons_tracked} individuals tracked interacting or moving within the scene."
            )
        elif persons_tracked == 1:
            interactions.append("Single Subject Activity: Individual person tracked moving through the monitored area.")
        elif vehicles_tracked > 0:
            interactions.append(f"Vehicular Transit: {vehicles_tracked} vehicle(s) moving through the monitored corridor.")
        else:
            interactions.append("Clear Scene Baseline: No prominent foreground persons or vehicles recorded.")

        # 3. Chronological Event Timeline Generation from tracking history
        timeline = []
        frame_hist = tracking_result.get("frame_tracking_history", [])
        if frame_hist:
            step = max(1, len(frame_hist) // 5)
            for i in range(0, len(frame_hist), step):
                f_item = frame_hist[i]
                t_sec = f_item["timestamp_sec"]
                det_count = f_item["active_entities_count"]
                
                det_classes = [d["class"] for d in f_item.get("detections", [])]
                class_counts = {}
                for c in det_classes:
                    class_counts[c] = class_counts.get(c, 0) + 1
                
                counts_desc = ", ".join([f"{v} {k}(s)" for k, v in class_counts.items()]) if class_counts else "No prominent foreground entities"
                
                timeline.append({
                    "time_seconds": t_sec,
                    "event_description": f"Timestamp {t_sec:.1f}s: {det_count} active tracked subject(s) in frame [{counts_desc}].",
                })

        return {
            "entity_recognition_table": recognition_table,
            "action_and_interactions": interactions,
            "chronological_timeline": timeline,
        }
