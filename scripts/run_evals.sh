#!/bin/bash
# scripts/run_evals.sh
#
# Master evaluation runner script.
# Wraps pytest (unit tests) and adk eval CLI (integration tests) into one command.
#
# USAGE:
#   ./scripts/run_evals.sh                  # Run everything (unit + integration)
#   ./scripts/run_evals.sh --mode unit      # Run unit tests only (fast)
#   ./scripts/run_evals.sh --mode integration  # Run integration tests only
#   ./scripts/run_evals.sh --mode unit --verbose  # Verbose output
#
# EXIT CODES:
#   0  All tests passed
#   1  One or more tests failed
#   2  Environment / setup error

set -e  # Exit immediately if any command fails

# ─── Colours for output ────────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
BOLD='\033[1m'
NC='\033[0m' # No Colour

# ─── Defaults ─────────────────────────────────────────────────────────────────
MODE="all"        # all | unit | integration
VERBOSE=false
DETAILED=false

# ─── Parse Arguments ──────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
    case $1 in
        --mode)
            MODE="$2"
            shift 2
            ;;
        --verbose|-v)
            VERBOSE=true
            shift
            ;;
        --detailed)
            DETAILED=true
            shift
            ;;
        --help|-h)
            echo "Usage: $0 [--mode unit|integration|all] [--verbose] [--detailed]"
            echo ""
            echo "  --mode unit          Run only unit tests via pytest (fast)"
            echo "  --mode integration   Run only integration tests via adk eval CLI"
            echo "  --mode all           Run both (default)"
            echo "  --verbose            Show verbose pytest output"
            echo "  --detailed           Show detailed adk eval results"
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown argument: $1${NC}"
            exit 2
            ;;
    esac
done

# ─── Resolve paths ────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
TESTS_DIR="$PROJECT_ROOT/tests"
UNIT_DIR="$TESTS_DIR/unit"
INTEGRATION_DIR="$TESTS_DIR/integration"

# ─── Environment Check ────────────────────────────────────────────────────────
echo -e "\n${BOLD}${BLUE}═══════════════════════════════════════════════════════${NC}"
echo -e "${BOLD}${BLUE}    ADK Agent Evaluation Runner${NC}"
echo -e "${BOLD}${BLUE}═══════════════════════════════════════════════════════${NC}"
echo -e "Mode: ${YELLOW}$MODE${NC}"
echo -e "Project root: $PROJECT_ROOT"
echo ""

# Load .env if it exists
if [ -f "$PROJECT_ROOT/.env" ]; then
    echo -e "📂 Loading .env file..."
    export $(grep -v '^#' "$PROJECT_ROOT/.env" | xargs)
fi

# Validate required env vars
if [ -z "$OPENAI_API_KEY" ]; then
    echo -e "${RED}❌ ERROR: OPENAI_API_KEY is not set.${NC}"
    echo -e "   Add it to your .env file or export it before running this script."
    exit 2
fi

echo -e "✅ Environment check passed.\n"

# ─── Track results ────────────────────────────────────────────────────────────
UNIT_EXIT=0
INTEGRATION_EXIT=0
START_TIME=$(date +%s)

# ─── Run Unit Tests ───────────────────────────────────────────────────────────
run_unit_tests() {
    echo -e "${BOLD}${BLUE}─── Unit Tests (pytest) ───────────────────────────────${NC}"
    echo -e "Running unit tests from: ${UNIT_DIR}\n"
    
    PYTEST_ARGS="tests/ -m unit"
    
    if [ "$VERBOSE" = true ]; then
        PYTEST_ARGS="$PYTEST_ARGS -v"
    fi
    
    cd "$PROJECT_ROOT"
    
    if python -m pytest $PYTEST_ARGS; then
        echo -e "\n${GREEN}✅ Unit tests PASSED${NC}\n"
        return 0
    else
        echo -e "\n${RED}❌ Unit tests FAILED${NC}\n"
        return 1
    fi
}

# ─── Run Integration Tests ────────────────────────────────────────────────────
run_integration_tests() {
    echo -e "${BOLD}${BLUE}─── Integration Tests (adk eval) ──────────────────────${NC}"
    echo -e "Running integration tests from: ${INTEGRATION_DIR}\n"
    
    ADK_ARGS="$PROJECT_ROOT/my_agent \
        $INTEGRATION_DIR/full_workflow.evalset.json \
        --config_file_path $INTEGRATION_DIR/eval_config.json"
    
    if [ "$DETAILED" = true ]; then
        ADK_ARGS="$ADK_ARGS --print_detailed_results"
    fi
    
    cd "$PROJECT_ROOT"
    
    if python -m google.adk.cli eval $ADK_ARGS 2>&1; then
        echo -e "\n${GREEN}✅ Integration tests PASSED${NC}\n"
        return 0
    else
        echo -e "\n${RED}❌ Integration tests FAILED${NC}\n"
        return 1
    fi
}

# ─── Execute based on mode ────────────────────────────────────────────────────
case $MODE in
    unit)
        run_unit_tests || UNIT_EXIT=1
        ;;
    integration)
        run_integration_tests || INTEGRATION_EXIT=1
        ;;
    all)
        run_unit_tests || UNIT_EXIT=1
        
        # Only run integration if unit tests passed
        # (no point running slow integration tests if basics are broken)
        if [ $UNIT_EXIT -eq 0 ]; then
            run_integration_tests || INTEGRATION_EXIT=1
        else
            echo -e "${YELLOW}⚠️  Skipping integration tests because unit tests failed.${NC}\n"
        fi
        ;;
    *)
        echo -e "${RED}❌ Unknown mode: $MODE. Use: unit | integration | all${NC}"
        exit 2
        ;;
esac

# ─── Summary ──────────────────────────────────────────────────────────────────
END_TIME=$(date +%s)
ELAPSED=$((END_TIME - START_TIME))

echo -e "${BOLD}${BLUE}═══════════════════════════════════════════════════════${NC}"
echo -e "${BOLD}    Evaluation Summary${NC}"
echo -e "${BOLD}${BLUE}═══════════════════════════════════════════════════════${NC}"
echo -e "Time elapsed: ${ELAPSED}s"
echo ""

if [ "$MODE" = "all" ] || [ "$MODE" = "unit" ]; then
    if [ $UNIT_EXIT -eq 0 ]; then
        echo -e "  Unit Tests:        ${GREEN}PASSED ✅${NC}"
    else
        echo -e "  Unit Tests:        ${RED}FAILED ❌${NC}"
    fi
fi

if [ "$MODE" = "all" ] || [ "$MODE" = "integration" ]; then
    if [ $INTEGRATION_EXIT -eq 0 ]; then
        echo -e "  Integration Tests: ${GREEN}PASSED ✅${NC}"
    else
        echo -e "  Integration Tests: ${RED}FAILED ❌${NC}"
    fi
fi

echo ""

# Exit with failure if anything failed
FINAL_EXIT=$((UNIT_EXIT + INTEGRATION_EXIT))
if [ $FINAL_EXIT -eq 0 ]; then
    echo -e "${GREEN}${BOLD}All evaluations passed! 🎉${NC}\n"
else
    echo -e "${RED}${BOLD}Some evaluations failed. Review output above.${NC}\n"
fi

exit $FINAL_EXIT