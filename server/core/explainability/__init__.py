"""
PHASE 3: Explainability Module

Complete explainability layer for face recognition and anti-spoofing system.

Features:
- Grad-CAM for visual explanations
- SHAP for feature-level explanations
- Optional, non-blocking, production-safe
- Zero overhead when disabled

Usage:
    from core.explainability import Explanation, ExplainabilityHooks
    
    # Configure in core/explainability/config.py
    ENABLE_EXPLAINABILITY = True
    
    # Register callbacks (optional)
    ExplainabilityHooks.register_liveness_hook(my_callback)
    ExplainabilityHooks.register_recognition_hook(my_callback)
    
    # Hooks are triggered automatically after inference
"""

from .base import (
    Explanation,
    GradCAMExplanation,
    SHAPExplanation,
    ExplanationSet,
)
from .hooks import ExplainabilityHooks
from .config import (
    ENABLE_EXPLAINABILITY,
    LIVENESS_CONFIG,
    RECOGNITION_CONFIG,
    STORAGE_CONFIG,
    PERFORMANCE_CONFIG,
)
from .gradcam import GradCAM, GradCAMONNX

__all__ = [
    'Explanation',
    'GradCAMExplanation',
    'SHAPExplanation',
    'ExplanationSet',
    'ExplainabilityHooks',
    'GradCAM',
    'GradCAMONNX',
    'ENABLE_EXPLAINABILITY',
    'LIVENESS_CONFIG',
    'RECOGNITION_CONFIG',
    'STORAGE_CONFIG',
    'PERFORMANCE_CONFIG',
]
