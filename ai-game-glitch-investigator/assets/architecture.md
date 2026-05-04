# AI Game Glitch Investigator — System Architecture

The diagram below traces every data flow through the 8-step agent pipeline.
Solid arrows = sequential execution order. Dashed arrows = data fed forward to a later step.

```mermaid
flowchart TD

    %% ── Entry points ────────────────────────────────────────────────────────
    USER(["User Bug Report<br/>plain-English string, CLI prompt"])
    EVAL(["evaluator.py<br/>12 predefined test cases<br/>stdout suppressed per run"])

    %% ── Input layer ─────────────────────────────────────────────────────────
    subgraph INPUT ["Input Layer"]
        direction TB
        CLI["main.py<br/>argparse: --report / --quiet / interactive<br/>calls agent.investigate(report)"]
    end

    %% ── Guardrails ──────────────────────────────────────────────────────────
    subgraph GUARD ["Guardrails  ·  guardrails.py"]
        direction TB
        STEP1{"Step 1  ·  Hard Gate<br/>validate_report(report)<br/>─────────────────<br/>min 15 chars · min 4 words<br/>avg word len ≤ 14 · game keyword required"}
        REJECT[/"Rejected<br/>status = needs_revision<br/>error reason returned to caller"/]
        STEP2["Step 2  ·  Soft Assessment<br/>assess_vagueness(report)<br/>─────────────────<br/>checks: platform · version · repro steps<br/>frequency · error messages<br/>returns list of actionable prompts"]
    end

    %% ── Agent pipeline ──────────────────────────────────────────────────────
    subgraph AGENT ["8-Step Agent Workflow  ·  glitch_agent.py  ·  GlitchAgent.investigate()"]
        direction TB
        STEP3["Step 3  ·  Keyword Classifier<br/>_classify_local(report)<br/>─────────────────<br/>14 category keyword lists<br/>selects highest word-overlap match"]

        STEP4["Step 4  ·  TF-IDF Retriever<br/>GlitchRetriever.retrieve(report, top_k=3)<br/>─────────────────<br/>vectorizes query · cosine similarity<br/>returns top-3 entries with score"]

        STEP56["Steps 5 & 6  ·  Diagnosis Generator<br/>_generate_local_diagnosis(report, classification, matches)<br/>↓  _parse_investigation(raw_text)<br/>─────────────────<br/>injects KB cause + solution as first bullet<br/>appends keyword-matched rule causes<br/>deduplicates · caps at 3 causes, 3 fix_steps<br/>emits LIKELY CAUSES / DEBUGGING STEPS / SELF-CHECK"]

        STEP7["Step 7  ·  Self-Check<br/>_self_check_verdict(self_check)<br/>─────────────────<br/>pattern-matches High / Moderate / Low<br/>in the SELF-CHECK section of diagnosis<br/>returns verdict label for display"]

        STEP8["Step 8  ·  Confidence Scorer<br/>_compute_confidence(...)<br/>─────────────────<br/>0.50 × top_sim<br/>+ 0.35 × min(word_count ÷ 30, 1.0)<br/>− 0.15  if hedging phrases in raw_text<br/>− 0.05 × missing_count  (max −0.20)<br/>− 0.20  if classification = unknown<br/>− 0.10  if top_sim less than 0.05"]

        STATUS["Status Assignment<br/>─────────────────<br/>top_sim less than 0.10 AND unknown  →  insufficient_info<br/>confidence less than 0.40            →  low_confidence<br/>otherwise                            →  completed"]
    end

    %% ── Knowledge Base ──────────────────────────────────────────────────────
    subgraph RAG ["Local Knowledge Base  ·  retriever.py + data/"]
        direction TB
        KB[("glitch_knowledge_base.txt<br/>17 entries<br/>── 10 Streamlit / number-game bugs<br/>── 7 general game categories<br/>TF-IDF index built at GlitchAgent init<br/>fields: title · category · symptoms<br/>cause · solution · tags")]
    end

    %% ── Output ──────────────────────────────────────────────────────────────
    OUTPUT[/"Terminal Output  ·  main.print_result(result)<br/>status-aware header<br/>category · confidence bar · missing-detail prompts<br/>retrieved evidence with score bars<br/>likely causes · debugging steps · self-check · latency"/]

    %% ── Logging ─────────────────────────────────────────────────────────────
    subgraph LOGGING ["Logging  ·  logger_config.py"]
        direction TB
        LOGGER["log_investigation(result)<br/>called after every run<br/>including rejected reports"]
        APPLOG[("logs/app.log<br/>human-readable timestamped lines<br/>status · category · confidence · guardrail")]
        JSONL[("logs/investigations.jsonl<br/>one JSON object per run<br/>full result dict + timestamp")]
    end

    EVALLOG[("logs/eval_results.json<br/>written by evaluator.py<br/>accuracy · avg_confidence · per-case breakdown")]

    %% ════════════════════════════════════════════════════════════════════════
    %% Main sequential pipeline
    %% ════════════════════════════════════════════════════════════════════════
    USER      -->                           CLI
    CLI       -->                           STEP1
    STEP1     -->|"✗  validation fails"| REJECT
    STEP1     -->|"✓  passed · word_count stored"| STEP2
    STEP2     -->                           STEP3
    STEP3     -->                           STEP4
    KB        -->|"TF-IDF index at init"| STEP4
    STEP4     -->                           STEP56
    STEP56    -->                           STEP7
    STEP7     -->                           STEP8
    STEP8     -->                           STATUS
    STATUS    -->                           OUTPUT

    %% ════════════════════════════════════════════════════════════════════════
    %% Data feeds — dashed arrows show what data flows into which step
    %% ════════════════════════════════════════════════════════════════════════

    %% Into Diagnosis Generator (Steps 5+6)
    STEP3     -.->|"classification label"| STEP56
    STEP4     -.->|"top-3 KB matches<br/>(cause · solution · score)"| STEP56

    %% Into Confidence Scorer (Step 8) — skip-ahead feeds
    STEP2     -.->|"missing_details_count<br/>−0.05 per gap, max −0.20"| STEP8
    STEP3     -.->|"classification<br/>−0.20 if unknown"| STEP8
    STEP4     -.->|"top_sim<br/>−0.10 if less than 0.05"| STEP8
    STEP56    -.->|"raw_text<br/>−0.15 if hedging phrases"| STEP8

    %% ════════════════════════════════════════════════════════════════════════
    %% Logging paths
    %% ════════════════════════════════════════════════════════════════════════
    REJECT    --> LOGGER
    STATUS    --> LOGGER
    LOGGER    --> APPLOG
    LOGGER    --> JSONL

    %% ════════════════════════════════════════════════════════════════════════
    %% Evaluator — bypasses CLI, calls investigate() directly
    %% ════════════════════════════════════════════════════════════════════════
    EVAL      -.->|"agent.investigate(report)<br/>stdout captured via redirect_stdout"| STEP1
    EVAL      -->                           EVALLOG

    %% ════════════════════════════════════════════════════════════════════════
    %% Visual styling by system layer
    %% ════════════════════════════════════════════════════════════════════════
    classDef entryStyle   fill:#2563eb,stroke:#1e40af,color:#ffffff,font-weight:bold
    classDef guardrailStyle fill:#dc2626,stroke:#991b1b,color:#ffffff
    classDef rejectStyle  fill:#7f1d1d,stroke:#3f0000,color:#ffffff
    classDef agentStyle   fill:#16a34a,stroke:#14532d,color:#ffffff
    classDef kbStyle      fill:#7c3aed,stroke:#4c1d95,color:#ffffff
    classDef outputStyle  fill:#d97706,stroke:#92400e,color:#ffffff
    classDef logStyle     fill:#374151,stroke:#111827,color:#ffffff
    classDef evalStyle    fill:#0891b2,stroke:#164e63,color:#ffffff

    class USER,CLI        entryStyle
    class STEP1,STEP2     guardrailStyle
    class REJECT          rejectStyle
    class STEP3,STEP4,STEP56,STEP7,STEP8,STATUS  agentStyle
    class KB              kbStyle
    class OUTPUT          outputStyle
    class LOGGER,APPLOG,JSONL,EVALLOG  logStyle
    class EVAL            evalStyle
```

---

## Color legend

| Color | Layer |
|-------|-------|
| Blue | Entry points — user input and CLI |
| Red | Guardrails — hard gate and soft vagueness check |
| Dark red | Rejection path — report blocked before retrieval |
| Green | Agent workflow — all 8 steps inside `glitch_agent.py` |
| Purple | Knowledge base — local text file + TF-IDF index |
| Amber | Terminal output — formatted result display |
| Dark grey | Logging — app.log, investigations.jsonl, eval_results.json |
| Teal | Evaluator — separate entry point, bypasses CLI |

---

## Key design notes reflected in this diagram

**Early exit at Step 1.** A rejected report goes directly to the logger and terminal output. Steps 2–8 are never reached, which means no retrieval, no classification, and no API cost.

**Two-layer guardrails.** Step 1 (hard gate) and Step 2 (soft assessment) are separate nodes with different exit behaviors. Step 1 can halt the pipeline; Step 2 never does — it only penalizes confidence.

**Steps 5 and 6 are one function call.** `_generate_local_diagnosis()` builds a structured text block and `_parse_investigation()` splits it into causes, fix_steps, and self_check. They are drawn together because the split happens inside the same function scope.

**Confidence has four skip-ahead inputs.** The dashed arrows from Steps 2, 3, 4, and 5/6 into Step 8 show that `_compute_confidence()` aggregates signals from across the pipeline. This is why the confidence score can only be computed last.

**The evaluator bypasses `main.py`.** It instantiates `GlitchAgent` directly and calls `investigate()` with `stdout` redirected. The CLI formatting layer is never reached during eval runs.
