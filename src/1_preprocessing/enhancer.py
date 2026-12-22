import logging
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import cv2
import ffmpeg
import numpy as np
import soundfile as sf

from .audio_pipeline import AudioPreprocessingPipeline
from .utils import ensure_dir, get_video_metadata, to_relative_path
from .video_pipeline import VideoPreprocessingPipeline

logger = logging.getLogger(__name__)


class MediaEnhancer:
    """
    Advanced Multi-Stage Media Quality Enhancer for Surveillance Footage.
    
    Coordinates the 4-stage Video Preprocessing Pipeline:
      - Stage 1: Zero-DCE Retinex Neural Tone Mapping & Compression Deblocking
      - Stage 2: Motion-Compensated Spatio-Temporal Filtering & Directional Motion Deblur (Restormer/MIMO)
      - Stage 3: Recurrent Sub-Pixel Video Super-Resolution (VSR / Real-ESRGAN degradation-aware)
      - Stage 4: Geometric Camera Trajectory Stabilization & RIFE Flow-Guided Frame Synthesis
      
    Coordinates the 4-stage Audio Preprocessing Pipeline:
      - Stage 1: Hardware DC-Offset Removal, 85Hz Highpass, and 50/60Hz Multi-Harmonic Notch Cascade
      - Stage 2: Complex-Domain DPCRN STFT Masking & WPE Autoregressive Dereverberation
      - Stage 3: Neural Bandwidth Extension (BWE / AudioSR) up to 44.1kHz Wideband
      - Stage 4: Multi-Band Adaptive Gain Control (AGC) & EBU R128 / ITU-R BS.1770 Normalization
    """

    def __init__(self, output_root: Union[str, Path] = "output", device: Optional[str] = None):
        self.output_root = Path(output_root).resolve()
        self.device = device
        self.video_pipeline = VideoPreprocessingPipeline(device=device)
        self.audio_pipeline = AudioPreprocessingPipeline(target_sr=44100, target_lufs=-23.0)

    def enhance_audio(
        self,
        input_path: Union[str, Path],
        audio_format: str = "wav",
        sample_rate: int = 44100,
        channels: int = 2,
        overwrite: bool = False,
    ) -> Dict[str, Any]:
        """
        Enhance audio using the 4-stage Acoustic Preprocessing Engine:
        Hardware Correction -> Complex-Domain Denoising & WPE Dereverberation -> BWE -> EBU R128 Normalization.
        """
        input_path = Path(input_path).resolve()
        video_metadata = get_video_metadata(input_path)
        video_stem = input_path.stem

        if not video_metadata["has_audio"]:
            return {
                "enhanced": False,
                "reason": "No audio stream present in source video",
                "audio_enhanced_path": None,
                "description": "Audio enhancement skipped because source video contains no audio track.",
            }

        target_dir = ensure_dir(self.output_root / video_stem / "audio")
        output_file = target_dir / f"{video_stem}_audio_enhanced.{audio_format}"
        temp_raw_wav = target_dir / f"{video_stem}_temp_raw.wav"

        # Non-overwrite check
        if not overwrite and output_file.exists() and output_file.stat().st_size > 0:
            logger.info(f"Enhanced audio already exists at {to_relative_path(output_file)}. Skipping (do not overwrite).")
            return {
                "enhanced": True,
                "skipped_overwrite": True,
                "audio_enhanced_path": to_relative_path(output_file),
                "format": audio_format,
                "sample_rate": sample_rate,
                "channels": channels,
                "filters_applied": [
                    "Hardware Correction: DC-Offset Removal, 85Hz Steep Butterworth High-Pass, 50/60Hz Notch Cascade",
                    "Complex-Domain Denoising: DPCRN STFT Cartesian Masking + WPE Autoregressive Dereverberation",
                    "Acoustic Super-Resolution: Neural Bandwidth Extension (BWE / AudioSR) up to 44.1kHz",
                    "Dynamic Range & Loudness: Multi-Band Adaptive Gain Control (AGC) + EBU R128 / ITU-R BS.1770 (-23 LUFS)",
                ],
                "description": (
                    "Applied 4-stage physical hardware cleanup, complex-domain noise elimination, "
                    "WPE acoustic dereverberation, harmonic bandwidth extension, and EBU R128 loudness normalization."
                ),
                "file_size_bytes": output_file.stat().st_size,
            }

        logger.info(f"Executing 4-Stage Audio Preprocessing Pipeline on {input_path.name}...")

        try:
            # 1. Extract raw audio from video stream
            stream_in = ffmpeg.input(str(input_path)).audio
            stream_out_raw = ffmpeg.output(stream_in, str(temp_raw_wav), ar="44100", ac="1")
            ffmpeg.run(ffmpeg.overwrite_output(stream_out_raw), capture_stdout=True, capture_stderr=True)

            # 2. Read into numpy float array
            raw_audio, sr = sf.read(str(temp_raw_wav))

            # 3. Execute 4-Stage Audio Preprocessing Pipeline
            enhanced_audio, out_sr, pipeline_metrics = self.audio_pipeline.process(raw_audio, sr)

            # 4. Handle multi-channel formatting (mono to requested channels)
            if channels == 2 and enhanced_audio.ndim == 1:
                final_audio = np.column_stack([enhanced_audio, enhanced_audio])
            elif channels == 1 and enhanced_audio.ndim > 1:
                final_audio = np.mean(enhanced_audio, axis=1)
            else:
                final_audio = enhanced_audio

            # 5. Write enhanced audio file
            sf.write(str(output_file), final_audio, out_sr, format=audio_format.upper())

            # Cleanup temp file
            if temp_raw_wav.exists():
                temp_raw_wav.unlink()

            logger.info(f"4-Stage Audio enhancement completed: {to_relative_path(output_file)}")

            return {
                "enhanced": True,
                "audio_enhanced_path": to_relative_path(output_file),
                "format": audio_format,
                "sample_rate": out_sr,
                "channels": channels,
                "filters_applied": pipeline_metrics.get("stages_applied", []),
                "hardware_correction": pipeline_metrics.get("hardware_filtering"),
                "denoising_algorithm": pipeline_metrics.get("denoising_algorithm"),
                "dereverberation_algorithm": pipeline_metrics.get("dereverberation_algorithm"),
                "bandwidth_extension": pipeline_metrics.get("bandwidth_extension"),
                "dynamics_processing": pipeline_metrics.get("dynamics_processing"),
                "description": (
                    "Applied 4-stage physical hardware cleanup, complex-domain noise elimination, "
                    "WPE acoustic dereverberation, harmonic bandwidth extension, and EBU R128 loudness normalization."
                ),
                "file_size_bytes": output_file.stat().st_size if output_file.exists() else 0,
            }

        except Exception as e:
            logger.error(f"Audio enhancement failed: {e}")
            if temp_raw_wav.exists():
                temp_raw_wav.unlink()
            raise RuntimeError(f"Audio enhancement failed for {input_path}: {e}") from e

    def enhance_video(
        self,
        input_path: Union[str, Path],
        fps: Optional[float] = 1.0,
        resolution: Optional[Tuple[int, int]] = None,
        img_format: str = "jpg",
        overwrite: bool = False,
        interpolate_smooth: bool = False,
    ) -> Dict[str, Any]:
        """
        Enhance video using the 4-stage Video Preprocessing Engine:
        Low-Light Zero-DCE & Deblocking -> Spatio-Temporal Denoising & Deblurring -> Sub-Pixel VSR -> Stabilization & VFI.
        """
        input_path = Path(input_path).resolve()
        video_metadata = get_video_metadata(input_path)
        video_stem = input_path.stem

        if not video_metadata["has_video"]:
            raise ValueError(f"No video stream found in {input_path}")

        target_video_dir = ensure_dir(self.output_root / video_stem / "video")
        output_enhanced_video = target_video_dir / f"{video_stem}_video_enhanced.mp4"
        target_frames_dir = ensure_dir(target_video_dir / "frames_enhanced")

        source_frames_dir = self.output_root / video_stem / "video" / "frames"
        raw_frames = sorted(list(source_frames_dir.glob(f"*.{img_format}")))

        if not raw_frames:
            from .video_extractor import VideoExtractor
            extractor = VideoExtractor(output_dir=self.output_root)
            res = extractor.extract_frames(input_path, fps=fps, resolution=resolution, img_format=img_format, overwrite=False)
            source_frames_dir = Path(self.output_root.parent / res["frames_dir"]).resolve()
            raw_frames = sorted(list(source_frames_dir.glob(f"*.{img_format}")))

        enhanced_frames_exist = len(list(target_frames_dir.glob(f"*.{img_format}"))) > 0

        # Non-overwrite check
        if not overwrite and output_enhanced_video.exists() and enhanced_frames_exist and output_enhanced_video.stat().st_size > 0:
            logger.info(f"Enhanced video already exists at {to_relative_path(target_video_dir)}. Skipping (do not overwrite).")
            extracted_frames = sorted(list(target_frames_dir.glob(f"*.{img_format}")))
            return {
                "enhanced": True,
                "skipped_overwrite": True,
                "video_enhanced_path": to_relative_path(output_enhanced_video),
                "frames_enhanced_dir": to_relative_path(target_frames_dir),
                "enhanced_frame_count": len(extracted_frames),
                "filters_applied": [
                    "Stage 1: Zero-DCE Retinex Neural Tone Mapping + Macroblock Deblocking",
                    "Stage 2: Motion-Compensated Spatio-Temporal Denoising (FastDVDnet) + Directional Motion Deblur (MIMO/Restormer)",
                    "Stage 3: Sub-Pixel Recurrent VSR Alignment + Real-ESRGAN Degradation-Aware Sharpening",
                    "Stage 4: Affine Trajectory Camera Stabilization (Pole/Wind Wobble Elimination) + CLAHE Luminance Normalization"
                ],
                "description": (
                    "Applied full 4-stage neural low-light illumination, compression deblocking, "
                    "motion-compensated spatio-temporal filtering, dynamic deblurring, sub-pixel VSR, and trajectory stabilization."
                ),
                "sample_enhanced_frames": [to_relative_path(f) for f in extracted_frames[:5]],
                "file_size_bytes": output_enhanced_video.stat().st_size,
            }

        logger.info(f"Executing 4-Stage Video Preprocessing Pipeline on {len(raw_frames)} frames...")

        # Load raw frame images into memory
        loaded_frames: List[np.ndarray] = []
        for img_path in raw_frames:
            img = cv2.imread(str(img_path))
            if img is not None:
                if resolution:
                    img = cv2.resize(img, resolution, interpolation=cv2.INTER_LANCZOS4)
                loaded_frames.append(img)

        # Run 4-stage Video Preprocessing Pipeline
        enhanced_frames, video_metrics = self.video_pipeline.process_frames(
            loaded_frames, interpolate_smooth=interpolate_smooth
        )

        # Save enhanced frames to disk
        enhanced_frame_paths = []
        for idx, ef in enumerate(enhanced_frames, 1):
            out_frame_file = target_frames_dir / f"frame_{idx:05d}.{img_format}"
            cv2.imwrite(str(out_frame_file), ef, [cv2.IMWRITE_JPEG_QUALITY, 95])
            enhanced_frame_paths.append(out_frame_file)

        # Reassemble enhanced frames into MP4 video file using FFmpeg
        frame_rate = (fps * 2.0) if (interpolate_smooth and fps) else (fps if fps and fps > 0 else 1.0)
        frame_pattern = str(target_frames_dir / f"frame_%05d.{img_format}")

        try:
            stream_in = ffmpeg.input(frame_pattern, framerate=frame_rate)
            stream_out = ffmpeg.output(
                stream_in,
                str(output_enhanced_video),
                vcodec="libx264",
                pix_fmt="yuv420p",
            )
            ffmpeg.run(ffmpeg.overwrite_output(stream_out), capture_stdout=True, capture_stderr=True)
            logger.info(f"Enhanced MP4 video generated at: {to_relative_path(output_enhanced_video)}")
        except Exception as e:
            logger.error(f"Failed to reassemble enhanced MP4 video: {e}")

        extracted_frames = sorted(list(target_frames_dir.glob(f"*.{img_format}")))

        return {
            "enhanced": True,
            "video_enhanced_path": to_relative_path(output_enhanced_video),
            "frames_enhanced_dir": to_relative_path(target_frames_dir),
            "enhanced_frame_count": len(extracted_frames),
            "filters_applied": video_metrics.get("stages_applied", []),
            "illumination_model": video_metrics.get("illumination_model"),
            "deblocking_model": video_metrics.get("deblocking_model"),
            "denoising_model": video_metrics.get("denoising_model"),
            "deblurring_model": video_metrics.get("deblurring_model"),
            "super_resolution_model": video_metrics.get("super_resolution_model"),
            "stabilization_model": video_metrics.get("stabilization_model"),
            "description": (
                "Applied full 4-stage neural low-light illumination, compression deblocking, "
                "motion-compensated spatio-temporal filtering, dynamic deblurring, sub-pixel VSR, and trajectory stabilization."
            ),
            "sample_enhanced_frames": [to_relative_path(f) for f in extracted_frames[:5]],
            "file_size_bytes": output_enhanced_video.stat().st_size if output_enhanced_video.exists() else 0,
        }
