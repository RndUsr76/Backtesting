import numpy as np
from .models import TriggerRule

class SignalGenerator:
    @staticmethod
    def generate_signals(values: np.ndarray, rule: TriggerRule) -> np.ndarray:
        """
        Convert indicator/pattern values into boolean entry signals.
        """
        if rule == TriggerRule.POSITIVE:
            return values > 0
        elif rule == TriggerRule.NEGATIVE:
            return values < 0
        elif rule == TriggerRule.NONZERO:
            return values != 0
        else:
            raise ValueError(f"Unknown trigger rule: {rule}")

    @staticmethod
    def generate_directional_signals(values: np.ndarray, rule: TriggerRule):
        """Returns (long_signals, short_signals) boolean arrays."""
        if rule == TriggerRule.POSITIVE:
            return values > 0, values < 0
        elif rule == TriggerRule.NEGATIVE:
            return values < 0, values > 0
        elif rule == TriggerRule.NONZERO:
            return values > 0, values < 0
        else:
            raise ValueError(f"Unknown trigger rule: {rule}")
