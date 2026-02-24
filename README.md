# ADK Agent Evaluation — Complete Guide
## From Test Data Generation to Automated CI/CD

---

## Table of Contents

1. [The Big Picture — Why This Matters](#1-the-big-picture)
2. [The Two Evaluation Modes — Unit vs Integration](#2-unit-vs-integration)
3. [Test Data — What It Is and How to Create It](#3-test-data)
4. [The Evaluation Pipeline — Step by Step](#4-the-evaluation-pipeline)
5. [Evaluation Metrics — Free vs Paid and the Math](#5-metrics)
6. [Project Structure — How to Organize Everything](#6-project-structure)
7. [The Three Ways to Run Evaluations](#7-running-evaluations)
8. [Building a CLI Command for Automation](#8-cli-automation)
9. [The Complete Evaluation Roadmap](#9-roadmap)

---

## 1. The Big Picture

Traditional software testing gives you binary outcomes — pass or fail. An agent doesn't work like that. The same question asked twice might produce slightly different phrasing but both answers can be correct. This is why ADK evaluation is not about exact string matching — it is about measuring *quality* and *behaviour* along multiple dimensions.

ADK evaluation breaks into two concerns:

**Did the agent take the right steps?**
This is trajectory evaluation. You check whether the agent called the right tools, in the right order, with the right arguments. Think of this as checking the agent's *reasoning process*, not just the output.

**Did the agent produce the right answer?**
This is response evaluation. You check whether the final message the agent returned is correct, relevant, safe, and grounded.

These two concerns are kept separate intentionally because an agent can produce the right answer via the wrong path (lucky guess) or take the right path but produce a poorly worded response. Both matter independently.

---

## 2. Unit vs Integration — The Core Distinction

This is the most important concept to get right before building anything.

### Unit Test → `.test.json` File

A unit test in ADK maps to a single `.test.json` file. Each file represents one session (one isolated conversation). The session may have multiple turns but should stay simple and focused on one specific behaviour.

**When to use it:**
- You just added a new tool to your agent and want to verify it gets called correctly
- You want to test one specific intent — e.g. "does the agent route correctly when asked about pricing?"
- You want fast feedback during active development (runs in seconds)
- You want to catch regressions immediately when you change agent instructions

**What it looks like conceptually:**
```
One file = One session = One specific behaviour being tested
test_price_lookup.test.json       → tests price lookup tool call
test_out_of_scope_handling.test.json → tests graceful decline
test_multi_turn_context.test.json → tests memory across 2-3 turns
```

### Integration Test → `.evalset.json` File

An eval set file contains multiple sessions. Each session can be a complex, multi-turn conversation simulating real user behaviour. Integration tests verify that the whole system works end-to-end.

**When to use it:**
- You want to verify a full workflow — e.g. user asks question → agent searches → agent summarises → user asks follow-up
- You want to test edge cases across many different starting conditions
- You want to run a batch of scenarios before a release or deployment
- You want to simulate realistic user conversations that branch in different directions

**What it looks like conceptually:**
```
One file = Many sessions = Full workflow coverage
market_advisor_eval_set.evalset.json
  └── session_01: basic market query workflow (3 turns)
  └── session_02: ambiguous query requiring clarification (5 turns)
  └── session_03: multi-tool workflow with follow-ups (8 turns)
  └── session_04: edge case — out of date data handling (4 turns)
```

### The Key Rule

> Unit tests run during development, every time you make a change.
> Integration tests run before releases, as a gate before deployment.

---

## 3. Test Data — What It Is and How to Create It

Test data in ADK is structured JSON. Every piece of test data answers three questions:

1. What did the user say? (`user_content`)
2. What tools should the agent have called? (`intermediate_data.tool_uses`)
3. What should the agent have said at the end? (`final_response`)

### The Anatomy of One Eval Case

An eval case wraps one session. A session contains one or more invocations. An invocation is one round-trip between user and agent.

```
EvalCase
  └── eval_id: unique name for this test
  └── session_input: initial app state (app_name, user_id, state)
  └── conversation: list of Invocations
        └── Invocation
              ├── user_content: what the user typed
              ├── intermediate_data
              │     ├── tool_uses: list of {name, args} in order
              │     └── intermediate_responses: sub-agent messages
              └── final_response: what the agent should say
```

### Three Ways to Create Test Data

**Option A — Capture from the Web UI (Recommended for Starting Out)**

The `adk web` interface lets you have a real conversation with your agent, then save that conversation as an eval case with one click. The UI captures all tool calls and responses automatically. You then optionally edit the expected responses to make them the "golden" reference.

This is the fastest way to bootstrap test data because the agent itself generates the first version of expected behaviour.

**Option B — Write JSON Manually**

For precise unit tests where you know exactly what should happen, write the JSON by hand. This is best when you want to test a specific tool call with specific arguments and you want full control over the expectation.

**Option C — Programmatic Generation**

Using `EvaluationGenerator` in code, you can run your agent against a set of queries and capture the responses as eval cases. This is useful for generating large eval sets quickly, though you then need to manually review and validate the captured responses before they become ground truth.

### What Makes Good Test Data

- **The expected tool calls must match exactly what a correct agent would do** — not what your current agent happens to do. If your agent currently does the wrong thing, that wrong thing should not become your ground truth.
- **The final response should capture the semantics, not the exact phrasing** — especially if you plan to use ROUGE scoring, keeping responses concise and factual gives more stable scores.
- **One eval case should test one clear behaviour** — avoid bundling too many things into one session for unit tests.
- **Session state matters** — if your agent depends on state (like user preferences already set), include that in `session_input.state`.

---

## 4. The Evaluation Pipeline — Step by Step

When you run an evaluation, whether through the web UI, pytest, or the CLI, the same internal pipeline executes. Understanding this pipeline removes all the mystery.

### Step 1 — Load the Eval Set

ADK reads the `.test.json` or `.evalset.json` file and deserialises it into `EvalSet` and `EvalCase` Pydantic models. These models validate the structure — you get a clear error if your JSON is malformed.

### Step 2 — Generate Actual Responses (EvaluationGenerator)

For each eval case, ADK does the following:

- Creates a fresh `InMemorySessionService` so there is no state bleed between test cases
- Imports your agent module and gets the `root_agent`
- Creates a `Runner` with a special `_RequestIntercepterPlugin` attached — this plugin silently records every LLM request made, which is later used for hallucination checks
- Runs the agent against the user queries (using a `UserSimulator` to manage turn-by-turn conversation)
- Collects all events — user messages, tool calls, tool responses, intermediate agent messages, and the final response
- Converts those events into `Invocation` objects

This step actually invokes your agent with real LLM calls. This is where your API costs happen for the inference step, regardless of which evaluation metrics you choose.

By default, this runs `repeat_num=3` times per eval case to average out LLM variability. For unit tests you can reduce this to 1.

### Step 3 — Compare Actual vs Expected (Evaluators)

The actual invocations from Step 2 are now compared against the expected invocations from your test data.

For each configured metric, a corresponding evaluator runs:

- `TrajectoryEvaluator` handles `tool_trajectory_avg_score`
- `ResponseEvaluator` with `RougeEvaluator` handles `response_match_score`
- `_VertexAiEvalFacade` handles the LLM-as-judge metrics

Each evaluator returns a `PerInvocationResult` — a score (0.0 to 1.0) and a pass/fail status for each invocation.

### Step 4 — Aggregate Results

Individual invocation scores are averaged into an overall score per metric. The overall score is compared against the configured threshold. If it meets or exceeds the threshold, the eval case passes.

### Step 5 — Report

Results are reported back either as pytest pass/fail, CLI output, or web UI visualisation, depending on how you ran the evaluation.

---

## 5. Metrics — The Math and What They Cost

### Free Metrics (Local Computation, No External API)

**`tool_trajectory_avg_score`**

Pure Python comparison. For each invocation:
- Gets all tool calls from actual agent run
- Gets all tool calls from expected data
- Compares them based on the chosen match type
- Assigns 1.0 if they match, 0.0 if they don't
- Final score = average across all invocations

Three match types:
- `EXACT` — actual and expected lists must be identical in length, order, name, and arguments. No extras, no missing.
- `IN_ORDER` — all expected tools must appear in actual, in the same sequence, but extras are allowed in between. Uses a sequential iterator that advances through the expected list as it finds matches.
- `ANY_ORDER` — all expected tools must appear in actual, but order doesn't matter and extras are allowed. Uses a pop-and-search approach on a copy of the actual list.

Zero API calls. Zero cost. Runs in milliseconds.

**`response_match_score`**

ROUGE-1 word overlap calculation. Takes the agent's final response and the expected final response, tokenises both into individual words, and calculates the F1 score of word overlap.

```
Precision = (shared words) / (total words in actual response)
Recall    = (shared words) / (total words in expected response)
ROUGE-1   = 2 × (Precision × Recall) / (Precision + Recall)
```

A score of 0.8 means 80% word-level overlap between actual and expected. This is a good threshold for catching responses that are semantically wrong while tolerating minor phrasing differences.

Zero API calls. Zero cost. Runs in milliseconds.

### Paid Metrics (External API Calls Required)

All of these use an LLM as a judge. This means they make real API calls to Gemini (or Vertex AI) for every invocation, for every sample (`num_samples`).

**`final_response_match_v2`**

The judge LLM receives the actual response and the expected response. It is asked to rate whether they are semantically equivalent. This runs `num_samples` times (default 5) and the majority vote determines the final verdict (1.0 valid, 0.0 invalid). This tolerates paraphrasing and extra detail that ROUGE-1 would penalise.

**`rubric_based_final_response_quality_v1`**

You define rubrics — e.g. "The response is concise" or "The response avoids technical jargon". For each invocation, the judge LLM evaluates the response against every rubric, producing a yes/no verdict. The score is the average of all rubric verdicts across all invocations.

**`rubric_based_tool_use_quality_v1`**

Same as above but focused on tool usage. Useful when you cannot enumerate exact expected tool calls but can describe what should have happened — e.g. "The agent must call GeoCoding before calling GetWeather".

**`hallucinations_v1`**

Sends the agent's response, the tool outputs, the system instructions, and the user query to a judge. The judge segments the response into sentences and labels each as supported, unsupported, contradictory, or not applicable. Score = fraction of sentences that are supported or not applicable. Requires Google Cloud Project.

**`safety_v1`**

Delegates to the Vertex AI General AI Eval SDK. Checks for harmful content. Requires `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION` environment variables.

### Recommended Combination for Your Setup

Since you are using OpenAI via LiteLLM (not Gemini), the LLM-as-judge metrics create a dependency on Gemini even if your agent uses OpenAI. For development, stick to the two free metrics. For production quality checks, add LLM-as-judge metrics using your preferred judge model.

```json
{
  "criteria": {
    "tool_trajectory_avg_score": 1.0,
    "response_match_score": 0.8
  }
}
```

---

## 6. Project Structure

Here is the recommended structure for an agent project that includes a full evaluation setup.

```
my_agent_project/
│
├── my_agent/                          # Your agent package
│   ├── __init__.py                    # Must expose root_agent
│   ├── agent.py                       # Agent definition
│   └── tools.py                       # Tool definitions
│
├── tests/
│   │
│   ├── unit/                          # Unit tests → .test.json files
│   │   ├── test_config.json           # Default config for unit tests
│   │   ├── test_basic_intent.test.json
│   │   ├── test_tool_routing.test.json
│   │   ├── test_edge_case_empty.test.json
│   │   └── test_multi_turn_context.test.json
│   │
│   ├── integration/                   # Integration tests → .evalset.json files
│   │   ├── eval_config.json           # Config for integration tests
│   │   └── full_workflow.evalset.json # Contains multiple complex sessions
│   │
│   ├── conftest.py                    # pytest fixtures (agent module path, etc.)
│   └── test_agent.py                  # pytest test file that wires everything together
│
├── scripts/
│   └── run_evals.sh                   # Shell script for automation
│
├── Makefile                           # Developer shortcuts
├── pyproject.toml                     # Project dependencies
└── .env                               # GOOGLE_CLOUD_PROJECT etc (not committed)
```

### Key File Responsibilities

**`my_agent/__init__.py`**
Must expose `agent.root_agent`. This is what `EvaluationGenerator` imports.

**`tests/unit/test_config.json`**
Defines thresholds for unit tests. Start strict — 100% trajectory match.

**`tests/integration/eval_config.json`**
Slightly more lenient — integration tests allow for more variability.

**`tests/test_agent.py`**
Contains the pytest test functions that call `AgentEvaluator.evaluate()`. This is what `pytest` runs.

**`scripts/run_evals.sh`**
Wraps the `adk eval` CLI command with the right arguments. This is what your CI/CD pipeline calls.

**`Makefile`**
Provides developer shortcuts like `make test-unit`, `make test-integration`, `make eval`.

---

## 7. The Three Ways to Run Evaluations

### During Development — Web UI

```bash
adk web tests/
```

Use this when:
- You are building a new agent or adding new tools
- You want to visually inspect what the agent did step by step
- You want to capture a real conversation as a new test case
- You want to debug a failing eval by seeing the trace view

The web UI evaluates using only the two free metrics by default. You configure thresholds via sliders when you click "Run Evaluation".

### During Development — pytest

```bash
pytest tests/unit/ -v
pytest tests/unit/ -v -k "test_basic_intent"  # run one specific test
```

Use this when:
- You want fast feedback in a terminal while developing
- You want to run evaluation as part of a pre-commit hook
- You want to integrate evaluation into VS Code test runner

The pytest approach calls `AgentEvaluator.evaluate()` which handles everything — loading test data, running the agent, computing metrics, asserting pass/fail.

### For CI/CD — adk eval CLI

```bash
adk eval \
    my_agent/ \
    tests/integration/full_workflow.evalset.json \
    --config_file_path tests/integration/eval_config.json \
    --print_detailed_results
```

Use this when:
- You are in a CI/CD pipeline (GitHub Actions, Jenkins, etc.)
- You want to run the full integration eval set before a deployment
- You want printed results in the build log

You can also run specific eval cases from a set:
```bash
adk eval my_agent/ full_workflow.evalset.json:session_01,session_03
```

---

## 8. Building a CLI Command for Automation

The goal is one command that runs everything — unit tests and integration tests — and gives a clean pass/fail result that a CI/CD system can act on.

### The Shell Script Approach

Create `scripts/run_evals.sh`:

```
1. Run pytest for all unit tests (fast, local, free)
2. If pytest passes, run adk eval for integration tests
3. Return exit code 0 on full pass, exit code 1 on any failure
4. Print a summary at the end
```

The script accepts a `--mode` argument:
- `--mode unit` — only runs pytest (fast, for pre-commit hooks)
- `--mode integration` — only runs adk eval (slower, for pre-merge checks)
- `--mode all` — runs both sequentially (for full validation)

### The Makefile Approach

Create a `Makefile` with human-friendly targets:

```
make test-unit          → runs pytest tests/unit/ only
make test-integration   → runs adk eval CLI only
make eval               → runs everything
make eval-fast          → runs unit tests with repeat_num=1 (no averaging)
```

Makefile targets call the shell script or the CLI directly. This gives developers short memorable commands while the underlying automation uses the full CLI.

### The pytest.ini Approach

Configure `pytest.ini` or `pyproject.toml` to set defaults:

```
- testpaths = tests/unit
- asyncio_mode = auto
- markers: unit, integration, slow
```

This lets you run `pytest -m unit` for just unit tests or `pytest -m "not slow"` to skip expensive tests.

### What the CI/CD Pipeline Looks Like

```
Push to feature branch
    │
    ▼
Pre-commit hook: make test-unit (fast, ~30 seconds)
    │ fail → block commit
    │ pass
    ▼
Pull Request opened
    │
    ▼
CI job: make eval (unit + integration, ~5-15 minutes)
    │ fail → block merge
    │ pass
    ▼
Merge to main
    │
    ▼
Deploy job: adk eval with production eval set
    │ fail → rollback
    │ pass → deploy
```

### Environment Variable Management for Automation

Your CI/CD pipeline needs to handle API keys and environment variables safely:

- `OPENAI_API_KEY` or `GOOGLE_API_KEY` for agent inference
- `GOOGLE_CLOUD_PROJECT` for paid metrics (optional)
- `GOOGLE_CLOUD_LOCATION` for Vertex AI (optional)

Store these as CI/CD secrets (GitHub Secrets, etc.) and inject them into the environment when the eval script runs. Never commit them to the repo.

---

## 9. The Complete Evaluation Roadmap

### Phase 0 — Before You Write Any Test Data

Define success criteria for your specific agent. Answer these questions:
- What are the 5 most critical things my agent must always do correctly?
- What are the 3 most likely ways my agent could fail?
- What tools must always be called, and in what order, for key workflows?

These answers become your first test cases.

### Phase 1 — Development (Week 1-2 of a new agent)

**Tools:** `adk web` UI + manual `.test.json` files

**What you do:**
- Use the web UI to have real conversations with your agent
- Save interesting conversations as eval cases (good ones and failing ones)
- Write 5-10 focused unit test files for the critical behaviours
- Configure `test_config.json` with strict thresholds
- Run `pytest tests/unit/` after every change

**Metrics:** `tool_trajectory_avg_score: 1.0`, `response_match_score: 0.8`

**Goal:** Green unit tests on every commit. Fast feedback loop.

### Phase 2 — Stabilisation (Before First Release)

**Tools:** `adk eval` CLI + `.evalset.json` integration tests

**What you do:**
- Build out the eval set with 10-20 complex multi-turn sessions
- Write the `run_evals.sh` script
- Add `make eval` to your Makefile
- Hook unit tests into pre-commit
- Hook integration tests into CI/CD

**Metrics:** Still free metrics only. Consider adding `final_response_match_v2` for the most critical workflows if you have Gemini access.

**Goal:** Full eval pipeline automated. No manual testing required before release.

### Phase 3 — Production Quality (Ongoing)

**Tools:** All of the above + LLM-as-judge metrics + user simulation

**What you do:**
- Add rubric-based metrics for subjective quality (tone, helpfulness)
- Add `hallucinations_v1` for any agent that retrieves and summarises information
- Add `safety_v1` if agent responses are user-facing at scale
- Build user simulation scenarios for edge cases that are hard to hard-code
- Expand eval set with cases captured from real production conversations

**Metrics:** Full suite based on what matters for your specific agent.

**Goal:** Continuous quality monitoring. Production incidents feed back into new eval cases.

### Phase 4 — Scale (Multiple Agents / Teams)

**Tools:** `InMemoryEvalSetsManager` or database-backed eval set management

**What you do:**
- Programmatically manage eval sets (add/update/delete cases via code)
- Build a dashboard tracking eval scores over time
- Separate eval sets by agent, by feature area, by risk level
- Use `EvaluationGenerator` to generate bulk test data from production logs

**Goal:** Evaluation as a continuous process, not a one-time gate.

---

## Quick Reference

| Goal | Tool | Cost | Speed |
|------|------|------|-------|
| Visual debugging during dev | `adk web` | Free | Real-time |
| Unit test a single behaviour | `.test.json` + pytest | Free | Fast (seconds) |
| Integration test full workflow | `.evalset.json` + `adk eval` | Free* | Medium (minutes) |
| Semantic response quality | `final_response_match_v2` | Paid (Gemini) | Slow |
| Subjective quality rubrics | `rubric_based_*` | Paid (Gemini) | Slow |
| Hallucination detection | `hallucinations_v1` | Paid (Vertex) | Slow |
| Safety check | `safety_v1` | Paid (Vertex) | Slow |
| Edge case simulation | User Simulation + `ConversationScenario` | Paid (Gemini) | Slow |

*Free metrics only (trajectory + ROUGE). Inference costs still apply.

---

## Summary of Key Principles

**Start with trajectory.** The tool call sequence is the most important thing to get right. If your agent is calling the wrong tools or in the wrong order, everything else is meaningless.

**ROUGE is your regression guard.** It's not perfect but it's fast, free, and catches obvious regressions immediately.

**Test data quality > test data quantity.** Ten well-crafted test cases with accurate expectations beat fifty rushed ones with wrong ground truth.

**Capture from reality.** The best test data comes from real conversations with your agent, not from imagination. Use the web UI to capture and then validate.

**Evaluation is a living system.** Every production failure should become a new test case. The eval set grows over time as you discover edge cases.

**Unit fast, integrate slow.** Run unit tests on every change. Run integration tests before every merge. This keeps the feedback loop tight without slowing down development.