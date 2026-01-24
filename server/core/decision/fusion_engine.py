"""
PHASE 4: Fusion Engine

Main decision fusion logic: combine signals and produce final decision.
Three-stage fusion: validation → hard gates → soft fusion → decision.
"""

import logging
import time
from typing import Optional, Tuple, Dict, List

import numpy as np

from .config import (
    LIVENESS_HARD_GATE,
    RECOGNITION_HARD_GATE,
    DEPTH_HARD_GATE,
    FUSION_WEIGHTS,
    MIN_ACCEPT_SCORE,
    ENABLE_DEPTH_ESTIMATION,
)
from .decision_record import Decision
from .signal_validator import SignalValidator

logger = logging.getLogger(__name__)


class DecisionFusionEngine:
    """
    Main decision fusion engine.
    
    Workflow:
    1. Validate signals (range, type)
    2. Apply hard gates (critical thresholds)
    3. Compute soft fusion (weighted combination)
    4. Make final decision (threshold-based)
    5. Generate traceability data
    """
    
    def __init__(self, config: Optional[Dict] = None):
        """
        Initialize fusion engine.
        
        Args:
            config: Optional config dict (overrides module defaults)
        """
        self.config = config or {}
        
        # Load configuration
        self.liveness_hard_gate = self.config.get('liveness_hard_gate', LIVENESS_HARD_GATE)
        self.recognition_hard_gate = self.config.get('recognition_hard_gate', RECOGNITION_HARD_GATE)
        self.depth_hard_gate = self.config.get('depth_hard_gate', DEPTH_HARD_GATE)
        self.fusion_weights = self.config.get('fusion_weights', FUSION_WEIGHTS)
        self.min_accept_score = self.config.get('min_accept_score', MIN_ACCEPT_SCORE)
        self.enable_depth = self.config.get('enable_depth_estimation', ENABLE_DEPTH_ESTIMATION)
        
        self.validator = SignalValidator()
    
    def make_decision(self,
                     recognition_score: float,
                     liveness_score: float,
                     depth_score: Optional[float] = None,
                     face_id: str = "") -> Decision:
        """
        Make final accept/reject decision.
        
        Args:
            recognition_score: Embedding similarity (0-1)
            liveness_score: Anti-spoof confidence (0-1)
            depth_score: Depth-based anti-spoof (0-1) if enabled
            face_id: Face identifier for tracking
        
        Returns:
            Decision object with full traceability
        """
        
        start_time = time.time()
        
        # Step 1: Validate signals
        is_valid, validation_errors = self.validator.validate_signals(
            recognition_score, liveness_score, depth_score
        )
        
        if not is_valid:
            logger.warning(f"Invalid signals for {face_id}: {validation_errors}")
            return self._make_rejection_decision(
                face_id,
                recognition_score,
                liveness_score,
                depth_score,
                f"Signal validation failed: {validation_errors[0]}",
                start_time
            )
        
        # Step 2: Apply hard gates
        gates_passed, gate_results, rejection_reasons = self._apply_hard_gates(
            recognition_score, liveness_score, depth_score
        )
        
        if not gates_passed:
            logger.info(f"Hard gate(s) failed for {face_id}: {rejection_reasons}")
            return self._make_rejection_decision(
                face_id,
                recognition_score,
                liveness_score,
                depth_score,
                "; ".join(rejection_reasons),
                start_time,
                gate_results,
                rejection_reasons
            )
        
        # Step 3: Compute soft fusion
        signals_available = self.validator.get_available_signals(
            recognition_score, liveness_score, depth_score
        )
        
        fused_score = self._compute_fused_score(
            recognition_score, liveness_score, depth_score, signals_available
        )
        
        # Step 4: Make final decision
        if fused_score >= self.min_accept_score:
            decision_type = "ACCEPT"
            decision_reason = f"Fused score {fused_score:.2%} >= threshold {self.min_accept_score:.2%}"
        else:
            decision_type = "REJECT"
            decision_reason = f"Fused score {fused_score:.2%} < threshold {self.min_accept_score:.2%}"
        
        # Step 5: Compute per-signal contributions
        per_signal_contribution = self._compute_contributions(
            recognition_score, liveness_score, depth_score, signals_available
        )
        
        # Create decision record
        decision = Decision(
            face_id=face_id,
            final_decision=decision_type,
            decision_confidence=fused_score,
            recognition_score=recognition_score,
            liveness_score=liveness_score,
            depth_score=depth_score,
            fused_score=fused_score,
            signal_weights=self.fusion_weights,
            gate_results=gate_results,
            decision_reason=decision_reason,
            rejection_reasons=[],
            per_signal_contribution=per_signal_contribution,
            computation_time_ms=(time.time() - start_time) * 1000,
        )
        
        logger.info(f"Decision for {face_id}: {decision}")
        
        return decision
    
    def _apply_hard_gates(self,
                         recognition: float,
                         liveness: float,
                         depth: Optional[float]) -> Tuple[bool, Dict[str, bool], List[str]]:
        """
        Apply hard gates (critical thresholds).
        
        Args:
            recognition, liveness, depth: Signal scores
        
        Returns:
            (all_gates_passed, gate_results_dict, rejection_reasons)
        
        Rationale:
            Hard gates implement critical safety rules:
            - Liveness < threshold → FAKE detected
            - Recognition < threshold → Wrong person
            - Depth < threshold → Likely 2D attack
            
            If ANY gate fails, reject immediately.
        """
        
        gate_results = {
            'liveness_gate': liveness >= self.liveness_hard_gate,
            'recognition_gate': recognition >= self.recognition_hard_gate,
            'depth_gate': True,  # Default: pass if disabled
        }
        
        rejection_reasons = []
        
        # Gate 1: Liveness
        if not gate_results['liveness_gate']:
            rejection_reasons.append(
                f"Liveness too low ({liveness:.2f} < {self.liveness_hard_gate})"
            )
        
        # Gate 2: Recognition
        if not gate_results['recognition_gate']:
            rejection_reasons.append(
                f"Recognition too low ({recognition:.2f} < {self.recognition_hard_gate})"
            )
        
        # Gate 3: Depth (if enabled)
        if self.enable_depth and depth is not None:
            gate_results['depth_gate'] = depth >= self.depth_hard_gate
            if not gate_results['depth_gate']:
                rejection_reasons.append(
                    f"Depth too low ({depth:.2f} < {self.depth_hard_gate})"
                )
        
        all_gates_passed = all(gate_results.values())
        
        return all_gates_passed, gate_results, rejection_reasons
    
    def _compute_fused_score(self,
                            recognition: float,
                            liveness: float,
                            depth: Optional[float],
                            signals_available: Dict[str, bool]) -> float:
        """
        Compute weighted fused score.
        
        Args:
            recognition, liveness, depth: Signal scores
            signals_available: Which signals are available
        
        Returns:
            Fused score (0-1)
        
        Rationale:
            Weighted combination of available signals.
            If depth unavailable, redistributes its weight.
            Final score directly comparable to acceptance threshold.
        """
        
        # Start with recognition + liveness
        weighted_sum = (
            self.fusion_weights['recognition'] * recognition +
            self.fusion_weights['liveness'] * liveness
        )
        
        total_weight = self.fusion_weights['recognition'] + self.fusion_weights['liveness']
        
        # Add depth if available
        if signals_available['depth'] and depth is not None:
            weighted_sum += self.fusion_weights['depth'] * depth
            total_weight += self.fusion_weights['depth']
        
        # Normalize to [0, 1]
        fused_score = weighted_sum / total_weight if total_weight > 0 else 0.5
        
        # Ensure bounded
        fused_score = float(np.clip(fused_score, 0.0, 1.0))
        
        return fused_score
    
    def _compute_contributions(self,
                              recognition: float,
                              liveness: float,
                              depth: Optional[float],
                              signals_available: Dict[str, bool]) -> Dict[str, float]:
        """
        Compute each signal's contribution to fused score.
        
        Args:
            recognition, liveness, depth: Signal scores
            signals_available: Which signals are available
        
        Returns:
            Dict mapping signal name to contribution (0-1)
        
        Rationale:
            Shows how much each signal contributed to final decision.
            Used for explainability and debugging.
        """
        
        contributions = {}
        
        # Compute normalized weights (in case depth unavailable)
        total_weight = self.fusion_weights['recognition'] + self.fusion_weights['liveness']
        if signals_available['depth'] and depth is not None:
            total_weight += self.fusion_weights['depth']
        
        # Per-signal contributions
        contributions['recognition'] = (
            (self.fusion_weights['recognition'] * recognition) / total_weight
            if total_weight > 0 else 0.0
        )
        
        contributions['liveness'] = (
            (self.fusion_weights['liveness'] * liveness) / total_weight
            if total_weight > 0 else 0.0
        )
        
        if signals_available['depth'] and depth is not None:
            contributions['depth'] = (
                (self.fusion_weights['depth'] * depth) / total_weight
                if total_weight > 0 else 0.0
            )
        
        return {k: float(v) for k, v in contributions.items()}
    
    def _make_rejection_decision(self,
                                face_id: str,
                                recognition: float,
                                liveness: float,
                                depth: Optional[float],
                                reason: str,
                                start_time: float,
                                gate_results: Optional[Dict] = None,
                                rejection_reasons: Optional[List] = None) -> Decision:
        """
        Helper to create rejection decision.
        
        Args:
            face_id: Face identifier
            recognition, liveness, depth: Signal scores
            reason: Rejection reason
            start_time: Start time for computation timing
            gate_results: Gate test results
            rejection_reasons: List of specific rejection reasons
        
        Returns:
            Decision with REJECT outcome
        """
        
        decision = Decision(
            face_id=face_id,
            final_decision="REJECT",
            decision_confidence=0.0,
            recognition_score=recognition,
            liveness_score=liveness,
            depth_score=depth,
            fused_score=0.0,
            signal_weights=self.fusion_weights,
            gate_results=gate_results or {},
            decision_reason=reason,
            rejection_reasons=rejection_reasons or [reason],
            per_signal_contribution={},
            computation_time_ms=(time.time() - start_time) * 1000,
        )
        
        return decision


# =====================================================
# GLOBAL INSTANCE
# =====================================================

_fusion_engine = None


def get_fusion_engine(config: Optional[Dict] = None) -> DecisionFusionEngine:
    """
    Get or create global fusion engine instance.
    
    Args:
        config: Optional configuration (for first creation)
    
    Returns:
        DecisionFusionEngine instance
    """
    global _fusion_engine
    
    if _fusion_engine is None:
        _fusion_engine = DecisionFusionEngine(config)
    
    return _fusion_engine
