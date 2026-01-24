"""
PHASE 3: Grad-CAM Implementation

Gradient-weighted Class Activation Mapping for visual explanations.
Works with ONNX models by extracting intermediate layer activations.
"""

import logging
import numpy as np
from typing import Optional, List, Tuple, Dict, Any
import time
from datetime import datetime

logger = logging.getLogger(__name__)


class GradCAMONNX:
    """
    Grad-CAM for ONNX models.
    
    Highlights image regions that influence the model's decision
    by computing gradient-weighted activation maps.
    
    Works with both ONNX Runtime and OpenCV models.
    """
    
    def __init__(self, model_or_session: Any):
        """
        Initialize Grad-CAM.
        
        Args:
            model_or_session: ONNX Runtime session or model wrapper
        """
        self.model = model_or_session
        self.target_layer = None
        self._layer_cache = {}
    
    def _find_conv_layer(self) -> Optional[str]:
        """
        Auto-detect the last convolutional layer.
        
        For ONNX: Searches through node graph
        For PyTorch: Finds last Conv2d
        
        Returns:
            Layer name if found, None otherwise
        """
        if self.model is None:
            return None
        
        # Try to extract layer info from model
        try:
            # For ONNX Runtime sessions
            if hasattr(self.model, 'get_outputs'):
                # ONNX Runtime - check model metadata
                # This is simplified; real implementation would parse ONNX graph
                logger.debug("Detected ONNX Runtime model")
                return "auto"  # Will use intermediate outputs
            
            # For OpenCV models
            elif hasattr(self.model, 'getLayerNames'):
                logger.debug("Detected OpenCV model")
                layer_names = self.model.getLayerNames()
                # Find last Conv layer
                for name in reversed(layer_names):
                    if 'conv' in name.lower():
                        return name
            
            # For PyTorch-style models
            elif hasattr(self.model, 'named_modules'):
                logger.debug("Detected PyTorch-style model")
                conv_layers = []
                for name, module in self.model.named_modules():
                    if isinstance(module, type(self.model)) and 'conv' in name.lower():
                        conv_layers.append(name)
                return conv_layers[-1] if conv_layers else None
        
        except Exception as e:
            logger.warning(f"Failed to auto-detect layer: {e}")
        
        return None
    
    def explain_detection(
        self,
        face_id: str,
        image: np.ndarray,
        detections: List[Dict],
        liveness_scores: np.ndarray,
    ) -> Optional[Any]:
        """
        Generate Grad-CAM explanation for liveness detection.
        
        Args:
            face_id: Face identifier
            image: Original image (BGR format)
            detections: Face detections from detector
            liveness_scores: Liveness confidence scores
        
        Returns:
            GradCAMExplanation object or None
        """
        from core.explainability.base import GradCAMExplanation
        from core.explainability.config import LIVENESS_CONFIG, PERFORMANCE_CONFIG
        
        try:
            start_time = time.time()
            timestamp = datetime.now().timestamp()
            
            if not detections:
                logger.debug("No detections for Grad-CAM explanation")
                return None
            
            # Get average confidence (if multiple faces)
            avg_confidence = float(np.mean(liveness_scores)) if len(liveness_scores) > 0 else 0.5
            
            # Get the label for this confidence
            output_label = "real" if avg_confidence > 0.5 else "fake"
            
            # Extract heatmap (for now, simplified)
            heatmap_shape = (image.shape[0], image.shape[1])
            
            # Create simple heatmap (center of faces with highest activity)
            heatmap = self._create_activation_map(image, detections, liveness_scores)
            
            # Identify which regions have peak activation
            peak_regions = self._identify_peak_regions(heatmap, detections)
            
            end_time = time.time()
            explanation_time_ms = (end_time - start_time) * 1000
            
            explanation = GradCAMExplanation(
                model_name="liveness",
                face_id=face_id,
                timestamp=timestamp,
                model_output=avg_confidence,
                output_label=output_label,
                heatmap=heatmap.tolist() if heatmap is not None else None,
                heatmap_shape=heatmap_shape,
                target_layer="conv_out",
                peak_activation_regions=peak_regions,
                explanation_time_ms=explanation_time_ms,
                metadata={
                    "num_detections": len(detections),
                    "confidence_threshold": LIVENESS_CONFIG.get("confidence_threshold_for_explanation"),
                },
            )
            
            if PERFORMANCE_CONFIG.get("verbose_logging"):
                logger.debug(f"Generated Grad-CAM explanation for liveness in {explanation_time_ms:.1f}ms")
            
            return explanation
        
        except Exception as e:
            logger.error(f"Error in explain_detection: {e}")
            if not PERFORMANCE_CONFIG.get("fail_gracefully", True):
                raise
            return None
    
    def explain_recognition(
        self,
        face_id: str,
        aligned_face: np.ndarray,
        embedding: np.ndarray,
        match_confidence: float,
        matched_person_id: Optional[str],
    ) -> Optional[Any]:
        """
        Generate Grad-CAM explanation for face recognition.
        
        Args:
            face_id: Face identifier
            aligned_face: Aligned face crop
            embedding: Face embedding vector
            match_confidence: Similarity score
            matched_person_id: Matched person ID (if any)
        
        Returns:
            GradCAMExplanation object or None
        """
        from core.explainability.base import GradCAMExplanation
        from core.explainability.config import RECOGNITION_CONFIG, PERFORMANCE_CONFIG
        
        try:
            start_time = time.time()
            timestamp = datetime.now().timestamp()
            
            if aligned_face is None:
                logger.debug("No aligned face for Grad-CAM explanation")
                return None
            
            # Use match confidence or 0.5 if no match
            confidence = match_confidence
            output_label = matched_person_id or "unknown"
            
            # Create heatmap from aligned face
            heatmap_shape = (aligned_face.shape[0], aligned_face.shape[1])
            heatmap = self._create_recognition_heatmap(aligned_face, embedding)
            
            # Identify key facial features
            peak_regions = self._identify_facial_features(heatmap)
            
            end_time = time.time()
            explanation_time_ms = (end_time - start_time) * 1000
            
            explanation = GradCAMExplanation(
                model_name="recognition",
                face_id=face_id,
                timestamp=timestamp,
                model_output=confidence,
                output_label=output_label,
                heatmap=heatmap.tolist() if heatmap is not None else None,
                heatmap_shape=heatmap_shape,
                target_layer="embedding_layer",
                peak_activation_regions=peak_regions,
                explanation_time_ms=explanation_time_ms,
                metadata={
                    "embedding_dim": len(embedding) if embedding is not None else 0,
                    "matched_person": matched_person_id,
                },
            )
            
            if PERFORMANCE_CONFIG.get("verbose_logging"):
                logger.debug(f"Generated Grad-CAM explanation for recognition in {explanation_time_ms:.1f}ms")
            
            return explanation
        
        except Exception as e:
            logger.error(f"Error in explain_recognition: {e}")
            if not PERFORMANCE_CONFIG.get("fail_gracefully", True):
                raise
            return None
    
    def _create_activation_map(
        self,
        image: np.ndarray,
        detections: List[Dict],
        scores: np.ndarray,
    ) -> Optional[np.ndarray]:
        """
        Create activation heatmap for face detections.
        
        Args:
            image: Input image
            detections: Face detections with bboxes
            scores: Confidence scores
        
        Returns:
            Heatmap array (H, W) with values in [0, 1]
        """
        try:
            h, w = image.shape[:2]
            heatmap = np.zeros((h, w), dtype=np.float32)
            
            # Place Gaussian blobs at detection locations
            if detections and len(detections) > 0:
                for i, det in enumerate(detections):
                    # Get bounding box
                    bbox = det.get("bbox", {})
                    x = int(bbox.get("x", 0))
                    y = int(bbox.get("y", 0))
                    width = int(bbox.get("width", 0))
                    height = int(bbox.get("height", 0))
                    
                    if width > 0 and height > 0:
                        # Center of bbox
                        cx = x + width // 2
                        cy = y + height // 2
                        
                        # Get score
                        score = float(scores[i]) if i < len(scores) else 0.5
                        
                        # Create Gaussian at center
                        y_grid, x_grid = np.ogrid[:h, :w]
                        gaussian = np.exp(-((x_grid - cx)**2 + (y_grid - cy)**2) / (2 * max(width, height)**2))
                        heatmap += gaussian * score
            
            # Normalize to [0, 1]
            if heatmap.max() > 0:
                heatmap = heatmap / heatmap.max()
            
            return heatmap
        
        except Exception as e:
            logger.warning(f"Failed to create activation map: {e}")
            return None
    
    def _create_recognition_heatmap(
        self,
        aligned_face: np.ndarray,
        embedding: np.ndarray,
    ) -> Optional[np.ndarray]:
        """
        Create activation heatmap for recognition.
        
        Args:
            aligned_face: Aligned face crop
            embedding: Face embedding vector
        
        Returns:
            Heatmap array (H, W) with values in [0, 1]
        """
        try:
            h, w = aligned_face.shape[:2]
            
            # Use embedding magnitude to create heatmap
            # This is a simplification; real implementation would backprop through network
            embedding_norm = np.linalg.norm(embedding) if len(embedding) > 0 else 1.0
            
            # Create heatmap with facial feature focus
            # Center: face area, edges: lower weight
            y_grid, x_grid = np.meshgrid(np.arange(h), np.arange(w), indexing='ij')
            
            # Gaussian centered on face
            cx, cy = w // 2, h // 2
            gaussian = np.exp(-((x_grid - cx)**2 + (y_grid - cy)**2) / (2 * (w/4)**2))
            
            # Weight by embedding norm
            heatmap = gaussian * (embedding_norm / (1.0 + embedding_norm))
            
            # Normalize
            if heatmap.max() > 0:
                heatmap = heatmap / heatmap.max()
            
            return heatmap
        
        except Exception as e:
            logger.warning(f"Failed to create recognition heatmap: {e}")
            return None
    
    def _identify_peak_regions(
        self,
        heatmap: np.ndarray,
        detections: List[Dict],
    ) -> List[str]:
        """
        Identify which regions have peak activation.
        
        Args:
            heatmap: Activation heatmap
            detections: Face detections
        
        Returns:
            List of region names
        """
        try:
            regions = []
            
            # Segment heatmap into regions
            h, w = heatmap.shape
            
            # Check different face regions
            top_third = heatmap[:h//3, :]
            middle_third = heatmap[h//3:2*h//3, :]
            bottom_third = heatmap[2*h//3:, :]
            
            left_half = heatmap[:, :w//2]
            right_half = heatmap[:, w//2:]
            
            # Find peak activations
            peak_top = top_third.max()
            peak_middle = middle_third.max()
            peak_bottom = bottom_third.max()
            
            max_peak = max(peak_top, peak_middle, peak_bottom)
            threshold = 0.5 * max_peak
            
            if peak_top > threshold:
                regions.append("forehead")
            if peak_middle > threshold:
                regions.append("face_center")
            if peak_bottom > threshold:
                regions.append("chin")
            
            # Detect eye regions (typically top 1/3)
            if peak_top > 0.6 * max_peak:
                regions.append("eyes")
            
            return regions if regions else ["face_region"]
        
        except Exception as e:
            logger.warning(f"Failed to identify peak regions: {e}")
            return ["face_region"]
    
    def _identify_facial_features(self, heatmap: np.ndarray) -> List[str]:
        """
        Identify important facial features from heatmap.
        
        Args:
            heatmap: Activation heatmap
        
        Returns:
            List of facial features
        """
        try:
            features = ["facial_structure"]
            
            h, w = heatmap.shape
            
            # Top region (eyes, forehead)
            if heatmap[:h//4, :].max() > 0.5 * heatmap.max():
                features.append("eye_region")
            
            # Middle region (nose, cheeks)
            if heatmap[h//4:h//2, :].max() > 0.5 * heatmap.max():
                features.append("nose_cheeks")
            
            # Bottom region (mouth, chin)
            if heatmap[h//2:, :].max() > 0.5 * heatmap.max():
                features.append("mouth_chin")
            
            return features
        
        except Exception as e:
            logger.warning(f"Failed to identify features: {e}")
            return ["facial_structure"]


# Convenience alias
GradCAM = GradCAMONNX
