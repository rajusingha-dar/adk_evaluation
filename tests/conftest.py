# tests/conftest.py
# Shared pytest configuration — auto-loaded by pytest before any tests run.

import os
import sys
import pytest

# ─── Path Setup ───────────────────────────────────────────────────────────────
# Add project root to sys.path so `my_agent` and `tests` are importable
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# ─── Constants ────────────────────────────────────────────────────────────────
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
UNIT_DIR = os.path.join(TESTS_DIR, "unit")
INTEGRATION_DIR = os.path.join(TESTS_DIR, "integration")
AGENT_MODULE = "my_agent"


# ─── Environment Check ─────────────────────────────────────────────────────────
def pytest_configure(config):
    """Validates required env vars before any tests run."""
    from dotenv import load_dotenv
    load_dotenv()

    required_vars = ["OPENAI_API_KEY"]
    missing = [v for v in required_vars if not os.getenv(v)]

    if missing:
        pytest.exit(
            f"\n\n❌ Missing required environment variables: {', '.join(missing)}\n"
            f"   Add them to your .env file.\n",
            returncode=1,
        )
    else:
        # Use sys.__stdout__ so this prints even when stdout is captured
        print(f"\n✅ Environment check passed. OPENAI_API_KEY is set.", file=sys.__stdout__)


# ─── Custom Markers ────────────────────────────────────────────────────────────
def pytest_collection_modifyitems(config, items):
    """
    Auto-marks tests based on their directory location so you can run:
        pytest -m unit          → only unit tests
        pytest -m integration   → only integration tests
        pytest -m "not slow"    → skip slow tests
    """
    for item in items:
        if "unit" in str(item.fspath):
            item.add_marker(pytest.mark.unit)
        elif "integration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)


# ─── Fixtures ─────────────────────────────────────────────────────────────────
@pytest.fixture(scope="session")
def agent_module():
    return AGENT_MODULE

@pytest.fixture(scope="session")
def unit_dir():
    return UNIT_DIR

@pytest.fixture(scope="session")
def integration_dir():
    return INTEGRATION_DIR










# # tests/conftest.py
# # Shared pytest fixtures for all evaluation tests.
# # conftest.py is automatically loaded by pytest — no imports needed in test files.

# import os
# import sys
# import pytest

# # ─── Path Setup ───────────────────────────────────────────────────────────────
# # Add the project root to sys.path so that `my_agent` can be imported
# # as a top-level module. This is needed for ADK's importlib.import_module() call.
# PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# if PROJECT_ROOT not in sys.path:
#     sys.path.insert(0, PROJECT_ROOT)

# # ─── Path Constants ────────────────────────────────────────────────────────────
# # Centralise all file paths here so test files stay clean and paths are easy to update.

# TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
# UNIT_DIR = os.path.join(TESTS_DIR, "unit")
# INTEGRATION_DIR = os.path.join(TESTS_DIR, "integration")

# # The module path string that ADK uses to import your agent.
# # This must match the package name exactly as it would be imported.
# AGENT_MODULE = "my_agent"


# @pytest.fixture(scope="session")
# def agent_module():
#     """Returns the agent module path string for ADK evaluation."""
#     return AGENT_MODULE


# @pytest.fixture(scope="session")
# def unit_dir():
#     """Returns the path to the unit test directory."""
#     return UNIT_DIR


# @pytest.fixture(scope="session")
# def integration_dir():
#     """Returns the path to the integration test directory."""
#     return INTEGRATION_DIR


# # ─── Environment Check ─────────────────────────────────────────────────────────

# def pytest_configure(config):
#     """
#     Called when pytest starts. Validates that required environment variables are set
#     before any tests run. Fails early with a clear message if something is missing.
#     """
#     from dotenv import load_dotenv
#     load_dotenv()
    
#     required_vars = ["OPENAI_API_KEY"]
#     missing = [v for v in required_vars if not os.getenv(v)]
    
#     if missing:
#         pytest.exit(
#             f"\n\n❌ Missing required environment variables: {', '.join(missing)}\n"
#             f"   Create a .env file in the project root with these variables set.\n",
#             returncode=1
#         )
#     else:
#         print(f"\n✅ Environment check passed. OPENAI_API_KEY is set.")


# # ─── Custom Pytest Markers ─────────────────────────────────────────────────────

# def pytest_collection_modifyitems(config, items):
#     """
#     Auto-marks tests based on their directory.
#     Tests in tests/unit/ get the 'unit' marker.
#     Tests in tests/integration/ get the 'integration' marker.
    
#     This lets you run: pytest -m unit  or  pytest -m integration
#     """
#     for item in items:
#         if "unit" in str(item.fspath):
#             item.add_marker(pytest.mark.unit)
#         elif "integration" in str(item.fspath):
#             item.add_marker(pytest.mark.integration)