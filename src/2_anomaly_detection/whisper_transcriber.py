import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import numpy as np
import soundfile as sf

logger = logging.getLogger(__name__)


class WhisperAudioTranscriber:
    """
    Local Automatic Speech Recognition (ASR) engine powered by faster-whisper.
    Provides fast, quantized CPU/CUDA speech recognition, voice activity detection (VAD),
    timestamped dialogue segmentation, and language identification.
    """

    _cached_model = None
    _cached_model_size = None

    def __init__(
        self,
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
    ):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type

    def _get_model(self):
        """Lazy load and cache WhisperModel instance."""
        if (
            WhisperAudioTranscriber._cached_model is not None
            and WhisperAudioTranscriber._cached_model_size == self.model_size
        ):
            return WhisperAudioTranscriber._cached_model

        try:
            from faster_whisper import WhisperModel

            logger.info(
                f"Loading faster-whisper model '{self.model_size}' (device={self.device}, compute={self.compute_type})..."
            )
            model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
            WhisperAudioTranscriber._cached_model = model
            WhisperAudioTranscriber._cached_model_size = self.model_size
            return model
        except Exception as e:
            logger.error(f"Failed to load faster-whisper model: {e}")
            return None

    def transcribe(
        self,
        audio_path: Union[str, Path],
        vad_filter: bool = True,
    ) -> Dict[str, Any]:
        """
        Transcribe an audio file and extract spoken speech segments.
        Returns detailed transcription payload including has_speech, language,
        transcript, and timestamped segments.
        """
        audio_path = Path(audio_path).resolve()
        if not audio_path.exists() or audio_path.stat().st_size == 0:
            return {
                "engine": "faster-whisper",
                "model_size": self.model_size,
                "has_speech": False,
                "language": None,
                "language_probability": 0.0,
                "duration": 0.0,
                "segments": [],
                "full_transcript": "",
            }

        model = self._get_model()
        if model is None:
            logger.warning("Whisper model unavailable, returning empty transcription.")
            return {
                "engine": "faster-whisper",
                "model_size": self.model_size,
                "has_speech": False,
                "language": None,
                "language_probability": 0.0,
                "duration": 0.0,
                "segments": [],
                "full_transcript": "",
                "error": "Whisper model failed to load",
            }

        try:
            # Read audio using soundfile to ensure float32 single-channel array for Silero VAD
            data, sr = sf.read(str(audio_path))
            if len(data) == 0:
                return {
                    "engine": "faster-whisper",
                    "model_size": self.model_size,
                    "has_speech": False,
                    "language": None,
                    "language_probability": 0.0,
                    "duration": 0.0,
                    "segments": [],
                    "full_transcript": "",
                }

            if data.ndim > 1:
                data = np.mean(data, axis=1)
            data = data.astype(np.float32)

            # Resample to 16,000 Hz if necessary
            if sr != 16000:
                from scipy import signal
                target_len = int(len(data) * 16000 / sr)
                data = signal.resample(data, target_len).astype(np.float32)

            segments_generator, info = model.transcribe(
                data,
                beam_size=1,
                temperature=0.0,
                condition_on_previous_text=False,
                vad_filter=vad_filter,
            )

            raw_segments = list(segments_generator)
            processed_segments: List[Dict[str, Any]] = []

            for s in raw_segments:
                txt = s.text.strip()
                # Filter out pure noise / subtitle artifacts
                if not txt or txt in ["[music]", "[applause]", "(music)", "♪", "♫", "."]:
                    continue
                # Filter out repetitive character / token spam
                if len(set(txt)) <= 3 and len(txt) > 8:
                    continue
                processed_segments.append({
                    "start": round(float(s.start), 2),
                    "end": round(float(s.end), 2),
                    "text": txt,
                    "no_speech_prob": round(float(s.no_speech_prob), 3),
                })

            full_transcript = " ".join(s["text"] for s in processed_segments).strip()
            has_speech = len(processed_segments) > 0 and len(full_transcript) > 3

            return {
                "engine": "faster-whisper",
                "model_size": self.model_size,
                "has_speech": has_speech,
                "language": info.language if info else None,
                "language_probability": round(float(info.language_probability), 3) if info else 0.0,
                "duration": round(float(info.duration), 2) if info else 0.0,
                "segments": processed_segments,
                "full_transcript": full_transcript,
            }

        except Exception as e:
            logger.error(f"Error transcribing {audio_path} with Whisper: {e}")
            return {
                "engine": "faster-whisper",
                "model_size": self.model_size,
                "has_speech": False,
                "language": None,
                "language_probability": 0.0,
                "duration": 0.0,
                "segments": [],
                "full_transcript": "",
                "error": str(e),
            }
