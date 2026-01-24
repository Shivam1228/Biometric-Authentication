"""
PHASE 4: Signal Validator

Validate input signals before fusion.
"""

import logging
from typing import Tuple, List

logger = logging.getLogger(__name__)


class SignalValidator:
    """
    Validate signal ranges and quality before fusion.
    
    Ensures all signals are in expected range [0, 1].
    """
    
    @staticmethod
    def validate_signals(recognition: float,
                        liveness: float,
                        depth: float = None) -> Tuple[bool, List[str]]:
        """
        Validate all input signals.
        
        Args:
            recognition: Embedding similarity score (0-1)
            liveness: Anti-spoof confidence (0-1)
            depth: Depth-based anti-spoof score (0-1) if enabled
        
        Returns:
            (is_valid, error_messages)
            is_valid: True if all signals in valid range
            error_messages: List of validation errors (empty if valid)
        
        Rationale:
            Early validation prevents bad signals from propagating.
            Clear error messages help with debugging.
        """
        
        errors = []
        
        # Check recognition
        if not isinstance(recognition, (int, float)):
            errors.append(f"recognition must be numeric, got {type(recognition)}")
        elif not (0 <= recognition <= 1):
            errors.append(f"recognition out of range [0,1]: {recognition}")
        
        # Check liveness
        if not isinstance(liveness, (int, float)):
            errors.append(f"liveness must be numeric, got {type(liveness)}")
        elif not (0 <= liveness <= 1):
            errors.append(f"liveness out of range [0,1]: {liveness}")
        
        # Check depth (optional)
        if depth is not None:
            if not isinstance(depth, (int, float)):
                errors.append(f"depth must be numeric, got {type(depth)}")
            elif not (0 <= depth <= 1):
                errors.append(f"depth out of range [0,1]: {depth}")
        
        is_valid = len(errors) == 0
        
        if not is_valid:
            for error in errors:
                logger.warning(f"Signal validation failed: {error}")
        
        return is_valid, errors
    
    @staticmethod
    def get_available_signals(recognition: float,
                             liveness: float,
                             depth: float = None) -> dict:
        """
        Determine which signals are available.
        
        Args:
            recognition: Recognition score (always available)
            liveness: Liveness score (always available)
            depth: Depth score (optional)
        
        Returns:
            Dict with signal availability:
            {
                'recognition': True,
                'liveness': True,
                'depth': True/False
            }
        """
        
        return {
            'recognition': recognition is not None,
            'liveness': liveness is not None,
            'depth': depth is not None,
        }
