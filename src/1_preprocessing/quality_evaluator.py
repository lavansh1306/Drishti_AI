import json
import logging
import tempfile
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import cv2
import ffmpeg
import numpy as np
import soundfile as sf

from .utils import get_video_metadata

logger = logging.getLogger(__name__)


class VideoQualityAnalyzer:
    """
    Evaluates raw input video visual quality metrics across 8 comprehensive checks:
    1. Spatial Sharpness & Focus (Laplacian Variance)
    2. Dynamic Contrast & Tonal Spread (Luminance Standard Deviation)
    3. Photometric Exposure Level (Mean Luminance)
    4. Shadow & Highlight Clipping (Dynamic Range Crushing / Blown Highlights)
    5. Sensor Noise & High-Frequency Grain (Median Residual)
    6. Compression Artifacts & Macroblocking (8x8 DCT Boundary Step Discontinuity)
    7. Color Richness & Chromatic Saturation (HSV Saturation Mean)
    8. Temporal Continuity & Frame Jitter (Inter-frame Motion Delta)
    """

    def __init__(self, default_threshold: float = 60.0):
        self.default_threshold = default_threshold

    def analyze(
        self,
        video_path: Union[str, Path],
        max_samples: int = 15,
        quality_threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        if quality_threshold is not None:
            try:
                threshold = float(quality_threshold.default if hasattr(quality_threshold, "default") else quality_threshold)
            except Exception:
                threshold = float(self.default_threshold)
        else:
            threshold = float(self.default_threshold)
        video_path = Path(video_path).resolve()

        if not video_path.exists():
            raise FileNotFoundError(f"Input video file not found for video quality analysis: {video_path}")

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return self._fallback_result(threshold, "Unable to open video stream.")

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)

        if total_frames <= 0:
            cap.release()
            return self._fallback_result(threshold, "Video frame count is zero.")

        sample_count = min(max_samples, total_frames)
        frame_indices = np.linspace(0, total_frames - 1, num=sample_count, dtype=int)

        sharpness_list: List[float] = []
        contrast_list: List[float] = []
        brightness_list: List[float] = []
        noise_list: List[float] = []
        shadow_clip_list: List[float] = []
        highlight_clip_list: List[float] = []
        sat_list: List[float] = []
        blockiness_list: List[float] = []
        frame_delta_list: List[float] = []

        prev_gray = None
        success_count = 0

        for target_idx in frame_indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, target_idx)
            ret, frame = cap.read()
            if not ret or frame is None:
                continue

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            success_count += 1

            # 1. Sharpness (Laplacian Variance)
            laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            sharpness_list.append(laplacian_var)

            # 2. Contrast (Standard Deviation)
            contrast_std = float(np.std(gray))
            contrast_list.append(contrast_std)

            # 3. Brightness (Mean Luminance)
            brightness_mean = float(np.mean(gray))
            brightness_list.append(brightness_mean)

            # 4. Noise estimate (Median blur absolute difference)
            blur_median = cv2.medianBlur(gray, 3)
            noise_est = float(np.mean(cv2.absdiff(gray, blur_median)))
            noise_list.append(noise_est)

            # 5. Dynamic range clipping (% deep shadow < 15, % highlight > 240)
            shadow_pct = float(np.mean(gray < 15) * 100.0)
            highlight_pct = float(np.mean(gray > 240) * 100.0)
            shadow_clip_list.append(shadow_pct)
            highlight_clip_list.append(highlight_pct)

            # 6. Color Saturation (HSV space S channel)
            try:
                hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
                sat_list.append(float(np.mean(hsv[:, :, 1])))
            except Exception:
                sat_list.append(50.0)

            # 7. Compression blockiness (8x8 boundary step ratio)
            if gray.shape[1] >= 16 and gray.shape[0] >= 16:
                try:
                    h_boundary = np.abs(gray[:, 7:-1:8].astype(np.float32) - gray[:, 8::8].astype(np.float32))
                    h_interior = np.abs(gray[:, 3:-1:8].astype(np.float32) - gray[:, 4:-1:8].astype(np.float32))
                    b_ratio = float(np.mean(h_boundary) / max(np.mean(h_interior), 1.0))
                    blockiness_list.append(b_ratio)
                except Exception:
                    blockiness_list.append(1.0)

            # 8. Temporal frame jitter / difference
            if prev_gray is not None and prev_gray.shape == gray.shape:
                delta = float(np.mean(cv2.absdiff(gray, prev_gray)))
                frame_delta_list.append(delta)
            prev_gray = gray

        cap.release()

        if success_count == 0:
            return self._fallback_result(threshold, "Failed to decode sampled video frames.")

        # Compute averages across sampled frames
        avg_sharpness = float(np.mean(sharpness_list))
        avg_contrast = float(np.mean(contrast_list))
        avg_brightness = float(np.mean(brightness_list))
        avg_noise = float(np.mean(noise_list))
        avg_shadow_clip = float(np.mean(shadow_clip_list)) if shadow_clip_list else 0.0
        avg_highlight_clip = float(np.mean(highlight_clip_list)) if highlight_clip_list else 0.0
        avg_sat = float(np.mean(sat_list)) if sat_list else 50.0
        avg_blockiness = float(np.mean(blockiness_list)) if blockiness_list else 1.0
        avg_delta = float(np.mean(frame_delta_list)) if frame_delta_list else 0.0

        # Sub-score calculations (0 - 100)
        sharpness_score = min(100.0, max(0.0, (avg_sharpness / 300.0) * 100.0))
        contrast_score = min(100.0, max(0.0, (avg_contrast / 64.0) * 100.0))

        if 80.0 <= avg_brightness <= 170.0:
            brightness_score = 100.0
        elif avg_brightness < 80.0:
            brightness_score = max(0.0, (avg_brightness / 80.0) * 100.0)
        else:
            brightness_score = max(0.0, ((255.0 - avg_brightness) / 85.0) * 100.0)

        noise_score = max(0.0, min(100.0, 100.0 - (avg_noise * 6.0)))
        clipping_score = max(0.0, min(100.0, 100.0 - (avg_shadow_clip * 2.0 + avg_highlight_clip * 2.0)))
        blockiness_score = max(0.0, min(100.0, 100.0 - max(0.0, (avg_blockiness - 1.2) * 20.0)))
        color_score = min(100.0, max(0.0, (avg_sat / 40.0) * 100.0))
        stability_score = max(0.0, min(100.0, 100.0 - avg_delta * 2.0))

        # Composite Video Quality Score
        composite_score = round(
            0.30 * sharpness_score
            + 0.25 * contrast_score
            + 0.20 * brightness_score
            + 0.15 * noise_score
            + 0.05 * clipping_score
            + 0.05 * blockiness_score,
            2,
        )

        defects = []
        if sharpness_score < 50.0:
            defects.append("Low Sharpness (Blurry / Out of Focus)")
        if contrast_score < 50.0:
            defects.append("Low Contrast (Washed out / Flat)")
        if avg_brightness < 80.0:
            defects.append("Underexposed (Dark Video)")
        elif avg_brightness > 170.0:
            defects.append("Overexposed (Too Bright)")
        if noise_score < 50.0:
            defects.append("High Noise / Sensor Grain")
        if (avg_shadow_clip + avg_highlight_clip) > 15.0:
            defects.append("Dynamic Range Clipping (Deep Shadows / Blown Highlights)")
        if blockiness_score < 50.0:
            defects.append("Compression Blockiness & Ringing Artifacts")

        requires_preprocessing = composite_score < threshold

        # 8 Detailed Individual Quality Checks
        quality_checks = [
            {
                "id": "sharpness",
                "name": "Spatial Sharpness & Focus",
                "category": "Visual Clarity",
                "description": "Laplacian variance measure detecting optical defocus and motion blur.",
                "measured_value": f"{round(avg_sharpness, 1)}",
                "raw_value": round(avg_sharpness, 2),
                "unit": "var",
                "normal_range": "≥ 100.0",
                "score": round(sharpness_score, 1),
                "status": "OPTIMAL" if sharpness_score >= 70 else ("PASS" if sharpness_score >= 50 else "DEGRADED"),
                "method_remedy": "Dynamic Motion Deblurring & Super-Resolution",
            },
            {
                "id": "contrast",
                "name": "Dynamic Contrast & Tonal Spread",
                "category": "Dynamic Range",
                "description": "Luminance standard deviation assessing tonal depth and haze degradation.",
                "measured_value": f"{round(avg_contrast, 1)}",
                "raw_value": round(avg_contrast, 2),
                "unit": "std",
                "normal_range": "≥ 45.0",
                "score": round(contrast_score, 1),
                "status": "OPTIMAL" if contrast_score >= 70 else ("PASS" if contrast_score >= 50 else "DEGRADED"),
                "method_remedy": "CLAHE Local Contrast Enhancement",
            },
            {
                "id": "brightness_exposure",
                "name": "Photometric Exposure Level",
                "category": "Illumination",
                "description": "Mean pixel luminance detecting underexposure or blinding glare.",
                "measured_value": f"{round(avg_brightness, 1)} / 255",
                "raw_value": round(avg_brightness, 2),
                "unit": "lum [0-255]",
                "normal_range": "80.0 - 170.0",
                "score": round(brightness_score, 1),
                "status": "OPTIMAL" if brightness_score >= 75 else ("PASS" if brightness_score >= 50 else "DEGRADED"),
                "method_remedy": "Zero-DCE Retinex Neural Tone Mapping",
            },
            {
                "id": "dynamic_range_clipping",
                "name": "Shadow & Highlight Clipping",
                "category": "Illumination",
                "description": "Percentage of crushed deep shadows (<15) and blown specular highlights (>240).",
                "measured_value": f"{round(avg_shadow_clip, 1)}% dark / {round(avg_highlight_clip, 1)}% bright",
                "raw_value": round(avg_shadow_clip + avg_highlight_clip, 2),
                "unit": "% clip",
                "normal_range": "< 8.0%",
                "score": round(clipping_score, 1),
                "status": "OPTIMAL" if clipping_score >= 70 else ("PASS" if clipping_score >= 50 else "DEGRADED"),
                "method_remedy": "Zero-DCE Dynamic Curve Optimization",
            },
            {
                "id": "noise_estimate",
                "name": "Sensor Noise & High-Frequency Grain",
                "category": "Noise & Cleanliness",
                "description": "Median absolute deviation residual estimating Poisson-Gaussian sensor noise.",
                "measured_value": f"{round(avg_noise, 2)}",
                "raw_value": round(avg_noise, 2),
                "unit": "residual",
                "normal_range": "< 4.0",
                "score": round(noise_score, 1),
                "status": "OPTIMAL" if noise_score >= 70 else ("PASS" if noise_score >= 50 else "DEGRADED"),
                "method_remedy": "FastDVDnet / Motion-Compensated Spatio-Temporal Filter",
            },
            {
                "id": "compression_blockiness",
                "name": "Compression Artifacts & Macroblocking",
                "category": "Artifacts",
                "description": "8x8 DCT grid boundary discontinuity ratio from video compression.",
                "measured_value": f"{round(avg_blockiness, 2)}x",
                "raw_value": round(avg_blockiness, 2),
                "unit": "ratio",
                "normal_range": "< 1.50x",
                "score": round(blockiness_score, 1),
                "status": "OPTIMAL" if blockiness_score >= 70 else ("PASS" if blockiness_score >= 50 else "DEGRADED"),
                "method_remedy": "H.264/H.265 Boundary Deblocking Filter",
            },
            {
                "id": "color_fidelity",
                "name": "Color Richness & Chromatic Saturation",
                "category": "Color",
                "description": "Mean chromatic saturation across HSV color space.",
                "measured_value": f"{round(avg_sat, 1)} / 255",
                "raw_value": round(avg_sat, 1),
                "unit": "sat [0-255]",
                "normal_range": "≥ 30.0",
                "score": round(color_score, 1),
                "status": "OPTIMAL" if color_score >= 70 else ("PASS" if color_score >= 50 else "DEGRADED"),
                "method_remedy": "LAB Space Contrast & Chroma Balancing",
            },
            {
                "id": "temporal_stability",
                "name": "Temporal Continuity & Frame Jitter",
                "category": "Stability",
                "description": "Inter-frame pixel velocity variance detecting camera shake.",
                "measured_value": f"{round(avg_delta, 1)}",
                "raw_value": round(avg_delta, 1),
                "unit": "delta",
                "normal_range": "< 15.0",
                "score": round(stability_score, 1),
                "status": "OPTIMAL" if stability_score >= 70 else ("PASS" if stability_score >= 50 else "DEGRADED"),
                "method_remedy": "Affine Trajectory Moving-Window Stabilization",
            },
        ]

        # Recommended Video Preprocessing Pipeline (5 Methods)
        recommended_remedies = {
            "low_light_tone_mapping": {
                "name": "Zero-DCE Neural Tone Mapping & CLAHE",
                "stage": 1,
                "triggered": bool(avg_brightness < 80.0 or avg_brightness > 170.0 or (avg_shadow_clip + avg_highlight_clip) > 8.0 or contrast_score < 50.0),
                "target_issue": "Non-linear illumination recovery and shadow illumination",
            },
            "denoising_deblocking": {
                "name": "Macroblock Deblocking & Spatio-Temporal Filtering",
                "stage": 2,
                "triggered": bool(noise_score < 65.0 or blockiness_score < 65.0),
                "target_issue": "H.264/H.265 8x8 DCT edge suppression and temporal noise reduction",
            },
            "motion_deblurring": {
                "name": "Dynamic Motion Deblurring (Strip Pooling & Wiener)",
                "stage": 3,
                "triggered": bool(sharpness_score < 60.0 or avg_delta > 12.0),
                "target_issue": "Point-Spread-Function (PSF) synthesis and directional deblurring",
            },
            "super_resolution": {
                "name": "Video Super-Resolution (Sub-Pixel Phase Alignment)",
                "stage": 4,
                "triggered": bool(width < 1280 or sharpness_score < 65.0),
                "target_issue": "Multi-frame sub-pixel alignment and Laplacian high-frequency edge injection",
            },
            "stabilization_vfi": {
                "name": "Affine Trajectory Stabilization & RIFE Flow-Guided VFI",
                "stage": 5,
                "triggered": bool(fps < 24.0 or stability_score < 70.0),
                "target_issue": "Moving-window camera shake suppression and flow frame interpolation",
            },
        }

        aspect_ratio = f"{round(width / max(height, 1), 2)}:1" if height > 0 else "16:9"
        duration_sec = round(total_frames / max(fps, 1.0), 2) if fps > 0 else 0.0

        stream_info = {
            "resolution": f"{width}x{height}",
            "width": width,
            "height": height,
            "aspect_ratio": aspect_ratio,
            "fps": round(fps, 1),
            "total_frames": total_frames,
            "frames_sampled": success_count,
            "duration_seconds": duration_sec,
        }

        return {
            "media_type": "video",
            "quality_score": composite_score,
            "quality_threshold": threshold,
            "requires_preprocessing": requires_preprocessing,
            "decision": "PREPROCESS_RECOMMENDED" if requires_preprocessing else "QUALITY_GOOD",
            "frames_sampled": success_count,
            "stream_info": stream_info,
            "metrics": {
                "sharpness_laplacian_var": round(avg_sharpness, 2),
                "sharpness_score": round(sharpness_score, 2),
                "contrast_std": round(avg_contrast, 2),
                "contrast_score": round(contrast_score, 2),
                "brightness_mean": round(avg_brightness, 2),
                "brightness_score": round(brightness_score, 2),
                "noise_estimate": round(avg_noise, 2),
                "noise_score": round(noise_score, 2),
                "shadow_clipping_pct": round(avg_shadow_clip, 2),
                "highlight_saturation_pct": round(avg_highlight_clip, 2),
                "clipping_score": round(clipping_score, 2),
                "blockiness_ratio": round(avg_blockiness, 2),
                "blockiness_score": round(blockiness_score, 2),
                "color_saturation": round(avg_sat, 1),
                "color_score": round(color_score, 2),
                "temporal_delta": round(avg_delta, 2),
                "stability_score": round(stability_score, 2),
            },
            "quality_checks": quality_checks,
            "recommended_remedies": recommended_remedies,
            "identified_defects": defects,
        }

    def _fallback_result(self, threshold: float, reason: str) -> Dict[str, Any]:
        return {
            "media_type": "video",
            "quality_score": 0.0,
            "quality_threshold": threshold,
            "requires_preprocessing": True,
            "decision": "PREPROCESS_RECOMMENDED",
            "reason": f"Fallback: {reason}",
            "frames_sampled": 0,
            "stream_info": {
                "resolution": "Unknown",
                "width": 0,
                "height": 0,
                "aspect_ratio": "N/A",
                "fps": 0.0,
                "total_frames": 0,
                "frames_sampled": 0,
                "duration_seconds": 0.0,
            },
            "metrics": {
                "sharpness_laplacian_var": 0.0,
                "sharpness_score": 0.0,
                "contrast_std": 0.0,
                "contrast_score": 0.0,
                "brightness_mean": 0.0,
                "brightness_score": 0.0,
                "noise_estimate": 0.0,
                "noise_score": 0.0,
                "clipping_score": 0.0,
                "blockiness_score": 0.0,
                "color_score": 0.0,
                "stability_score": 0.0,
            },
            "quality_checks": [],
            "recommended_remedies": {},
            "identified_defects": ["Unable to verify frame quality"],
        }


class AudioQualityAnalyzer:
    """
    Evaluates raw input audio stream quality metrics across 9 comprehensive acoustic checks:
    1. Audio Stream Ingestion & Integrity (Demux verification)
    2. Signal-to-Noise Ratio (SNR in dB)
    3. RMS Energy & Volume Level (RMS Amplitude)
    4. Digital Clipping & Peak Saturation (Clipping % and Peak Headroom)
    5. Hardware DC Offset Bias (Electrical Grounding Offset)
    6. Mains Hum & Grounding Loop (50/60 Hz Harmonic Energy Spike)
    7. Crest Factor & Dynamic Headroom (Peak-to-Average Ratio)
    8. High-Frequency Spectral Bandwidth (85% Spectral Energy Roll-Off)
    9. Estimated Loudness & EBU Compliance (Approximate LUFS)
    """

    def __init__(self, default_threshold: float = 60.0):
        self.default_threshold = default_threshold

    def _detect_acoustic_content(
        self,
        video_path: Path,
        temp_wav_path: Optional[str] = None,
        data: Optional[np.ndarray] = None,
        sr: int = 22050,
    ) -> Dict[str, Any]:
        """
        Evaluate whether the audio track contains spoken conversation or background music.
        Returns categorization dictionary with category, has_conversation, is_music_only.
        """
        stem = video_path.stem

        # 1. Check existing cached output metadata
        workspace_output = Path("output") / stem
        for candidate_file in [
            workspace_output / "stage2_metadata.json",
            workspace_output / "stage1_metadata.json",
            workspace_output / "audio" / f"{stem}_audio_conversation.json",
        ]:
            if candidate_file.exists():
                try:
                    with open(candidate_file, "r", encoding="utf-8") as f:
                        meta = json.load(f)

                    conv = (
                        meta.get("audio_scene_analysis", {}).get("conversation_analysis")
                        or meta.get("conversation_analysis")
                    )
                    if conv:
                        has_conv = bool(conv.get("has_conversation", False))
                        is_music = bool(conv.get("is_music_only", False) or conv.get("category") == "music_only")
                        cat = "conversation" if has_conv else ("music_only" if is_music else conv.get("category", "ambient_noise_only"))
                        label = "Conversation" if has_conv else ("Background Music" if is_music else "Ambient / Silent")
                        return {
                            "category": cat,
                            "has_conversation": has_conv,
                            "is_music_only": is_music,
                            "content_label": label,
                            "confidence": 0.95,
                        }
                except Exception:
                    pass

        # 2. If not cached, evaluate acoustic speech vs music
        has_speech = False
        try:
            import importlib
            wt_module = importlib.import_module("src.2_scene_description.whisper_transcriber")
            WhisperAudioTranscriber = wt_module.WhisperAudioTranscriber
            transcriber = WhisperAudioTranscriber(model_size="base")
            wav_target = temp_wav_path if temp_wav_path and Path(temp_wav_path).exists() else str(video_path)
            res = transcriber.transcribe(wav_target)
            has_speech = bool(res.get("has_speech", False))
        except Exception as we:
            logger.debug(f"Quick Whisper speech check unavailable: {we}")

        if has_speech:
            return {
                "category": "conversation",
                "has_conversation": True,
                "is_music_only": False,
                "content_label": "Conversation",
                "confidence": 0.92,
            }

        # 3. If no speech, analyze acoustic / spectral features for background music vs ambient/silence
        if data is not None and len(data) > 0:
            rms = float(np.sqrt(np.mean(data ** 2)))
            if rms < 0.005:
                return {
                    "category": "silent",
                    "has_conversation": False,
                    "is_music_only": False,
                    "content_label": "Silent",
                    "confidence": 0.99,
                }

            try:
                freqs = np.fft.rfftfreq(len(data), 1.0 / sr)
                mag = np.abs(np.fft.rfft(data))
                total_mag = np.sum(mag)
                if total_mag > 0:
                    spec_flatness = float(np.exp(np.mean(np.log(mag + 1e-10))) / (np.mean(mag) + 1e-10))
                else:
                    spec_flatness = 0.5
            except Exception:
                spec_flatness = 0.5

            if rms >= 0.015 and spec_flatness < 0.7:
                return {
                    "category": "music_only",
                    "has_conversation": False,
                    "is_music_only": True,
                    "content_label": "Background Music",
                    "confidence": 0.88,
                }

        return {
            "category": "ambient_noise_only",
            "has_conversation": False,
            "is_music_only": False,
            "content_label": "Ambient / No Speech",
            "confidence": 0.75,
        }

    def analyze(
        self,
        video_path: Union[str, Path],
        quality_threshold: Optional[float] = None,
        sample_duration_sec: int = 15,
    ) -> Dict[str, Any]:
        if quality_threshold is not None:
            try:
                threshold = float(quality_threshold.default if hasattr(quality_threshold, "default") else quality_threshold)
            except Exception:
                threshold = float(self.default_threshold)
        else:
            threshold = float(self.default_threshold)
        video_path = Path(video_path).resolve()

        metadata = get_video_metadata(video_path)
        if not metadata.get("has_audio"):
            return {
                "media_type": "audio",
                "has_audio": False,
                "quality_score": 100.0,
                "quality_threshold": threshold,
                "requires_preprocessing": False,
                "decision": "NO_AUDIO_TRACK",
                "reason": "No audio track present in source video.",
                "stream_info": {
                    "has_audio": False,
                    "sample_rate": 0,
                    "channels": 0,
                    "codec": "None",
                    "duration_seconds": 0.0,
                },
                "metrics": {},
                "quality_checks": [
                    {
                        "id": "audio_track_presence",
                        "name": "Audio Stream Ingestion & Demux",
                        "category": "Integrity",
                        "description": "Verification of valid audio stream track in media container.",
                        "measured_value": "No Audio Track Present",
                        "raw_value": 0.0,
                        "unit": "status",
                        "normal_range": "Present",
                        "score": 100.0,
                        "status": "NOT_APPLICABLE",
                        "method_remedy": "Audio Preprocessing Bypassed (Video Only)",
                    }
                ],
                "recommended_remedies": {},
                "identified_defects": [],
            }

        # Extract temporary wav segment to compute SNR, RMS energy, clipping, and spectral properties
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as temp_wav:
            temp_wav_path = temp_wav.name
            try:
                cmd = [
                    "ffmpeg", "-y",
                    "-ss", "0", "-i", str(video_path),
                    "-t", str(sample_duration_sec),
                    "-vn", "-ac", "1", "-ar", "22050",
                    "-f", "wav", temp_wav_path
                ]
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

                data, sr = sf.read(temp_wav_path)
                if len(data) == 0:
                    raise ValueError("Extracted audio sample is empty.")
            except Exception as e:
                logger.warning(f"Audio analysis extraction failed: {e}")
                return {
                    "media_type": "audio",
                    "has_audio": True,
                    "quality_score": 0.0,
                    "quality_threshold": threshold,
                    "requires_preprocessing": True,
                    "decision": "PREPROCESS_RECOMMENDED",
                    "reason": f"Failed to extract audio track for analysis: {e}",
                    "stream_info": {"has_audio": True},
                    "metrics": {},
                    "quality_checks": [],
                    "recommended_remedies": {},
                    "identified_defects": ["Audio track unreadable or corrupted"],
                }

        # 1. RMS Energy Level & Peak
        rms = float(np.sqrt(np.mean(data ** 2)))
        peak = float(np.max(np.abs(data)))

        # 2. DC-Offset (analog-to-digital converter center-line bias)
        dc_offset = float(np.abs(np.mean(data)))

        # 3. Dynamic Headroom / Crest Factor
        crest_factor_db = float(20.0 * np.log10(max(peak / max(rms, 1e-6), 1.0)))

        # 4. Clipping Rate (% of samples saturating at or above 0.98)
        clipping_pct = float(np.mean(np.abs(data) >= 0.98) * 100.0)

        # 5. Frame-wise Energy & SNR Estimation
        frame_len = int(0.02 * sr)  # 20ms frames
        if len(data) >= frame_len:
            num_frames = len(data) // frame_len
            frames = data[:num_frames * frame_len].reshape(num_frames, frame_len)
            frame_energies = np.sqrt(np.mean(frames ** 2, axis=1))

            noise_floor = max(float(np.percentile(frame_energies, 15)), 1e-6)
            signal_energy = max(float(np.percentile(frame_energies, 85)), 1e-5)

            snr_ratio = signal_energy / noise_floor
            snr_db = float(10.0 * np.log10(max(snr_ratio, 1.0)))
        else:
            snr_db = 20.0
            noise_floor = 1e-4

        # 6. Mains Hum & Power-Line Grounding Interference (50 Hz / 60 Hz)
        try:
            freqs = np.fft.rfftfreq(len(data), 1.0 / sr)
            mag = np.abs(np.fft.rfft(data))
            hum_band = (freqs >= 48) & (freqs <= 62)
            ref_band = (freqs >= 70) & (freqs <= 150)
            hum_energy = float(np.mean(mag[hum_band])) if np.any(hum_band) else 0.0
            ref_energy = float(np.mean(mag[ref_band])) if np.any(ref_band) else 1e-6
            mains_hum_ratio = float(hum_energy / max(ref_energy, 1e-6))
        except Exception:
            mains_hum_ratio = 1.0

        # 7. High-Frequency Spectral Bandwidth (85% energy roll-off)
        try:
            cumsum_mag = np.cumsum(mag)
            total_energy = cumsum_mag[-1] if len(cumsum_mag) > 0 else 1.0
            roll_off_idx = np.searchsorted(cumsum_mag, 0.85 * total_energy)
            spectral_bandwidth_hz = float(freqs[min(roll_off_idx, len(freqs) - 1)])
        except Exception:
            spectral_bandwidth_hz = 8000.0

        # 8. Estimated Integrated Loudness (LUFS approximation)
        loudness_lufs = float(-0.691 + 10.0 * np.log10(max(rms ** 2, 1e-10)))

        # Sub-score calculations (0 - 100)
        snr_score = min(100.0, max(0.0, (snr_db / 25.0) * 100.0))

        if 0.03 <= rms <= 0.35:
            volume_score = 100.0
        elif rms < 0.03:
            volume_score = max(0.0, (rms / 0.03) * 100.0)
        else:
            volume_score = max(0.0, ((1.0 - rms) / 0.65) * 100.0)

        clipping_score = max(0.0, 100.0 - (clipping_pct * 25.0))
        dc_score = max(0.0, min(100.0, 100.0 - (dc_offset * 10000.0)))
        hum_score = max(0.0, min(100.0, 100.0 - max(0.0, (mains_hum_ratio - 1.5) * 30.0)))
        crest_score = min(100.0, max(0.0, (crest_factor_db / 15.0) * 100.0)) if crest_factor_db <= 15.0 else max(0.0, 100.0 - (crest_factor_db - 15.0) * 5.0)
        bandwidth_score = min(100.0, max(0.0, (spectral_bandwidth_hz / 10000.0) * 100.0))
        lufs_diff = abs(loudness_lufs - (-23.0))
        lufs_score = max(0.0, min(100.0, 100.0 - (lufs_diff * 4.0)))

        # Composite Audio Quality Score
        audio_score = round(
            0.40 * snr_score
            + 0.25 * volume_score
            + 0.15 * clipping_score
            + 0.10 * dc_score
            + 0.05 * hum_score
            + 0.05 * bandwidth_score,
            2,
        )

        defects = []
        if snr_score < 50.0:
            defects.append("High Background Noise / Hum (Low SNR)")
        if rms < 0.03:
            defects.append("Low Audio Gain (Quiet Audio)")
        elif rms > 0.35:
            defects.append("High Audio Gain (Excessive Loudness)")
        if clipping_pct > 0.5:
            defects.append("Audio Clipping / Distortion Detected")
        if dc_offset > 0.005:
            defects.append("Hardware DC Offset Bias Detected")
        if mains_hum_ratio > 2.5:
            defects.append("50/60 Hz Mains Hum & Electrical Grounding Spike")
        if spectral_bandwidth_hz < 4000.0:
            defects.append("Narrowband Audio (< 4 kHz Speech Bandwidth)")

        # Acoustic Content Classification: Conversation vs Background Music vs Ambient/Silent
        acoustic_info = self._detect_acoustic_content(video_path, temp_wav_path=temp_wav_path, data=data, sr=sr)
        has_conv = acoustic_info.get("has_conversation", False)
        is_music = acoustic_info.get("is_music_only", False)
        content_cat = acoustic_info.get("category", "ambient_noise_only")
        content_label = acoustic_info.get("content_label", "Ambient / No Speech")

        # QA Audio Decision Rule:
        # 1. If background music -> no preprocessing
        # 2. If conversation -> do preprocessing if need else processing
        # 3. Else (ambient / silent) -> standard evaluation
        if is_music:
            requires_preprocessing = False
            decision = "QUALITY_GOOD"
            recommendation_reason = "Background music detected: no audio preprocessing applied to preserve musical fidelity and dynamics."
            action_label = "Background Music Detected -> Skip Audio Preprocessing (Preserve Music Fidelity)"
            content_status = "OPTIMAL"
            content_remedy = "Audio Preprocessing Bypassed (Preserving Music)"
        elif has_conv:
            needs_preprocessing = bool(defects or audio_score < threshold)
            requires_preprocessing = needs_preprocessing
            if needs_preprocessing:
                decision = "PREPROCESS_RECOMMENDED"
                recommendation_reason = "Conversation detected with acoustic noise/defects: preprocessing recommended (Denoising & Speech Enhancement)."
                action_label = "Conversation Detected with Defects -> Apply Audio Preprocessing (Denoising & Speech Enhancement)"
                content_status = "DEGRADED"
                content_remedy = "Complex-Domain Denoising & Adaptive Speech Conditioning"
            else:
                decision = "QUALITY_GOOD"
                recommendation_reason = "Clear conversation detected without acoustic defects: proceeding directly to processing."
                action_label = "Clear Conversation Detected -> Skip Preprocessing (Proceed directly to Speech Processing / Whisper ASR)"
                content_status = "OPTIMAL"
                content_remedy = "Proceed Directly to Speech Processing / ASR"
        else:
            requires_preprocessing = bool(audio_score < threshold and rms >= 0.01)
            decision = "PREPROCESS_RECOMMENDED" if requires_preprocessing else "QUALITY_GOOD"
            recommendation_reason = "Ambient soundscape evaluated." if not requires_preprocessing else "Ambient noise floor exceeds clean threshold."
            action_label = "Quality Poor -> Apply Audio Preprocessing" if requires_preprocessing else "Quality Good -> Skip Preprocessing"
            content_status = "PASS" if audio_score >= 50 else "DEGRADED"
            content_remedy = "Environmental Noise Reduction" if requires_preprocessing else "Proceed Directly to Processing"

        # 10 Detailed Individual Quality Checks
        quality_checks = [
            {
                "id": "acoustic_content_type",
                "name": "Acoustic Content & Conversation Detection",
                "category": "Semantic Content",
                "description": "Evaluation of spoken conversation vs background music vs ambient noise.",
                "measured_value": content_label,
                "raw_value": 1.0 if has_conv else (0.5 if is_music else 0.0),
                "unit": "type",
                "normal_range": "Conversation / Music",
                "score": 100.0 if (is_music or not requires_preprocessing) else 50.0,
                "status": content_status,
                "method_remedy": content_remedy,
            },
            {
                "id": "audio_track_presence",
                "name": "Audio Stream Ingestion & Demux",
                "category": "Integrity",
                "description": "Verification of valid audio stream track in media container.",
                "measured_value": "Track Present",
                "raw_value": 1.0,
                "unit": "status",
                "normal_range": "Present",
                "score": 100.0,
                "status": "OPTIMAL",
                "method_remedy": "Demux & Demultiplexing Pass",
            },
            {
                "id": "snr_cleanliness",
                "name": "Signal-to-Noise Ratio (SNR)",
                "category": "Signal Clarity",
                "description": "Ratio of 85th percentile signal power to 15th percentile noise floor.",
                "measured_value": f"{round(snr_db, 1)} dB",
                "raw_value": round(snr_db, 2),
                "unit": "dB",
                "normal_range": "≥ 18.0 dB",
                "score": round(snr_score, 1),
                "status": "OPTIMAL" if snr_score >= 70 else ("PASS" if snr_score >= 50 else "DEGRADED"),
                "method_remedy": "Complex-Domain STFT Ratio Masking (cRM Denoising)",
            },
            {
                "id": "rms_volume",
                "name": "RMS Energy & Gain Level",
                "category": "Gain Dynamics",
                "description": "Root-Mean-Square signal amplitude indicating loudness sufficiency.",
                "measured_value": f"{round(rms, 4)}",
                "raw_value": round(rms, 4),
                "unit": "RMS",
                "normal_range": "0.030 - 0.350",
                "score": round(volume_score, 1),
                "status": "OPTIMAL" if volume_score >= 70 else ("PASS" if volume_score >= 50 else "DEGRADED"),
                "method_remedy": "Multi-Band Adaptive Gain Control (AGC)",
            },
            {
                "id": "clipping_distortion",
                "name": "Digital Clipping & Peak Saturation",
                "category": "Clipping & Distortion",
                "description": "Percentage of samples saturating at or above 0.98 full scale (0 dBFS).",
                "measured_value": f"{round(clipping_pct, 2)}% ({round(peak, 2)} pk)",
                "raw_value": round(clipping_pct, 2),
                "unit": "% clip",
                "normal_range": "< 0.10%",
                "score": round(clipping_score, 1),
                "status": "OPTIMAL" if clipping_score >= 80 else ("PASS" if clipping_score >= 50 else "DEGRADED"),
                "method_remedy": "True-Peak Limiter (-1.5 dBTP Threshold)",
            },
            {
                "id": "dc_offset",
                "name": "Hardware DC Offset Bias",
                "category": "Physical Hardware",
                "description": "Centerline electrical DC bias from analog-to-digital converter.",
                "measured_value": f"{round(dc_offset, 5)}",
                "raw_value": round(dc_offset, 5),
                "unit": "offset",
                "normal_range": "< 0.005",
                "score": round(dc_score, 1),
                "status": "OPTIMAL" if dc_score >= 75 else ("PASS" if dc_score >= 50 else "DEGRADED"),
                "method_remedy": "DC-Offset Removal & 85 Hz Butterworth High-Pass",
            },
            {
                "id": "mains_hum",
                "name": "Mains Hum & Grounding Loop (50/60 Hz)",
                "category": "Physical Hardware",
                "description": "Spectral energy at 50/60 Hz power-line frequencies and harmonics.",
                "measured_value": f"{round(mains_hum_ratio, 1)}x ref",
                "raw_value": round(mains_hum_ratio, 2),
                "unit": "ratio",
                "normal_range": "< 2.0x ref",
                "score": round(hum_score, 1),
                "status": "OPTIMAL" if hum_score >= 70 else ("PASS" if hum_score >= 50 else "DEGRADED"),
                "method_remedy": "Multi-Harmonic Notch Filter Cascade (50-300 Hz)",
            },
            {
                "id": "dynamic_headroom",
                "name": "Crest Factor & Dynamic Headroom",
                "category": "Gain Dynamics",
                "description": "Peak-to-average amplitude ratio indicating dynamic compression margin.",
                "measured_value": f"{round(crest_factor_db, 1)} dB",
                "raw_value": round(crest_factor_db, 1),
                "unit": "dB",
                "normal_range": "6.0 - 20.0 dB",
                "score": round(crest_score, 1),
                "status": "OPTIMAL" if crest_score >= 70 else ("PASS" if crest_score >= 50 else "DEGRADED"),
                "method_remedy": "Soft-Knee Dynamic Range Compression",
            },
            {
                "id": "spectral_bandwidth",
                "name": "Spectral Bandwidth & HF Roll-Off",
                "category": "Acoustic Clarity",
                "description": "85% spectral energy roll-off frequency determining voice intelligibility.",
                "measured_value": f"{int(round(spectral_bandwidth_hz))} Hz",
                "raw_value": int(round(spectral_bandwidth_hz)),
                "unit": "Hz",
                "normal_range": "≥ 10,000 Hz",
                "score": round(bandwidth_score, 1),
                "status": "OPTIMAL" if bandwidth_score >= 70 else ("PASS" if bandwidth_score >= 50 else "DEGRADED"),
                "method_remedy": "Neural Bandwidth Extension (AudioSR 44.1 kHz BWE)",
            },
            {
                "id": "loudness_compliance",
                "name": "Estimated Loudness & EBU Compliance",
                "category": "Broadcast Standard",
                "description": "Estimated K-weighted integrated loudness relative to ITU-R BS.1770.",
                "measured_value": f"{round(loudness_lufs, 1)} LUFS",
                "raw_value": round(loudness_lufs, 1),
                "unit": "LUFS",
                "normal_range": "-26.0 to -20.0 LUFS",
                "score": round(lufs_score, 1),
                "status": "OPTIMAL" if lufs_score >= 70 else ("PASS" if lufs_score >= 50 else "DEGRADED"),
                "method_remedy": "EBU R128 Loudness Normalization (-23 LUFS Target)",
            },
        ]

        # Recommended Audio Preprocessing Pipeline (5 Methods)
        recommended_remedies = {
            "hardware_cleanup": {
                "name": "DC-Offset Removal & Multi-Harmonic Notch Filter",
                "stage": 1,
                "triggered": bool(dc_offset > 0.003 or mains_hum_ratio > 1.8),
                "target_issue": "85Hz Butterworth steep high-pass and 50/60/100/120Hz hum suppression",
            },
            "complex_stft_denoising": {
                "name": "Complex-Domain STFT Ratio Masking (cRM Denoising)",
                "stage": 2,
                "triggered": bool(snr_score < 65.0),
                "target_issue": "Phase-coherent background noise suppression without musical artifacts",
            },
            "dereverberation_wpe": {
                "name": "Weighted Prediction Error (WPE) Dereverberation",
                "stage": 3,
                "triggered": bool(snr_score < 75.0 and crest_factor_db > 10.0),
                "target_issue": "Autoregressive late acoustic reflection and room echo cancellation",
            },
            "bandwidth_extension": {
                "name": "Neural Bandwidth Extension (AudioSR 44.1 kHz BWE)",
                "stage": 4,
                "triggered": bool(spectral_bandwidth_hz < 10000.0),
                "target_issue": "Non-linear harmonic resynthesis extending narrowband to wideband",
            },
            "loudness_normalization": {
                "name": "Adaptive Gain Control (AGC) & EBU R128 Normalization",
                "stage": 5,
                "triggered": bool(volume_score < 80.0 or abs(loudness_lufs - (-23.0)) > 3.0),
                "target_issue": "ITU-R BS.1770 -23 LUFS integrated loudness targeting with -1.5 dBTP limit",
            },
        }

        # If audio is background music OR clear conversation needing no preprocessing,
        # disable all audio preprocessing remedy triggers
        if is_music or (has_conv and not requires_preprocessing):
            for k in recommended_remedies:
                recommended_remedies[k]["triggered"] = False

        first_audio = metadata.get("audio_streams", [{}])[0] if metadata.get("audio_streams") else {}
        stream_info = {
            "has_audio": True,
            "sample_rate": first_audio.get("sample_rate") or 44100,
            "channels": first_audio.get("channels") or 1,
            "channel_layout": first_audio.get("channel_layout") or "mono",
            "codec": first_audio.get("codec") or "aac",
            "duration_seconds": metadata.get("duration_seconds", 0.0),
        }

        return {
            "media_type": "audio",
            "has_audio": True,
            "quality_score": audio_score,
            "quality_threshold": threshold,
            "requires_preprocessing": requires_preprocessing,
            "decision": decision,
            "action_label": action_label,
            "has_conversation": has_conv,
            "is_music_only": is_music,
            "acoustic_content": content_cat,
            "content_label": content_label,
            "recommendation_reason": recommendation_reason,
            "stream_info": stream_info,
            "metrics": {
                "snr_db": round(snr_db, 2),
                "snr_score": round(snr_score, 2),
                "rms_level": round(rms, 4),
                "peak_level": round(peak, 4),
                "volume_score": round(volume_score, 2),
                "clipping_pct": round(clipping_pct, 2),
                "clipping_score": round(clipping_score, 2),
                "dc_offset": round(dc_offset, 5),
                "dc_score": round(dc_score, 2),
                "mains_hum_ratio": round(mains_hum_ratio, 2),
                "hum_score": round(hum_score, 2),
                "crest_factor_db": round(crest_factor_db, 1),
                "crest_score": round(crest_score, 2),
                "spectral_bandwidth_hz": int(round(spectral_bandwidth_hz)),
                "bandwidth_score": round(bandwidth_score, 2),
                "loudness_lufs": round(loudness_lufs, 1),
                "lufs_score": round(lufs_score, 2),
            },
            "quality_checks": quality_checks,
            "recommended_remedies": recommended_remedies,
            "identified_defects": defects,
        }


class MediaQualityAnalyzer:
    """
    Combined Media Quality Analyzer performing comprehensive separate video and audio quality checks.
    """

    def __init__(self, video_threshold: float = 60.0, audio_threshold: float = 60.0):
        self.video_analyzer = VideoQualityAnalyzer(default_threshold=video_threshold)
        self.audio_analyzer = AudioQualityAnalyzer(default_threshold=audio_threshold)

    def analyze_media(
        self,
        video_path: Union[str, Path],
        video_threshold: Optional[float] = None,
        audio_threshold: Optional[float] = None,
    ) -> Dict[str, Any]:
        v_res = self.video_analyzer.analyze(video_path, quality_threshold=video_threshold)
        a_res = self.audio_analyzer.analyze(video_path, quality_threshold=audio_threshold)

        req_v = v_res["requires_preprocessing"]
        req_a = a_res["requires_preprocessing"]

        # Enforce QA Audio Decision Rule:
        # - if background music -> no preprocessing
        if a_res.get("is_music_only"):
            req_a = False
        # - if conversation -> do preprocessing if need else processing
        elif a_res.get("has_conversation") and not a_res.get("requires_preprocessing"):
            req_a = False

        if req_v and req_a:
            recommended_mode = "both"
            recommended_desc = "Preprocess Both Video & Audio"
        elif req_v:
            recommended_mode = "video"
            if a_res.get("is_music_only"):
                recommended_desc = "Preprocess Video Only (Background music detected: audio preprocessing bypassed to preserve music fidelity)"
            elif a_res.get("has_conversation"):
                recommended_desc = "Preprocess Video Only (Clear conversation detected: audio preprocessing not needed)"
            else:
                recommended_desc = "Preprocess Video Only"
        elif req_a:
            recommended_mode = "audio"
            recommended_desc = "Preprocess Audio Only (Conversation detected with acoustic defects)"
        else:
            recommended_mode = "skip"
            if a_res.get("is_music_only"):
                recommended_desc = "Skip Preprocessing (Background music detected, video quality optimal)"
            elif a_res.get("has_conversation"):
                recommended_desc = "Skip Preprocessing (Clear conversation detected, video quality optimal)"
            else:
                recommended_desc = "Skip Preprocessing (Proceed directly to Video Processing)"

        return {
            "video_assessment": v_res,
            "audio_assessment": a_res,
            "recommended_mode": recommended_mode,
            "recommended_desc": recommended_desc,
        }
