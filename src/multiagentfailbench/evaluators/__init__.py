"""Independent evaluation. The ONLY package allowed to load References.

`tests/research/test_isolation.py` enforces that agents/, orchestration/ and models/ never import
from this package.
"""

from multiagentfailbench.evaluators.reference_store import ReferenceStore
from multiagentfailbench.evaluators.registry import EVALUATORS, evaluate

__all__ = ["EVALUATORS", "ReferenceStore", "evaluate"]
