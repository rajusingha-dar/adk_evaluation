# Makefile — Developer shortcuts for ADK Agent Evaluation
# 
# USAGE:
#   make help              Show all available commands
#   make install           Install all dependencies via UV
#   make test-unit         Run unit tests only (fast, ~30 seconds)
#   make test-integration  Run integration tests only (slower)
#   make eval              Run everything (unit + integration)
#   make eval-verbose      Run everything with verbose output
#   make eval-detailed     Run everything with detailed result printing
#   make eval-fast         Run unit tests with repeat_num=1 (no averaging, fastest)
#   make web               Start ADK web UI for visual inspection
#   make clean             Clean up __pycache__ and .pytest_cache

# ─── Configuration ─────────────────────────────────────────────────────────────
PYTHON      := python
PYTEST      := python -m pytest
ADK         := python -m google.adk.cli
AGENT_DIR   := my_agent
TESTS_DIR   := tests
UNIT_DIR    := $(TESTS_DIR)/unit
INT_DIR     := $(TESTS_DIR)/integration
SCRIPTS_DIR := scripts

# Make script executable automatically
SHELL_SCRIPT := $(SCRIPTS_DIR)/run_evals.sh

# ─── Colours ───────────────────────────────────────────────────────────────────
BLUE  := \033[0;34m
GREEN := \033[0;32m
BOLD  := \033[1m
NC    := \033[0m

# ─── Default target ────────────────────────────────────────────────────────────
.DEFAULT_GOAL := help

# ─── Help ──────────────────────────────────────────────────────────────────────
.PHONY: help
help:
	@echo ""
	@echo "$(BOLD)$(BLUE)ADK Agent Evaluation — Available Commands$(NC)"
	@echo "════════════════════════════════════════════"
	@echo ""
	@echo "  $(BOLD)Setup$(NC)"
	@echo "    make install           Install dependencies via UV"
	@echo ""
	@echo "  $(BOLD)Running Evaluations$(NC)"
	@echo "    make test-unit         Run unit tests only (pytest, fast)"
	@echo "    make test-integration  Run integration eval set (adk eval CLI)"
	@echo "    make eval              Run everything — unit then integration"
	@echo "    make eval-verbose      Run everything with verbose pytest output"
	@echo "    make eval-detailed     Run everything with detailed adk results"
	@echo "    make eval-ci           Run everything — optimised for CI/CD pipelines"
	@echo ""
	@echo "  $(BOLD)Individual Test Files$(NC)"
	@echo "    make test-basic-intent     Run test_basic_intent.test.json only"
	@echo "    make test-tool-routing     Run test_tool_routing.test.json only"
	@echo "    make test-edge-cases       Run test_edge_case_empty.test.json only"
	@echo "    make test-multi-turn       Run test_multi_turn_context.test.json only"
	@echo ""
	@echo "  $(BOLD)Development Tools$(NC)"
	@echo "    make web               Start ADK web UI (visual inspection + capture)"
	@echo "    make clean             Remove __pycache__ and .pytest_cache"
	@echo "    make check-env         Verify environment variables are set"
	@echo ""

# ─── Setup ─────────────────────────────────────────────────────────────────────
.PHONY: install
install:
	@echo "$(BLUE)Installing dependencies via UV...$(NC)"
	uv sync
	@echo "$(GREEN)✅ Dependencies installed.$(NC)"

# ─── Environment Check ─────────────────────────────────────────────────────────
.PHONY: check-env
check-env:
	@echo "$(BLUE)Checking environment variables...$(NC)"
	@python -c "\
import os; \
from dotenv import load_dotenv; \
load_dotenv(); \
missing = [v for v in ['OPENAI_API_KEY'] if not os.getenv(v)]; \
print('❌ Missing: ' + ', '.join(missing)) if missing else print('✅ All required environment variables are set.'); \
exit(1 if missing else 0) \
"

# ─── Unit Tests ────────────────────────────────────────────────────────────────
.PHONY: test-unit
test-unit: check-env
	@echo ""
	@echo "$(BLUE)Running unit tests...$(NC)"
	$(PYTEST) $(TESTS_DIR)/ -m unit -v
	@echo ""
	@echo "$(GREEN)✅ Unit tests complete.$(NC)"

# ─── Integration Tests ─────────────────────────────────────────────────────────
.PHONY: test-integration
test-integration: check-env
	@echo ""
	@echo "$(BLUE)Running integration tests via adk eval...$(NC)"
	$(ADK) eval \
		$(AGENT_DIR) \
		$(INT_DIR)/full_workflow.evalset.json \
		--config_file_path $(INT_DIR)/eval_config.json \
		--print_detailed_results
	@echo ""
	@echo "$(GREEN)✅ Integration tests complete.$(NC)"

# ─── Individual Test Files ─────────────────────────────────────────────────────
.PHONY: test-basic-intent
test-basic-intent: check-env
	@echo "$(BLUE)Running basic intent test...$(NC)"
	$(PYTEST) $(TESTS_DIR)/test_agent.py::test_basic_intent -v

.PHONY: test-tool-routing
test-tool-routing: check-env
	@echo "$(BLUE)Running tool routing test...$(NC)"
	$(PYTEST) $(TESTS_DIR)/test_agent.py::test_tool_routing -v

.PHONY: test-edge-cases
test-edge-cases: check-env
	@echo "$(BLUE)Running edge case tests...$(NC)"
	$(PYTEST) $(TESTS_DIR)/test_agent.py::test_edge_case_handling -v

.PHONY: test-multi-turn
test-multi-turn: check-env
	@echo "$(BLUE)Running multi-turn context test...$(NC)"
	$(PYTEST) $(TESTS_DIR)/test_agent.py::test_multi_turn_context -v

# ─── Full Evaluation Suite ─────────────────────────────────────────────────────
.PHONY: eval
eval: check-env
	@chmod +x $(SHELL_SCRIPT)
	@bash $(SHELL_SCRIPT) --mode all

.PHONY: eval-verbose
eval-verbose: check-env
	@chmod +x $(SHELL_SCRIPT)
	@bash $(SHELL_SCRIPT) --mode all --verbose

.PHONY: eval-detailed
eval-detailed: check-env
	@chmod +x $(SHELL_SCRIPT)
	@bash $(SHELL_SCRIPT) --mode all --verbose --detailed

# ─── CI/CD Optimised ──────────────────────────────────────────────────────────
# In CI, we want: no colour codes, detailed results, non-zero exit on failure
.PHONY: eval-ci
eval-ci:
	@echo "Running full evaluation suite for CI/CD..."
	$(PYTEST) $(TESTS_DIR)/ -m unit --tb=short -q
	$(ADK) eval \
		$(AGENT_DIR) \
		$(INT_DIR)/full_workflow.evalset.json \
		--config_file_path $(INT_DIR)/eval_config.json \
		--print_detailed_results

# ─── Development Tools ─────────────────────────────────────────────────────────
.PHONY: web
web:
	@echo "$(BLUE)Starting ADK web UI...$(NC)"
	@echo "Open http://localhost:8000 to interact with your agent."
	@echo "Use the Eval tab to capture sessions as test cases.\n"
	$(ADK) web $(TESTS_DIR)/

.PHONY: clean
clean:
	@echo "$(BLUE)Cleaning up cache files...$(NC)"
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	@echo "$(GREEN)✅ Clean complete.$(NC)"