

# tests/test_agent.py — UPDATED (fixed API + logging added)
#
# KEY FIXES vs original:
#   1. Removed `config_file_path` arg — does not exist in AgentEvaluator.evaluate()
#      ADK auto-discovers test_config.json from the same folder as the .test.json file
#   2. Added `num_runs=1` for speed (default is 2)
#   3. Wrapped every test with EvalLogger for structured log output
#   4. Integration test uses evaluate_eval_set() directly to pass eval_config explicitly
#
# Run commands:
#   pytest tests/ -m unit -v                           # all unit tests
#   pytest tests/ -m integration -v                    # all integration tests
#   pytest tests/test_agent.py::test_basic_intent -v   # single test

import os
import pytest

from tests.eval_logger import EvalLogger

# ─── Paths ────────────────────────────────────────────────────────────────────
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
UNIT_DIR = os.path.join(TESTS_DIR, "unit")
INTEGRATION_DIR = os.path.join(TESTS_DIR, "integration")
AGENT_MODULE = "my_agent"

# ─── Safe import with helpful error ───────────────────────────────────────────
try:
    from google.adk.evaluation.agent_evaluator import AgentEvaluator
except ImportError:
    pytest.exit(
        "\n\n❌ google-adk[eval] is not installed.\n"
        "   Run:  uv add 'google-adk[eval]'\n",
        returncode=1,
    )


# ══════════════════════════════════════════════════════════════════════════════
# UNIT TESTS
# ══════════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
@pytest.mark.unit
async def test_basic_intent():
    """
    Unit Test: Basic intent detection.
    Verifies the agent identifies weather intents and calls get_weather
    with the correct city argument.

    Test data : tests/unit/test_basic_intent.test.json
    Config    : tests/unit/test_config.json  ← auto-discovered by ADK
    Covers    : weather queries for Singapore and London
    """
    async with EvalLogger("test_basic_intent", "unit") as logger:
        await logger.run(
            AgentEvaluator.evaluate(
                agent_module=AGENT_MODULE,
                eval_dataset_file_path_or_dir=os.path.join(
                    UNIT_DIR, "test_basic_intent.test.json"
                ),
                num_runs=1,
                print_detailed_results=True,
            )
        )


@pytest.mark.asyncio
@pytest.mark.unit
async def test_tool_routing():
    """
    Unit Test: Tool routing accuracy.
    Verifies correct tool selection (calculate vs get_product_info) with
    the right arguments per intent.

    Test data : tests/unit/test_tool_routing.test.json
    Config    : tests/unit/test_config.json  ← auto-discovered by ADK
    Covers    : addition, multiplication, product lookup
    """
    async with EvalLogger("test_tool_routing", "unit") as logger:
        await logger.run(
            AgentEvaluator.evaluate(
                agent_module=AGENT_MODULE,
                eval_dataset_file_path_or_dir=os.path.join(
                    UNIT_DIR, "test_tool_routing.test.json"
                ),
                num_runs=1,
                print_detailed_results=True,
            )
        )


@pytest.mark.asyncio
@pytest.mark.unit
async def test_edge_case_handling():
    """
    Unit Test: Edge case handling.
    Verifies the agent calls the right tool even when it returns an error.
    tool_trajectory_avg_score should still be 1.0 — the tool IS called correctly.

    Test data : tests/unit/test_edge_case_empty.test.json
    Config    : tests/unit/test_config.json  ← auto-discovered by ADK
    """
    async with EvalLogger("test_edge_case_handling", "unit") as logger:
        await logger.run(
            AgentEvaluator.evaluate(
                agent_module=AGENT_MODULE,
                eval_dataset_file_path_or_dir=os.path.join(
                    UNIT_DIR, "test_edge_case_empty.test.json"
                ),
                num_runs=1,
                print_detailed_results=True,
            )
        )


@pytest.mark.asyncio
@pytest.mark.unit
async def test_multi_turn_context():
    """
    Unit Test: Multi-turn conversation context.
    Verifies the agent switches tools correctly across turns in one session.

    Test data : tests/unit/test_multi_turn_context.test.json
    Config    : tests/unit/test_config.json  ← auto-discovered by ADK
    """
    async with EvalLogger("test_multi_turn_context", "unit") as logger:
        await logger.run(
            AgentEvaluator.evaluate(
                agent_module=AGENT_MODULE,
                eval_dataset_file_path_or_dir=os.path.join(
                    UNIT_DIR, "test_multi_turn_context.test.json"
                ),
                num_runs=1,
                print_detailed_results=True,
            )
        )


@pytest.mark.asyncio
@pytest.mark.unit
async def test_entire_unit_suite():
    """
    Unit Test: Run ALL .test.json files in tests/unit/ at once.
    ADK discovers every *.test.json in the folder and auto-picks test_config.json.
    """
    async with EvalLogger("test_entire_unit_suite", "unit") as logger:
        await logger.run(
            AgentEvaluator.evaluate(
                agent_module=AGENT_MODULE,
                eval_dataset_file_path_or_dir=UNIT_DIR,
                num_runs=1,
                print_detailed_results=True,
            )
        )


# ══════════════════════════════════════════════════════════════════════════════
# INTEGRATION TESTS
# ══════════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
@pytest.mark.integration
async def test_full_workflow_integration():
    """
    Integration Test: Full end-to-end workflow validation.

    NOTE: For .evalset.json files, ADK's evaluate() does NOT auto-discover
    config — we call evaluate_eval_set() directly to pass eval_config explicitly.

    Sessions:
      01 — Multi-city weather + temperature comparison
      02 — Product lookup + cost calculation + stock check
      03 — Multi-product comparison + price difference

    Test data : tests/integration/full_workflow.evalset.json
    Config    : tests/integration/eval_config.json
    """
    from google.adk.evaluation.eval_config import get_evaluation_criteria_or_default

    eval_set_file = os.path.join(INTEGRATION_DIR, "full_workflow.evalset.json")
    eval_config_file = os.path.join(INTEGRATION_DIR, "eval_config.json")
    eval_config = get_evaluation_criteria_or_default(eval_config_file)
    eval_set = AgentEvaluator._load_eval_set_from_file(
        eval_set_file,
        eval_config=eval_config,
        initial_session=None,
    )

    async with EvalLogger("test_full_workflow_integration", "integration") as logger:
        await logger.run(
            AgentEvaluator.evaluate_eval_set(
                agent_module=AGENT_MODULE,
                eval_set=eval_set,
                eval_config=eval_config,
                num_runs=1,
                print_detailed_results=True,
            )
        )




# # tests/test_agent.py
# # This is the main pytest test file. Each function is one test category.
# # Run all:            pytest tests/
# # Run unit only:      pytest tests/ -m unit
# # Run integration:    pytest tests/ -m integration
# # Run one test:       pytest tests/ -k "test_basic_intent"
# # Verbose output:     pytest tests/ -v

# import os
# import pytest
# from google.adk.evaluation.agent_evaluator import AgentEvaluator

# # ─── Pull paths from conftest fixtures ────────────────────────────────────────
# # conftest.py defines AGENT_MODULE, UNIT_DIR, INTEGRATION_DIR as fixtures.
# # We also use the module-level constants directly for clarity.

# TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
# UNIT_DIR = os.path.join(TESTS_DIR, "unit")
# INTEGRATION_DIR = os.path.join(TESTS_DIR, "integration")
# AGENT_MODULE = "my_agent"


# # ══════════════════════════════════════════════════════════════════════════════
# # UNIT TESTS
# # Each test function maps to one .test.json file.
# # These run fast and test one specific behaviour each.
# # ══════════════════════════════════════════════════════════════════════════════

# @pytest.mark.asyncio
# @pytest.mark.unit
# async def test_basic_intent():
#     """
#     Unit Test: Basic intent detection.
#     Verifies that the agent correctly identifies weather-related intents
#     and calls get_weather with the right city argument.
    
#     Test data: tests/unit/test_basic_intent.test.json
#     Covers: weather queries for Singapore and London
#     """
#     await AgentEvaluator.evaluate(
#         agent_module=AGENT_MODULE,
#         eval_dataset_file_path_or_dir=os.path.join(UNIT_DIR, "test_basic_intent.test.json"),
#         # config_file_path is optional — if omitted, ADK uses default thresholds:
#         #   tool_trajectory_avg_score: 1.0
#         #   response_match_score: 0.8
#         # We pass our custom config to use a more lenient response threshold.
#         config_file_path=os.path.join(UNIT_DIR, "test_config.json"),
#     )


# @pytest.mark.asyncio
# @pytest.mark.unit
# async def test_tool_routing():
#     """
#     Unit Test: Tool routing accuracy.
#     Verifies that the agent routes to the correct tool (calculate vs get_product_info)
#     based on the user's intent, with the right arguments.
    
#     Test data: tests/unit/test_tool_routing.test.json
#     Covers: addition, multiplication, product lookup
#     """
#     await AgentEvaluator.evaluate(
#         agent_module=AGENT_MODULE,
#         eval_dataset_file_path_or_dir=os.path.join(UNIT_DIR, "test_tool_routing.test.json"),
#         config_file_path=os.path.join(UNIT_DIR, "test_config.json"),
#     )


# @pytest.mark.asyncio
# @pytest.mark.unit
# async def test_edge_case_handling():
#     """
#     Unit Test: Edge case and error handling.
#     Verifies that the agent still calls the right tool even when the tool
#     returns an error (unknown city, missing product), and responds gracefully.
    
#     Test data: tests/unit/test_edge_case_empty.test.json
#     Covers: unknown city weather query, product not found
    
#     NOTE: trajectory score should still be 1.0 (tool IS called correctly),
#     even though the tool returns an error response.
#     """
#     await AgentEvaluator.evaluate(
#         agent_module=AGENT_MODULE,
#         eval_dataset_file_path_or_dir=os.path.join(UNIT_DIR, "test_edge_case_empty.test.json"),
#         config_file_path=os.path.join(UNIT_DIR, "test_config.json"),
#     )


# @pytest.mark.asyncio
# @pytest.mark.unit
# async def test_multi_turn_context():
#     """
#     Unit Test: Multi-turn conversation context.
#     Verifies that the agent handles a conversation with multiple turns correctly,
#     switching between different tools as the user's intent changes across turns.
    
#     Test data: tests/unit/test_multi_turn_context.test.json
#     Covers: weather query followed by calculation in same session
#     """
#     await AgentEvaluator.evaluate(
#         agent_module=AGENT_MODULE,
#         eval_dataset_file_path_or_dir=os.path.join(UNIT_DIR, "test_multi_turn_context.test.json"),
#         config_file_path=os.path.join(UNIT_DIR, "test_config.json"),
#     )


# @pytest.mark.asyncio
# @pytest.mark.unit
# async def test_entire_unit_suite():
#     """
#     Unit Test: Run ALL unit tests in the unit directory at once.
    
#     When you pass a directory path instead of a file path, ADK automatically
#     discovers all *.test.json files in that directory and runs them all.
#     It also looks for a test_config.json in the same directory and uses it.
    
#     This is the most convenient way to run everything — one call handles all files.
#     """
#     await AgentEvaluator.evaluate(
#         agent_module=AGENT_MODULE,
#         # Pass the directory — ADK discovers all .test.json files automatically
#         eval_dataset_file_path_or_dir=UNIT_DIR,
#     )


# # ══════════════════════════════════════════════════════════════════════════════
# # INTEGRATION TESTS
# # These run the full workflow eval set with multiple complex sessions.
# # Takes longer than unit tests. Run before merging / before deployment.
# # ══════════════════════════════════════════════════════════════════════════════

# @pytest.mark.asyncio
# @pytest.mark.integration
# async def test_full_workflow_integration():
#     """
#     Integration Test: Full end-to-end workflow validation.
    
#     Runs the complete eval set which includes:
#     - Session 01: Multi-city weather queries + temperature comparison calculation
#     - Session 02: Product lookup + cost calculation + stock check
#     - Session 03: Multi-product comparison + price difference calculation
    
#     This test validates that the agent correctly handles realistic multi-turn
#     conversations that involve multiple tools in sequence.
    
#     Test data: tests/integration/full_workflow.evalset.json
#     Config:    tests/integration/eval_config.json
#     """
#     await AgentEvaluator.evaluate(
#         agent_module=AGENT_MODULE,
#         eval_dataset_file_path_or_dir=os.path.join(
#             INTEGRATION_DIR, "full_workflow.evalset.json"
#         ),
#         config_file_path=os.path.join(INTEGRATION_DIR, "eval_config.json"),
#     )