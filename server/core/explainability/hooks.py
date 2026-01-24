"""
PHASE 3: Hook System for Explainability

Centralized hook registry allowing downstream modules to opt-in to
explanations without modifying core inference logic.

Usage:
    from core.explainability.hooks import ExplainabilityHooks
    
    # Register callbacks
    ExplainabilityHooks.register_liveness_hook(my_callback)
    
    # Trigger hooks during inference
    ExplainabilityHooks.trigger_liveness_hook(...)
"""

import logging
from typing import Callable, List, Optional, Dict, Any

logger = logging.getLogger(__name__)


class ExplainabilityHooks:
    """
    Central registry for explainability hooks.
    
    Allows clean separation: core inference code calls hooks,
    explainability module registers callbacks.
    """
    
    # Registered callbacks
    _liveness_hooks: List[Callable] = []
    _recognition_hooks: List[Callable] = []
    
    @classmethod
    def register_liveness_hook(cls, callback: Callable) -> None:
        """
        Register callback to receive liveness explanations.
        
        Callback signature:
            async def callback(explanation: Explanation) -> None:
                # Process liveness explanation
        
        Args:
            callback: Function to call after liveness inference
        """
        cls._liveness_hooks.append(callback)
        logger.debug(f"Registered liveness hook: {callback.__name__}")
    
    @classmethod
    def register_recognition_hook(cls, callback: Callable) -> None:
        """
        Register callback to receive recognition explanations.
        
        Callback signature:
            async def callback(explanation: Explanation) -> None:
                # Process recognition explanation
        
        Args:
            callback: Function to call after recognition inference
        """
        cls._recognition_hooks.append(callback)
        logger.debug(f"Registered recognition hook: {callback.__name__}")
    
    @classmethod
    def clear_hooks(cls) -> None:
        """Clear all registered hooks (for testing)."""
        cls._liveness_hooks.clear()
        cls._recognition_hooks.clear()
    
    @classmethod
    def trigger_liveness_hook(
        cls,
        face_id: str,
        image: Any,  # np.ndarray
        detections: List[Dict],
        liveness_scores: Any,  # np.ndarray
        track_data: Optional[Dict] = None,
    ) -> None:
        """
        Trigger liveness explanation generation.
        
        Called from LivenessDetector.detect_faces() after inference.
        
        Args:
            face_id: Unique face identifier (track ID)
            image: Original input image (BGR format)
            detections: Face detection results
            liveness_scores: Confidence scores from model
            track_data: Additional tracking data
        """
        if not cls._liveness_hooks:
            return  # No-op if no hooks registered
        
        try:
            # Import here to avoid circular imports
            from core.explainability.config import ENABLE_EXPLAINABILITY
            
            if not ENABLE_EXPLAINABILITY:
                return  # Disabled, skip
            
            # Generate explanations (will be lazy-loaded)
            explanations = _generate_liveness_explanations(
                face_id=face_id,
                image=image,
                detections=detections,
                liveness_scores=liveness_scores,
                track_data=track_data,
            )
            
            # Call all registered callbacks
            for explanation in explanations:
                for hook in cls._liveness_hooks:
                    try:
                        hook(explanation)
                    except Exception as e:
                        logger.error(f"Error in liveness hook {hook.__name__}: {e}")
                        # Continue with other hooks (fail gracefully)
        
        except Exception as e:
            logger.error(f"Error triggering liveness hook: {e}")
            # Fail gracefully - don't break inference
    
    @classmethod
    def trigger_recognition_hook(
        cls,
        face_id: str,
        aligned_face: Any,  # np.ndarray
        embedding: Any,  # np.ndarray
        match_confidence: float,
        matched_person_id: Optional[str] = None,
        track_data: Optional[Dict] = None,
    ) -> None:
        """
        Trigger recognition explanation generation.
        
        Called from FaceRecognizer.recognize() after embedding and matching.
        
        Args:
            face_id: Unique face identifier (track ID)
            aligned_face: Aligned face crop (preprocessed)
            embedding: Face embedding vector
            match_confidence: Similarity score to matched person
            matched_person_id: ID of matched person (if any)
            track_data: Additional tracking data
        """
        if not cls._recognition_hooks:
            return  # No-op if no hooks registered
        
        try:
            from core.explainability.config import ENABLE_EXPLAINABILITY
            
            if not ENABLE_EXPLAINABILITY:
                return  # Disabled, skip
            
            # Generate explanations
            explanations = _generate_recognition_explanations(
                face_id=face_id,
                aligned_face=aligned_face,
                embedding=embedding,
                match_confidence=match_confidence,
                matched_person_id=matched_person_id,
                track_data=track_data,
            )
            
            # Call all registered callbacks
            for explanation in explanations:
                for hook in cls._recognition_hooks:
                    try:
                        hook(explanation)
                    except Exception as e:
                        logger.error(f"Error in recognition hook {hook.__name__}: {e}")
                        # Continue with other hooks (fail gracefully)
        
        except Exception as e:
            logger.error(f"Error triggering recognition hook: {e}")
            # Fail gracefully - don't break inference


def _generate_liveness_explanations(
    face_id: str,
    image: Any,
    detections: List[Dict],
    liveness_scores: Any,
    track_data: Optional[Dict],
) -> List:
    """
    Generate explanations for liveness detection.
    
    Returns:
        List of Explanation objects
    """
    from core.explainability.config import LIVENESS_CONFIG, PERFORMANCE_CONFIG
    import time
    import logging
    
    logger = logging.getLogger(__name__)
    explanations = []
    
    try:
        start_time = time.time()
        
        # Generate Grad-CAM if enabled
        if LIVENESS_CONFIG.get("enable_gradcam", True):
            try:
                from core.explainability.gradcam import GradCAM
                from core.models.liveness_detector.detector import _global_liveness_detector
                
                if _global_liveness_detector is not None:
                    cam = GradCAM(_global_liveness_detector)
                    explanation = cam.explain_detection(
                        face_id=face_id,
                        image=image,
                        detections=detections,
                        liveness_scores=liveness_scores,
                    )
                    if explanation:
                        explanations.append(explanation)
            except Exception as e:
                if not PERFORMANCE_CONFIG.get("fail_gracefully", True):
                    raise
                logger.debug(f"Failed to generate Grad-CAM for liveness: {e}")
        
        end_time = time.time()
        
        if PERFORMANCE_CONFIG.get("verbose_logging"):
            logger.debug(f"Generated {len(explanations)} liveness explanations in {(end_time-start_time)*1000:.1f}ms")
    
    except Exception as e:
        if not PERFORMANCE_CONFIG.get("fail_gracefully", True):
            raise
        logger.error(f"Error generating liveness explanations: {e}")
    
    return explanations


def _generate_recognition_explanations(
    face_id: str,
    aligned_face: Any,
    embedding: Any,
    match_confidence: float,
    matched_person_id: Optional[str],
    track_data: Optional[Dict],
) -> List:
    """
    Generate explanations for face recognition.
    
    Returns:
        List of Explanation objects
    """
    from core.explainability.config import RECOGNITION_CONFIG, PERFORMANCE_CONFIG
    import time
    import logging
    
    logger = logging.getLogger(__name__)
    explanations = []
    
    try:
        start_time = time.time()
        
        # Generate Grad-CAM if enabled
        if RECOGNITION_CONFIG.get("enable_gradcam", True):
            try:
                from core.explainability.gradcam import GradCAM
                from core.models.face_recognizer.recognizer import _global_face_recognizer
                
                if _global_face_recognizer is not None:
                    cam = GradCAM(_global_face_recognizer)
                    explanation = cam.explain_recognition(
                        face_id=face_id,
                        aligned_face=aligned_face,
                        embedding=embedding,
                        match_confidence=match_confidence,
                        matched_person_id=matched_person_id,
                    )
                    if explanation:
                        explanations.append(explanation)
            except Exception as e:
                if not PERFORMANCE_CONFIG.get("fail_gracefully", True):
                    raise
                logger.debug(f"Failed to generate Grad-CAM for recognition: {e}")
        
        end_time = time.time()
        
        if PERFORMANCE_CONFIG.get("verbose_logging"):
            logger.debug(f"Generated {len(explanations)} recognition explanations in {(end_time-start_time)*1000:.1f}ms")
    
    except Exception as e:
        if not PERFORMANCE_CONFIG.get("fail_gracefully", True):
            raise
        logger.error(f"Error generating recognition explanations: {e}")
    
    return explanations
