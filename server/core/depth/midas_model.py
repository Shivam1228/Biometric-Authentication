"""
PHASE 4: MiDaS Model Wrapper

Lazy-loaded MiDaS model for monocular depth estimation.
Handles model initialization, inference, and error handling.
"""

import numpy as np
import logging
from typing import Optional
import time

# Torch is imported lazily to avoid breaking imports if torch not installed

logger = logging.getLogger(__name__)


class MiDaSModel:
    """
    Wrapper around MiDaS depth estimation model.
    
    Features:
    - Lazy loading (only load if used)
    - GPU/CPU support
    - Error handling and fallback
    - Inference timing
    """
    
    _instance = None  # Singleton instance
    
    def __new__(cls):
        """Singleton pattern - reuse same model instance"""
        if cls._instance is None:
            cls._instance = super(MiDaSModel, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        """Initialize (only once due to singleton)"""
        if self._initialized:
            return
        
        self.model = None
        self.device = None
        self.input_size = None
        self.load_attempted = False
        self._initialized = True
    
    def initialize(self, model_type: str = 'midas_small',
                   device: str = 'cpu',
                   input_size: int = 256) -> bool:
        """
        Load MiDaS model.
        
        Args:
            model_type: 'midas_small', 'midas', 'midas_large'
            device: 'cpu' or 'cuda'
            input_size: Input resolution (256, 384, 512)
        
        Returns:
            True if successful, False otherwise
        
        Rationale:
            Lazy loading defers model download/initialization
            until depth estimation is actually enabled.
            Speeds up startup.
        """
        
        if self.model is not None:
            return True  # Already loaded
        
        self.load_attempted = True
        
        try:
            logger.info(f"Loading MiDaS model ({model_type}) on {device}...")
            
            # Import torch here (lazy import)
            try:
                import torch
            except ImportError:
                logger.error("PyTorch required for depth estimation (pip install torch)")
                return False
            
            # Import here to avoid dependency if depth disabled
            try:
                import cv2
            except ImportError:
                logger.error("OpenCV required for depth estimation")
                return False
            
            # Load model from torch hub
            # Note: torch.hub requires internet connectivity on first run
            self.model = torch.hub.load(
                'intel-isl/MiDaS',
                model_type,
                pretrained=True,
                trust_repo=True
            )
            
            # Check device availability
            if device == 'cuda' and not torch.cuda.is_available():
                logger.warning("CUDA not available, falling back to CPU")
                device = 'cpu'
            
            self.device = torch.device(device)
            self.model.to(self.device)
            self.model.eval()
            self.input_size = input_size
            
            logger.info(f"✓ MiDaS model loaded on {device}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to load MiDaS model: {e}")
            self.model = None
            return False
    
    def infer(self, image: np.ndarray) -> Optional[np.ndarray]:
        """
        Run depth estimation on image.
        
        Args:
            image: Input image (H, W, C) as float32 in [0, 1]
        
        Returns:
            Depth map (H, W) or None if inference fails
        
        Rationale:
            Returns inverse depth (farther = smaller value).
            This is standard MiDaS output.
        """
        
        if self.model is None:
            logger.warning("MiDaS model not initialized")
            return None
        
        if image is None or image.size == 0:
            logger.warning("Invalid image for depth inference")
            return None
        
        try:
            # Import torch here (lazy)
            import torch
            
            # Ensure image is float32 in [0, 1]
            if image.dtype != np.float32:
                image = image.astype(np.float32)
            
            if image.max() > 1.5:  # Probably [0, 255]
                image = image / 255.0
            
            # Convert to torch tensor
            if len(image.shape) == 3 and image.shape[2] == 3:
                # BGR -> RGB if needed
                if np.mean(image[:, :, 2]) > np.mean(image[:, :, 0]):
                    # Looks like BGR, convert to RGB
                    image = image[:, :, ::-1]
                
                # HWC -> CHW
                image_tensor = torch.from_numpy(image.transpose(2, 0, 1)).float()
            else:
                logger.warning(f"Unexpected image shape: {image.shape}")
                return None
            
            # Add batch dimension
            image_tensor = image_tensor.unsqueeze(0).to(self.device)
            
            # Inference
            start_time = time.time()
            with torch.no_grad():
                depth = self.model(image_tensor)
            inference_time = (time.time() - start_time) * 1000  # ms
            
            logger.debug(f"Depth inference took {inference_time:.1f}ms")
            
            # Remove batch dimension and move to numpy
            depth_np = depth.squeeze(0).cpu().numpy()
            
            return depth_np
            
        except ImportError:
            logger.error("PyTorch not available for depth inference")
            return None
        except Exception as e:
            logger.error(f"Depth inference failed: {e}")
            return None
    
    def is_ready(self) -> bool:
        """Check if model is loaded and ready"""
        return self.model is not None
    
    def unload(self):
        """Unload model from memory"""
        if self.model is not None:
            self.model = None
            try:
                import torch
                torch.cuda.empty_cache() if torch.cuda.is_available() else None
            except ImportError:
                pass
            logger.info("MiDaS model unloaded")


# =====================================================
# GLOBAL INSTANCE
# =====================================================

_midas_instance = None


def get_midas_model() -> MiDaSModel:
    """
    Get singleton MiDaS model instance.
    
    Returns:
        MiDaSModel instance
    
    Rationale:
        Ensures only one model is loaded in memory.
    """
    global _midas_instance
    if _midas_instance is None:
        _midas_instance = MiDaSModel()
    return _midas_instance


def initialize_midas(model_type: str = 'midas_small',
                     device: str = 'cpu',
                     input_size: int = 256) -> bool:
    """
    Initialize global MiDaS model.
    
    Args:
        model_type: MiDaS model variant
        device: 'cpu' or 'cuda'
        input_size: Input resolution
    
    Returns:
        True if successful
    """
    model = get_midas_model()
    return model.initialize(model_type, device, input_size)


def run_depth_inference(image: np.ndarray) -> Optional[np.ndarray]:
    """
    Run depth inference on image.
    
    Args:
        image: Input image
    
    Returns:
        Depth map or None
    """
    model = get_midas_model()
    return model.infer(image)
