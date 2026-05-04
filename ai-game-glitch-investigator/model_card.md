# Model Card — AI Game Glitch Investigator

**Version:** 1.0  
**Date:** 2026-05-03  
**Author:** Garima Thapa  
**Course:** AI Engineering — Final Project

---

## System Overview

| Field | Value |
|-------|-------|
| System type | Rule-based NLP pipeline with TF-IDF retrieval |
| External model API used | None — fully local, no internet required |
| Language | Python 3.10+ |
| Retrieval method | TF-IDF vectorization + cosine similarity (scikit-learn) |
| Classification method | Keyword frequency scoring across 14 named categories |
| Knowledge base | 17 hand-written bug entries (10 Streamlit-specific, 7 general game) |
| Latency | < 50 ms per investigation on a standard laptop |

> **Important note on terminology:** This system is named "AI Game Glitch Investigator" and uses NLP techniques (TF-IDF, keyword analysis, retrieval-augmented generation pattern). It does not call a large language model or any external AI service. All diagnosis text is generated from rule-based templates grounded by retrieved knowledge-base content.

---

## 1. Intended Use

This system is a **learning and debugging aid** for student developers working on small game projects. It is designed to:

- Accept a plain-English bug report from a developer
- Run a visible, step-by-step investigation pipeline
- Return a structured diagnosis including likely causes, debugging steps, and a confidence score
- Flag when a report is too vague to diagnose usefully and prompt for specific missing details

The system is not a production debugging tool. It works best on the categories of bugs present in its knowledge base: Streamlit state management issues, game logic errors (inverted hints, type mismatches, scoring bugs), and common general game bugs (physics, audio, performance, save/load, networking, UI, graphics).

---

## 2. Who This System Is For

**Primary audience:** Beginner to intermediate Python developers working on course projects, game jam prototypes, or small personal game projects who want a structured first pass at diagnosing a bug before asking a mentor or searching Stack Overflow.

**Secondary audience:** Instructors who want to demonstrate agentic workflow design, RAG pipelines, or reliability engineering patterns to students.

**Not intended for:** Senior developers debugging production systems, developers working in languages other than Python, or anyone expecting medical-grade accuracy. The system is a starting point, not a final answer.

---

## 3. What Inputs It Expects

**Primary input:** A plain-English bug report string.

| Constraint | Value | What happens if violated |
|---|---|---|
| Minimum length | 15 characters | Hard rejection at Step 1 |
| Maximum length | 800 characters | Hard rejection at Step 1 |
| Minimum word count | 4 words | Hard rejection at Step 1 |
| Average word length | ≤ 14 characters | Hard rejection (gibberish check) |
| Domain relevance | Must contain ≥ 1 game-domain keyword | Hard rejection (off-topic check) |

**Game-domain keyword examples used for relevance check:** `game`, `bug`, `glitch`, `score`, `collision`, `fps`, `render`, `hint`, `guess`, `session`, `history`, `reset`, `level`, `checkpoint`, `audio`, `network`, and 20+ others.

**Quality signals** (do not block, but reduce confidence):
- Platform or engine mentioned (Unity, Godot, Pygame, browser, etc.)
- Version or build mentioned
- Reproduction steps included
- Frequency described (always, sometimes, only on Hard mode, etc.)
- Error messages or console output included

Reports missing any of these five signals receive a targeted follow-up prompt in the output and a −0.05 confidence penalty per missing item, capped at −0.20 total.

---

## 4. What Outputs It Produces

The `investigate()` method returns a Python dictionary with the following fields:

| Field | Type | Description |
|---|---|---|
| `status` | str | `completed`, `low_confidence`, `insufficient_info`, or `needs_revision` |
| `guardrail_passed` | bool | Whether the report cleared the hard validation gate |
| `category` | str | Predicted bug category (e.g., `logic_inversion`, `physics_bug`) |
| `confidence` | float | Score from 0.0 to 1.0; reflects evidence strength, not guaranteed accuracy |
| `causes` | list[str] | 1–3 likely root causes drawn from KB matches and keyword rules |
| `fix_steps` | list[str] | 1–3 concrete debugging or fix suggestions |
| `retrieved_matches` | list[dict] | Top KB entries with title, category, cause, solution, and similarity score |
| `missing_details` | list[str] | Actionable follow-up prompts for missing context (empty if report is complete) |
| `self_check` | str | Confidence label and one-sentence reasoning |
| `error` | str or None | Human-readable rejection reason if `guardrail_passed` is False |
| `latency_ms` | int | Wall-clock time for the full 8-step pipeline in milliseconds |

**Status values and what they mean:**

| Status | Condition | Display |
|---|---|---|
| `completed` | Normal result, confidence ≥ 0.40 | ✓ Investigation Summary |
| `low_confidence` | Confidence < 0.40 | ⚠ Investigation Summary (low confidence) |
| `insufficient_info` | Top retrieval score < 0.10 AND category = unknown | ⚠ Insufficient Information — Cannot Diagnose |
| `needs_revision` | Failed hard validation gate | ⚠ Report Rejected |

All outputs are **advisory only**. The developer must evaluate every suggested fix before applying it. The system cannot read code, run code, or verify that a suggested fix is correct for a specific codebase.

---

## 5. Limitations and Biases

**Coverage bias — Streamlit overrepresentation.**
Ten of the 17 knowledge-base entries describe bugs specific to a Streamlit number-guessing game (the base module project). A report about a Unity physics bug or a JavaScript canvas game will have fewer KB matches and will receive lower retrieval scores, lower confidence, and shallower diagnosis compared to a Streamlit-specific bug of equivalent description quality. The system is biased toward its training domain.

**Vocabulary bias in the keyword classifier.**
The Step 3 classifier counts keyword matches from 14 predefined lists. A developer who describes a type mismatch without using the words "string", "integer", "10", "two-digit", or "comparison" will receive an `unknown` classification and a −0.20 confidence penalty, even if the retriever correctly identifies the bug via TF-IDF. Unusual phrasing punishes the system's confidence unfairly.

**Short-report ceiling.**
The clarity signal saturates at 30 words (`min(word_count / 30, 1.0)`). A 30-word report and a 300-word report receive the same clarity bonus. Very detailed reports are not rewarded beyond the 30-word threshold.

**No semantic understanding.**
TF-IDF matches on word frequency, not meaning. "My character passes through solid walls" and "collision detection is broken" may score very differently against the same KB entry depending on vocabulary overlap, even though they describe the same bug.

**Confidence measures evidence quality, not answer correctness.**
A high confidence score means the report was detailed and the retriever found a strong KB match. It does not mean the diagnosis is accurate for the developer's specific code. A bug may have an unusual root cause that the KB does not cover, yet still receive high confidence because the vocabulary overlaps.

**No code access.**
The system diagnoses from natural language descriptions alone. It cannot inspect the developer's actual source code, variables, or runtime state, so it cannot distinguish between two different implementations of the same bug.

---

## 6. Possible Misuse

**Over-reliance on confident outputs.** A developer might apply a suggested fix directly to production code without verifying it against their actual codebase, especially if the confidence score is high. High confidence reflects evidence quality, not correctness.

**Using diagnosis text as authoritative documentation.** The cause and fix text is drawn from rule-based templates and KB entries. A developer who pastes it directly into a pull request or bug report as if it were verified fact could mislead teammates.

**Submitting it as a complete AI system.** The system uses TF-IDF and keyword rules. Describing it as "powered by AI" without qualification misrepresents the underlying technique to evaluators or employers.

---

## 7. How Misuse Is Reduced

| Risk | Mitigation |
|---|---|
| Over-reliance | All output headers include confidence score and status label. Low-confidence and insufficient-info cases display a warning header. Every output section is labeled as "Likely Causes" and "Debugging Steps" — not "Root Cause" or "Fix." |
| Inflated confidence on weak reports | No base confidence bonus. Every point in the confidence score must be earned from retrieval signal or report clarity. Confidence penalties for missing details, unknown classification, and near-zero retrieval scores. |
| Missing context leading to wrong diagnosis | Vagueness assessment runs on every valid report and returns specific, actionable prompts rather than a generic "add more detail" message. |
| Gibberish or off-topic inputs causing nonsensical output | Hard validation gate checks report length, word count, average word length, and domain vocabulary membership before any retrieval or classification runs. |
| Misrepresenting the system | This model card and the README explicitly describe the system as a rule-based NLP pipeline, not an LLM-powered tool. |

---

## 8. Reliability Testing Results

The evaluation script (`evaluator.py`) runs 12 predefined test cases that cover the main behavioral contracts of the system.

**Test case categories:**

| Category | Cases | What is verified |
|---|---|---|
| Valid reports, full pipeline | TC-01 to TC-08 | Guardrail passes, correct category, confidence above minimum, retrieval returns evidence |
| Vagueness detection | TC-09 | Vagueness flag fires, confidence stays below maximum threshold (not inflated on weak input) |
| Guardrail rejections | TC-10 to TC-12 | Hard gate fires, status is `needs_revision`, investigation halts before retrieval |

**Checks per case:** Up to 7 per test — `guardrail`, `category`, `conf_min`, `conf_max`, `vagueness_flagged`, `evidence_retrieved`, `status`.

**What the evaluator does not check:** The literal text of causes and fix steps. Whether a suggested fix is correct for a specific codebase. Edge cases involving mixed-language input, extremely long reports near the 800-character limit, or bugs with overlapping keyword signals across two categories.

**Known fragile cases:** The audio bug (TC-08) uses a lower `confidence_min` of 0.15 because audio-related vocabulary has limited overlap with the rest of the KB, resulting in weaker TF-IDF retrieval scores. The evaluator acknowledges this by setting a more permissive threshold rather than inflating the confidence formula.

---

## 9. Reflection on AI Collaboration

This project was designed and implemented with the assistance of Claude (Anthropic's AI assistant) acting as a pair programmer. Claude helped architect the system, write initial implementations of each module, and review the design at each stage.

Working with an AI collaborator on a software project is different from asking it factual questions. The AI generates plausible-looking code quickly, which means errors are not always obvious at first glance — they look like the right answer. The most important skill I developed was reading generated code critically rather than accepting it because it ran without errors.

Two specific examples illustrate this:

---

### 10. One Helpful AI Suggestion

The most valuable structural suggestion was the **two-layer guardrail design**: separating hard input validation (`validate_report`) from soft vagueness assessment (`assess_vagueness`) into two distinct functions with different behaviors.

My initial instinct was a single validation function that either passed or rejected the report. Claude suggested that vague reports and invalid reports are fundamentally different problems: an invalid report (gibberish, off-topic, too short) should never reach the pipeline, but a vague report from a real developer who just forgot to include their platform should still get a useful, if penalized, diagnosis.

This distinction made the system more honest and more useful. A developer whose report says "the game score is wrong" gets five specific follow-up prompts and a low-confidence diagnosis rather than a hard rejection. The two-layer design also made the evaluator cleaner — TC-09 through TC-12 test different behaviors that now live in cleanly separated code.

---

### 11. One Flawed or Incorrect AI Suggestion

The original confidence formula included a **+0.15 base bonus**:

```python
raw_score = 0.15 + (0.50 * retrieval_signal) + (0.35 * clarity_signal) - penalties
```

This seemed reasonable as a way to avoid returning 0% confidence on short but valid reports. In practice, it caused a one-sentence vague report — "the game score seems broken" — to claim 15–20% confidence before any evidence was evaluated. On a scale where "above 40% is normal" and "above 65% would be high," giving 15–20% to an almost-empty report was misleading.

The fix was to remove the base bonus entirely and accept that a report with no retrieval signal and no clarity deserves near-zero confidence. Confidence should be earned from evidence, not gifted as a floor. This required accepting that the evaluator's `confidence_min` thresholds for valid cases needed to be genuinely achievable from retrieval + clarity alone — which forced me to verify the formula rather than trust it.

The lesson: AI-generated numerical formulas for scoring systems tend to look reasonable without being verified. The formula ran without errors and produced numbers that felt plausible, but the underlying logic was wrong. Numbers need to be tested against real inputs, not just read.

---

### 12. What I Would Improve Next

**Add a real language model for diagnosis generation.** The current cause and fix text comes from rule-based templates. The output is useful but formulaic — every logic inversion bug gets the same three sentences. Replacing the `_generate_local_diagnosis` function with a call to Claude (using the prompt templates already written in `prompts.py`) would allow the diagnosis to adapt to the specific language of each report. The architecture is already designed for this: the retriever, classifier, and confidence scorer would stay the same; only Step 5 would change.

**Expand and balance the knowledge base.** 10 of the 17 entries describe one specific Streamlit project. The system's retrieval quality outside that domain is noticeably weaker. A more balanced KB with 5–8 entries per major category (physics, performance, audio, networking, graphics, save/load) would reduce the Streamlit bias without requiring architectural changes.

**Add a test for diagnosis text quality.** The evaluator verifies category labels, confidence thresholds, and guardrail behavior but never checks whether the causes and fix steps are coherent or relevant. Even a basic smoke test — checking that each non-empty cause string is over 20 characters and doesn't contain placeholder text — would catch regressions that the current test suite misses.

---

## Ethical Considerations

- No user data leaves the local machine. Bug reports are not sent to any external service.
- All log files are written to the local `logs/` directory. They contain the bug report text and the diagnosis result. No personal information is collected or required.
- The system cannot execute code, modify files, or take any action beyond generating text output.
- All outputs are advisory. The developer retains full responsibility for evaluating and applying any suggested fix.
- The system's knowledge base was written by hand for this project. It does not scrape or reproduce content from external sources without attribution.
