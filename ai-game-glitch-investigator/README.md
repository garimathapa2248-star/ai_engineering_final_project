# AI Game Glitch Investigator

A command-line agent that diagnoses game bugs from plain-language reports. It runs a visible 8-step investigation pipeline, retrieves grounding evidence from a local knowledge base, flags vague inputs before processing them, and scores its own confidence honestly.

Built as a final project extending a Streamlit number-guessing game from a prior module.

---

## Table of Contents

1. [Base Project](#base-project)
2. [Final Project Summary](#final-project-summary)
3. [New AI Features](#new-ai-features)
4. [Architecture](#architecture)
5. [Setup](#setup)
6. [Running the App](#running-the-app)
7. [Running the Evaluator](#running-the-evaluator)
8. [Sample Interactions](#sample-interactions)
9. [Guardrail Examples](#guardrail-examples)
10. [Evaluation Results](#evaluation-results)
11. [Design Decisions](#design-decisions)
12. [Testing Summary](#testing-summary)
13. [Reflection](#reflection)
14. [Limitations](#limitations)
15. [Future Improvements](#future-improvements)
16. [Demo Video](#demo-video)

---

## Base Project

The original project (from Module 1) was a **Streamlit number-guessing game intentionally shipped with bugs**. Its goal was to teach debugging by having students play a broken app, identify what was wrong, refactor game logic into a testable `logic_utils.py` module, and verify correctness through a `pytest` suite. The base project focused entirely on manual debugging, code organization, and test-driven development — no AI, no automation, and no NLP.

The student's task was to play the broken game, identify the bugs, fix them, move logic into `logic_utils.py`, and pass a `pytest` test suite.

**Original bugs in the base game:**
- Secret number reset on every button click (Streamlit `session_state` not used)
- Hint direction inverted — "go higher" when already too high
- Two-digit comparisons broken due to string/integer type mismatch
- Guess history not cleared when starting a new game
- Score formula applied an oversized penalty, producing negative scores immediately
- Difficulty levels had inverted attempt limits (Easy got fewer guesses than Hard)

**Base project scope:** Debug an existing app, write fixes, refactor into testable functions. No AI, no retrieval, no automation.

---

## Final Project Summary

This final project **flips the premise**: instead of a student manually hunting for bugs, an AI agent investigates bug reports submitted by developers and produces a structured diagnosis.

A developer types a description of their bug in plain English. The agent:
1. Validates the report and rejects anything too vague, too short, or off-topic
2. Flags specific missing details with actionable follow-up prompts
3. Classifies the bug into one of 17 known categories
4. Searches a curated knowledge base for the most relevant documented bugs
5. Generates a cause list and debugging steps grounded in that evidence
6. Self-checks its own diagnosis and assigns a confidence label
7. Returns a structured result with category, causes, fix steps, retrieved evidence, and a numeric confidence score

The base project's 10 Streamlit-specific bug patterns are preserved in the knowledge base. Seven additional general game bug categories (graphics, physics, save/load, performance, networking, UI, audio) were added to broaden coverage.

---

## New AI Features

### Retrieval-Augmented Generation (RAG)

A TF-IDF index is built at startup over 17 knowledge-base entries. When a report arrives, it is vectorized and compared against the index using cosine similarity. The top 3 matching entries — including their documented cause and solution — are injected into the diagnosis generation step to ground the output in real evidence rather than generic rules.

**Why TF-IDF instead of a vector database?** The knowledge base has 17 entries. At this scale, TF-IDF is deterministic, requires no external service, starts in under 10 ms, and produces interpretable similarity scores. The architecture is designed to swap in dense embeddings later without changing the retrieval interface.

### 8-Step Agentic Workflow

Each step is named, timed, and printed to the terminal as it runs. Steps 1–2 are pure validation. Steps 3–4 are retrieval and classification. Steps 5–7 build and review the diagnosis. Step 8 scores confidence. The agent halts early at Step 1 if the report fails validation, logging the rejection reason before exiting.

### Two-Layer Guardrails

**Hard gate (`validate_report`):** Rejects reports that are empty, fewer than 15 characters, fewer than 4 words, potentially gibberish (average word length > 14), or contain no game-domain vocabulary. A rejected report never proceeds to classification or retrieval.

**Soft assessment (`assess_vagueness`):** Runs only on reports that pass the hard gate. Checks for five categories of missing context — platform/engine, version/build, reproduction steps, frequency, and error messages. Returns specific, actionable prompts rather than a generic "add more detail" message. Missing details penalize the confidence score but do not block the investigation.

### Evidence-Weighted Confidence Scoring

Confidence is computed by the application, not asserted by the model. The formula rewards concrete evidence and penalizes uncertainty:

```
confidence = 0.50 × retrieval_signal
           + 0.35 × clarity_signal
           − 0.15  (if hedging language detected in diagnosis)
           − 0.05 × missing_detail_count  (capped at −0.20)
           − 0.20  (if category is "unknown")
           − 0.10  (if top retrieval score is near zero)
```

`retrieval_signal` is the cosine similarity of the top KB match. `clarity_signal` saturates at 30 words. There is no free base bonus — every point must be earned from evidence.

### Structured Logging

Every investigation is written in two formats simultaneously:
- `logs/app.log` — human-readable timestamped lines for monitoring
- `logs/investigations.jsonl` — one JSON object per run, including status, category, confidence, and all result fields, for offline analysis

---

## Architecture

The system is a single-process Python CLI with five distinct layers. User input enters through `main.py`, which hands the raw report to `glitch_agent.py`. The agent runs an 8-step linear pipeline: the first two steps are guardrail checks (hard validation, then soft vagueness assessment), steps 3–4 classify the bug and retrieve the three closest knowledge-base entries using TF-IDF cosine similarity, steps 5–7 build a structured diagnosis from the retrieved evidence and self-check it, and step 8 computes a confidence score from a formula that weights retrieval signal and report clarity. Results flow back to `main.py` for display and to `logger_config.py` for dual-format logging. The knowledge base and retriever are completely decoupled from the agent — swapping TF-IDF for dense embeddings requires changes only in `retriever.py`.

```
                        User Input (CLI)
                               │
                        ┌──────▼──────┐
                        │   main.py   │  argparse: --report / --quiet / interactive
                        └──────┬──────┘
                               │
                    ┌──────────▼──────────┐
                    │    glitch_agent.py  │  orchestrates 8 steps
                    └──┬──┬──┬──┬──┬──┬──┘
                       │  │  │  │  │  │
         Step 1  ──────┘  │  │  │  │  │  guardrails.validate_report()
         Step 2  ─────────┘  │  │  │  │  guardrails.assess_vagueness()
         Step 3  ────────────┘  │  │  │  keyword classifier (local)
         Step 4  ───────────────┘  │  │  retriever.GlitchRetriever.retrieve()
         Steps 5-7  ───────────────┘  │  local rule + KB diagnosis + self-check
         Step 8  ─────────────────────┘  _compute_confidence()
                               │
                    ┌──────────▼──────────┐
                    │   logger_config.py  │  → logs/app.log
                    │                     │  → logs/investigations.jsonl
                    └─────────────────────┘
                               │
                        ┌──────▼──────┐
                        │   main.py   │  formats and prints result dict
                        └─────────────┘

  ┌─────────────────────────────────────────┐
  │  retriever.py                           │
  │    GlitchRetriever                      │
  │      ├── TF-IDF vectorizer (sklearn)    │
  │      └── cosine_similarity (numpy)      │
  │            │                            │
  │            ▼                            │
  │    data/glitch_knowledge_base.txt       │
  │      17 entries × {title, category,    │
  │        symptoms, cause, solution, tags} │
  └─────────────────────────────────────────┘

  evaluator.py  ──  12 test cases, suppressed stdout, JSON report
```

> Full interactive Mermaid diagram (color-coded by layer, labeled data flows): [assets/architecture.md](assets/architecture.md)

---

## Setup

**Requirements:** Python 3.10 or later. No API key required — the system runs entirely locally.

```bash
# 1. Navigate to the project folder
cd ai-game-glitch-investigator

# 2. Create a virtual environment (recommended)
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Mac / Linux

# 3. Install dependencies
pip install -r requirements.txt
```

**Dependencies installed:** `scikit-learn`, `numpy` (for the TF-IDF retriever). The remaining entries in `requirements.txt` support the optional base-project Streamlit game and test suite.

---

## Running the App

### Interactive mode

```bash
python main.py
```

Type a bug report at the prompt and press Enter. Type `quit` or press `Ctrl+C` to exit.

### Single-report mode

```bash
python main.py --report "Every time I click Submit the secret number resets to a new value."
```

### Quiet mode (summary only, no evidence block)

```bash
python main.py --report "The hints are backwards." --quiet
```

### Also runnable: original Streamlit base game

```bash
streamlit run ../ai110-module1show-gameglitchinvestigator-starter/app.py
```

---

## Running the Evaluator

```bash
python evaluator.py
```

The evaluator runs 12 predefined test cases silently (agent step output is suppressed), then prints a per-case result table, a summary with accuracy and average confidence, and a failure mode breakdown. Full results are saved to `logs/eval_results.json`.

---

## Sample Interactions

### 1 — Well-described report: logic inversion bug

**Input:**
```
The hints are backwards. When my guess is too high it says go higher,
and when I am too low it tells me to go lower. The directions are wrong.
```

**Agent output:**
```
[Step 1/8] Validate bug report ················  ✓  passed (30 words)
[Step 2/8] Identify missing details ···········  ⚠  3 gap(s) noted
           · What platform or engine are you using? (e.g. Unity, Godot, Pygame, Streamlit, web browser)
           · What version or build? (e.g. v1.2, Unity 2023, latest update, beta build)
           · Are there any error messages in the console or terminal? If so, paste the exact text.
[Step 3/8] Classify glitch category ···········  ✓  logic_inversion
[Step 4/8] Retrieve knowledge base entries ····  ✓  3 match(es) | top score: 0.53
           [1] █████░░░ 0.53  Hints are inverted — higher says lower and lower says higher
           [2] ███░░░░░ 0.31  Variable resets on every button click
           [3] ██░░░░░░ 0.18  New game button does not reset the game status
[Step 5/8] Generate likely causes ·············  ✓  2 cause(s) identified
[Step 6/8] Suggest debugging / fix steps ······  ✓  2 step(s) generated
[Step 7/8] Self-check the answer ··············  ✓  Moderate confidence
           · Moderate confidence — This diagnosis is based on retrieved knowledge-base matches
             and keyword evidence from the bug report.
[Step 8/8] Score confidence ··················  ✓  ██████░░░░ 58% (total: 31 ms)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  ✓  Investigation Summary
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Category   : logic_inversion
  Confidence : ██████░░░░ 58%

  To improve this diagnosis, add:
  ────────────────────────────────────────────────
  ·  What platform or engine are you using?
  ·  What version or build?
  ·  Are there any error messages in the console or terminal?

  Retrieved Evidence  (RAG — what grounded this diagnosis)
  ────────────────────────────────────────────────
  [1] █████░░░ 0.53  Hints are inverted — higher says lower and lower says higher  (logic_inversion)
       ↳ The comparison operators or the returned hint strings are swapped.

  Likely Causes
  ────────────────────────────────────────────────
  • The comparison operators or the returned hint strings are swapped. A guess
    greater than the secret returns the "Too Low" message instead of "Too High".
  • The comparison logic for hints may be inverted, causing high guesses and
    low guesses to display the wrong message.

  Debugging Steps
  ────────────────────────────────────────────────
  1. Check the if-else branches in the check_guess function. When guess > secret
     the message should be "Go LOWER". Swap the messages or fix the operators.
  2. Check the conditional branches for guess > target and guess < target,
     then swap the hint messages if needed.

  Self-Check
  ────────────────────────────────────────────────
  Moderate confidence — This diagnosis is based on retrieved knowledge-base
  matches and keyword evidence from the bug report.

  Total latency : 31 ms
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

### 2 — Vague but valid report: score category, low detail

**Input:**
```
The game score is wrong and something seems broken.
```

**Agent output (summary block):**
```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  ⚠  Investigation Summary  (low confidence)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Category   : score_calculation
  Confidence : ███░░░░░░░ 29%

  To improve this diagnosis, add:
  ────────────────────────────────────────────────
  ·  What platform or engine are you using?
  ·  What version or build?
  ·  What are the exact steps to reproduce this?
  ·  How often does this happen?
  ·  Are there any error messages in the console or terminal?

  Retrieved Evidence  (RAG — what grounded this diagnosis)
  ────────────────────────────────────────────────
  [1] ████░░░░ 0.39  Score goes deeply negative after one wrong guess  (score_calculation)
       ↳ The scoring formula subtracts too many points per wrong guess.
  ...
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

All five vagueness prompts are triggered. Confidence is penalized to 29% — below the 40% low-confidence threshold — and the status header reflects that.

---

### 3 — Physics bug: general game category (not Streamlit-specific)

**Input:**
```
My character falls through the floor when jumping near the edge of a platform.
Collision detection seems broken at the boundary. Happens every time on Hard mode.
```

**Agent output (summary block):**
```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  ✓  Investigation Summary
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Category   : physics_bug
  Confidence : ███████░░░ 67%

  Retrieved Evidence  (RAG — what grounded this diagnosis)
  ────────────────────────────────────────────────
  [1] ██████░░ 0.61  Character clips through walls or falls through the floor  (physics_bug)
       ↳ The collision detection runs too infrequently relative to the object's
         speed (tunneling), or the collision shapes do not match the visible geometry.

  Likely Causes
  ────────────────────────────────────────────────
  • The collision detection runs too infrequently relative to the object's speed
    (tunneling), or the collision shapes do not match visible geometry.
  • The player may be spawning below a collider or the floor collision mesh may
    be missing near platform edges.

  Debugging Steps
  ────────────────────────────────────────────────
  1. Use continuous collision detection (CCD) for fast-moving objects. Ensure
     collider shapes are aligned with visible meshes.
  2. Inspect collision meshes, spawn position, and checkpoint restore coordinates.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## Guardrail Examples

### Hard rejection — report too short

```
Input  : "broken"
Output : ✗  Report is too vague. Use at least four words to describe what you observed.
Status : needs_revision  (investigation halted at Step 1, no retrieval performed)
```

### Hard rejection — gibberish input

```
Input  : "asdfghjkl qwerty zxcvbnm poiuyt"
Output : ✗  Report appears to contain gibberish or non-English text.
Status : needs_revision
```

### Hard rejection — completely off-topic

```
Input  : "I want to know the weather forecast for tomorrow in New York City please."
Output : ✗  This does not appear to describe a game bug. Please describe a specific
            issue you observed while playing or coding the game.
Status : needs_revision
```

### Soft flag — vague but processable

A report that passes the hard gate but lacks platform, version, reproduction steps, frequency, or error messages will produce up to five targeted follow-up prompts. The investigation continues, but confidence is reduced by 0.05 per missing detail (capped at −0.20 total).

---

## Evaluation Results

Run with `python evaluator.py`. The evaluator suppresses agent step output during the run and shows it only for failing cases.

**Test case breakdown (12 total):**

| ID | Description | Checks |
|----|-------------|--------|
| TC-01 | State management — secret resets on click | guardrail, category, conf_min, vagueness, evidence |
| TC-02 | Logic inversion — hints point wrong direction | guardrail, category, conf_min, evidence |
| TC-03 | Type mismatch — two-digit comparison wrong | guardrail, category, conf_min, evidence |
| TC-04 | History not cleared after new game | guardrail, category, conf_min, evidence |
| TC-05 | Score drops to negative on Hard mode | guardrail, category, conf_min, evidence |
| TC-06 | Physics bug — falls through floor | guardrail, category, conf_min, evidence |
| TC-07 | Performance — FPS drops over time | guardrail, category, conf_min, evidence |
| TC-08 | Audio bug — sound loops indefinitely | guardrail, category, conf_min, evidence |
| TC-09 | Vague valid report — confidence capped | guardrail, conf_max, vagueness, evidence |
| TC-10 | GUARDRAIL — report too short | guardrail, status |
| TC-11 | GUARDRAIL — gibberish input | guardrail, status |
| TC-12 | GUARDRAIL — off-topic input | guardrail, status |

**Metrics reported:**
- Pass / fail per case with per-check breakdown
- Overall accuracy (passed / total)
- Average confidence across diagnosable cases only (status ≠ `needs_revision`)
- Failure mode analysis grouped by check type (category mismatch, confidence inflation, retrieval failure, etc.)

Full results written to `logs/eval_results.json` after each run.

---

## Design Decisions

**Local-only operation, no external API.**
The system uses TF-IDF retrieval and keyword-based classification rather than an LLM API call. This makes every run deterministic, requires no API key or internet connection, and produces sub-50 ms latency on all test cases. The prompt templates in `prompts.py` are preserved to make an LLM integration straightforward to add later.

**Two-layer guardrail design.**
Hard rejection and soft vagueness assessment are intentionally separate. Hard rejection stops the pipeline immediately — no retrieval, no logging of a result. Soft vagueness lets the investigation proceed so the developer still gets a useful (if penalized) diagnosis rather than a dead end. This matches how a human reviewer would handle the two cases differently.

**Confidence is earned, not given.**
An earlier version of the confidence formula included a +0.15 base bonus. This caused short, vague reports to claim ~15% confidence despite having almost no evidence. Removing the base bonus means every percentage point requires either a strong retrieval match or a detailed report, which makes the score honest enough to be useful.

**Status field drives display and logging separately.**
Four status values — `completed`, `low_confidence`, `insufficient_info`, `needs_revision` — are propagated through the result dict. This lets `main.py` adjust the output header, lets `logger_config.py` log a structured status field, and lets the evaluator assert specific status values in test cases, all without the three components needing to share logic.

**RAG evidence displayed explicitly.**
Surfacing the retrieved KB entry — score bar, title, category, and first sentence of cause — gives the developer transparency about what grounded the diagnosis. It also makes it obvious when the retriever found a strong match versus when it fell back to weaker keyword evidence.

---

## Testing Summary

**What worked well:**

The guardrail layer was the most reliable component. All three hard-rejection cases (too-short, gibberish, off-topic) pass consistently across every run because the validation rules are deterministic — no model inference, no retrieval. The two-layer separation (hard gate vs. soft vagueness) proved to be the right design: it meant that a poorly-described but technically valid report still produced a useful diagnosis rather than a dead end.

Retrieval accuracy was strong for the 10 Streamlit-specific bug categories. Reports that used vocabulary close to the knowledge base entries — words like "reset", "hint", "score", "session state" — consistently returned a top cosine similarity score above 0.45, which in practice translated to a grounded, accurate diagnosis.

**What didn't work as expected:**

The keyword classifier (Step 3) is brittle for paraphrased reports. During development, a type-mismatch report written without the words "string", "integer", or "compare" was misclassified as `unknown`, triggering a −0.20 confidence penalty even though the retriever found the right KB entry. The classifier and retriever are not coordinated — the classifier fires first and can penalize a report that the retriever would have handled correctly.

Confidence calibration took multiple iterations. The initial formula included a +0.15 base bonus that caused vague reports to claim 15%+ confidence with no evidence. Removing the base bonus and capping the vagueness penalty at −0.20 produced scores that felt honest: reports with strong retrieval matches score 55–70%, and genuinely vague reports fall to 25–35%.

**What was learned:**

Deterministic scoring formulas are easier to trust than model-asserted confidence — but they require careful weight tuning and expose every edge case explicitly. Writing the evaluator before finalizing the confidence formula forced each design choice to be defensible against a specific test case, which was more effective than informal manual testing.

---

## Reflection

This project made clear how much structure matters in an AI system even when there is no large language model involved. The 8-step pipeline with named, timed steps forced every intermediate decision to be explicit and inspectable — if a step produces a wrong result, it is immediately visible in the terminal output rather than hidden inside a black box. That visibility is something worth preserving even when integrating a more powerful model later.

The hardest design question was where to draw the line between "stop the user" and "proceed with a warning." Early versions either rejected too aggressively (blocking reports that a human reviewer would have processed) or too permissively (producing confident-looking diagnoses from nearly empty input). The two-layer guardrail that emerged — hard rejection for truly invalid input, soft vagueness flags for processable-but-incomplete input — is a pattern that generalizes well beyond bug investigation.

Building the confidence scoring formula surfaced a broader lesson about AI honesty: a system that expresses uncertainty transparently is more useful than one that always sounds confident. Developers who receive a 28% confidence score with five specific follow-up prompts know exactly what to do next. Developers who receive a 75% score on a vague diagnosis may act on bad information. Making a system calibrated enough to be trusted is harder than making it sound authoritative, and it is the more important goal.

---



- **Knowledge base size.** The KB has 17 entries. Bugs outside these categories will score low on retrieval and fall through to keyword-only diagnosis, which is shallower and less precise.

- **Keyword classifier is brittle.** Step 3 uses word overlap counts. A report that describes a type mismatch without using the words "string", "integer", "10", "compare", or "two-digit" will likely be classified as `unknown`, which triggers a −0.20 confidence penalty.

- **TF-IDF has no semantic understanding.** Two semantically identical sentences with different vocabulary may score very differently. The classifier has no understanding of synonyms or paraphrase.

- **Confidence scores are heuristic.** The formula approximates evidence quality but does not measure whether the diagnosis is actually correct. A short but precise report for a rare bug might score lower than a long, vague report.

- **Evaluation checks behavior, not diagnosis quality.** The 12 test cases verify category labels, confidence thresholds, and guardrail behavior. No test checks whether the causes and fix steps are medically accurate, only whether they are present.

---

## Future Improvements

- **LLM-backed diagnosis generation.** The local keyword/rule system is a working baseline. Swapping Step 5 to call Claude (using the existing prompt templates in `prompts.py`) would improve cause quality and handle edge cases the keyword rules miss. The architecture is designed to make this a single-function replacement.

- **Expanded knowledge base.** Adding 30–50 entries with more granular bug variants would improve retrieval precision across more bug types. The retriever's interface does not need to change.

- **Dense embeddings for retrieval.** Replacing TF-IDF with `sentence-transformers` would allow semantic similarity matching. A report saying "my player clips through solid geometry" would match the physics bug entry even if none of the exact words overlap.

- **Streamlit web interface.** A browser UI with a text area, step progress bar, and collapsible evidence panel would make the tool accessible to non-CLI users without changing the agent logic.

- **Persistent evaluation tracking.** Running `evaluator.py` currently overwrites `logs/eval_results.json`. Appending results with a run timestamp would allow tracking accuracy trends as the knowledge base grows.

---

## Demo Video

[https://drive.google.com/file/d/1ZV0Qre5BbRgqnXObl5cRmkKIHGD4-Efz/view?usp=sharing]

The demo shows:
1. Interactive mode with a well-described bug report (full 8-step output)
2. A vague report triggering vagueness prompts and low confidence
3. Three guardrail rejections (too short, gibberish, off-topic)
4. The evaluator running and printing the 12-case results table

---

## File Reference

| File | Purpose |
|------|---------|
| `main.py` | CLI entry point — interactive, `--report`, and `--quiet` modes |
| `glitch_agent.py` | 8-step investigation orchestrator; classifier; diagnosis; confidence scoring |
| `guardrails.py` | `validate_report()` hard gate + `assess_vagueness()` soft assessment |
| `retriever.py` | TF-IDF index builder and cosine similarity search over the knowledge base |
| `prompts.py` | Prompt templates (preserved for future LLM integration) |
| `logger_config.py` | Python `logging` → `logs/app.log`; JSONL writer → `logs/investigations.jsonl` |
| `evaluator.py` | 12-case evaluation suite; accuracy, avg confidence, failure mode analysis |
| `data/glitch_knowledge_base.txt` | 17 documented bug entries (10 Streamlit-specific + 7 general game categories) |
| `logs/app.log` | Human-readable timestamped log (auto-created) |
| `logs/investigations.jsonl` | One JSON line per investigation run (auto-created) |
| `logs/eval_results.json` | Written by `evaluator.py` after each eval run |
| `model_card.md` | System description, guardrails table, confidence formula, limitations |

---

## Rubric Checklist

| Item | How it is satisfied |
|------|---------------------|
| Base project identified | Original `app.py` + `logic_utils.py` + `tests/` in the module starter folder; 10 base bugs preserved in KB |
| Substantial AI/NLP feature | TF-IDF RAG retrieval + keyword classifier + evidence-weighted confidence scoring |
| Architecture diagram | ASCII diagram above; full Mermaid version at [assets/architecture.md](assets/architecture.md) |
| End-to-end CLI demo | `python main.py` |
| Guardrail component | `guardrails.py` — hard validation gate + soft vagueness assessment |
| Logging | `logger_config.py` — `app.log` + `investigations.jsonl` with status field |
| README / setup | This file |
| RAG (stretch) | `retriever.py` — TF-IDF over `data/glitch_knowledge_base.txt`; top match grounds diagnosis |
| Agentic workflow (stretch) | 8 named, visible steps in `glitch_agent.py`; early exit on guardrail failure |
| Evaluation script (stretch) | `evaluator.py` — 12 test cases, per-check breakdown, failure mode analysis, JSON export |
