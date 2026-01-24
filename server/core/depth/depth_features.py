"""
PHASE 4: Depth Features

Extract statistical features from depth maps for anti-spoof decision.
Each feature is numeric, deterministic, and interpretable.
"""

import numpy as np
import logging
from dataclasses import dataclass, field, asdict
from typing import Dict, Any, Optional
from datetime import datetime
import json

logger = logging.getLogger(__name__)


@dataclass
class DepthFeatures:
    """
    Container for extracted depth-based anti-spoof features.
    
    All fields numeric, deterministic, and JSON-serializable.
    
    Interpretation:
    - High planarity_score (close to 1.0) → likely genuine 3D face
    - High flatness_indicator (True) → likely 2D attack
    - High edge_center_diff (close to 1.0) → real face contour
    """
    
    # Feature identification
    explanation_type: str = "depth"
    model_name: str = "midas_depth"
    face_id: str = ""
    
    # Timestamps (no defaults after required fields)
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())
    
    # Core features (extracted from depth map)
    mean_depth: float = 0.0                    # 0-1, average depth in ROI
    depth_variance: float = 0.0                # 0-1, normalized variance
    planarity_score: float = 0.0               # 0-1, inverse of variance (3D-ness)
    edge_center_diff: float = 0.0              # -1 to +1, center-edge diff
    flatness_indicator: bool = False           # True = likely flat (attack)
    temporal_stability: Optional[float] = None # 0-1 if multiple frames
    
    # Quality metrics
    depth_map_quality: float = 0.8             # 0-1, confidence in depth
    roi_coverage: float = 1.0                  # 0-1, % valid depth pixels
    
    # Timing
    inference_time_ms: float = 0.0             # Depth inference time
    feature_extraction_time_ms: float = 0.0    # Feature computation time
    
    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        """Convert to JSON-serializable dictionary"""
        return {
            'explanation_type': self.explanation_type,
            'model_name': self.model_name,
            'face_id': self.face_id,
            'timestamp': self.timestamp,
            'mean_depth': float(self.mean_depth),
            'depth_variance': float(self.depth_variance),
            'planarity_score': float(self.planarity_score),
            'edge_center_diff': float(self.edge_center_diff),
            'flatness_indicator': bool(self.flatness_indicator),
            'temporal_stability': float(self.temporal_stability) if self.temporal_stability else None,
            'depth_map_quality': float(self.depth_map_quality),
            'roi_coverage': float(self.roi_coverage),
            'inference_time_ms': float(self.inference_time_ms),
            'feature_extraction_time_ms': float(self.feature_extraction_time_ms),
            'metadata': self.metadata,
        }
    
    def to_json(self) -> str:
        """Convert to JSON string"""
        return json.dumps(self.to_dict(), indent=2)
    
    def to_score(self) -> float:
        """
        Convert features to single 0-1 anti-spoof score.
        
        Rationale:
            Combine multiple features into single decision score.
            Used in fusion engine.
        
        Returns:
            Score 0-1 where:
            - 1.0 = definitely genuine face
            - 0.5 = neutral
            - 0.0 = definitely 2D attack
        """
        
        # Weight individual components
        planarity_weight = 0.5
        flatness_weight = 0.3
        edge_center_weight = 0.2
        
        # Planarity: higher = more 3D = more genuine
        planarity_contribution = self.planarity_score * planarity_weight
        
        # Flatness: False = more genuine, True = more attack
        flatness_contribution = (1.0 - float(self.flatness_indicator)) * flatness_weight
        
        # Edge-center: more positive = more genuine (nose protrusion)
        # Map [-1, 1] to [0, 1]
        edge_center_score = (self.edge_center_diff + 1.0) / 2.0
        edge_center_contribution = edge_center_score * edge_center_weight
        
        # Combine with quality adjustment
        base_score = planarity_contribution + flatness_contribution + edge_center_contribution
        
        # Adjust by quality: lower quality = lower confidence in score
        # Keep neutral (0.5) if quality is very low
        adjusted_score = 0.5 + (base_score - 0.5) * self.depth_map_quality
        
        return float(np.clip(adjusted_score, 0.0, 1.0))


class DepthFeatureExtractor:
    """
    Extract depth-based anti-spoof features from ROI depth map.
    """
    
    def __init__(self, config: Optional[Dict] = None):
        """
        Initialize feature extractor.
        
        Args:
            config: Configuration dict with thresholds
        """
        self.config = config or {}
        
        # Get thresholds from config
        self.variance_threshold_flat = self.config.get('variance_threshold_flat', 0.08)
        self.variance_threshold_3d = self.config.get('variance_threshold_3d', 0.15)
        self.edge_center_threshold = self.config.get('edge_center_threshold', 0.02)
        self.min_roi_coverage = self.config.get('min_roi_coverage', 0.8)
    
    def extract(self, roi_depth: np.ndarray,
               face_id: str = "") -> DepthFeatures:
        """
        Extract all features from ROI depth map.
        
        Args:
            roi_depth: Depth values in face ROI
            face_id: Face identifier for tracking
        
        Returns:
            DepthFeatures object with all computed features
        """
        
        start_time_ms = logger._start_time if hasattr(logger, '_start_time') else None
        
        # Initialize features object
        features = DepthFeatures(face_id=face_id)
        
        # Handle invalid/empty input
        if roi_depth is None or roi_depth.size == 0:
            logger.warning(f"Empty depth ROI for face {face_id}")
            features.depth_map_quality = 0.1
            return features
        
        # Filter valid values
        valid_mask = ~np.isnan(roi_depth) & np.isfinite(roi_depth)
        valid_values = roi_depth[valid_mask]
        
        if valid_values.size == 0:
            logger.warning(f"No valid depth values in ROI for face {face_id}")
            features.depth_map_quality = 0.0
            return features
        
        # Compute quality metrics
        coverage = len(valid_values) / roi_depth.size
        features.roi_coverage = float(coverage)
        
        # Compute mean depth
        features.mean_depth = float(np.mean(valid_values))
        
        # Compute normalized variance
        # Variance in [0, 1] range, normalized to [0, 1] scale
        raw_variance = float(np.var(valid_values))
        max_variance = 0.25  # Max variance of uniform [0, 1] distribution
        features.depth_variance = min(raw_variance / max_variance, 1.0)
        
        # Planarity score = inverse of variance (higher variance = more 3D)
        features.planarity_score = 1.0 - features.depth_variance
        
        # Edge-center difference
        try:
            center_depth, edge_depth = self._extract_regions(roi_depth)
            if center_depth.size > 0 and edge_depth.size > 0:
                center_mean = np.mean(center_depth[~np.isnan(center_depth)])
                edge_mean = np.mean(edge_depth[~np.isnan(edge_depth)])
                
                # Normalize to [-1, 1]
                # Positive = center deeper (real face), Negative = edge deeper (photo)
                diff = center_mean - edge_mean
                max_diff = np.max(np.abs([center_mean, edge_mean])) + 1e-6
                features.edge_center_diff = float(diff / max_diff)
        except Exception as e:
            logger.warning(f"Failed to compute edge-center diff: {e}")
            features.edge_center_diff = 0.0
        
        # Flatness indicator (binary decision)
        is_flat = (features.depth_variance < self.variance_threshold_flat) and \
                 (features.edge_center_diff < self.edge_center_threshold)
        features.flatness_indicator = bool(is_flat)
        
        # Quality assessment
        if coverage < 0.5:
            features.depth_map_quality = 0.0
        elif coverage < self.min_roi_coverage:
            # Marginal coverage
            features.depth_map_quality = 0.5
        else:
            # Good coverage
            features.depth_map_quality = min(coverage, 1.0)
        
        logger.debug(f"Extracted depth features for {face_id}: "
                    f"variance={features.depth_variance:.3f}, "
                    f"flat={features.flatness_indicator}, "
                    f"quality={features.depth_map_quality:.2f}")
        
        return features
    
    def _extract_regions(self, roi_depth: np.ndarray) -> tuple:
        """
        Extract center and edge regions from ROI.
        
        Args:
            roi_depth: Full ROI depth map
        
        Returns:
            (center_depth, edge_depth) - two numpy arrays
        """
        
        if roi_depth is None or roi_depth.size == 0:
            return np.array([]), np.array([])
        
        h, w = roi_depth.shape
        
        # Center region: innermost 40%
        center_percent = 40
        edge_percent = 15
        
        c_h = max(1, int(h * center_percent / 100))
        c_w = max(1, int(w * center_percent / 100))
        center_y = (h - c_h) // 2
        center_x = (w - c_w) // 2
        
        center_depth = roi_depth[center_y:center_y+c_h, center_x:center_x+c_w]
        
        # Edge region: border pixels
        e_h = max(1, int(h * edge_percent / 100))
        e_w = max(1, int(w * edge_percent / 100))
        
        edges = [
            roi_depth[0:e_h, :],              # Top
            roi_depth[h-e_h:h, :],            # Bottom
            roi_depth[:, 0:e_w],              # Left
            roi_depth[:, w-e_w:w],            # Right
        ]
        
        edge_depth = np.concatenate([e.flatten() for e in edges if e.size > 0])
        
        return center_depth, edge_depth
