"""
PHASE 4: Depth ROI Handler

Handle face ROI extraction, preprocessing, and depth map mapping.
Links between detector output (Phase 2) and depth inference (Phase 4).
"""

import numpy as np
import logging
from typing import Optional, Tuple
from cv2 import resize, INTER_LINEAR, INTER_AREA

logger = logging.getLogger(__name__)


class DepthROIHandler:
    """
    Manages face ROI preprocessing for depth estimation.
    
    Responsibilities:
    - Extract face ROI from original image
    - Resize to MiDaS input size
    - Track transformation (for mapping back)
    - Validate ROI quality
    """
    
    def __init__(self, midas_input_size: int = 256, 
                 roi_padding_percent: int = 10):
        """
        Initialize ROI handler.
        
        Args:
            midas_input_size: MiDaS input resolution (e.g., 256)
            roi_padding_percent: % padding around face bbox
        """
        self.midas_input_size = midas_input_size
        self.roi_padding_percent = roi_padding_percent
        
        # Track last transformation for mapping back
        self.last_transform = None
    
    def extract_and_preprocess(self, image: np.ndarray,
                              face_bbox: Tuple[int, int, int, int]) -> Optional[Tuple[np.ndarray, dict]]:
        """
        Extract face ROI from image and preprocess for MiDaS.
        
        Args:
            image: Original image (H, W, C) in BGR or RGB
            face_bbox: Face bounding box (x1, y1, x2, y2) in image space
        
        Returns:
            (preprocessed_roi, transform_info) or None if invalid
            
            preprocessed_roi: Ready for MiDaS (256x256)
            transform_info: Data to map depth back to original space
        
        Rationale:
            MiDaS expects 256x256 input. We need to:
            1. Extract ROI with padding
            2. Resize to 256x256
            3. Track transformation to map depth back
        """
        
        if image is None or image.size == 0:
            logger.warning("Invalid image for ROI extraction")
            return None
        
        if face_bbox is None:
            logger.warning("No face bbox provided")
            return None
        
        h_img, w_img = image.shape[:2]
        x1, y1, x2, y2 = face_bbox
        
        # Add padding around face
        pad_x = int((x2 - x1) * self.roi_padding_percent / 100)
        pad_y = int((y2 - y1) * self.roi_padding_percent / 100)
        
        x1_padded = max(0, x1 - pad_x)
        y1_padded = max(0, y1 - pad_y)
        x2_padded = min(w_img, x2 + pad_x)
        y2_padded = min(h_img, y2 + pad_y)
        
        # Validate ROI
        roi_w = x2_padded - x1_padded
        roi_h = y2_padded - y1_padded
        
        if roi_w <= 0 or roi_h <= 0:
            logger.warning(f"Invalid ROI dimensions: {roi_w}x{roi_h}")
            return None
        
        # Extract ROI
        roi_image = image[y1_padded:y2_padded, x1_padded:x2_padded]
        
        # Resize to MiDaS input size
        roi_resized = resize(roi_image, 
                            (self.midas_input_size, self.midas_input_size),
                            interpolation=INTER_LINEAR)
        
        # Convert to float32 if needed
        if roi_resized.dtype != np.float32:
            roi_resized = roi_resized.astype(np.float32) / 255.0
        
        # Track transformation
        transform_info = {
            'original_bbox': face_bbox,
            'padded_bbox': (x1_padded, y1_padded, x2_padded, y2_padded),
            'roi_shape': roi_image.shape,
            'image_shape': image.shape[:2],
            'scale_x': self.midas_input_size / roi_w,
            'scale_y': self.midas_input_size / roi_h,
            'offset_x': x1_padded,
            'offset_y': y1_padded,
        }
        
        self.last_transform = transform_info
        
        return roi_resized, transform_info
    
    def map_depth_to_image_space(self, depth_roi: np.ndarray,
                                 transform_info: dict) -> Optional[np.ndarray]:
        """
        Map depth from MiDaS space back to original image space.
        
        Args:
            depth_roi: Depth map in MiDaS space (256x256)
            transform_info: Transformation metadata from extract_and_preprocess
        
        Returns:
            Depth map in original image space, or None if invalid
        
        Rationale:
            Need to map back to original image for visualization
            and spatial reasoning.
        """
        
        if depth_roi is None or transform_info is None:
            return None
        
        # Resize back to ROI size
        roi_h, roi_w = transform_info['roi_shape'][:2]
        
        depth_roi_resized = resize(depth_roi,
                                   (roi_w, roi_h),
                                   interpolation=INTER_LINEAR)
        
        # Create full image-sized depth (pad with zeros)
        img_h, img_w = transform_info['image_shape']
        depth_full = np.zeros((img_h, img_w), dtype=np.float32)
        
        x1, y1, x2, y2 = transform_info['padded_bbox']
        depth_full[y1:y2, x1:x2] = depth_roi_resized
        
        return depth_full
    
    def extract_roi_depth_in_image_space(self, 
                                        depth_full: np.ndarray,
                                        face_bbox: Tuple[int, int, int, int]) -> Optional[np.ndarray]:
        """
        Extract depth values exactly within original face bbox.
        
        Args:
            depth_full: Full-size depth map (from map_depth_to_image_space)
            face_bbox: Original face bbox (x1, y1, x2, y2)
        
        Returns:
            Depth values in face bbox, or None if invalid
        
        Rationale:
            For feature extraction, we want depth exactly within
            the detected face region (not padded version).
        """
        
        if depth_full is None or face_bbox is None:
            return None
        
        x1, y1, x2, y2 = face_bbox
        
        # Validate bounds
        h, w = depth_full.shape[:2]
        if x1 < 0 or y1 < 0 or x2 > w or y2 > h:
            logger.warning(f"Face bbox {face_bbox} out of bounds {depth_full.shape}")
            return None
        
        roi_depth = depth_full[y1:y2, x1:x2]
        
        if roi_depth.size == 0:
            return None
        
        return roi_depth


# =====================================================
# CONVENIENCE FUNCTION
# =====================================================

def create_roi_handler(midas_input_size: int = 256) -> DepthROIHandler:
    """
    Factory function to create DepthROIHandler.
    
    Args:
        midas_input_size: MiDaS input resolution
    
    Returns:
        DepthROIHandler instance
    """
    return DepthROIHandler(midas_input_size=midas_input_size)
