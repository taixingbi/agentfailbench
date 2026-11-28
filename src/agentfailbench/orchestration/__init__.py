from agentfailbench.orchestration.chain import ChainWorkflow, RunContext, WorkflowOutcome
from agentfailbench.orchestration.self_consistency import SelfConsistencyWorkflow
from agentfailbench.orchestration.termination import BudgetTracker, Limits, Terminate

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
