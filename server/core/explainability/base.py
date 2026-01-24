"""
PHASE 3: Base Explanation Classes

Standardized explanation output format for all explainability methods.
Ensures consistent, JSON-serializable explanations across Grad-CAM and SHAP.
"""

import json
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict, field
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class Explanation:
    """
    Base explanation class.
    
    Represents a single explanation for a model decision.
    Can be converted to JSON for storage or API responses.
    """
    
    # Basic metadata (no defaults - must come first)
    explanation_type: str  # "gradcam" or "shap" or "other"
    model_name: str        # "liveness" or "recognition"
    face_id: str           # Track ID or face identifier
    
    # Timing (no defaults)
    timestamp: float       # Unix timestamp (seconds since epoch)
    model_output: float    # Raw model output (confidence or similarity)
    
    # Timing with defaults
    inference_time_ms: float = 0.0  # How long inference took
    explanation_time_ms: float = 0.0  # How long to generate explanation
    
    # Decision context
    output_label: str = ""  # "real"/"fake" or person name
    
    # Explanation data
    explanation_data: Dict[str, Any] = field(default_factory=dict)
    
    # Optional metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        """
        Convert explanation to JSON-serializable dictionary.
        
        Returns:
            Dictionary with all explanation data
        """
        return {
            "explanation_type": self.explanation_type,
            "model_name": self.model_name,
            "face_id": self.face_id,
            "timestamp": self.timestamp,
            "inference_time_ms": self.inference_time_ms,
            "explanation_time_ms": self.explanation_time_ms,
            "model_output": float(self.model_output),
            "output_label": self.output_label,
            "explanation_data": self.explanation_data,
            "metadata": self.metadata,
        }
    
    def to_json(self) -> str:
        """
        Convert to JSON string.
        
        Returns:
            JSON string representation
        """
        return json.dumps(self.to_dict(), indent=2)
    
    def save(self, path: str) -> bool:
        """
        Save explanation to JSON file.
        
        Args:
            path: File path to save to
        
        Returns:
            True if successful, False otherwise
        """
        try:
            with open(path, 'w') as f:
                f.write(self.to_json())
            logger.debug(f"Saved explanation to {path}")
            return True
        except Exception as e:
            logger.error(f"Failed to save explanation to {path}: {e}")
            return False


class GradCAMExplanation(Explanation):
    """
    Explanation using Grad-CAM (Gradient-weighted Class Activation Mapping).
    
    Provides visual explanation by highlighting image regions that influenced
    the model's decision.
    """
    
    def __init__(
        self,
        model_name: str,
        face_id: str,
        timestamp: float,
        model_output: float,
        output_label: str,
        heatmap: Optional[List[List[float]]] = None,  # Height × Width array
        heatmap_shape: Optional[tuple] = None,        # (H, W) original shape
        heatmap_path: Optional[str] = None,           # Where heatmap was saved
        target_layer: str = "auto-detected",
        peak_activation_regions: Optional[List[str]] = None,
        inference_time_ms: float = 0.0,
        explanation_time_ms: float = 0.0,
        metadata: Optional[Dict] = None,
    ):
        """
        Args:
            model_name: "liveness" or "recognition"
            face_id: Unique face identifier
            timestamp: Unix timestamp
            model_output: Confidence or similarity score
            output_label: Label for the output
            heatmap: Heatmap array (optional, can be large)
            heatmap_shape: Original shape of heatmap
            heatmap_path: Path where heatmap was saved
            target_layer: Which layer was used for Grad-CAM
            peak_activation_regions: Regions with highest activation
            inference_time_ms: Time for forward pass
            explanation_time_ms: Time to generate explanation
            metadata: Additional metadata
        """
        explanation_data = {
            "type": "gradcam",
            "target_layer": target_layer,
            "heatmap_shape": heatmap_shape,
            "heatmap_path": heatmap_path,
            "peak_activation_regions": peak_activation_regions or [],
        }
        
        # Only include heatmap if it's not too large (can add to response)
        if heatmap is not None and len(str(heatmap)) < 100_000:
            explanation_data["heatmap"] = heatmap
        
        super().__init__(
            explanation_type="gradcam",
            model_name=model_name,
            face_id=face_id,
            timestamp=timestamp,
            inference_time_ms=inference_time_ms,
            explanation_time_ms=explanation_time_ms,
            model_output=model_output,
            output_label=output_label,
            explanation_data=explanation_data,
            metadata=metadata or {},
        )


class SHAPExplanation(Explanation):
    """
    Explanation using SHAP (SHapley Additive exPlanations).
    
    Provides feature-level explanation of numeric model outputs.
    Explains which features (or feature combinations) drove the decision.
    """
    
    def __init__(
        self,
        model_name: str,
        face_id: str,
        timestamp: float,
        model_output: float,
        output_label: str,
        feature_names: List[str],
        feature_values: List[float],
        shap_values: List[float],
        base_value: float,
        inference_time_ms: float = 0.0,
        explanation_time_ms: float = 0.0,
        metadata: Optional[Dict] = None,
    ):
        """
        Args:
            model_name: "liveness" or "recognition"
            face_id: Unique face identifier
            timestamp: Unix timestamp
            model_output: Confidence or similarity score
            output_label: Label for the output
            feature_names: Names of input features
            feature_values: Values of each feature
            shap_values: SHAP contribution of each feature
            base_value: Base prediction value (before features)
            inference_time_ms: Time for forward pass
            explanation_time_ms: Time to generate explanation
            metadata: Additional metadata
        """
        assert len(feature_names) == len(feature_values) == len(shap_values), \
            "Feature names, values, and SHAP values must have same length"
        
        # Sort by absolute SHAP value (descending)
        sorted_indices = sorted(
            range(len(shap_values)),
            key=lambda i: abs(shap_values[i]),
            reverse=True,
        )
        
        explanation_data = {
            "type": "shap",
            "feature_names": feature_names,
            "feature_values": [float(v) for v in feature_values],
            "shap_values": [float(v) for v in shap_values],
            "base_value": float(base_value),
            "top_features": [
                {
                    "rank": i + 1,
                    "name": feature_names[idx],
                    "value": float(feature_values[idx]),
                    "shap_value": float(shap_values[idx]),
                    "contribution": "+" if shap_values[idx] > 0 else "-",
                }
                for i, idx in enumerate(sorted_indices[:5])  # Top 5 features
            ],
        }
        
        super().__init__(
            explanation_type="shap",
            model_name=model_name,
            face_id=face_id,
            timestamp=timestamp,
            inference_time_ms=inference_time_ms,
            explanation_time_ms=explanation_time_ms,
            model_output=model_output,
            output_label=output_label,
            explanation_data=explanation_data,
            metadata=metadata or {},
        )


class ExplanationSet:
    """
    Container for multiple explanations.
    
    Combines Grad-CAM, SHAP, and other explanations for a single decision.
    """
    
    def __init__(
        self,
        face_id: str,
        timestamp: float,
        model_output: float,
        output_label: str,
    ):
        self.face_id = face_id
        self.timestamp = timestamp
        self.model_output = model_output
        self.output_label = output_label
        self.explanations: List[Explanation] = []
    
    def add_explanation(self, explanation: Explanation):
        """Add an explanation to the set."""
        self.explanations.append(explanation)
    
    def to_dict(self) -> Dict:
        """Convert all explanations to dict."""
        return {
            "face_id": self.face_id,
            "timestamp": self.timestamp,
            "model_output": float(self.model_output),
            "output_label": self.output_label,
            "explanations": [exp.to_dict() for exp in self.explanations],
        }
    
    def to_json(self) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict(), indent=2)
    
    def save(self, path: str) -> bool:
        """Save all explanations to file."""
        try:
            with open(path, 'w') as f:
                f.write(self.to_json())
            logger.debug(f"Saved explanation set to {path}")
            return True
        except Exception as e:
            logger.error(f"Failed to save explanation set: {e}")
            return False
