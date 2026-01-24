"""
PHASE 4: Depth Utilities

Helper functions for depth map processing:
- Normalization
- ROI extraction
- Depth map quality assessment
"""

import numpy as np
import logging
from typing import Tuple, Optional

logger = logging.getLogger(__name__)


def normalize_depth_map(depth_map: np.ndarray) -> np.ndarray:
    """
    Normalize depth map to 0-1 range.
    
    Args:
        depth_map: Raw depth map from MiDaS (any range)
    
    Returns:
        Normalized depth map in [0, 1]
    
    Rationale:
        MiDaS outputs arbitrary scale. Normalization makes features
        comparable across different scenes/distances.
    """
    # Handle empty or invalid input
    if depth_map is None or depth_map.size == 0:
        return np.array([])
    
    # Get min/max
    min_depth = np.min(depth_map)
    max_depth = np.max(depth_map)
    
    # Avoid division by zero
    if max_depth == min_depth:
        return np.full_like(depth_map, 0.5, dtype=np.float32)
    
    # Normalize to [0, 1]
    normalized = (depth_map - min_depth) / (max_depth - min_depth)
    
    return normalized.astype(np.float32)


def extract_roi_depth(depth_map: np.ndarray, 
                      roi_box: Tuple[int, int, int, int]) -> Optional[np.ndarray]:
    """
    Extract depth values within face ROI bounding box.
    
    Args:
        depth_map: Normalized depth map (H, W)
        roi_box: Bounding box (x1, y1, x2, y2) in depth map space
    
    Returns:
        Depth values in ROI region (numpy array), or None if invalid
    
    Rationale:
        We only care about depth within the face region.
        Extracting ROI isolates the anti-spoof signal.
    """
    if depth_map is None or roi_box is None:
        return None
    
    x1, y1, x2, y2 = roi_box
    
    # Validate bounds
    h, w = depth_map.shape
    if x1 < 0 or y1 < 0 or x2 > w or y2 > h or x1 >= x2 or y1 >= y2:
        logger.warning(f"Invalid ROI box {roi_box} for depth map {depth_map.shape}")
        return None
    
    # Extract ROI
    roi_depth = depth_map[y1:y2, x1:x2]
    
    # Check coverage
    valid_pixels = np.sum(~np.isnan(roi_depth)) + np.sum(roi_depth >= 0)
    total_pixels = (y2 - y1) * (x2 - x1)
    coverage = valid_pixels / total_pixels if total_pixels > 0 else 0.0
    
    if coverage < 0.5:
        logger.warning(f"Low depth coverage in ROI: {coverage:.2%}")
        return None
    
    return roi_depth


def compute_roi_statistics(roi_depth: np.ndarray) -> dict:
    """
    Compute statistical features from ROI depth.
    
    Args:
        roi_depth: Depth values in face ROI
    
    Returns:
        Dict with statistics:
        - mean, std, min, max
        - quartiles
        - valid_pixel_count
    
    Rationale:
        These statistics feed into depth-based features.
        Need to handle NaN and invalid values gracefully.
    """
    if roi_depth is None or roi_depth.size == 0:
        return {
            'mean': 0.0,
            'std': 0.0,
            'min': 0.0,
            'max': 0.0,
            'q25': 0.0,
            'q50': 0.0,
            'q75': 0.0,
            'valid_count': 0,
            'total_count': 0,
        }
    
    # Filter valid values
    valid_mask = ~np.isnan(roi_depth) & np.isfinite(roi_depth)
    valid_values = roi_depth[valid_mask]
    
    if valid_values.size == 0:
        return {
            'mean': 0.0,
            'std': 0.0,
            'min': 0.0,
            'max': 0.0,
            'q25': 0.0,
            'q50': 0.0,
            'q75': 0.0,
            'valid_count': 0,
            'total_count': int(roi_depth.size),
        }
    
    return {
        'mean': float(np.mean(valid_values)),
        'std': float(np.std(valid_values)),
        'min': float(np.min(valid_values)),
        'max': float(np.max(valid_values)),
        'q25': float(np.percentile(valid_values, 25)),
        'q50': float(np.percentile(valid_values, 50)),
        'q75': float(np.percentile(valid_values, 75)),
        'valid_count': int(valid_values.size),
        'total_count': int(roi_depth.size),
    }


def extract_center_and_edge_regions(roi_depth: np.ndarray, 
                                     center_percent: int = 40,
                                     edge_percent: int = 15) -> Tuple[np.ndarray, np.ndarray]:
    """
    Extract center and edge depth regions.
    
    Args:
        roi_depth: Full ROI depth map
        center_percent: % of ROI to use as center region
        edge_percent: % of ROI to use as edge region
    
    Returns:
        (center_depth, edge_depth) - two numpy arrays
    
    Rationale:
        Real faces have protruding noses (center deeper).
        Photos show flat edges. Edge-center difference detects this.
        
    Logic:
        - Center: innermost circle/square (40% of ROI)
        - Edge: outermost border (15% of ROI)
    """
    if roi_depth is None or roi_depth.size == 0:
        return np.array([]), np.array([])
    
    h, w = roi_depth.shape
    
    # Center region: innermost rectangle
    c_h = int(h * center_percent / 100)
    c_w = int(w * center_percent / 100)
    center_y = (h - c_h) // 2
    center_x = (w - c_w) // 2
    
    center_depth = roi_depth[center_y:center_y+c_h, center_x:center_x+c_w]
    
    # Edge region: border pixels
    e_h = int(h * edge_percent / 100)
    e_w = int(w * edge_percent / 100)
    
    edge_depth = np.concatenate([
        roi_depth[0:e_h, :].flatten(),           # Top
        roi_depth[-e_h:, :].flatten(),           # Bottom
        roi_depth[:, 0:e_w].flatten(),           # Left
        roi_depth[:, -e_w:].flatten(),           # Right
    ])
    
    return center_depth, edge_depth


def assess_depth_quality(roi_depth: np.ndarray, 
                         min_coverage: float = 0.8) -> float:
    """
    Assess quality of depth estimation in ROI.
    
    Args:
        roi_depth: Depth values in face ROI
        min_coverage: Minimum % of pixels with valid depth
    
    Returns:
        Quality score 0-1:
        - 1.0: Excellent coverage
        - 0.5: Marginal coverage
        - 0.0: Very poor coverage
    
    Rationale:
        If depth estimation is unreliable (too many holes),
        we should reduce confidence in depth-based features.
    """
    if roi_depth is None or roi_depth.size == 0:
        return 0.0
    
    # Count valid pixels
    valid_mask = ~np.isnan(roi_depth) & np.isfinite(roi_depth)
    valid_count = np.sum(valid_mask)
    total_count = roi_depth.size
    
    coverage = valid_count / total_count if total_count > 0 else 0.0
    
    # Quality score = how much above minimum coverage
    if coverage < min_coverage * 0.5:
        return 0.0
    elif coverage < min_coverage:
        return (coverage - min_coverage*0.5) / (min_coverage - min_coverage*0.5) * 0.5
    else:
        return 0.5 + (coverage - min_coverage) / (1.0 - min_coverage) * 0.5
    
    return float(np.clip(quality, 0.0, 1.0))


def compute_depth_variance_normalized(roi_depth: np.ndarray) -> float:
    """
    Compute normalized depth variance in ROI.
    
    Args:
        roi_depth: Depth values in face ROI (0-1 normalized)
    
    Returns:
        Variance score 0-1
    
    Rationale:
        Raw variance depends on input scale. We normalize relative to
        possible maximum variance of [0,1] range = 0.25.
    """
    if roi_depth is None or roi_depth.size == 0:
        return 0.0
    
    valid_mask = ~np.isnan(roi_depth) & np.isfinite(roi_depth)
    valid_values = roi_depth[valid_mask]
    
    if valid_values.size < 2:
        return 0.0
    
    variance = float(np.var(valid_values))
    # Max variance of [0,1] distribution ≈ 0.25
    # Normalize to [0, 1] scale
    normalized_variance = min(variance / 0.25, 1.0)
    
    return normalized_variance
