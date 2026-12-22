import logging
from pathlib import Path
from typing import Any, Dict, Union

import ffmpeg

from .utils import ensure_dir, get_video_metadata, to_relative_path

logger = logging.getLogger(__name__)


class AudioExtractor:
    """Handles audio extraction from input video files into separate output directories."""

    SUPPORTED_CODECS = {
        "wav": "pcm_s16le",
        "mp3": "libmp3lame",
        "aac": "aac",
        "flac": "flac",
    }

    def __init__(self, output_dir: Union[str, Path] = "output"):
        self.output_dir = Path(output_dir)

    def extract(
        self,
        input_path: Union[str, Path],
        audio_format: str = "wav",
        sample_rate: int = 44100,
        channels: int = 2,
        overwrite: bool = False,
    ) -> Dict[str, Any]:
        """
        Extract audio track from video file into output audio folder.

        Args:
            input_path: Path to raw input video.
            audio_format: Target format ('wav', 'mp3', 'aac', 'flac').
            sample_rate: Target sample rate in Hz (e.g., 44100, 16000).
            channels: Target channel count (1 for mono, 2 for stereo).
            overwrite: Whether to overwrite existing output audio file.

        Returns:
            Dict containing extraction status and audio file details.
        """
        input_path = Path(input_path).resolve()
        video_metadata = get_video_metadata(input_path)

        video_stem = input_path.stem
        target_dir = ensure_dir(self.output_dir / video_stem / "audio")
        output_file = target_dir / f"{video_stem}_audio.{audio_format}"

        if not video_metadata["has_audio"]:
            logger.warning(f"No audio stream found in {input_path.name}.")
            return {
                "extracted": False,
                "reason": "No audio stream present in source video",
                "audio_path": None,
                "format": audio_format,
            }

        # Non-overwrite check
        if not overwrite and output_file.exists() and output_file.stat().st_size > 0:
            logger.info(f"Audio file already exists at {to_relative_path(output_file)}. Skipping extraction (do not overwrite).")
            return {
                "extracted": True,
                "skipped_overwrite": True,
                "audio_path": to_relative_path(output_file),
                "format": audio_format,
                "sample_rate": sample_rate,
                "channels": channels,
                "file_size_bytes": output_file.stat().st_size,
                "source_audio_info": video_metadata["audio_streams"][0] if video_metadata["audio_streams"] else {},
            }

        audio_codec = self.SUPPORTED_CODECS.get(audio_format.lower())
        if not audio_codec:
            raise ValueError(f"Unsupported audio format: {audio_format}. Supported: {list(self.SUPPORTED_CODECS.keys())}")

        logger.info(f"Extracting audio to {to_relative_path(output_file)} ({audio_format}, {sample_rate}Hz, {channels}ch)...")

        try:
            stream = ffmpeg.input(str(input_path))
            audio_stream = stream.audio

            output_kwargs = {
                "acodec": audio_codec,
                "ar": str(sample_rate),
                "ac": str(channels),
            }

            stream_out = ffmpeg.output(audio_stream, str(output_file), **output_kwargs)
            
            if overwrite:
                stream_out = ffmpeg.overwrite_output(stream_out)

            ffmpeg.run(stream_out, capture_stdout=True, capture_stderr=True)
            
            logger.info(f"Audio extraction completed: {to_relative_path(output_file)}")
            
            return {
                "extracted": True,
                "audio_path": to_relative_path(output_file),
                "format": audio_format,
                "sample_rate": sample_rate,
                "channels": channels,
                "file_size_bytes": output_file.stat().st_size if output_file.exists() else 0,
                "source_audio_info": video_metadata["audio_streams"][0] if video_metadata["audio_streams"] else {},
            }

        except ffmpeg.Error as e:
            err_msg = e.stderr.decode() if e.stderr else str(e)
            logger.error(f"Error during audio extraction: {err_msg}")
            raise RuntimeError(f"Audio extraction failed for {input_path}: {err_msg}") from e
