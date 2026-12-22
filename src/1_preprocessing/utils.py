import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional, Union

import ffmpeg

logger = logging.getLogger(__name__)


def ensure_dir(path: Union[str, Path]) -> Path:
    """Ensure that directory path exists and returns Path object."""
    target_path = Path(path)
    target_path.mkdir(parents=True, exist_ok=True)
    return target_path


def to_relative_path(path: Union[str, Path, None], base_dir: Union[str, Path] = Path.cwd()) -> Optional[str]:
    """Convert absolute path to relative path relative to base_dir (default: current working directory)."""
    if path is None:
        return None
    p = Path(path).resolve()
    base = Path(base_dir).resolve()
    try:
        return str(p.relative_to(base))
    except ValueError:
        return os.path.relpath(str(p), str(base))


def get_video_metadata(video_path: Union[str, Path]) -> Dict[str, Any]:
    """
    Extract metadata from a video file using ffmpeg probe.
    
    Args:
        video_path: Path to the input video file.
        
    Returns:
        Dict containing video streams, audio streams, and format details.
    """
    video_path = Path(video_path)
    if not video_path.exists():
        raise FileNotFoundError(f"Input video file not found: {video_path}")

    try:
        probe = ffmpeg.probe(str(video_path))
    except ffmpeg.Error as e:
        logger.error(f"FFmpeg probe error: {e.stderr.decode() if e.stderr else str(e)}")
        raise RuntimeError(f"Failed to probe video metadata for {video_path}: {e}") from e

    streams = probe.get("streams", [])
    format_info = probe.get("format", {})

    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]

    metadata = {
        "file_name": video_path.name,
        "file_path": to_relative_path(video_path),
        "file_size_bytes": format_info.get("size"),
        "duration_seconds": float(format_info.get("duration", 0.0)),
        "bit_rate": format_info.get("bit_rate"),
        "format_name": format_info.get("format_name"),
        "has_video": len(video_streams) > 0,
        "has_audio": len(audio_streams) > 0,
        "video_streams": [],
        "audio_streams": [],
    }

    for v in video_streams:
        avg_fps_str = v.get("avg_frame_rate", "0/1")
        try:
            num, den = map(float, avg_fps_str.split("/"))
            fps = num / den if den != 0 else 0.0
        except Exception:
            fps = 0.0

        v_info = {
            "codec": v.get("codec_name"),
            "width": v.get("width"),
            "height": v.get("height"),
            "fps": fps,
            "r_frame_rate": v.get("r_frame_rate"),
            "pix_fmt": v.get("pix_fmt"),
            "total_frames": int(v.get("nb_frames")) if v.get("nb_frames") else None,
        }
        metadata["video_streams"].append(v_info)

    for a in audio_streams:
        a_info = {
            "codec": a.get("codec_name"),
            "sample_rate": int(a.get("sample_rate")) if a.get("sample_rate") else None,
            "channels": a.get("channels"),
            "channel_layout": a.get("channel_layout"),
        }
        metadata["audio_streams"].append(a_info)

    return metadata
