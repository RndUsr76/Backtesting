import pytest
import numpy as np
from src.engine.signals import SignalGenerator
from src.engine.models import TriggerRule

def test_signal_generator():
    values = np.array([-100, 0, 100, 0, 50])
    
    pos_signals = SignalGenerator.generate_signals(values, TriggerRule.POSITIVE)
    assert np.array_equal(pos_signals, [False, False, True, False, True])
    
    neg_signals = SignalGenerator.generate_signals(values, TriggerRule.NEGATIVE)
    assert np.array_equal(neg_signals, [True, False, False, False, False])
    
    nonzero_signals = SignalGenerator.generate_signals(values, TriggerRule.NONZERO)
    assert np.array_equal(nonzero_signals, [True, False, True, False, True])
