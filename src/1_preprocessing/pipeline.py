import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

from .audio_extractor import AudioExtractor
from .enhancer import MediaEnhancer
from .keyframe_extractor import KeyframeExtractor
from .quality_evaluator import MediaQualityAnalyzer
from .utils import ensure_dir, get_video_metadata, to_relative_path
from .video_extractor import VideoExtractor

logger = logging.getLogger(__name__)


class Stage1Pipeline:
    """
    Stage 1 Video Preprocessing Pipeline.
    
    Responsible for:
    - Decoding and parsing raw input video metadata.
    - Automated separate video and audio quality threshold evaluations.
    - User/configurable selection for preprocessing mode (both, video only, audio only, or skip).
    - Separately extracting audio tracks into output/<video_stem>/audio/ directory.
    - Separately extracting normalized video streams and image frames into output/<video_stem>/video/ directory.
    - Selective quality enhancement of audio and/or video based on user choice/thresholds.
    - Producing clean, standardized metadata for Stage 2 processing.
    """

    def __init__(self, output_root: Union[str, Path] = "output"):
        self.output_root = Path(output_root).resolve()

        self.audio_extractor = AudioExtractor(output_dir=self.output_root)
        self.video_extractor = VideoExtractor(output_dir=self.output_root)
        self.media_enhancer = MediaEnhancer(output_root=self.output_root)
        self.media_quality_analyzer = MediaQualityAnalyzer()
        self.keyframe_extractor = KeyframeExtractor(output_root=self.output_root)

    def run(
        self,
        input_video: Union[str, Path],
        extract_audio: bool = True,
        extract_frames: bool = True,
        extract_normalized_video: bool = True,
        video_threshold: float = 60.0,
        audio_threshold: float = 60.0,
        preprocess_mode: str = "auto",
        fps: Optional[float] = 1.0,
        resolution: Optional[Tuple[int, int]] = None,
        audio_format: str = "wav",
        sample_rate: int = 44100,
        audio_channels: int = 2,
        img_format: str = "jpg",
        overwrite: bool = False,
    ) -> Dict[str, Any]:
        """
        Execute Stage 1 Preprocessing pipeline on the given input video file.
        """
        start_time = time.time()
        input_path = Path(input_video).resolve()

        if not input_path.exists():
            raise FileNotFoundError(f"Input video file not found at: {input_path}")

        video_stem = input_path.stem
        target_dir = ensure_dir(self.output_root / video_stem)

        logger.info(f"--- Starting Stage 1 Preprocessing for: {input_path.name} ---")

        # Step 1: Probe Metadata
        raw_metadata = get_video_metadata(input_path)

        # Step 1.5: Separate Video & Audio Quality Threshold Checks
        media_assessment = self.media_quality_analyzer.analyze_media(
            video_path=input_path,
            video_threshold=video_threshold,
            audio_threshold=audio_threshold,
        )

        selected_mode = preprocess_mode.lower()
        if selected_mode == "auto":
            selected_mode = media_assessment["recommended_mode"]

        should_enhance_video = selected_mode in ["both", "video"]
        should_enhance_audio = selected_mode in ["both", "audio"] and raw_metadata.get("has_audio", False)

        logger.info(f"Quality Preprocessing Mode Selected: '{selected_mode.upper()}' "
                    f"(Video Enhance: {should_enhance_video}, Audio Enhance: {should_enhance_audio})")

        # Step 2: Separate Audio Extraction
        audio_result = None
        if extract_audio:
            try:
                audio_result = self.audio_extractor.extract(
                    input_path=input_path,
                    audio_format=audio_format,
                    sample_rate=sample_rate,
                    channels=audio_channels,
                    overwrite=overwrite,
                )
            except Exception as e:
                logger.error(f"Audio extraction failed: {e}")
                audio_result = {"extracted": False, "error": str(e)}

        # Step 3: Separate Video Extraction (Frames & Normalized MP4)
        frames_result = None
        if extract_frames:
            try:
                frames_result = self.video_extractor.extract_frames(
                    input_path=input_path,
                    fps=fps,
                    resolution=resolution,
                    img_format=img_format,
                    overwrite=overwrite,
                )
            except Exception as e:
                logger.error(f"Frame extraction failed: {e}")
                frames_result = {"extracted": False, "error": str(e)}

        normalized_video_result = None
        if extract_normalized_video:
            try:
                normalized_video_result = self.video_extractor.extract_normalized_video(
                    input_path=input_path,
                    fps=fps,
                    resolution=resolution,
                    overwrite=overwrite,
                )
            except Exception as e:
                logger.error(f"Normalized video creation failed: {e}")
                normalized_video_result = {"extracted": False, "error": str(e)}

        # Step 4: Selective Quality Enhancement (Audio & Video)
        enhanced_audio_result = None
        enhanced_video_result = None

        if should_enhance_audio:
            try:
                enhanced_audio_result = self.media_enhancer.enhance_audio(
                    input_path=input_path,
                    audio_format=audio_format,
                    sample_rate=sample_rate,
                    channels=audio_channels,
                    overwrite=overwrite,
                )
            except Exception as e:
                logger.error(f"Audio enhancement failed: {e}")
                enhanced_audio_result = {"enhanced": False, "error": str(e)}
        else:
            logger.info("Audio enhancement skipped based on mode selection.")

        if should_enhance_video:
            try:
                enhanced_video_result = self.media_enhancer.enhance_video(
                    input_path=input_path,
                    fps=fps,
                    resolution=resolution,
                    img_format=img_format,
                    overwrite=overwrite,
                )
            except Exception as e:
                logger.error(f"Video enhancement failed: {e}")
                enhanced_video_result = {"enhanced": False, "error": str(e)}
        else:
            logger.info("Video enhancement skipped based on mode selection.")

        # Step 4.5: Generate Intelligent Salient Keyframe Storyboard
        keyframe_storyboard = None
        if extract_frames and frames_result and frames_result.get("extracted"):
            try:
                keyframe_storyboard = self.keyframe_extractor.generate_storyboard(
                    video_stem=video_stem,
                    target_dir=target_dir,
                    source_video_path=input_path,
                    overwrite=overwrite,
                )
            except Exception as e:
                logger.error(f"Keyframe storyboard generation failed: {e}")

        elapsed_time = round(time.time() - start_time, 3)

        # Step 5: Assemble Stage 1 Output Report
        stage1_report = {
            "stage": 1,
            "step": 1,
            "stage_name": "Video & Audio Preprocessing & Quality Enhancement",
            "source_video": raw_metadata,
            "quality_assessment": media_assessment,
            "processing_metrics": {
                "execution_time_seconds": elapsed_time,
                "fps_sampled": fps,
                "target_resolution": resolution,
                "selected_preprocess_mode": selected_mode,
                "video_enhancement_triggered": should_enhance_video,
                "audio_enhancement_triggered": should_enhance_audio,
            },
            "outputs": {
                "audio": audio_result,
                "video": {
                    "frames": frames_result,
                    "normalized_video": normalized_video_result,
                    "keyframe_storyboard": keyframe_storyboard,
                },
            },
            "enhancements": {
                "audio_enhancement": enhanced_audio_result,
                "video_enhancement": enhanced_video_result,
            },
        }

        metadata_file = target_dir / "stage1_metadata.json"
        with open(metadata_file, "w", encoding="utf-8") as f:
            json.dump(stage1_report, f, indent=2)

        logger.info(f"--- Stage 1 Preprocessing completed in {elapsed_time}s ---")
        logger.info(f"Stage 1 metadata written to: {to_relative_path(metadata_file)}")

        return stage1_report


# Alias for explicit 4-step sequence
Step1Pipeline = Stage1Pipeline

