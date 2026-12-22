"""
Stage 3 Vision Reasoning Package
Performs vision model entity detection, recognition, multi-object tracking, action understanding, video summarization, and contextual reasoning.
"""

from .pipeline import Stage3Pipeline, Step3Pipeline, VLMDescriptionPipeline
from .tracker import EntityTracker
from .vision_engine import VisionReasoningEngine

__all__ = [
    "Stage3Pipeline",
    "Step3Pipeline",
    "VLMDescriptionPipeline",
    "EntityTracker",
    "VisionReasoningEngine",
]

