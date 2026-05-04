# Loom Presentation Script — AI Game Glitch Investigator
# Target length: 5–7 minutes  (~130 words/min ≈ 700–900 spoken words)
# [Stage directions] are in brackets and not read aloud.

---

## INTRO  (0:00 – 0:30)

[Open with your terminal and the project folder visible. No code running yet.]

Hey, I'm Garima, and this is my final project for the AI Engineering course — the AI Game Glitch Investigator.

The idea is simple: a developer describes a bug they're seeing in their game, and instead of them Googling it or waiting for a code review, a local AI agent investigates the report step by step and gives them a structured diagnosis.

Let me start with where this came from, walk you through what I built, and then run a live demo.

---

## SECTION 1 — THE BASE PROJECT  (0:30 – 1:00)

[Switch to the Streamlit app or show the starter folder in the file tree.]

So the original module project was a number-guessing game built in Streamlit — and it was intentionally broken. The secret number reset on every button click because Streamlit reruns the whole script on every interaction. The hints were inverted — telling you to go higher when you were already too high. Two-digit comparisons broke because numbers were being compared as strings. Guess history carried over between games.

My job in that module was to find and fix those bugs, move the logic into a testable file, and pass a pytest suite.

For this final project, I flipped the premise. Instead of me hunting for bugs — the AI does it.

---

## SECTION 2 — WHAT I ADDED  (1:00 – 1:45)

[Switch to your project folder or the README in the IDE.]

I built a CLI agent on top of that base project. Here's what's new:

First, a **local knowledge base** — 17 documented bug patterns, including all the original Streamlit bugs plus seven general game categories: physics, audio, performance, save and load, networking, UI, and graphics.

Second, a **RAG retrieval system** — the agent searches that knowledge base using TF-IDF and cosine similarity to find the most relevant documented bugs for any given report.

Third, an **8-step agentic workflow** — each step is named and printed as it runs, so you can watch the agent reason through the problem.

And finally, **guardrails, confidence scoring, structured logging, and an evaluation suite** — which I'll show you in a moment.

The whole system is fully local. No API calls, no internet required, runs in under 50 milliseconds.

---

## SECTION 3 — ARCHITECTURE  (1:45 – 2:30)

[Open assets/architecture.md in the browser or show the ASCII diagram in the README.]

Here's the high-level flow.

A bug report comes in through the CLI. The first thing that happens is the hard validation gate — if the report is too short, gibberish, or completely off-topic, it gets rejected right here and the investigation stops.

If it passes, we go to the soft vagueness check. This doesn't block the report — it flags what's missing and penalizes confidence later.

Then we hit the core of the agent: keyword classification to label the bug category, TF-IDF retrieval to pull the most relevant KB entries, diagnosis generation that uses both the retrieved evidence and keyword rules, a self-check step, and finally confidence scoring.

The confidence scorer is the last step because it aggregates signals from across the whole pipeline — retrieval quality, report clarity, missing details, whether the classifier recognized the category.

Everything gets logged in two formats: a human-readable app.log and a structured JSONL file for later analysis.

Let me show you this live.

---

## SECTION 4 — DEMO: CLEAR BUG REPORT  (2:30 – 3:30)

[Switch to the terminal. Run:
  python main.py --report "The hints are backwards. When my guess is too high it says go higher, and when I am too low it tells me to go lower."
]

Okay, first input — a clear, specific bug report describing inverted hints.

[Wait for output.]

Watch the steps as they print. Step 1 passes — 22 words, well above the minimum. Step 2 flags three missing details: platform, version, and whether there are any error messages. The investigation continues but those gaps will cost confidence.

Step 3 classifies this as logic_inversion — the keyword classifier matched "backwards", "higher", "lower". Step 4 retrieved three KB matches, and the top one scores 0.53 — that's a solid match for a TF-IDF search.

[Scroll to the summary block.]

The summary shows: category logic_inversion, 58% confidence. That's above the 40% threshold, so the status is "completed." Down here you can see the retrieved evidence — the first entry says "The comparison operators or the returned hint strings are swapped." That KB entry is what grounded the diagnosis. The causes and fix steps came partly from that entry and partly from the keyword rules.

---

## SECTION 5 — DEMO: VAGUE BUG REPORT  (3:30 – 4:10)

[Run:
  python main.py --report "The game score is wrong and something seems broken."
]

Now let's try something much vaguer.

[Wait for output.]

Still passes the hard gate — it's over 15 characters and has the word "score" which is a game keyword. But Step 2 fires all five vagueness prompts: platform, version, reproduction steps, frequency, and error messages.

[Scroll to summary.]

Confidence dropped to 29%. That's below the 40% threshold, so the header now shows a warning — "Investigation Summary, low confidence." The system didn't refuse to diagnose it — it gave a best-effort answer — but it was honest that the evidence was weak, and it told the developer exactly what to add to get a better result.

This is the key design decision in the guardrails: vague reports should get a penalized answer, not a hard rejection. Because sometimes a developer genuinely doesn't know their platform or version yet — you still want to help them.

---

## SECTION 6 — DEMO: INVALID INPUT  (4:10 – 4:35)

[Run:
  python main.py --report "broken"
]

Last one — let's break it on purpose.

[Wait for output.]

Rejected immediately at Step 1. "Report is too vague — use at least four words." The pipeline stopped right there. No retrieval, no classification, no wasted processing.

[Run:
  python main.py --report "I want to know the weather forecast for New York."
]

And an off-topic one. "This does not appear to describe a game bug." The keyword check found no game-domain vocabulary, so it blocked it before anything ran.

---

## SECTION 7 — HOW RAG WORKS  (4:35 – 5:10)

[Open glitch_knowledge_base.txt briefly, or show the retriever.py file.]

Let me quickly explain the retrieval piece, because it's the core of why the diagnoses are grounded rather than generic.

At startup, the system reads all 17 knowledge base entries and builds a TF-IDF matrix — that's a numerical representation where each bug entry is a vector based on its word frequencies. When a report comes in, it gets vectorized the same way, and we compute cosine similarity against every entry. The top three matches are returned with their similarity scores.

What matters is that the top match's actual cause and solution text gets injected directly into the diagnosis. So when the hints bug report came in and the retriever found "Hints are inverted — higher says lower," that entry's cause became the first bullet in the output. That's the RAG pattern: retrieve relevant grounding evidence, then generate on top of it.

---

## SECTION 8 — GUARDRAILS AND EVALUATION  (5:10 – 5:50)

[Run:
  python evaluator.py
]

The evaluation suite runs 12 test cases automatically. Each case specifies the expected behavior — expected category, minimum confidence, whether vagueness should fire, whether retrieval should return results — and the evaluator checks every one.

[Wait for output to print.]

You can see the per-case breakdown here — each check labeled pass or fail. At the bottom there's an overall accuracy, average confidence across the diagnosable cases, and a failure mode analysis that tells you which check type failed most often if anything went wrong.

This was important to me because I didn't want to just show a demo that looked good — I wanted to actually verify the system behaves correctly across a range of inputs, including the edge cases.

---

## SECTION 9 — WHAT I LEARNED  (5:50 – 6:20)

A few things stood out for me building this.

The confidence scoring was harder than I expected. My first version had a base bonus of 15% that every report got for free. That sounds harmless but it meant a one-sentence vague report was claiming 15 to 20% confidence before any evidence was evaluated. I had to rethink what "confidence" actually means — it should reflect the quality of the evidence, not just whether the report passed the gate. Removing that bonus and making every point earned from retrieval or clarity made the score honest.

The two-layer guardrail design was a good suggestion I got from my AI coding assistant. Separating hard rejections from soft vagueness flags made the system more useful — developers get a penalized diagnosis instead of a dead end when they forget a detail.

---

## SECTION 10 — LIMITATIONS AND FUTURE WORK  (6:20 – 6:55)

To be honest about what this system can't do:

The knowledge base only has 17 entries. If you describe a bug that isn't covered, the retrieval score will be low and the diagnosis will fall back to shallow keyword rules. The system is biased toward the Streamlit bugs from the original module — 10 of 17 entries are from that project.

The keyword classifier is brittle. Unusual phrasing for a known bug type will likely miss the category and trigger a confidence penalty.

For future improvements — the most impactful change would be swapping the rule-based diagnosis generation for an actual LLM call. The prompt templates are already written in prompts.py, the retriever interface wouldn't change at all — it's a single function replacement. I also want to expand the knowledge base with more varied bug patterns and add dense embedding retrieval for better semantic matching.

---

## OUTRO  (6:55 – 7:10)

[Show the terminal with the evaluator results or the README visible.]

So that's the AI Game Glitch Investigator — a local agentic pipeline that validates, classifies, retrieves, diagnoses, and honestly scores its own confidence on game bug reports.

Thanks for watching. The full source code, README, and model card are all in the repo.

---

# TIMING GUIDE

| Section | Start | End | Duration |
|---------|-------|-----|----------|
| Intro | 0:00 | 0:30 | 30 sec |
| Base project | 0:30 | 1:00 | 30 sec |
| What I added | 1:00 | 1:45 | 45 sec |
| Architecture | 1:45 | 2:30 | 45 sec |
| Demo: clear report | 2:30 | 3:30 | 60 sec |
| Demo: vague report | 3:30 | 4:10 | 40 sec |
| Demo: invalid input | 4:10 | 4:35 | 25 sec |
| How RAG works | 4:35 | 5:10 | 35 sec |
| Evaluator | 5:10 | 5:50 | 40 sec |
| What I learned | 5:50 | 6:20 | 30 sec |
| Limitations | 6:20 | 6:55 | 35 sec |
| Outro | 6:55 | 7:10 | 15 sec |
| **Total** | | | **~6:50** |

---

# BEFORE YOU RECORD — CHECKLIST

- [ ] Run `pip install -r requirements.txt` in your venv and confirm it works
- [ ] Run `python main.py --report "test"` once to make sure the KB loads cleanly
- [ ] Run `python evaluator.py` once so you know what the output looks like
- [ ] Close any tabs/apps that might show notifications on screen
- [ ] Have a clean terminal with font size bumped up so it's readable on video
- [ ] Navigate to the project folder first: `cd ai-game-glitch-investigator`
- [ ] Keep the README open in a second tab in case you want to reference architecture
- [ ] Practice the three demo inputs once before recording so you type them smoothly

# COMMANDS TO COPY-PASTE DURING DEMO

```
python main.py --report "The hints are backwards. When my guess is too high it says go higher, and when I am too low it tells me to go lower."
```

```
python main.py --report "The game score is wrong and something seems broken."
```

```
python main.py --report "broken"
```

```
python main.py --report "I want to know the weather forecast for New York."
```

```
python evaluator.py
```
