"""
PHASE 4: Decision Module Initialization

Public API for decision fusion engine.
"""

import logging

# Import configuration
from .config import (
    ENABLE_DECISION_ENGINE,
    LIVENESS_HARD_GATE,
    RECOGNITION_HARD_GATE,
    DEPTH_HARD_GATE,
    FUSION_WEIGHTS,
    MIN_ACCEPT_SCORE,
    ENABLE_DEPTH_ESTIMATION,
    ENABLE_DECISION_EXPLANATIONS,
    validate_config,
)

# Import core classes
from .decision_record import Decision
from .fusion_engine import DecisionFusionEngine, get_fusion_engine
from .signal_validator import SignalValidator
from .decision_utils import format_decision_summary, log_decision

logger = logging.getLogger(__name__)

__all__ = [
    # Configuration
    'ENABLE_DECISION_ENGINE',
    'LIVENESS_HARD_GATE',
    'RECOGNITION_HARD_GATE',
    'DEPTH_HARD_GATE',
    'FUSION_WEIGHTS',
    'MIN_ACCEPT_SCORE',
    'ENABLE_DEPTH_ESTIMATION',
    'ENABLE_DECISION_EXPLANATIONS',
    'validate_config',
    
    # Core classes
    'Decision',
    'DecisionFusionEngine',
    'SignalValidator',
    
    # Functions
    'get_fusion_engine',
    'format_decision_summary',
    'log_decision',
]

logger.info(f"✓ Decision module loaded (enabled={ENABLE_DECISION_ENGINE})")
