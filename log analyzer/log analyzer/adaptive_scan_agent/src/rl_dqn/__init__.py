"""Deep Q-Network experiment.

The dashboard may load one saved policy for an experimental ranking. Random
Forest remains the production recommendation. This package does not replace it.
"""

from rl_dqn.agent import DQNAgent, DQNConfig

__all__ = ["DQNAgent", "DQNConfig"]
