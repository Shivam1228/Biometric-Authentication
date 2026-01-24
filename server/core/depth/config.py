"""
PHASE 4: Depth Estimation Configuration

Master configuration for depth-based anti-spoof features.
Controls MiDaS model, feature extraction, and safety settings.
"""

import logging

logger = logging.getLogger(__name__)

# =====================================================
# MASTER CONTROL: Enable/Disable Depth Estimation
# =====================================================
ENABLE_DEPTH_ESTIMATION = False  # Default: disabled (zero overhead)


# =====================================================
# PART A: DEPTH ESTIMATION CONFIGURATION
# =====================================================

DEPTH_MODEL_CONFIG = {
    'model_type': 'midas_small',  # Small model for speed
    'device': 'cpu',               # CPU by default, GPU optional
    'input_resolution': 256,       # MiDaS input size (256x256)
    'normalize_input': True,       # Normalize to [-1, 1]
    'half_precision': False,       # Use float32 for stability
    'cache_model': True,           # Keep model in memory
    'batch_size': 1,               # Single frame processing
}

DEPTH_ROI_CONFIG = {
    'padding_percent': 10,         # % padding around face bbox
    'min_roi_size': 32,            # Minimum ROI dimension
    'max_roi_size': 512,           # Maximum ROI dimension
    'interpolation': 'bilinear',   # Resize interpolation method
}

DEPTH_FEATURE_CONFIG = {
    # Variance thresholds (determines "flatness")
    'variance_threshold_flat': 0.08,    # Below = likely flat/2D
    'variance_threshold_3d': 0.15,      # Above = likely 3D
    
    # Edge-center difference thresholds
    'edge_center_threshold': 0.02,      # Threshold for suspicion
    
    # Quality requirements
    'min_roi_coverage': 0.80,           # % of ROI with valid depth
    'min_valid_depth_values': 50,       # Minimum pixels with depth
    
    # Feature computation
    'center_region_percent': 40,        # % for center region
    'edge_region_percent': 15,          # % for edge region
}

DEPTH_PERFORMANCE_CONFIG = {
    'inference_timeout_ms': 500,   # Max time for depth inference
    'feature_timeout_ms': 100,     # Max time for feature extraction
    'cache_depth_map': True,       # Cache result per frame
    'cache_ttl_ms': 1000,          # Cache TTL (1 second)
    'fail_gracefully': True,       # Non-blocking on failure
    'log_failures': True,          # Log when depth fails
}


# =====================================================
# VALIDATION FUNCTION
# =====================================================

def validate_config():
    """
    Validate depth configuration at startup.
    Raises AssertionError if invalid.
    """
    
    # Check master control
    assert isinstance(ENABLE_DEPTH_ESTIMATION, bool), "ENABLE_DEPTH_ESTIMATION must be bool"
    
    # Check model config
    assert DEPTH_MODEL_CONFIG['input_resolution'] > 0, "input_resolution must be > 0"
    assert DEPTH_MODEL_CONFIG['input_resolution'] <= 512, "input_resolution should be <= 512"
    assert DEPTH_MODEL_CONFIG['batch_size'] == 1, "batch_size must be 1"
    
    # Check ROI config
    assert DEPTH_ROI_CONFIG['padding_percent'] >= 0, "padding_percent must be >= 0"
    assert DEPTH_ROI_CONFIG['min_roi_size'] > 0, "min_roi_size must be > 0"
    assert DEPTH_ROI_CONFIG['max_roi_size'] > DEPTH_ROI_CONFIG['min_roi_size'], \
        "max_roi_size must be > min_roi_size"
    
    # Check feature config
    assert 0 <= DEPTH_FEATURE_CONFIG['variance_threshold_flat'] <= 1, \
        "variance_threshold_flat must be in [0, 1]"
    assert 0 <= DEPTH_FEATURE_CONFIG['variance_threshold_3d'] <= 1, \
        "variance_threshold_3d must be in [0, 1]"
    assert DEPTH_FEATURE_CONFIG['variance_threshold_flat'] < DEPTH_FEATURE_CONFIG['variance_threshold_3d'], \
        "flat threshold must be < 3d threshold"
    
    assert 0 < DEPTH_FEATURE_CONFIG['min_roi_coverage'] <= 1, \
        "min_roi_coverage must be in (0, 1]"
    
    # Check performance config
    assert DEPTH_PERFORMANCE_CONFIG['inference_timeout_ms'] > 0, \
        "inference_timeout_ms must be > 0"
    assert DEPTH_PERFORMANCE_CONFIG['feature_timeout_ms'] > 0, \
        "feature_timeout_ms must be > 0"
    
    logger.info("✓ Depth estimation configuration valid")


# =====================================================
# CONVENIENCE FUNCTIONS
# =====================================================

def get_depth_input_size() -> int:
    """Get MiDaS input resolution"""
    return DEPTH_MODEL_CONFIG['input_resolution']


def get_variance_range() -> tuple:
    """Get variance thresholds (flat_threshold, 3d_threshold)"""
    return (
        DEPTH_FEATURE_CONFIG['variance_threshold_flat'],
        DEPTH_FEATURE_CONFIG['variance_threshold_3d']
    )


# =====================================================
# RUN VALIDATION ON IMPORT
# =====================================================

if ENABLE_DEPTH_ESTIMATION:
    validate_config()
