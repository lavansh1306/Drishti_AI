"""
Step 2 Scene Description Package
Performs comprehensive visual scene understanding (YOLOv8 object analysis, spatial kinematic trails,
rendered detection videos) and acoustic scene classification (STFT spectrograms, acoustic narratives, spectral telemetry).
"""

from .pipeline import Stage2Pipeline, Step2Pipeline, SceneDescriptionPipeline
from .feature_extractor import FeatureExtractor
from .yolo_analyzer import YOLOAnalyzer
from .audio_scene_analyzer import AudioSceneAnalyzer
from .whisper_transcriber import WhisperAudioTranscriber

__all__ = [
    "Stage2Pipeline",
    "Step2Pipeline",
    "SceneDescriptionPipeline",
    "FeatureExtractor",
    "YOLOAnalyzer",
    "AudioSceneAnalyzer",
    "WhisperAudioTranscriber",
]
