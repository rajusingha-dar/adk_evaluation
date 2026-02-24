# my_agent/__init__.py
# CRITICAL: ADK's EvaluationGenerator does `importlib.import_module(module_path)`
# and then accesses `agent_module.agent.root_agent`.
# This means your package must expose an `agent` sub-module that has `root_agent` on it.
# The import below makes that work.

from . import agent