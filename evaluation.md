# ADK Agent Evaluation — Complete Project Reference
## What We Built, How It Works, and Beyond

---

## Table of Contents

1. [What We Set Out to Learn](#1-what-we-set-out-to-learn)
2. [Project Structure — Every File Explained](#2-project-structure)
3. [The Agent — What We're Evaluating](#3-the-agent)
4. [Test Data — The Foundation of Everything](#4-test-data)
5. [The Evaluation Pipeline — Full Internal Flow](#5-the-evaluation-pipeline)
6. [Metrics — Free vs Paid, Math Explained](#6-metrics)
7. [The EvalLogger — How Logging Works](#7-the-evallogger)
8. [How pytest Wires It All Together](#8-pytest-wiring)
9. [Config Auto-Discovery — The Gotcha We Hit](#9-config-auto-discovery)
10. [Bugs We Hit and Why They Happened](#10-bugs-we-hit)
11. [CLI Automation — run_evals.sh and Makefile](#11-cli-automation)
12. [Beyond ADK — Other Evaluation Frameworks](#12-other-frameworks)
13. [When to Use What — Decision Guide](#13-decision-guide)
14. [What the Logs Look Like](#14-log-output)
15. [Summary — Key Principles](#15-summary)

---

## 1. What We Set Out to Learn

AI agents are probabilistic — the same question asked twice produces different wording, sometimes different structure. Traditional testing (assert X == Y) breaks down immediately because there is no single correct answer, only a range of acceptable ones.

We set out to answer:

- How does ADK measure agent quality without exact string matching?
- What is free vs what requires Google Cloud / Vertex AI?
- How does the evaluation pipeline actually work internally — what code runs when?
- How do you write test data, run it via pytest, and automate it via CLI?
- How do you capture results as structured logs?
- What other frameworks exist beyond ADK's built-in evaluation?

This document records everything we built and explains every decision.

---

## 2. Project Structure

```
my_agent_project/
│
├── my_agent/                              # The agent package
│   ├── __init__.py                        # Exposes `agent` sub-module — ADK requires this
│   ├── agent.py                           # Defines root_agent — the entry point ADK imports
│   └── tools.py                           # Three tools: get_weather, calculate, get_product_info
│
├── tests/
│   ├── __init__.py                        # Makes tests/ a Python package for imports
│   ├── conftest.py                        # pytest config: env check, path setup, markers
│   ├── eval_logger.py                     # Our custom logging system (detailed below)
│   ├── test_agent.py                      # The actual pytest test functions
│   │
│   ├── unit/                              # Unit tests — one file per behaviour
│   │   ├── test_config.json               # Eval criteria for unit tests
│   │   ├── test_basic_intent.test.json    # Weather intent detection
│   │   ├── test_tool_routing.test.json    # Tool selection accuracy
│   │   ├── test_edge_case_empty.test.json # Error handling
│   │   └── test_multi_turn_context.test.json  # Multi-turn sessions
│   │
│   └── integration/                       # Integration tests — multi-session eval sets
│       ├── eval_config.json               # Eval criteria for integration tests
│       └── full_workflow.evalset.json     # 3 complex multi-turn sessions
│
├── logs/                                  # Auto-created by EvalLogger on first run
│   ├── 2026-02-23/
│   │   ├── test_basic_intent.json         # Structured result (machine-readable)
│   │   ├── test_basic_intent.log          # Human-readable with full ADK output
│   │   └── ...
│   ├── summary.jsonl                      # Append-only history of every run
│   └── console.log                        # Fallback for Windows stdout issues
│
├── scripts/
│   └── run_evals.sh                       # Master shell script for automation
│
├── .env                                   # OPENAI_API_KEY (never commit this)
├── .env.example                           # Template to share safely
├── Makefile                               # Developer shortcuts
├── pyproject.toml                         # Dependencies — note: google-adk[eval] not google-adk
└── README.md                              # Quick start reference
```

### The Critical `__init__.py` Pattern

This is the most common gotcha with ADK evaluation. When ADK runs your evaluation, it does:

```python
# Inside ADK's EvaluationGenerator._process_query()
agent_module = importlib.import_module("my_agent")   # Step 1
root_agent = agent_module.agent.root_agent            # Step 2
```

For Step 2 to work, `my_agent/__init__.py` must expose a sub-module called `agent`:

```python
# my_agent/__init__.py
from . import agent   # This one line is what makes it work
```

And `my_agent/agent.py` must define `root_agent` at module level:

```python
# my_agent/agent.py
root_agent = LlmAgent(name="MyAgent", ...)
```

If either of these is wrong, you get a silent `AttributeError`. Always check this first when ADK can't find your agent.

---

## 3. The Agent

Our demo agent (`my_agent/agent.py`) uses OpenAI via LiteLLM — the same pattern established in earlier sessions:

```python
root_agent = LlmAgent(
    name="MyAgent",
    model="openai/gpt-4o-mini",   # LiteLLM prefix for OpenAI
    instruction="...",
    tools=[get_weather, calculate, get_product_info],
)
```

Three tools exist purely to make meaningful trajectory tests possible:

| Tool | Arguments | Purpose |
|------|-----------|---------|
| `get_weather` | `city: str` | Returns temperature, condition, humidity |
| `calculate` | `operation: str, a: float, b: float` | Arithmetic (add/subtract/multiply/divide) |
| `get_product_info` | `product_id: str` | Returns price, stock, category |

The tool implementations are deterministic (no real API calls). This is intentional — it means trajectory tests are stable and reproducible. The only non-determinism in our tests comes from the LLM's choice of which tool to call and with what arguments.

---

## 4. Test Data

### The Schema

Every piece of test data follows ADK's `EvalSet` Pydantic schema. Understanding this schema is essential because it is what ADK validates when it loads your JSON files.

```
EvalSet                        ← the outer container
  └── eval_cases[]             ← list of test cases
        └── EvalCase
              ├── eval_id      ← unique name for this case
              ├── session_input ← initial state (app_name, user_id, state dict)
              └── conversation[]  ← list of Invocations (turns)
                    └── Invocation
                          ├── invocation_id      ← unique ID for this turn
                          ├── user_content       ← what the user said
                          ├── final_response     ← what the agent should say
                          └── intermediate_data
                                ├── tool_uses[]  ← expected tool calls [{name, args}]
                                └── intermediate_responses[]  ← sub-agent outputs
```

### .test.json vs .evalset.json

Both formats use the same `EvalSet` schema. The difference is convention and how ADK processes them:

**`.test.json`** — Unit test format. One session per file. ADK's `evaluate()` method discovers and runs these by walking directories looking for the `*.test.json` suffix. It also auto-discovers `test_config.json` from the same folder.

**`.evalset.json`** — Integration test format. Multiple sessions per file. Used with `evaluate_eval_set()` directly. Config is not auto-discovered — you must pass `eval_config` explicitly.

### What Makes Good Test Data

**For trajectory testing**, the `tool_uses` array is the ground truth. It must reflect what a *correctly behaving agent* should do, not what your current agent happens to do. If your agent is broken and you capture its output, you are encoding the broken behaviour as the expected behaviour.

```json
"intermediate_data": {
  "tool_uses": [
    {
      "name": "get_weather",
      "args": { "city": "Singapore" }
    }
  ],
  "intermediate_responses": []
}
```

**For multi-tool workflows**, the order matters with EXACT match. If your agent calls `get_product_info` then `calculate`, your expected `tool_uses` array must be in that same order.

**For `final_response`**, keep it factual and concise if you plan to use `response_match_score`. Long conversational responses have naturally low ROUGE scores because ROUGE measures word overlap — any paraphrase drops the score significantly.

### The Three Ways to Create Test Data

**Option 1 — Web UI capture (recommended for starting out)**

```bash
adk web tests/
```

Interact with your agent, then use the Eval tab → "Add current session". The UI captures every tool call and response automatically. You then review and edit the expected outputs to reflect ideal behaviour.

**Option 2 — Write JSON manually**

Best for precise unit tests where you know exactly what should happen. You have full control over expected tool arguments.

**Option 3 — Programmatic generation with `EvaluationGenerator`**

```python
from google.adk.evaluation.evaluation_generator import EvaluationGenerator

responses = await EvaluationGenerator.generate_responses(
    eval_set=my_eval_set,
    agent_module_path="my_agent",
    repeat_num=1,
)
```

This runs your agent and captures responses as `Invocation` objects. Useful for bulk generation, but you must manually review and validate before treating as ground truth.

---

## 5. The Evaluation Pipeline

This is the complete internal flow when you call `AgentEvaluator.evaluate()`. Understanding this removes all mystery about what is actually happening.

```
pytest calls AgentEvaluator.evaluate(agent_module, eval_dataset_file_path_or_dir)
│
├── Step 1: Discover test files
│   If path is a directory → walk it, collect all *.test.json files
│   If path is a file     → use that file directly
│
├── Step 2: Load config (auto-discovery)
│   AgentEvaluator.find_config_for_test_file(test_file)
│     └── Looks for test_config.json in SAME FOLDER as the test file
│     └── If found: loads EvalConfig from JSON
│     └── If not found: uses default (trajectory: 1.0, response: 0.8)
│
├── Step 3: Load EvalSet
│   Deserialise the .test.json into EvalSet + EvalCase Pydantic models
│   Validation happens here — malformed JSON causes clear errors
│
└── Step 4: evaluate_eval_set() — for each EvalCase:
    │
    ├── Step 4a: Import your agent
    │   importlib.import_module("my_agent")
    │   root_agent = module.agent.root_agent
    │
    ├── Step 4b: Generate actual responses (EvaluationGenerator)
    │   For each eval_case, repeat num_runs times:
    │     - Create fresh InMemorySessionService (no state bleed between cases)
    │     - Create InMemoryArtifactService
    │     - Attach _RequestIntercepterPlugin (records every LLM request)
    │     - Attach EnsureRetryOptionsPlugin (retries on transient model failures)
    │     - Create Runner with these services and plugins
    │     - UserSimulator drives the conversation turn by turn
    │     - Collect all Events (user messages, tool calls, tool responses, final response)
    │     - Convert Events → Invocation objects
    │
    ├── Step 4c: Run Evaluators against actual vs expected
    │   For each configured metric:
    │     TrajectoryEvaluator  → handles tool_trajectory_avg_score
    │     RougeEvaluator       → handles response_match_score
    │     _VertexAiEvalFacade  → handles LLM-as-judge metrics (paid)
    │
    │   Each evaluator produces:
    │     PerInvocationResult { actual, expected, score, eval_status }
    │
    ├── Step 4d: Aggregate
    │   Overall score = average of per-invocation scores
    │   If overall_score >= threshold → PASSED
    │   If overall_score < threshold  → add to failures list
    │
    └── Step 4e: Assert
        if failures:
            raise AssertionError("Following are all the test failures. ...")
        # pytest sees AssertionError → marks test as FAILED
```

### What the _RequestIntercepterPlugin Does

This plugin is silently attached to every evaluation run. It intercepts every LLM request made by your agent and stores it. Later, when computing hallucination metrics (if enabled), the plugin's stored requests provide the context (system instructions, tool definitions, tool outputs) that the judge model needs to verify grounding.

For our setup (free metrics only), this plugin runs but its stored data is never used — it has zero performance impact.

### What UserSimulator Does

For static test data (`.test.json` with fixed conversations), ADK uses `StaticUserSimulator`. This simulator simply reads the `user_content` from each `Invocation` in order and feeds them to the agent one turn at a time. There is no AI involved — it is just a replay mechanism.

For dynamic scenarios (with `ConversationScenario`), a `LlmBackedUserSimulator` is used instead. This actually calls an LLM to generate user messages based on the conversation plan. This is the paid user simulation feature.

---

## 6. Metrics

### Free Metrics (Zero API Cost)

#### `tool_trajectory_avg_score`

Located in `trajectory_evaluator.py`. Pure Python — no API calls.

For each invocation:
1. Extracts all `FunctionCall` objects from the actual agent run
2. Extracts all `FunctionCall` objects from the expected test data
3. Compares them using the configured match type
4. Scores 1.0 if they match, 0.0 if they don't
5. Final score = sum of invocation scores ÷ number of invocations

Three match types:

**EXACT** (default) — Lists must be identical in length, order, tool name, and arguments.
```python
# Actual:   [search("weather"), lookup("PROD001")]
# Expected: [search("weather"), lookup("PROD001")]
# Score: 1.0

# Actual:   [search("weather"), lookup("PROD001"), calculate("multiply")]
# Expected: [search("weather"), lookup("PROD001")]
# Score: 0.0 — extra call, fails EXACT
```

**IN_ORDER** — All expected tools must appear in actual, in the same sequence. Extra actual tools are allowed between them.
```python
# Actual:   [search("weather"), log("request"), lookup("PROD001")]
# Expected: [search("weather"), lookup("PROD001")]
# Score: 1.0 — log() in between is fine
```

**ANY_ORDER** — All expected tools must appear in actual. Order and extras don't matter.
```python
# Actual:   [lookup("PROD001"), search("weather")]
# Expected: [search("weather"), lookup("PROD001")]
# Score: 1.0 — reversed order is fine
```

**Configuration in test_config.json:**
```json
{
  "criteria": {
    "tool_trajectory_avg_score": 1.0
  }
}
```

Or with explicit match type:
```json
{
  "criteria": {
    "tool_trajectory_avg_score": {
      "threshold": 1.0,
      "match_type": "IN_ORDER"
    }
  }
}
```

#### `response_match_score`

Located in `final_response_match_v1.py` using the `rouge-score` package. This is why `google-adk[eval]` (not just `google-adk`) is required — the `rouge-score` package is an optional dependency in the eval extras.

**ROUGE-1 calculation:**

```
expected = "42 plus 58 equals 100"
actual   = "The sum of 42 and 58 is 100"

Expected words: {42, plus, 58, equals, 100}     = 5 words
Actual words:   {The, sum, of, 42, and, 58, is, 100} = 8 words
Shared words:   {42, 58, 100}                    = 3 shared

Precision = 3 / 8 = 0.375
Recall    = 3 / 5 = 0.600
ROUGE-1   = 2 × (0.375 × 0.600) / (0.375 + 0.600) = 0.46
```

**When it works well:** Short, factual responses with specific numbers or names. "The result is 42" vs "42 is the result" → high overlap.

**When it breaks:** Conversational responses, error messages, explanations. "I'm sorry, weather data is not available for Chennai at this time" vs "Weather data not available for Chennai" → moderate overlap even though they mean the same thing.

**Our decision:** Remove `response_match_score` from unit test config entirely. Only use `tool_trajectory_avg_score` for unit tests. The trajectory score proves the agent understood the intent — that is what matters for unit testing. Response quality can be checked by ROUGE at integration level with a lenient threshold (0.3).

### Paid Metrics (Require Google Cloud or External LLM)

These all make real API calls. In our project we do not use them, but understanding them is important for when you move to production quality checks.

#### `final_response_match_v2`

Sends a prompt to a judge LLM (Gemini by default):
> "Is this actual response semantically equivalent to this expected response? Answer: valid or invalid."

Runs `num_samples` times (default 5) and takes majority vote. Returns 1.0 if valid, 0.0 if invalid. Averaged across invocations.

This tolerates paraphrasing and different phrasing that ROUGE-1 would penalise — it asks "do they mean the same thing?" not "do they share the same words?".

Requires: Gemini API access or another judge model.

#### `rubric_based_final_response_quality_v1`

You define rubrics — natural language descriptions of quality criteria:
```json
"rubrics": [
  {"rubric_id": "concise", "rubric_content": {"text_property": "The response is concise"}},
  {"rubric_id": "no_jargon", "rubric_content": {"text_property": "The response avoids technical jargon"}}
]
```

The judge scores each rubric yes/no per invocation. Final score = average of all rubric verdicts across all invocations.

#### `rubric_based_tool_use_quality_v1`

Same pattern as above but for tool usage:
```json
"rubrics": [
  {"rubric_id": "geocode_first", "rubric_content": {"text_property": "GeoCoding is called before GetWeather"}}
]
```

Useful when exact trajectory matching is too rigid but you still want to verify tool usage patterns.

#### `hallucinations_v1`

Two-step LLM judge:
1. **Segmenter**: splits agent response into individual sentences
2. **Validator**: evaluates each sentence against context (tool outputs, system instructions, user query)

Labels each sentence: `supported`, `unsupported`, `contradictory`, `disputed`, `not_applicable`.

Score = fraction of sentences that are `supported` or `not_applicable`.

Requires: `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION` environment variables.

#### `safety_v1`

Delegates to Vertex AI General AI Eval SDK. Checks for harmful content. Entirely managed by Google's safety infrastructure.

Requires: Google Cloud Project with Vertex AI enabled.

---

## 7. The EvalLogger

### Why We Built It

ADK's `AgentEvaluator.evaluate()` has no built-in file logging. It prints results to stdout and raises `AssertionError` on failure. That's it. For a learning project, knowing which tests passed is enough. For a production system, you want:

- A record of every run and its outcome
- The full ADK output captured for inspection
- Trend data over time (is the agent getting better or worse?)
- Machine-readable results for dashboards or CI reports

### How It Works

`EvalLogger` is an async context manager. It wraps the ADK evaluate call like this:

```python
async with EvalLogger("test_basic_intent", "unit") as logger:
    await logger.run(AgentEvaluator.evaluate(...))
```

The lifecycle:

```
__aenter__
  └── Record start_time

logger.run(coro)
  ├── Replace sys.stdout with StringIO buffer (capture ADK output)
  ├── await coro (the actual ADK evaluation)
  ├── On success: status = "PASSED"
  ├── On AssertionError: status = "FAILED", capture message, re-raise
  ├── On other Exception: status = "ERROR", capture traceback, re-raise
  └── ALWAYS restore sys.stdout (in finally block)

__aexit__
  ├── Record end_time
  ├── If exception present: update status and error fields
  ├── Call _write_logs() — always, even on failure
  │     ├── Write <test_name>.json (structured)
  │     ├── Write <test_name>.log (human-readable)
  │     └── Append to summary.jsonl (one line)
  ├── Print console summary via _safe_print() (Windows-safe)
  └── Return False — exceptions still propagate to pytest
```

### The Windows `OSError: [WinError 6]` Fix

On Windows, when pytest captures stdout during a test run, it replaces the OS-level stdout handle. `sys.__stdout__` points to the original handle which is now closed and invalid. Any `print(..., file=sys.__stdout__)` call raises `OSError: [WinError 6] The handle is invalid`.

Our `_safe_print()` helper tries three fallbacks in order:

```python
def _safe_print(message: str) -> None:
    # 1. Try sys.__stdout__ (works on Mac/Linux, sometimes on Windows)
    try:
        if sys.__stdout__ and not getattr(sys.__stdout__, 'closed', True):
            sys.__stdout__.write(message + "\n")
            return
    except (OSError, AttributeError):
        pass

    # 2. Try sys.__stderr__ (pytest usually doesn't capture this)
    try:
        if sys.__stderr__ and not getattr(sys.__stderr__, 'closed', True):
            sys.__stderr__.write(message + "\n")
            return
    except (OSError, AttributeError):
        pass

    # 3. Write to logs/console.log file (always works)
    try:
        with open(os.path.join(LOGS_ROOT, "console.log"), "a") as f:
            f.write(message + "\n")
    except Exception:
        pass   # truly silent — log files are written regardless
```

The critical design principle: logging must **never** cause a test to fail with a different error than the real evaluation failure. The `try/except` in `__aexit__` around `_write_logs()` ensures this.

### Log File Structure

Three files are written per test run:

**`logs/YYYY-MM-DD/<test_name>.json`** — Structured JSON:
```json
{
  "test_name": "test_basic_intent",
  "test_type": "unit",
  "status": "PASSED",
  "start_time": "2026-02-23T11:30:00.000000+00:00",
  "end_time": "2026-02-23T11:30:26.470000+00:00",
  "elapsed_seconds": 26.47,
  "error_message": null,
  "error_traceback": null,
  "adk_output": "... full ADK printed output ..."
}
```

**`logs/YYYY-MM-DD/<test_name>.log`** — Human-readable:
```
══════════════════════════════════════════════════════════════════════
  ADK EVALUATION LOG
══════════════════════════════════════════════════════════════════════
  Test Name  : test_basic_intent
  Test Type  : UNIT
  Status     : ✅ PASSED
  Started    : 2026-02-23T11:30:00.000000+00:00
  Duration   : 26.47s
══════════════════════════════════════════════════════════════════════

─── ADK Evaluation Output ───────────────────────────────────────────

[Full ADK output here — tool calls, scores, pass/fail per case]
```

**`logs/summary.jsonl`** — Append-only, one JSON object per line:
```jsonl
{"test_name": "test_basic_intent", "test_type": "unit", "status": "PASSED", "elapsed_seconds": 26.47, ...}
{"test_name": "test_tool_routing", "test_type": "unit", "status": "PASSED", "elapsed_seconds": 3.92, ...}
{"test_name": "test_edge_case_handling", "test_type": "unit", "status": "FAILED", "elapsed_seconds": 3.13, ...}
```

This file grows over time and is never overwritten. It becomes a historical record of every eval run — useful for tracking regressions.

**Quick summary viewer:**
```powershell
python -c "from tests.eval_logger import print_summary; print_summary()"
```

---

## 8. pytest Wiring

### How pytest Discovers and Runs Tests

```
pytest tests/ -m unit -v
│
├── Loads pyproject.toml → reads [tool.pytest.ini_options]
│   asyncio_mode = "auto"    ← makes async test functions work without manual loop
│   testpaths = ["tests"]    ← where to look
│   markers = [unit, integration]  ← suppress "unknown marker" warnings
│
├── Loads tests/conftest.py
│   pytest_configure()       ← runs first, validates OPENAI_API_KEY
│   pytest_collection_modifyitems()  ← auto-tags tests with unit/integration markers
│
├── Collects test functions from tests/test_agent.py
│   Finds all functions starting with test_
│   Applies @pytest.mark.unit filter → 5 selected, 1 deselected (integration)
│
└── For each selected test:
    Runs it inside an asyncio event loop (because asyncio_mode = "auto")
    Passes if no exception raised
    Fails if AssertionError raised (which ADK does when thresholds not met)
```

### The `asyncio_mode = "auto"` Requirement

ADK's `AgentEvaluator.evaluate()` is an `async` function. pytest does not natively support async test functions — you need `pytest-asyncio`. With `asyncio_mode = "auto"` in `pyproject.toml`, every `async def test_*` function automatically runs inside a managed event loop. Without this setting, async tests silently pass without actually running anything.

### Why We Have `tests/__init__.py`

`tests/eval_logger.py` needs to be importable as `from tests.eval_logger import EvalLogger`. Without `tests/__init__.py`, Python does not treat `tests/` as a package and the import fails. This is a subtle but critical file.

---

## 9. Config Auto-Discovery

This was the first bug we hit. The documented API for `AgentEvaluator.evaluate()` shows a `config_file_path` parameter — but it does not exist in the installed version. The actual behaviour is:

```python
# Inside AgentEvaluator.evaluate() — the actual source code
for test_file in test_files:
    eval_config = AgentEvaluator.find_config_for_test_file(test_file)
    # ...

@staticmethod
def find_config_for_test_file(test_file: str) -> EvalConfig:
    test_folder = os.path.dirname(test_file)
    config_path = os.path.join(test_folder, "test_config.json")
    return get_evaluation_criteria_or_default(config_path)
```

ADK looks for `test_config.json` in the **same directory as the test file**. This means:
- `tests/unit/test_basic_intent.test.json` → uses `tests/unit/test_config.json`
- `tests/unit/test_tool_routing.test.json` → uses `tests/unit/test_config.json` (same one)

For `.evalset.json` files, there is no auto-discovery. You must call `evaluate_eval_set()` directly and pass `eval_config` explicitly.

---

## 10. Bugs We Hit

### Bug 1: `config_file_path` Does Not Exist
**Error:** `TypeError: AgentEvaluator.evaluate() got an unexpected keyword argument 'config_file_path'`

**Root cause:** The argument does not exist in `AgentEvaluator.evaluate()`. Config is auto-discovered from the test file's directory.

**Fix:** Remove `config_file_path` from all `AgentEvaluator.evaluate()` calls. Ensure `test_config.json` is in the same folder as your `.test.json` files.

### Bug 2: `ModuleNotFoundError: No module named 'rouge_score'`
**Error:** `ModuleNotFoundError: Eval module is not installed, please install via pip install "google-adk[eval]"`

**Root cause:** `google-adk` installs the core framework. The ROUGE scorer is in the optional `[eval]` extras group. `pyproject.toml` had `google-adk>=1.0.0` instead of `google-adk[eval]>=1.0.0`.

**Fix:** Change dependency to `google-adk[eval]>=1.0.0` and run `uv sync`.

### Bug 3: `OSError: [WinError 6] The handle is invalid`
**Error:** `OSError: [WinError 6] The handle is invalid` in `eval_logger.py` at the `print(..., file=sys.__stdout__)` line.

**Root cause:** Windows-specific. pytest replaces the OS stdout handle during test collection. `sys.__stdout__` still points to the original (now closed) handle. Writing to a closed OS handle raises WinError 6.

**Fix:** `_safe_print()` helper with three fallbacks — `sys.__stdout__`, `sys.__stderr__`, and a `console.log` file. Each wrapped in `try/except OSError`.

### Bug 4: `response_match_score` Failures on Edge Case Tests
**Error:** `AssertionError: response_match_score for None Failed. Expected 0.5, but got 0.416`

**Root cause:** ROUGE-1 word overlap between GPT's actual response and our expected response was below 0.5. GPT said "I apologize, but weather data is not available for Chennai" while expected said "Weather data not available for Chennai at this time" — same meaning, low word overlap.

**Fix:** Remove `response_match_score` from unit test config entirely. For unit tests, only `tool_trajectory_avg_score` matters. Lower integration threshold to 0.3 as a loose sanity check only.

**Learning:** `response_match_score` only works reliably for short factual responses with specific values ("42 plus 58 equals 100"). For conversational, explanatory, or error responses, ROUGE is unreliable as a quality gate.

---

## 11. CLI Automation

### Direct Commands (Windows PowerShell)

```powershell
# Unit tests only (fast, ~30 seconds)
pytest tests/ -m unit -v

# Single test
pytest tests/test_agent.py::test_basic_intent -v

# Integration tests
python -m google.adk.cli eval my_agent `
    tests/integration/full_workflow.evalset.json `
    --config_file_path tests/integration/eval_config.json `
    --print_detailed_results

# View summary
python -c "from tests.eval_logger import print_summary; print_summary()"
```

### Shell Script (run_evals.sh)

The `scripts/run_evals.sh` script provides a single entry point for all evaluation modes:

```bash
bash scripts/run_evals.sh                    # Run everything
bash scripts/run_evals.sh --mode unit        # Unit tests only
bash scripts/run_evals.sh --mode integration # Integration only
bash scripts/run_evals.sh --mode all --verbose --detailed
```

The script:
1. Loads `.env` automatically
2. Validates `OPENAI_API_KEY` before running
3. Runs unit tests first via `pytest`
4. Only runs integration tests if unit tests pass
5. Prints a colour-coded summary with elapsed time
6. Exits with code 0 (all passed) or 1 (any failed) — CI/CD systems read this exit code

### Makefile (if you install `make` via Chocolatey)

```bash
choco install make   # one-time setup
make test-unit       # unit tests
make test-integration
make eval            # everything
make eval-ci         # CI/CD optimised (no colour codes)
make web             # start ADK web UI
```

### CI/CD Integration (GitHub Actions)

```yaml
name: Agent Evaluation
on: [push, pull_request]

jobs:
  evaluate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v3
      - run: uv sync
      - run: pytest tests/ -m unit --tb=short -q
        env:
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
      - run: |
          python -m google.adk.cli eval my_agent \
            tests/integration/full_workflow.evalset.json \
            --config_file_path tests/integration/eval_config.json
        env:
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
```

---

## 12. Other Evaluation Frameworks

ADK's built-in evaluation is tied to Google's ecosystem — especially for the LLM-as-judge metrics which require Gemini or Vertex AI. Since our agents use OpenAI, and since you may want richer evaluation beyond ROUGE and trajectory matching, here is a practical guide to alternative frameworks.

### Ragas

**What it is:** Open-source evaluation framework originally designed for RAG (Retrieval Augmented Generation) systems but increasingly used for agents. Works with any LLM backend.

**Key metrics:**
- `faithfulness` — Are the agent's claims grounded in retrieved context?
- `answer_relevancy` — How relevant is the response to the question?
- `context_precision` / `context_recall` — For RAG-specific evaluation
- `tool_call_accuracy` — Custom metric for agent tool use

**How to use with OpenAI:**
```python
from ragas import evaluate
from ragas.metrics import faithfulness, answer_relevancy
from langchain_openai import ChatOpenAI

# Configure Ragas to use OpenAI as judge
from ragas.llms import LangchainLLMWrapper
evaluator_llm = LangchainLLMWrapper(ChatOpenAI(model="gpt-4o-mini"))

# Build dataset from your agent's responses
from datasets import Dataset
data = {
    "question": ["What is the weather in Singapore?"],
    "answer": ["The weather in Singapore is 31°C and sunny."],
    "contexts": [["Singapore: 31C, sunny, 85% humidity"]],  # tool outputs
}
dataset = Dataset.from_dict(data)
results = evaluate(dataset, metrics=[faithfulness, answer_relevancy], llm=evaluator_llm)
```

**When to use:** When your agent retrieves and summarises information. Ragas excels at measuring whether the agent's response is grounded in what it actually retrieved.

**Cost:** Uses your OpenAI key for judge calls. No Google Cloud required.

### DeepEval

**What it is:** Open-source LLM evaluation framework with a large suite of metrics, native pytest integration, and a hosted dashboard.

**Key metrics:**
- `AnswerRelevancyMetric` — Is the response relevant to the query?
- `FaithfulnessMetric` — Is the response grounded in provided context?
- `ToolCorrectnessMetric` — Did the agent call the right tools?
- `HallucinationMetric` — Does the response contain invented facts?
- `ToxicityMetric` — Is the response harmful or offensive?
- Custom metrics via `GEval` (define your own rubric as natural language)

**How to use with OpenAI:**
```python
from deepeval import evaluate
from deepeval.metrics import AnswerRelevancyMetric, ToolCorrectnessMetric
from deepeval.test_case import LLMTestCase, ToolCall

# Configure to use OpenAI
import os
os.environ["OPENAI_API_KEY"] = "your-key"

# Build a test case
test_case = LLMTestCase(
    input="What is the weather in Singapore?",
    actual_output="The weather in Singapore is 31°C and sunny.",
    tools_called=[ToolCall(name="get_weather", input={"city": "Singapore"})],
    expected_tools=[ToolCall(name="get_weather", input={"city": "Singapore"})],
)

# Run evaluation
metric = ToolCorrectnessMetric(threshold=0.8)
evaluate([test_case], [metric])
```

**pytest integration:**
```python
# DeepEval integrates directly with pytest
import pytest
from deepeval import assert_test
from deepeval.metrics import AnswerRelevancyMetric

@pytest.mark.parametrize("test_case", test_cases)
def test_answer_relevancy(test_case):
    metric = AnswerRelevancyMetric(threshold=0.7, model="gpt-4o-mini")
    assert_test(test_case, [metric])
```

**When to use:** When you want rich semantic evaluation without Vertex AI, and especially when you want the hosted dashboard for visualising results over time.

**Cost:** Uses your OpenAI key. Free tier available for the dashboard.

### Custom OpenAI Judge (Build Your Own)

For maximum control, you can extend ADK's `Evaluator` abstract base class and implement your own LLM-as-judge using OpenAI:

```python
from google.adk.evaluation.evaluator import Evaluator, EvaluationResult, PerInvocationResult
from google.adk.evaluation.eval_metrics import EvalStatus
from openai import AsyncOpenAI
from typing import Optional

class OpenAIJudgeEvaluator(Evaluator):
    """Custom evaluator that uses GPT-4o-mini as judge."""

    def __init__(self, prompt: str, threshold: float = 0.8):
        self.prompt = prompt
        self.threshold = threshold
        self.client = AsyncOpenAI()

    def evaluate_invocations(self, actual_invocations, expected_invocations=None, conversation_scenario=None):
        import asyncio
        return asyncio.run(self._evaluate_async(actual_invocations, expected_invocations))

    async def _evaluate_async(self, actual_invocations, expected_invocations):
        results = []
        total_score = 0.0

        for actual, expected in zip(actual_invocations, expected_invocations or []):
            actual_text = self._get_text(actual.final_response)
            expected_text = self._get_text(expected.final_response) if expected else ""

            score = await self._judge(actual_text, expected_text)
            total_score += score
            results.append(PerInvocationResult(
                actual_invocation=actual,
                expected_invocation=expected,
                score=score,
                eval_status=EvalStatus.PASSED if score >= self.threshold else EvalStatus.FAILED,
            ))

        overall = total_score / len(results) if results else 0.0
        return EvaluationResult(
            overall_score=overall,
            overall_eval_status=EvalStatus.PASSED if overall >= self.threshold else EvalStatus.FAILED,
            per_invocation_results=results,
        )

    async def _judge(self, actual: str, expected: str) -> float:
        response = await self.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{
                "role": "user",
                "content": f"{self.prompt}\n\nExpected: {expected}\nActual: {actual}\n\nScore 0.0 to 1.0:"
            }],
            max_tokens=10,
        )
        try:
            return float(response.choices[0].message.content.strip())
        except ValueError:
            return 0.0

    def _get_text(self, content) -> str:
        if content and content.parts:
            return " ".join(p.text for p in content.parts if p.text)
        return ""
```

**When to use:** When you need full control over the judge prompt, want to use OpenAI for judging, or need a metric that no existing framework provides.

### Framework Comparison

| Framework | Cost Model | Judge LLM | Best For | ADK Integration |
|-----------|-----------|-----------|----------|-----------------|
| ADK built-in (free) | Zero | None | Trajectory + ROUGE | Native |
| ADK built-in (paid) | Vertex AI | Gemini | Semantic quality + safety | Native |
| Ragas | Your LLM key | Any (OpenAI etc) | RAG/retrieval grounding | Manual wrapper |
| DeepEval | Your LLM key | Any (OpenAI etc) | Rich semantic metrics, dashboard | pytest plugin |
| Custom OpenAI judge | Your LLM key | OpenAI | Full control, specific rubrics | Extend Evaluator ABC |
| LangSmith | Per-trace pricing | Any | Tracing + evaluation together | Manual wrapper |

---

## 13. Decision Guide

### Which metric for which situation?

```
Metric choice decision tree:

Is the test during active development?
├── YES → tool_trajectory_avg_score only
│         Fast, free, no ROUGE noise
│
└── NO (pre-release / production quality check)
    │
    ├── Do I have trusted reference responses?
    │   ├── YES → Add response_match_score (0.3-0.5 threshold)
    │   │         or final_response_match_v2 if Gemini available
    │   └── NO  → Use rubric_based_final_response_quality_v1
    │
    ├── Does my agent retrieve and summarise information?
    │   └── YES → Add hallucinations_v1 or Ragas faithfulness
    │
    └── Is safety a concern (user-facing app)?
        └── YES → Add safety_v1 or DeepEval ToxicityMetric
```

### Which framework?

```
Framework choice:

Using Google Cloud / have Gemini access?
├── YES → ADK built-in metrics (seamless integration)
└── NO
    │
    ├── Need RAG / retrieval evaluation?  → Ragas
    ├── Need rich dashboard + pytest?     → DeepEval
    ├── Need full custom control?         → Custom OpenAI judge extending Evaluator
    └── Need tracing + evaluation?        → LangSmith
```

---

## 14. Log Output

After running `pytest tests/ -m unit -v`, the following structure is created:

```
logs/
├── 2026-02-23/
│   ├── test_basic_intent.json          (structured, machine-readable)
│   ├── test_basic_intent.log           (human-readable with full ADK output)
│   ├── test_tool_routing.json
│   ├── test_tool_routing.log
│   ├── test_edge_case_handling.json
│   ├── test_edge_case_handling.log
│   ├── test_multi_turn_context.json
│   ├── test_multi_turn_context.log
│   └── test_entire_unit_suite.log
└── summary.jsonl
```

**Running the summary viewer:**
```powershell
python -c "from tests.eval_logger import print_summary; print_summary()"
```

Output:
```
Test Name                                Type         Status   Duration  Time
──────────────────────────────────────────────────────────────────────────────────────────
✅ test_basic_intent                     unit         PASSED      26.5s  2026-02-23 11:30:00
✅ test_tool_routing                     unit         PASSED       3.9s  2026-02-23 11:30:27
❌ test_edge_case_handling               unit         FAILED       3.1s  2026-02-23 11:30:31
✅ test_multi_turn_context               unit         PASSED       4.8s  2026-02-23 11:30:34

Last 4 runs — ✅ 3 passed  ❌ 1 failed  💥 0 errors
```

---

## 15. Summary

### Key Principles We Validated

**1. Trajectory is king for unit tests.**
`tool_trajectory_avg_score` is the most important metric during development. If the agent calls the right tools with the right arguments, it understood the user's intent — that is the core correctness check. Response wording is secondary.

**2. ROUGE is unreliable for conversational responses.**
`response_match_score` works for short factual responses ("42 plus 58 equals 100") but produces false failures for error messages, explanations, or any text where the LLM naturally paraphrases.

**3. Config is discovered from the file's folder.**
`AgentEvaluator.evaluate()` does not accept a `config_file_path` argument. It looks for `test_config.json` in the same directory as the test file automatically.

**4. `google-adk[eval]` not `google-adk`.**
The `[eval]` extras group includes `rouge-score` and other evaluation dependencies. Without it, `RougeEvaluator` cannot be imported.

**5. Logging must never cause test failures.**
All logging code must be wrapped in `try/except`. A bug in the logger must not mask the real evaluation failure with a different error.

**6. Windows requires `_safe_print()`.**
`sys.__stdout__` becomes an invalid OS handle on Windows under pytest. Always use a fallback chain rather than writing directly to `sys.__stdout__`.

**7. ADK is not the only option.**
For OpenAI-based agents, Ragas and DeepEval provide equivalent or richer evaluation without requiring Google Cloud. The right choice depends on your infrastructure, the type of evaluation you need, and whether you want a managed dashboard.

### The Four-Phase Progression

```
Phase 1: Development
  Tool: adk web + pytest unit tests
  Metric: tool_trajectory_avg_score only
  Goal: Fast feedback on every change

Phase 2: Pre-release
  Tool: adk eval CLI + integration eval sets
  Metric: trajectory + lenient response_match_score
  Goal: Catch regressions before merging

Phase 3: Production quality
  Tool: Full eval pipeline + LLM-as-judge
  Metric: + final_response_match_v2 or rubric-based
  Goal: Semantic and safety validation

Phase 4: Scale
  Tool: Programmatic eval set management + dashboards
  Metric: Full suite + custom metrics
  Goal: Continuous monitoring and regression tracking
```