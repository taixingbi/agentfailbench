from multiagentfailbench.orchestration.chain import ChainWorkflow, RunContext, WorkflowOutcome
from multiagentfailbench.orchestration.self_consistency import SelfConsistencyWorkflow
from multiagentfailbench.orchestration.termination import BudgetTracker, Limits, Terminate

Workflow = ChainWorkflow | SelfConsistencyWorkflow

__all__ = [
    "BudgetTracker",
    "ChainWorkflow",
    "Limits",
    "RunContext",
    "SelfConsistencyWorkflow",
    "Terminate",
    "Workflow",
    "WorkflowOutcome",
]
