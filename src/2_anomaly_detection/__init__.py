"""
Legacy Stage 2 Anomaly Detection Package (Backward Compatibility Facade).

For the refactored 4-step sequence:
- Step 2 (Scene Description): see `src.2_scene_description`
- Step 4 (Anomaly Detection): see `src.4_anomaly_detection`
"""

import importlib

_s2 = importlib.import_module("src.2_scene_description")
Stage2Pipeline = _s2.Stage2Pipeline
Step2Pipeline = _s2.Step2Pipeline
SceneDescriptionPipeline = _s2.SceneDescriptionPipeline
FeatureExtractor = _s2.FeatureExtractor
YOLOAnalyzer = _s2.YOLOAnalyzer
AudioSceneAnalyzer = _s2.AudioSceneAnalyzer

_s4 = importlib.import_module("src.4_anomaly_detection")
Stage4Pipeline = _s4.Stage4Pipeline
Step4Pipeline = _s4.Step4Pipeline
AnomalyDetectionPipeline = _s4.AnomalyDetectionPipeline
AnomalyDetector = _s4.AnomalyDetector

__all__ = [
    "Stage2Pipeline",
    "Step2Pipeline",
    "SceneDescriptionPipeline",
    "Stage4Pipeline",
    "Step4Pipeline",
    "AnomalyDetectionPipeline",
    "FeatureExtractor",
    "YOLOAnalyzer",
    "AudioSceneAnalyzer",
    "AnomalyDetector",
]
