# DRISHTI AI: Multimodal Video Surveillance, Scene Understanding & Anomaly Intelligence Platform

**DRISHTI AI** (*Digital Repository Intelligence for Scene understanding, Holistic Threat detection and Identification using AI*) is a modular, 4-stage sequential video processing and multimodal intelligence pipeline. It transforms raw, unconstrained surveillance streams into quality-conditioned media, spatial object/kinematic analytics, Vision-Language Model (VLM) forensic narratives, and calibrated multimodal anomaly alerts.

> **Full Step-by-Step Walkthrough:** See **[USER_GUIDE.md](USER_GUIDE.md)** for complete installation instructions (Docker & Local), UI walkthroughs with screenshot placeholders, CLI examples, output schemas, and troubleshooting.

---

## Pipeline Overview

```text
                 Raw Video Stream (mp4, avi, mov, mkv, webm)
                                    │
                                    ▼
         Step 1: Adaptive Preprocessing & Quality Gate (Audio & Video)
         ├── QA Gate: 8 Visual Quality Checks & 9 Acoustic Quality Checks
         ├── Video: Zero-DCE Tone Mapping, CLAHE Contrast, Macroblock Deblocking,
         │          Spatio-Temporal Denoising, Wiener Deblur, VSR & Stabilization
         └── Audio: DC/High-Pass/Notch Filtering, Complex STFT Speech Denoising,
                    WPE Dereverberation, Harmonic BWE & EBU R128 Normalization
                                    │
                                    ▼
         Step 2: Multimodal Perception & Scene Description (Visual & Audio)
         ├── Visual: YOLOv8 Person & Vehicle Detection, Posture Aspect-Ratio Checks,
         │           Person-Vehicle Proximity Alerts & Annotated Detection Video
         └── Audio: STFT Spectrogram Synthesis, Acoustic Scene Classification,
                    Energy Surge Detection & faster-whisper ASR Transcription
                                    │
                                    ▼
         Step 3: VLM Contextual Reasoning & Spatial Forensics
         ├── Multimodal VLM: Air-Gapped Local SmolVLM-500M-Instruct (Primary) &
         │                   Google Gemini Vision API (Early-Stage Comparison Only)
         ├── Spatial Tracking: Persistent Entity Trajectories & Displacement Vectors
         ├── Incident Sequence: Chronological Milestones & Annotated Keyframes
         └── 4D Reasoning: Scene Layout, Subject Behavior, Causal Dynamics & Risk Score
                                    │
                                    ▼
         Step 4: Multimodal Anomaly Detection & Operational Triage
         ├── Anomaly Fusion: Sliding-Window Fusion of Motion, Brightness, Audio & VLM
         ├── Explainability: 3-Tier XAI Trace (Sensor -> Scene -> VLM Reasoning)
         └── Triage Console: Critical/Warning/Low Filtering, Dispatch & Audit Reports
```

---

## Key Capabilities

* **Stage 1 — Adaptive Preprocessing & Quality Gate (`src/1_preprocessing/`)**:
  * Evaluates 8 visual metrics (sharpness, contrast, brightness, noise, shadow/highlight clipping, blockiness, stability) and 9 acoustic metrics (demux, SNR, RMS, clipping, DC offset, 50/60 Hz hum, headroom, bandwidth, loudness).
  * Automatically routes speech vs. background music (`Music Only` skips distortion-inducing filters) and repairs degraded video/audio using Zero-DCE, CLAHE, Wiener deconvolution, Farneback optical flow stabilization, complex-domain STFT masking, WPE dereverberation, and EBU R128 normalization.
* **Stage 2 — Visual & Acoustic Scene Description (`src/2_scene_description/`)**:
  * Runs Ultralytics YOLOv8 (`yolov8n.pt`) for person/vehicle detection, posture checks, proximity alerts, and H.264 annotated video rendering (`*_yolo_detections.mp4`).
  * Generates calibrated STFT spectrograms (`scipy.signal.spectrogram`), detects acoustic energy transients, and transcribes spoken dialogue with `faster-whisper`.
* **Stage 3 — VLM Forensic Reasoning & Tracking (`src/3_vision_reasoning/`)**:
  * **Primary Local VLM:** Air-gapped offline inference using `HuggingFaceTB/SmolVLM-500M-Instruct` cached in `models/`.
  * **Early-Stage Comparison Engine:** Optional Google Gemini Vision API (`--vlm-provider gemini` / `both`) retained strictly for early-stage baseline comparison and benchmarking.
  * Produces multi-paragraph executive summaries, 4D contextual reasoning, entity trajectory tables, and severity-annotated keyframe screenshots.
* **Stage 4 — Multimodal Anomaly Fusion & Operational Triage (`src/4_anomaly_detection/`)**:
  * Combines normalized visual motion, luminance surges, acoustic RMS spikes, and VLM incidents via sliding-window smoothing and consecutive-frame filtering, attaching 3-tier XAI explainability traces and generating forensic audit reports.

---

## Directory Structure

```text
video-analysis/
├── src/
│   ├── 1_preprocessing/           # Step 1: QA gate, video/audio extractors & enhancers
│   ├── 2_scene_description/       # Step 2: YOLOv8 analyzer, audio DSP & Whisper ASR
│   ├── 3_vision_reasoning/        # Step 3: Local SmolVLM / Gemini comparison & tracking
│   ├── 4_anomaly_detection/       # Step 4: Multimodal fusion detector & triage reports
│   └── 2_anomaly_detection/       # Backward-compatibility package
├── frontend/                      # Next.js 16 + React 19 Dashboard (port 3000)
│   ├── Dockerfile                 # Multi-stage Node 22 Alpine frontend image
│   └── src/app/                   # Routes: /quality, /enhancement, /storyboard, /scene, /anomaly
├── models/                        # Local VLM weights (e.g., SmolVLM-500M-Instruct)
├── test_data/                     # Sample/test videos
├── uploads/                       # Videos uploaded via the Web UI
├── output/                        # Generated artifacts, metadata JSONs & Markdown reports
├── main.py                        # Unified CLI entry point
├── dashboard.py                   # FastAPI REST & SSE streaming backend (port 8000)
├── evaluation.py                  # Empirical benchmark & ground-truth evaluation runner
├── start.sh                       # Local full-stack launcher (Linux/macOS)
├── Dockerfile.backend             # Python 3.12 + FFmpeg + uv backend image (CPU/GPU)
├── docker-compose.yml             # Cross-platform CPU Docker Compose stack
├── docker-compose.gpu.yml         # NVIDIA GPU Docker Compose override
├── pyproject.toml                 # Python dependencies (>=3.12)
└── USER_GUIDE.md                  # Full installation, walkthrough & screenshot guide
```

---

## Quick Start

### Option 1: Docker Compose

```bash
# 1. (Optional) Configure API key for early-stage Gemini comparison
cp .env.example .env

# 2. Build and start Frontend (:3000) and Backend (:8000) in CPU mode
docker compose -f docker-compose.yml up --build -d

# Or with NVIDIA GPU acceleration (Linux / WSL2 with NVIDIA Container Toolkit):
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build -d
```

Open **`http://localhost:3000`** for the Web UI and **`http://localhost:8000/docs`** for the FastAPI Swagger documentation.

### Option 2: Local Native Execution (Python 3.12 + FFmpeg + Node.js)

```bash
# 1. Install backend & frontend dependencies
uv sync
cd frontend && npm install && cd ..

# 2. Launch both Backend (:8000) and Frontend (:3000) on Linux/macOS
./start.sh
```
*(On Windows without bash, run `uv run python dashboard.py` and `cd frontend && npm run dev` in two terminals.)*

---

## Web Dashboard Workflow

1. **File Upload & Quality Gate (`/quality`)**: Upload or select a video, inspect Visual (8 checks) & Audio (9 checks) QA metrics, configure stages/VLM engine in the Run Pipeline modal, and watch live SSE logs.
2. **Enhancement (`/enhancement`)**: *(Shown when preprocessing enhancement is applied)* Compare raw vs. enhanced video and audio with interactive curtain/side-by-side playback.
3. **Summarization (`/storyboard`)**: Review salient motion/scene-cut keyframes curated before scene analysis.
4. **Scene Description (`/scene`)**: Explore YOLOv8 detection playback, acoustic scene classification, STFT spectrogram, Whisper speech transcript, and VLM chronological timeline (with click-to-seek).
5. **Anomaly Detection (`/anomaly`)**: Triage flagged incidents by severity, inspect 3-tier XAI evidence, dispatch response units, and export Markdown/JSON forensic audit reports.

---

## How to Run (CLI)

```bash
# Complete 4-stage pipeline with Local SmolVLM (default/primary)
uv run python main.py --stage all --input test_data/Theft1.mp4 --vlm-provider local

# Run individual stages
uv run python main.py --stage 1 --input test_data/Theft1.mp4 --preprocess-mode both
uv run python main.py --stage 2 --input output/Theft1/stage1_metadata.json
uv run python main.py --stage 3 --input output/Theft1/stage1_metadata.json --vlm-provider local
uv run python main.py --stage 4 --input output/Theft1/stage3_metadata.json

# Early-stage comparison: run Gemini or Both (Local vs. Gemini)
uv run python main.py --stage 3 --input output/Theft1/stage1_metadata.json --vlm-provider gemini
uv run python main.py --stage 3 --input output/Theft1/stage1_metadata.json --vlm-provider both
```

*(Inside Docker, prefix commands with `docker compose -f docker-compose.yml exec backend python main.py ...`.)*

### Command-Line Options Reference

| Flag | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `--stage` | Choice | `all` | Stage to run: `1`, `2`, `3`, `4`, or `all`. |
| `--input`, `-i` | Path | `test_data` | Video file, video directory, or Stage metadata JSON. |
| `--output-dir`, `-o` | Path | `output` | Root directory for output artifacts. |
| `--video-threshold` | Float | `60.0` | Video quality score threshold `[0.0 - 100.0]`. |
| `--audio-threshold` | Float | `60.0` | Audio quality score threshold `[0.0 - 100.0]`. |
| `--preprocess-mode` | Choice | `interactive` / `auto` | Mode: `auto`, `both`, `video`, `audio`, `skip`, `interactive`. |
| `--vlm-provider` | Choice | `local` | Stage 3 VLM: `local`, `smolvlm`, `gemini` (early-stage comparison only), `both`, `interactive`. |
| `--vlm-model` | String | `None` (auto) | Model repo/ID (e.g., `HuggingFaceTB/SmolVLM-500M-Instruct`). |
| `--vlm-api-key` | String | `None` | Optional API key for Gemini (early-stage comparison only). |
| `--fps` | Float | `1.0` | Frame sampling rate for Stage 1. |
| `--resolution` | String | `None` | Target resolution `WIDTHxHEIGHT` (e.g., `1280x720`). |
| `--audio-format` | Choice | `wav` | Extracted audio format: `wav`, `mp3`, `aac`, `flac`. |
| `--no-yolo` | Flag | `False` | Disable YOLOv8 detection and scene analysis. |
| `--yolo-model` | String | `yolov8n.pt` | YOLO model weight file or identifier. |
| `--yolo-conf` | Float | `0.25` | YOLO detection confidence threshold `[0.0 - 1.0]`. |
| `--anomaly-threshold` | Float | `0.55` | Stage 4 anomaly sensitivity threshold `[0.0 - 1.0]`. |
| `--min-consecutive-frames` | Int | `2` | Minimum consecutive frames to confirm an anomaly event. |
| `--overwrite` | Flag | `False` | Overwrite existing outputs instead of reusing cached metadata. |
| `--generate-sample` | Flag | `False` | Generate a synthetic test video with audio tone. |
| `--dashboard` | Flag | `False` | Launch the FastAPI backend server. |
| `--port` | Int | `8000` | Port for `--dashboard` (`default: 8000`). |
# Drishti_AI
