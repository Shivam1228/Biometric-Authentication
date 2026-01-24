"""
PHASE 4: Decision Record

Data model for final accept/reject decision with full traceability.
"""

import json
import logging
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class Decision:
    """
    Final accept/reject decision with complete traceability.
    
    All fields are JSON-serializable.
    Designed for logging, storage, and explainability.
    """
    
    # Identity
    face_id: str                        # Face/person identifier
    
    # Decision outcome
    final_decision: str                 # "ACCEPT" or "REJECT"
    decision_confidence: float          # 0-1 overall confidence
    
    # Individual signal scores
    recognition_score: float            # 0-1 identity similarity
    liveness_score: float               # 0-1 anti-spoof confidence
    depth_score: Optional[float] = None # 0-1 3D anti-spoof (if enabled)
    
    # Fusion details
    fused_score: float = 0.0            # 0-1 weighted combination
    signal_weights: Dict[str, float] = field(default_factory=dict)
    
    # Gate results (which hard gates passed/failed)
    gate_results: Dict[str, bool] = field(default_factory=dict)
    
    # Traceability
    decision_reason: str = ""           # Why accepted/rejected
    rejection_reasons: List[str] = field(default_factory=list)  # Specific failures
    per_signal_contribution: Dict[str, float] = field(default_factory=dict)  # Each signal's impact
    
    # Metadata
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())
    computation_time_ms: float = 0.0
    
    # Additional context
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        """Convert to JSON-serializable dictionary"""
        return {
            'face_id': self.face_id,
            'final_decision': self.final_decision,
            'decision_confidence': float(self.decision_confidence),
            'recognition_score': float(self.recognition_score),
            'liveness_score': float(self.liveness_score),
            'depth_score': float(self.depth_score) if self.depth_score is not None else None,
            'fused_score': float(self.fused_score),
            'signal_weights': {k: float(v) for k, v in self.signal_weights.items()},
            'gate_results': self.gate_results,
            'decision_reason': self.decision_reason,
            'rejection_reasons': self.rejection_reasons,
            'per_signal_contribution': {k: float(v) for k, v in self.per_signal_contribution.items()},
            'timestamp': self.timestamp,
            'computation_time_ms': float(self.computation_time_ms),
            'metadata': self.metadata,
        }
    
    def to_json(self) -> str:
        """Convert to JSON string"""
        return json.dumps(self.to_dict(), indent=2)
    
    def save(self, path: str) -> bool:
        """
        Save decision to JSON file.
        
        Args:
            path: File path to save to
        
        Returns:
            True if successful, False otherwise
        """
        try:
            with open(path, 'w') as f:
                f.write(self.to_json())
            logger.debug(f"Saved decision to {path}")
            return True
        except Exception as e:
            logger.error(f"Failed to save decision to {path}: {e}")
            return False
    
    def __str__(self) -> str:
        """Human-readable decision summary"""
        summary = f"{self.final_decision}: {self.face_id} (conf={self.decision_confidence:.2%})"
        
        if self.rejection_reasons:
            summary += f" - {'; '.join(self.rejection_reasons)}"
        
        return summary
