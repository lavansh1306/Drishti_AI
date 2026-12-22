import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

import ffmpeg

from .utils import ensure_dir, get_video_metadata, to_relative_path

logger = logging.getLogger(__name__)


class VideoExtractor:
    """Handles video frame extraction and video stream normalization into separate output directories."""

    def __init__(self, output_dir: Union[str, Path] = "output"):
        self.output_dir = Path(output_dir)

    def extract_frames(
        self,
        input_path: Union[str, Path],
        fps: Optional[float] = 1.0,
        resolution: Optional[Tuple[int, int]] = None,
        img_format: str = "jpg",
        overwrite: bool = False,
    ) -> Dict[str, Any]:
        """
        Extract sampled or raw video frames to target directory as image files.

        Args:
            input_path: Path to raw input video.
            fps: Frame extraction rate (e.g. 1.0 for 1 frame per second). None extracts all frames.
            resolution: Optional tuple (width, height) to resize frames during extraction.
            img_format: Output image extension ('jpg', 'png').
            overwrite: Whether to overwrite existing frame files.

        Returns:
            Dict containing frame extraction output path, frame count, and pattern details.
        """
        input_path = Path(input_path).resolve()
        video_metadata = get_video_metadata(input_path)

        if not video_metadata["has_video"]:
            raise ValueError(f"No video stream found in {input_path}")

        video_stem = input_path.stem
        target_frames_dir = ensure_dir(self.output_dir / video_stem / "video" / "frames")
        pattern = f"frame_%05d.{img_format}"
        output_pattern = target_frames_dir / pattern

        existing_frames = sorted(list(target_frames_dir.glob(f"*.{img_format}")))
        if not overwrite and len(existing_frames) > 0:
            logger.info(f"Extracted frames already exist in {to_relative_path(target_frames_dir)}. Skipping frame extraction (do not overwrite).")
            return {
                "extracted": True,
                "skipped_overwrite": True,
                "frames_dir": to_relative_path(target_frames_dir),
                "frame_count": len(existing_frames),
                "frame_pattern": pattern,
                "fps_sampled": fps,
                "resolution": resolution or (
                    video_metadata["video_streams"][0].get("width"),
                    video_metadata["video_streams"][0].get("height"),
                ),
                "sample_frames": [to_relative_path(f) for f in existing_frames[:5]],
            }

        logger.info(f"Extracting video frames from {input_path.name} to {to_relative_path(target_frames_dir)}...")

        try:
            stream = ffmpeg.input(str(input_path))
            v_stream = stream.video

            if fps is not None:
                v_stream = v_stream.filter("fps", fps=fps)

            if resolution is not None:
                width, height = resolution
                v_stream = v_stream.filter("scale", width, height)

            output_kwargs = {}
            if img_format.lower() in ["jpg", "jpeg"]:
                output_kwargs["qscale:v"] = "2"  # high quality JPEG

            stream_out = ffmpeg.output(v_stream, str(output_pattern), **output_kwargs)

            if overwrite:
                stream_out = ffmpeg.overwrite_output(stream_out)

            ffmpeg.run(stream_out, capture_stdout=True, capture_stderr=True)

            extracted_frames = sorted(list(target_frames_dir.glob(f"*.{img_format}")))
            logger.info(f"Extracted {len(extracted_frames)} frames to {to_relative_path(target_frames_dir)}")

            return {
                "extracted": True,
                "frames_dir": to_relative_path(target_frames_dir),
                "frame_count": len(extracted_frames),
                "frame_pattern": pattern,
                "fps_sampled": fps,
                "resolution": resolution or (
                    video_metadata["video_streams"][0].get("width"),
                    video_metadata["video_streams"][0].get("height"),
                ),
                "sample_frames": [to_relative_path(f) for f in extracted_frames[:5]],
            }

        except ffmpeg.Error as e:
            err_msg = e.stderr.decode() if e.stderr else str(e)
            logger.error(f"Error during video frame extraction: {err_msg}")
            raise RuntimeError(f"Frame extraction failed for {input_path}: {err_msg}") from e

    def extract_normalized_video(
        self,
        input_path: Union[str, Path],
        fps: Optional[float] = None,
        resolution: Optional[Tuple[int, int]] = None,
        codec: str = "libx264",
        pix_fmt: str = "yuv420p",
        overwrite: bool = False,
    ) -> Dict[str, Any]:
        """
        Produce a normalized video file (standard resolution/fps/codec) without audio for Stage 2 processing.

        Args:
            input_path: Path to raw input video.
            fps: Target normalized frame rate.
            resolution: Optional target tuple (width, height).
            codec: Video codec (default: 'libx264').
            pix_fmt: Pixel format (default: 'yuv420p').
            overwrite: Whether to overwrite existing file.

        Returns:
            Dict with path to normalized video and specs.
        """
        input_path = Path(input_path).resolve()
        video_metadata = get_video_metadata(input_path)

        video_stem = input_path.stem
        target_dir = ensure_dir(self.output_dir / video_stem / "video")
        output_file = target_dir / f"{video_stem}_normalized.mp4"

        if not overwrite and output_file.exists() and output_file.stat().st_size > 0:
            logger.info(f"Normalized video already exists at {to_relative_path(output_file)}. Skipping creation (do not overwrite).")
            return {
                "extracted": True,
                "skipped_overwrite": True,
                "normalized_video_path": to_relative_path(output_file),
                "codec": codec,
                "pix_fmt": pix_fmt,
                "file_size_bytes": output_file.stat().st_size,
            }

        logger.info(f"Generating normalized video stream at {to_relative_path(output_file)}...")

        try:
            stream = ffmpeg.input(str(input_path))
            v_stream = stream.video

            if fps is not None:
                v_stream = v_stream.filter("fps", fps=fps)

            if resolution is not None:
                width, height = resolution
                v_stream = v_stream.filter("scale", width, height)

            stream_out = ffmpeg.output(
                v_stream,
                str(output_file),
                vcodec=codec,
                pix_fmt=pix_fmt,
                an=None,  # No audio in normalized video clip
            )

            if overwrite:
                stream_out = ffmpeg.overwrite_output(stream_out)

            ffmpeg.run(stream_out, capture_stdout=True, capture_stderr=True)

            logger.info(f"Normalized video saved at: {to_relative_path(output_file)}")

            return {
                "extracted": True,
                "normalized_video_path": to_relative_path(output_file),
                "codec": codec,
                "pix_fmt": pix_fmt,
                "file_size_bytes": output_file.stat().st_size if output_file.exists() else 0,
            }

        except ffmpeg.Error as e:
            err_msg = e.stderr.decode() if e.stderr else str(e)
            logger.error(f"Error creating normalized video: {err_msg}")
            raise RuntimeError(f"Normalized video creation failed for {input_path}: {err_msg}") from e
