# prompts.py
# All prompt templates live here so that wording can be adjusted without
# touching agent logic. Each function takes structured data and returns
# a plain string ready to send to the Claude API.
#
# Rule: raw user text is always wrapped in quotes and labelled clearly so
# the model knows not to treat it as instructions (basic prompt injection guard).

KNOWN_CATEGORIES = [
    # Base project categories (Streamlit number-guessing game)
    "state_management",
    "logic_inversion",
    "type_mismatch",
    "off_by_one",
    "range_error",
    "history_not_cleared",
    "score_calculation",
    "ui_not_updating",
    "boundary_error",
    "attempt_limit",
    # General game bug categories
    "graphics_glitch",
    "physics_bug",
    "save_load_bug",
    "performance_issue",
    "networking_bug",
    "ui_bug",
    "audio_bug",
]


def build_diagnosis_prompt(report: str, retrieved_bugs: list[dict]) -> str:
    """
    Build the main diagnosis prompt sent to Claude.
    Injects the sanitised bug report and the top retrieved knowledge-base
    entries as grounding context (RAG pattern).
    """
    category_list = ", ".join(KNOWN_CATEGORIES)

    if retrieved_bugs:
        context_blocks = []
        for bug in retrieved_bugs:
            block = (
                f"  Title   : {bug.get('title', 'N/A')}\n"
                f"  Category: {bug.get('category', 'N/A')}\n"
                f"  Cause   : {bug.get('cause', 'N/A')}\n"
                f"  Solution: {bug.get('solution', 'N/A')}\n"
                f"  Relevance score: {bug.get('score', 0.0):.2f}"
            )
            context_blocks.append(block)
        context_section = "\n\n".join(context_blocks)
    else:
        context_section = "No closely matching bugs were found in the knowledge base."

    return f"""You are an AI game bug investigator. Your job is to diagnose bugs in game code based on user reports.

USER BUG REPORT:
\"\"\"{report}\"\"\"

RELEVANT ENTRIES FROM THE KNOWLEDGE BASE:
{context_section}

INSTRUCTIONS:
Using the report and knowledge base context above, provide a structured diagnosis.

Respond in exactly this format:

Category: <one of: {category_list}>
Root Cause: <2-3 sentences explaining what is going wrong and why>
Suggested Fix: <1-3 concrete steps the developer should take>
Confidence Note: <one sentence — state "high confidence", "moderate confidence", or "low confidence / unclear" and briefly explain why>

Important rules:
- Base your diagnosis on evidence in the report, not assumptions.
- If the report is too vague to diagnose, say "low confidence / unclear" in the Confidence Note.
- Do not invent symptoms that were not mentioned.
- Keep the entire response under 200 words."""


def build_investigation_prompt(
    report: str, classification: str, retrieved_bugs: list[dict]
) -> str:
    """
    Structured prompt for Steps 5-7 of the agentic workflow.

    Claude must respond with exactly three labelled sections so the parser in
    glitch_agent._parse_investigation() can split them reliably:
        LIKELY CAUSES:
        DEBUGGING STEPS:
        SELF-CHECK:

    The retrieved KB entries are injected as grounding context (RAG).
    Raw user text is always quoted to prevent prompt injection.
    """
    category_list = ", ".join(KNOWN_CATEGORIES)

    if retrieved_bugs:
        kb_blocks = []
        for bug in retrieved_bugs:
            block = (
                f"  Title   : {bug.get('title', 'N/A')}\n"
                f"  Category: {bug.get('category', 'N/A')}\n"
                f"  Cause   : {bug.get('cause', 'N/A')}\n"
                f"  Solution: {bug.get('solution', 'N/A')}\n"
                f"  Relevance: {bug.get('score', 0.0):.2f}"
            )
            kb_blocks.append(block)
        kb_section = "\n\n".join(kb_blocks)
    else:
        kb_section = "No closely matching bugs found in the knowledge base."

    return f"""You are an AI game bug investigator. Analyze the report below carefully.

REPORT:
\"\"\"{report}\"\"\"

INITIAL CLASSIFICATION: {classification}

KNOWLEDGE BASE CONTEXT:
{kb_section}

Respond using EXACTLY the format below. Keep every section header word-for-word.
Do not add extra sections. Total response must be under 220 words.

LIKELY CAUSES:
- [most likely cause based on the report and KB evidence]
- [second possible cause, if applicable]

DEBUGGING STEPS:
1. [first concrete action the developer should take]
2. [second action]
3. [third action, if needed]

SELF-CHECK:
[Begin with exactly one of: "High confidence", "Moderate confidence", or "Low confidence". \
Then in one sentence explain why — cite evidence from the report or name what is missing.]"""


def build_classification_prompt(report: str) -> str:
    """
    Lightweight prompt for Step 3 — returns only a category name (≤ 20 tokens).
    """
    category_list = ", ".join(KNOWN_CATEGORIES)
    return f"""Classify the following game bug report into exactly one category.

Report: \"\"\"{report}\"\"\"

Available categories: {category_list}

Reply with only the category name and nothing else."""
