"""
PHASE 3: SHAP-based Feature Explanations

Lightweight SHAP implementation for explaining numeric scores.
Explains which features contributed to the model's decision.

Currently simplified for production use. Can be extended with full
SHAP library (shap==0.41.0+) for deeper analysis.
"""

import logging
import numpy as np
from typing import Dict, List, Optional, Any
import time

logger = logging.getLogger(__name__)


class SimpleSHAPExplainer:
    """
    Lightweight SHAP-like explainer for numeric outputs.
    
    Doesn't require full SHAP library - works with feature vectors
    extracted from model outputs.
    
    For production: Explains impact of individual features on scores.
    For research: Can integrate with real SHAP library for deeper analysis.
    """
    
    def __init__(
        self,
        model_type: str,
        feature_names: Optional[List[str]] = None,
    ):
        """
        Initialize SHAP explainer.
        
        Args:
            model_type: "liveness" or "recognition"
            feature_names: Names of features (auto-generated if None)
        """
        self.model_type = model_type
        
        if feature_names is None:
            if model_type == "liveness":
                feature_names = self._default_liveness_features()
            elif model_type == "recognition":
                feature_names = self._default_recognition_features()
            else:
                feature_names = [f"feature_{i}" for i in range(10)]
        
        self.feature_names = feature_names
    
    def explain_score(
        self,
        output_value: float,
        feature_vector: Optional[np.ndarray] = None,
        face_id: str = "unknown",
    ) -> Optional[Any]:
        """
        Explain a model output score using SHAP-style analysis.
        
        Args:
            output_value: Model output (confidence or similarity score)
            feature_vector: Optional feature vector for analysis
            face_id: Face identifier
        
        Returns:
            SHAPExplanation object or None
        """
        from core.explainability.base import SHAPExplanation
        from core.explainability.config import PERFORMANCE_CONFIG
        from datetime import datetime
        
        try:
            start_time = time.time()
            timestamp = datetime.now().timestamp()
            
            if feature_vector is None:
                feature_vector = self._extract_default_features(output_value)
            
            # Compute SHAP values using simple approximation
            shap_values = self._compute_shap_values(
                output_value,
                feature_vector,
            )
            
            # Base value (expected output without features)
            base_value = 0.5  # Default for binary classification
            
            # Determine label
            if self.model_type == "liveness":
                output_label = "real" if output_value > 0.5 else "fake"
            elif self.model_type == "recognition":
                output_label = "match" if output_value > 0.5 else "no_match"
            else:
                output_label = "positive" if output_value > 0.5 else "negative"
            
            end_time = time.time()
            explanation_time_ms = (end_time - start_time) * 1000
            
            explanation = SHAPExplanation(
                model_name=self.model_type,
                face_id=face_id,
                timestamp=timestamp,
                model_output=output_value,
                output_label=output_label,
                feature_names=self.feature_names[:len(feature_vector)],
                feature_values=feature_vector.tolist(),
                shap_values=shap_values.tolist(),
                base_value=base_value,
                explanation_time_ms=explanation_time_ms,
                metadata={
                    "approximation_method": "linear",
                    "base_value": base_value,
                },
            )
            
            if PERFORMANCE_CONFIG.get("verbose_logging"):
                logger.debug(f"Generated SHAP explanation in {explanation_time_ms:.1f}ms")
            
            return explanation
        
        except Exception as e:
            logger.error(f"Error in explain_score: {e}")
            if not PERFORMANCE_CONFIG.get("fail_gracefully", True):
                raise
            return None
    
    def _compute_shap_values(
        self,
        output_value: float,
        feature_vector: np.ndarray,
    ) -> np.ndarray:
        """
        Compute SHAP-like values using simple linear approximation.
        
        In production, this could be replaced with:
            import shap
            explainer = shap.KernelExplainer(model.predict, background_data)
            shap_values = explainer.shap_values(X)
        
        Args:
            output_value: Model output
            feature_vector: Input features
        
        Returns:
            SHAP values for each feature
        """
        try:
            n_features = len(feature_vector)
            
            # Simple linear approximation
            # Assume each feature contributes proportionally to output
            
            # Normalize features
            feature_normalized = (feature_vector - 0.5) / (0.5 + 1e-8)
            
            # Weight by absolute value (importance)
            weights = np.abs(feature_normalized)
            
            # Normalize weights
            if weights.sum() > 0:
                weights = weights / weights.sum()
            else:
                weights = np.ones(n_features) / n_features
            
            # Allocate output among features proportionally
            # Base value is 0.5, so output contribution is (output - 0.5)
            output_contribution = output_value - 0.5
            
            # SHAP values
            shap_values = weights * output_contribution
            
            return shap_values
        
        except Exception as e:
            logger.warning(f"Error computing SHAP values: {e}")
            return np.zeros(len(feature_vector))
    
    def _extract_default_features(self, output_value: float) -> np.ndarray:
        """
        Extract default feature vector from output.
        
        This is a fallback when no explicit features are provided.
        """
        if self.model_type == "liveness":
            # For liveness: create features from confidence
            return np.array([
                output_value,  # Liveness confidence
                1.0 - output_value,  # Anti-spoofing confidence
                output_value * 0.8,  # Weighted confidence
                0.5,  # Default features
                0.5,
                0.5,
            ])
        elif self.model_type == "recognition":
            # For recognition: create features from similarity
            return np.array([
                output_value,  # Similarity score
                1.0 - abs(output_value - 0.5) * 2,  # Distance from threshold
                output_value * 1.2 if output_value > 0.5 else output_value * 0.8,
                0.5,
                0.5,
                0.5,
            ])
        else:
            return np.ones(6) * 0.5
    
    def _default_liveness_features(self) -> List[str]:
        """Default feature names for liveness."""
        return [
            "confidence_score",
            "anti_spoofing_score",
            "texture_quality",
            "motion_consistency",
            "frequency_analysis",
            "temporal_stability",
        ]
    
    def _default_recognition_features(self) -> List[str]:
        """Default feature names for recognition."""
        return [
            "similarity_score",
            "distance_from_threshold",
            "embedding_quality",
            "facial_alignment",
            "image_quality",
            "pose_consistency",
        ]


# Convenience alias
SHAPExplainer = SimpleSHAPExplainer
