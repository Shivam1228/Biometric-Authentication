"""
PHASE 4: Depth Module Initialization

Public API for depth estimation module.
"""

import logging

# Import configuration
from .config import (
    ENABLE_DEPTH_ESTIMATION,
    DEPTH_MODEL_CONFIG,
    DEPTH_ROI_CONFIG,
    DEPTH_FEATURE_CONFIG,
    DEPTH_PERFORMANCE_CONFIG,
    validate_config,
)

# Import core classes and functions
from .depth_features import DepthFeatures, DepthFeatureExtractor
from .depth_roi_handler import DepthROIHandler, create_roi_handler
from .midas_model import MiDaSModel, get_midas_model, initialize_midas, run_depth_inference
from .depth_utils import (
    normalize_depth_map,
    extract_roi_depth,
    compute_roi_statistics,
    extract_center_and_edge_regions,
    assess_depth_quality,
    compute_depth_variance_normalized,
)

logger = logging.getLogger(__name__)

__all__ = [
    # Configuration
    'ENABLE_DEPTH_ESTIMATION',
    'DEPTH_MODEL_CONFIG',
    'DEPTH_ROI_CONFIG',
    'DEPTH_FEATURE_CONFIG',
    'DEPTH_PERFORMANCE_CONFIG',
    'validate_config',
    
    # Core classes
    'DepthFeatures',
    'DepthFeatureExtractor',
    'DepthROIHandler',
    'MiDaSModel',
    
    # Utility functions
    'create_roi_handler',
    'get_midas_model',
    'initialize_midas',
    'run_depth_inference',
    'normalize_depth_map',
    'extract_roi_depth',
    'compute_roi_statistics',
    'extract_center_and_edge_regions',
    'assess_depth_quality',
    'compute_depth_variance_normalized',
]

logger.info(f"✓ Depth module loaded (enabled={ENABLE_DEPTH_ESTIMATION})")
