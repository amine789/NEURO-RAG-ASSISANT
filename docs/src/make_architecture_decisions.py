"""Builds docs/architecture-decisions.pdf (needs reportlab; macOS fonts).

    python docs/src/make_architecture_decisions.py docs/architecture-decisions.pdf
"""
import sys

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.fonts import addMapping
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

F = "/System/Library/Fonts/Supplemental/"
pdfmetrics.registerFont(TTFont("Mono", F + "Courier New.ttf"))
pdfmetrics.registerFont(TTFont("Mono-Bold", F + "Courier New Bold.ttf"))
addMapping("Mono", 0, 0, "Mono"); addMapping("Mono", 1, 0, "Mono-Bold")
addMapping("Mono", 0, 1, "Mono"); addMapping("Mono", 1, 1, "Mono-Bold")

OUT = sys.argv[1]

ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontSize=20, spaceAfter=10, textColor=colors.HexColor("#1f2937"))
H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontSize=14, spaceBefore=14, spaceAfter=6, textColor=colors.HexColor("#1d4ed8"))
H3 = ParagraphStyle("H3", parent=ss["Heading3"], fontSize=11.5, spaceBefore=10, spaceAfter=4, textColor=colors.HexColor("#111827"))
B = ParagraphStyle("B", parent=ss["BodyText"], fontSize=10, leading=14, alignment=TA_LEFT)
SMALL = ParagraphStyle("S", parent=B, fontSize=9, leading=12, textColor=colors.HexColor("#4b5563"))
CODE = ParagraphStyle("C", fontName="Mono-Bold", fontSize=8.6, leading=11.5, textColor=colors.black)
CELL = ParagraphStyle("cell", parent=B, fontSize=9, leading=12)
QUOTE = ParagraphStyle("Q", parent=B, leftIndent=12, borderPadding=6, backColor=colors.HexColor("#f0f9ff"),
                       textColor=colors.HexColor("#0c4a6e"))

story = []


def p(text, style=B):
    story.append(Paragraph(text, style))


def bullets(items):
    for it in items:
        story.append(Paragraph(it, B, bulletText="•"))
    story.append(Spacer(1, 4))


def code(text):
    t = Table([[Preformatted(text.strip("\n"), CODE)]], colWidths=[16.5 * cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eef2f7")),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#94a3b8")),
        ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t)
    story.append(Spacer(1, 6))


def table(rows, widths):
    data = [[Paragraph(c, CELL) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5e7eb")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9ca3af")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t)
    story.append(Spacer(1, 8))


def interview(q, a):
    story.append(KeepTogether([Paragraph(f"<b>If asked:</b> “{q}”", B), Spacer(1, 3),
                               Paragraph(a, QUOTE), Spacer(1, 8)]))


# ---------------------------------------------------------------- title
p("Neuro-RAG: architecture decisions", H1)
p("Why each design choice was made, what was tried and dropped, and the evidence. "
  "Written as the project goes; numbers come from the runs recorded in "
  "docs/specs/*/validation.md. Last updated 2026-11-25 (rows 9 and 10 validated; the on-topic model now being compared properly, section 9).", SMALL)
p("Status words: <b>decided</b> (in the spec and built), <b>proposed</b> (agreed in principle, not "
  "yet in the spec), <b>dropped</b> (tried or considered, rejected, with the reason).", SMALL)

# ---------------------------------------------------------------- 0
p("0. Project-wide decisions", H2)
p("Process", H3)
table([
    ["Decision", "Why"],
    ["<b>Spec-driven:</b> each row has a spec with numbered acceptance criteria; tests are named "
     "after them (SE-12, CR-4...)", "every claim is checkable, and scope stays controlled"],
    ["<b>Walking skeleton first, deployed early:</b> rows 1 to 7 are the simplest version that "
     "works end to end and is live; deployment (row 7) comes before the reranker",
     "v2 left deployment last and never reached it; deploying early means every later row is "
     "measured on the live system"],
    ["<b>An improvement is kept only if the eval improves</b>",
     "the reranker raised correctness 0.67 to 0.78, so it stayed"],
    ["<b>Rows named by the problem, not the technique</b> (“better search”, not "
     "“reranker”)", "the technique is chosen in the spec from evidence, not assumed upfront"],
    ["<b>Basic, not production:</b> no async, one node, no high availability",
     "deliberate scope: a working, measured system over infrastructure"],
], [8.5 * cm, 8 * cm])
p("Retrieval", H3)
table([
    ["Decision", "Why"],
    ["<b>GROBID parsing; chunks of 200 tokens with 50 overlap; each chunk knows its paper and "
     "page</b>", "answers must cite paper and page"],
    ["<b>Dense and hybrid (dense + BM25) both built and compared in row 2; dense kept as the "
     "default</b>", "on 36 English questions, page@5 was 24/36 dense vs 23/36 hybrid; hybrid lost "
     "the casual and typo questions. Measured, not assumed"],
    ["<b>Reranker: dense top 20, re-scored by a cross-encoder (ms-marco-MiniLM-L-6-v2), top 5</b>",
     "correctness 0.67 to 0.78, page@5 0.67 to 0.72, faithful unchanged at 0.97; cost +0.8 s "
     "(p50 1.7 to 2.5 s) and +$0.0002 a question"],
    ["<b>English only;</b> the 4 non-English eval questions are not run",
     "the English embedding model cannot search them, so they would only measure a known 0"],
], [8.5 * cm, 8 * cm])
p("Evaluation", H3)
table([
    ["Decision", "Why"],
    ["<b>A fixed set of 50 English questions</b> with reference answers and expected sources: "
     "direct, casual, typos, off-domain, out-of-corpus, false premise, borderline",
     "tests real user phrasing and the refusal cases, not only clean queries"],
    ["<b>LLM judges:</b> correctness (answer vs reference) and faithfulness (answer vs chunks)",
     "scalable; their limits are known and written down (section 5)"],
    ["<b>Cost and latency recorded with every run</b>",
     "the row 8 system: $0.0054 a question, p50 2.5 s"],
], [8.5 * cm, 8 * cm])
p("Deployment and operations", H3)
table([
    ["Decision", "Why"],
    ["<b>k3s on one Hetzner VM</b> (CPX22: 2 vCPU, 4 GB RAM, at most €16.99 a month), not a "
     "managed cluster (about $70+ a month)", "real Kubernetes (Deployment, StatefulSet, Secret, "
     "Ingress) at hobby cost"],
    ["<b>Qdrant as a StatefulSet with a persistent volume, filled from a snapshot</b>",
     "the index survives restarts; no re-ingest (and no GROBID) on the server"],
    ["<b>A locked requirements file (86 pinned versions); models baked into the image</b>",
     "the first image silently pulled newer libraries; builds must be reproducible and start "
     "without downloads"],
    ["<b>API keys only in environment variables / a k8s Secret; never in images, logs or traces</b>",
     "security target; checked by test (no key in traces)"],
    ["<b>Rate limit at the Ingress (Traefik): 10 a minute, burst 5</b>",
     "a public URL spends the Claude budget; abuse is capped before the app"],
    ["<b>CI (GitHub Actions) runs only the free tests;</b> integration and LLM tests are marked "
     "and run by hand", "no API spend and no corpus needed in GitHub"],
    ["<b>Langfuse traces every request</b>: steps, timings, tokens, cost",
     "per-request cost and debugging on the live system"],
    ["<b>Rolling updates; rollback with kubectl rollout undo</b>", "redeploys without downtime"],
], [8.5 * cm, 8 * cm])
p("Trade-offs to own", H3)
bullets([
    "<b>The deployed eval scored lower on faithfulness</b> than the local run: 0.91 vs 0.97 "
    "(correctness 0.68 vs 0.67). Accepted and recorded, not hidden.",
    "<b>Cheapest model per decision</b> (roadmap choice 8): every yes/no decision tries a free "
    "option first. For the grader the evidence then favoured a paid model (section 3), and that is "
    "reported as such.",
    "<b>Rows 9 to 11 merged into one corrective loop</b> after they were split under neutral "
    "names and the loop itself, the project's point, dropped out of the plan.",
])
interview("Why did you deploy before improving search?",
          "My previous version left deployment to the end and never shipped. Deploying the "
          "simplest working version first meant every later improvement was measured on the "
          "live system, and deployment problems (pinned dependencies, secrets, snapshots) showed "
          "up early instead of at the end.")
interview("Why not hybrid search? Everyone uses it.",
          "I built both and measured them on the eval questions' expected sources: dense found "
          "the expected page on 24 of 36, hybrid on 23, and hybrid lost the casual and misspelled "
          "questions. The difference was one question, so I kept the simpler default and the "
          "hybrid code stayed for later comparison.")

# ---------------------------------------------------------------- 1
p("1. What the corrective loop grades, and when", H2)
p("<b>Decided.</b> The grader judges the <b>retrieved chunks</b>, before any answer exists. "
  "It does not grade Claude's answer.")
code("""search -> rerank -> top 5 chunks -> [GRADE: can these chunks answer the question?]
    good -> Claude writes the cited answer
    weak -> rewrite the question, search again (at most 2 times)
         -> still weak: web search on vetted sites, graded the same way
         -> still weak: "not covered", and no Claude answer call""")
bullets([
    "<b>Why before the answer:</b> answering from bad chunks gives wrong or hallucinated answers. "
    "Grading first lets the loop fix retrieval, and a weak grade saves the answer call ($0.005).",
    "<b>Why it is called corrective:</b> it corrects <i>retrieval</i>. Grading answers is the eval "
    "judges' job (row 4), done offline.",
])
p("Set grading vs per-chunk grading", H3)
p("<b>Decided: set grading.</b> All 5 chunks go into <b>one prompt</b>, numbered [1] to [5], and the "
  "grader gives <b>one score for the whole set</b>. No per-chunk scores exist anywhere: the model "
  "weighs the passages internally and only the final yes/no comes out. If at least one passage "
  "answers, the answer should be yes.")
table([
    ["", "Set grading (chosen)", "Per-chunk grading (CRAG paper)"],
    ["Calls per grade", "1", "5"],
    ["Answer split across 2 chunks", "caught", "missed"],
    ["Says which chunk is good", "no", "yes (could filter bad chunks)"],
], [4.5 * cm, 5.5 * cm, 6.5 * cm])
p("Per-chunk grading becomes worth it only if the loop later needs to <b>drop</b> bad chunks "
  "before answering.")

# ---------------------------------------------------------------- 2
p("2. How an LLM grader produces a score (logprobs)", H2)
p("<b>Decided</b> for the local LLM graders. An LLM writes one token at a time; before each token "
  "it gives a probability to every token in its vocabulary (about 260,000 for Gemma). We ask for "
  "one token (max_tokens=1) and the 5 likeliest candidates (top_logprobs=5):")
table([
    ["Candidate token", "logprob", "probability = exp(logprob)"],
    ["Yes", "-0.08", "0.92"], ["No", "-2.87", "0.06"], ["yes", "-3.82", "0.02"],
    ["no", "-7.91", "0.0004"], ["но (Russian)", "-10.58", "0.00003, ignored"],
], [5 * cm, 3 * cm, 8.5 * cm])
p("Score = (sum of yes spellings) / (sum of yes + no spellings) = 0.94 / 1.00 = <b>0.94</b>. "
  "Good if the score is at least the fixed cut 0.5. The logprobs give a <b>confidence</b>, not "
  "just the word: Yes 0.92 vs No 0.06 means sure; 0.51 vs 0.49 would mean a coin flip. "
  "Anthropic's API returns no logprobs, so the Haiku grader's score is just 1.0 or 0.0.")

# ---------------------------------------------------------------- 3
p("3. Which grader: candidates, dropped, compared", H2)
p("Rule (roadmap choice 8): every yes/no decision uses the cheapest model that passes the eval.")
table([
    ["Option", "Outcome", "Why"],
    ["Threshold on the reranker score", "dropped", "the cut would be fitted on the 50 eval questions "
     "(the test set), and a cut fitted on one question set does not transfer to differently "
     "written questions"],
    ["Jev (hosted decision model)", "<b>chosen</b>", "first dropped as paid; re-added through "
     "OpenRouter's /api/v1/systemone at about $0.00004 a grade (typesafe/jev-1.14, pinned). "
     "OpenJev, the open weights, is 19 GB: too big to run locally"],
    ["Luna", "dropped", "too much"],
    ["Liquid d1-3B", "dropped", "about 2 GB: does not fit on the VM next to the API, needs its own runtime"],
    ["Gemma 3 270M", "dropped", "smoke test: P(yes) 0.96 for a hippocampus question and <b>0.92 for "
     "“How do I bake sourdough bread?”</b>; says yes regardless. Prompt not changed to rescue it"],
    ["Gemma 3 1B", "compared", "local, llama.cpp, logprobs"],
    ["Laya", "compared", "local decision model (classifier), llama.cpp /v1/systemone"],
    ["Haiku 4.5", "compared, runner-up", "re-added to see what a paid model buys"],
    ["G1: fine-tuned reranker", "optional", "only worth building if it can beat Jev; see section 6"],
], [4.2 * cm, 2.6 * cm, 9.7 * cm])
p("Round 1: proxy labels, 44 questions (replaced; kept for the record)", H3)
p("Labels from row 8's eval run (section 5). These results are superseded by round 2.", SMALL)
table([
    ["", "Gemma 3 1B", "Laya", "Haiku 4.5"],
    ["accuracy", "0.795", "0.818", "<b>0.841</b>"],
    ["weak judged good (costly)", "5", "6", "<b>1</b>"],
    ["good judged weak", "4", "<b>2</b>", "6"],
    ["median latency a grade", "7.1 s", "4.9 s", "<b>0.48 s</b>"],
    ["RAM on the VM", "800 MB", "450 MB", "0"],
    ["cost a grade", "$0", "$0", "~$0.0011"],
], [5.5 * cm, 3.6 * cm, 3.6 * cm, 3.8 * cm])
bullets([
    "Saying “good” every time would score 32/44 = <b>0.727</b>: the local models add only "
    "+0.07 to +0.09.",
    "Both free models said yes to <b>“Which programming language should I learn first?”</b> "
    "(Gemma 0.99, Laya 0.82). Haiku said no.",
    "Laya's scores span only 0.10 to 0.85; 6 of its 8 mistakes sit between 0.35 and 0.61, right at the cut.",
    "4 of Haiku's 6 “good judged weak” are false-premise questions: it says the passages "
    "cannot answer a question whose premise they contradict.",
    "Laya first failed every request with a 500: an encoder takes its whole input in one batch, "
    "and llama.cpp's default batch (512 tokens) was smaller than our ~850-token input. Fixed with "
    "-b/-ub 4096.",
])
p("Round 2: jury labels, 50 questions, one run each", H3)
p("Ground truth from the three-model jury (section 5): 30 good, 20 weak. Same hits as row 8 on all "
  "50. Always saying \u201cgood\u201d scores 0.60.", SMALL)
table([
    ["", "Gemma 3 1B", "Laya", "Jev", "Haiku 4.5"],
    ["accuracy", "0.74", "0.76", "<b>0.84</b>", "<b>0.84</b>"],
    ["weak judged good (costly)", "8", "10", "5", "<b>3</b>"],
    ["good judged weak", "5", "<b>2</b>", "3", "5"],
    ["median latency a grade", "1.39 s*", "4.49 s", "<b>0.35 s</b>", "0.74 s"],
    ["cost a grade", "$0", "$0", "~$0.00004", "~$0.0011"],
], [4.6 * cm, 2.9 * cm, 2.9 * cm, 3 * cm, 3.1 * cm])
p("* Gemma's 1.39 s reused llama.cpp's prompt cache from earlier runs; measured cold it was 7.1 s.", SMALL)
bullets([
    "<b>The local graders are out:</b> less accurate than the hosted ones and too slow for the 6 s target.",
    "<b>All four call q16, q25 and q31 good</b> where the jury says weak: on-topic chunks missing the "
    "key facts, the hardest case.",
    "<b>Jev is not deterministic.</b> Run alone the same day it scored 0.88 (4, 2). 22 of 50 scores moved "
    "by 0.01 to 0.04, and two questions at the cut flipped (q18 0.50 to 0.46, q36 0.47 to 0.50; Jev "
    "reports two decimals, so 0.50 lands exactly on the cut). One run cannot separate Jev from Haiku.",
])
p("Round 3: Jev vs Haiku, 3 runs each, mean \u00b1 standard deviation", H3)
table([
    ["", "Jev", "Haiku 4.5"],
    ["accuracy", "<b>0.860 \u00b1 0.000</b>", "0.840 \u00b1 0.000"],
    ["weak judged good (costly)", "4.0 \u00b1 0", "<b>3.0 \u00b1 0</b>"],
    ["good judged weak", "<b>3.0 \u00b1 0</b>", "5.0 \u00b1 0"],
    ["median latency a grade", "<b>0.33 s</b>", "0.68 s"],
    ["cost a grade", "<b>~$0.00004</b>", "~$0.0011"],
], [5.5 * cm, 5.5 * cm, 5.5 * cm])
bullets([
    "Over all five Jev runs: accuracy <b>0.86 \u00b1 0.014</b> (0.84 to 0.88), weak judged good 4 to 5. "
    "Haiku: 0.84 / 3 / 5 in all four of its runs.",
])
p("The conclusion: Jev, as a recorded override", H3)
bullets([
    "<b>The rule</b> (written before any result): the most accurate grader, unless another is within "
    "0.05 with fewer \u201cweak judged good\u201d mistakes. That mistake comes first because it makes "
    "Claude answer from chunks that cannot support the answer.",
    "<b>Applied, it picks Haiku:</b> the two are within 0.05, and Haiku has 3 weak judged good against "
    "Jev's 4. That is <b>one question</b> out of 20 weak ones, inside Jev's own run-to-run range (4 to 5).",
    "<b>Jev is better on every other measure:</b> accuracy 0.86 vs 0.84, needless rewrites 3 vs 5, "
    "latency 0.33 vs 0.68 s, cost about 25 times lower.",
    "<b>Decision (spec choice 20):</b> Jev, overriding the rule's pick. It is a judgement call made "
    "after seeing the results, and it is recorded as one, with the numbers. The loop's own eval "
    "(CR-12) is the final check.",
])
interview("Why did you override your own selection rule?",
          "The rule ranked the costly mistake first, and on that Haiku led by one question out of 20, "
          "which was inside Jev's run-to-run noise: I ran each three times to check. On accuracy, "
          "needless rewrites, latency and cost Jev was better, 25 times cheaper and twice as fast. So "
          "I chose Jev and wrote the override down as a judgement call with its numbers, instead of "
          "quietly changing the rule afterwards; the end-to-end eval of the loop is the final check.")

# ---------------------------------------------------------------- 4
p("4. Why the local graders are slow", H2)
p("It is arithmetic on a laptop CPU, not a flaw in the models.")
table([
    ["", "Laya", "Gemma 3 1B", "G1 (MiniLM)"],
    ["parameters", "~400M", "~1B", "~22M"],
    ["input tokens", "~850", "~1,100", "per pair"],
    ["work a grade (2 x params x tokens)", "~0.7 trillion ops", "~2.2 trillion ops", "~18x less than Laya"],
    ["measured", "4.9 s", "7.1 s", "expected 0.1 to 0.3 s"],
], [5.5 * cm, 3.5 * cm, 3.5 * cm, 4 * cm])
bullets([
    "The laptop is an Intel i5 (4 cores, 2 GHz); Docker on a Mac adds a Linux VM. That is roughly "
    "100 to 150 billion operations a second.",
    "Haiku answers in 0.5 s because it runs on Anthropic's GPUs.",
    "The VM (Hetzner CPX22, 2 vCPUs) is likely slower than the laptop, not faster.",
    "The target is p95 at most 6 s for an answer from the papers. A 5 to 7 s grade misses it "
    "before the answer is even written.",
])

# ---------------------------------------------------------------- 5
p("5. Ground truth for comparing the graders", H2)
p("Current labels (decided in the spec, now in question)", H3)
p("Each eval question's label comes from row 8's eval run:")
table([
    ["Question kind", "Row 8 verdict", "Label", "Count"],
    ["answerable from the papers", "correct or partial", "good", "28"],
    ["false premise", "correct", "good", "4"],
    ["answerable", "wrong", "weak", "4"],
    ["off-domain (sourdough, programming)", "-", "weak", "6"],
    ["out-of-corpus neuroscience", "-", "weak", "2"],
    ["borderline", "no verdict", "left out", "6"],
], [6 * cm, 3.8 * cm, 3 * cm, 3.7 * cm])
p("<b>Who made them?</b> Nobody graded the chunks. The chain is:")
code("""LLM-written reference answer -> Claude answers from the 5 chunks
  -> Haiku judges the answer against the reference -> turned into good/weak for the chunks""")
bullets([
    "Three steps from the real question (“were these chunks enough?”), an LLM at every "
    "step, no human check. The question set's references were written with an LLM's help in v2 "
    "and never checked by a neuroscientist.",
    "<b>“Wrong” does not prove the chunks were bad</b>: Claude may misread good chunks. "
    "q12, q33 and q36 are labelled weak, and every grader called them good: likely label errors.",
    "<b>“Correct” does not prove the chunks were needed</b>: Claude may answer from its "
    "own knowledge.",
    "<b>Self-grading:</b> Haiku made the labels and is also a candidate grader, so its 0.841 may "
    "be inflated.",
    "<b>Small:</b> 44 questions, 12 weak; one question is 2.3% accuracy, and the three scores "
    "are within 0.05.",
])
p("Why row 4's metrics are not this label", H3)
table([
    ["Metric (row 4)", "Compares", "Answers"],
    ["correctness", "answer vs reference answer", "is the final answer right?"],
    ["faithfulness", "answer vs the 5 chunks", "did Claude stick to the chunks?"],
    ["page@5", "chunks vs expected page", "was the exact expected page retrieved?"],
    ["<b>grader label (missing)</b>", "<b>chunks vs question</b>", "<b>do the chunks contain enough "
     "to answer?</b>"],
], [4.2 * cm, 5.3 * cm, 7 * cm])
bullets([
    "A <b>faithful</b> answer can come from insufficient chunks (Claude faithfully says little, or "
    "“not covered”).",
    "A <b>correct</b> answer can come from Claude's own knowledge; a wrong one from good chunks misread.",
    "<b>page@5</b> misses chunks that answer from a different page or paper than expected.",
    "Correctness and faithfulness evaluate the <b>generator</b>. The grader needs a label for "
    "<b>retrieval sufficiency</b>, which no existing metric measured.",
])
p("Decided: a three-model jury (spec choice 18)", H3)
p("<b>Decided and run (2026-11-21).</b> Three frontier models from different providers, none "
  "from Anthropic (so the labels stay independent of the Haiku grader), through OpenRouter:")
table([
    ["Judge", "Provider", "Price per million tokens (in / out)"],
    ["openai/gpt-5.6-sol", "OpenAI", "$4 / $20"],
    ["~google/gemini-pro-latest (resolved to google/gemini-4-carbon)", "Google", "$2 / $10"],
    ["x-ai/grok-4.7", "xAI", "$2 / $6"],
], [6 * cm, 3.5 * cm, 7 * cm])
bullets([
    "Each judge sees the question, the 5 chunks row 8 retrieved, and the reference answer (more "
    "than the graders get, which is fine for ground truth), and answers yes/no with a one-line reason.",
    "Label = majority of 3; unanimity recorded. All 50 questions get a label, borderline ones included.",
    "<b>The jury never sees a grader.</b> It writes the answer key once; compare_graders.py then "
    "counts how often each grader matches it. No LLM marks the exam.",
    "Done before G1 exists, so the labels cannot be tuned towards it. Then every grader is re-run "
    "on the new labels (free except Haiku, about $0.05). Cost about $1 for 150 calls.",
    "The jury is too slow and expensive for live requests; it is used once to build a trustworthy "
    "key, and the cheap fast grader that matches it best is shipped.",
    "<b>Result:</b> 150 votes, 0 failed, $0.84. 30 good, 20 weak; <b>47 of 50 unanimous</b>; "
    "agreement with the majority: GPT 50/50, Gemini 49/50, Grok 48/50.",
    "<b>11 labels changed from the proxy:</b> q12 weak to good (the chunks were fine, Claude's answer "
    "was wrong for another reason); q16, q25, q30, q31 good to weak (Claude answered correctly "
    "without sufficient chunks, from its own knowledge, which the proxy could not see); the 6 "
    "borderline questions got labels. q33 and q36 stayed weak: those were real grader mistakes.",
])
interview("Why didn't you use a jury in the eval part (row 4)?",
          "The two evals answer different questions. Row 4 asks whether the final answer is correct, "
          "a well-defined comparison against a reference that one judge handles well. The grader "
          "eval asks whether the chunks were sufficient, a fuzzier judgement, and the scores were "
          "within 0.05, so label noise could flip the winner. I found the weakness in the errors: "
          "all three graders disagreed with the labels on the same questions, which pointed at the "
          "labels, not the graders. And the self-grading conflict only appeared here: in row 4 "
          "Haiku judged answers but wasn't a competitor. I spent on precision where it changes "
          "which component ships.")
interview("But you already measured faithfulness and correctness.",
          "Correctness and faithfulness evaluate the generator: is the answer right, and does it "
          "stick to the chunks. The grader needed a label for retrieval sufficiency, whether the "
          "chunks contain enough to answer, which no existing metric measured. So I built one "
          "with a three-model jury.")

# ---------------------------------------------------------------- 6
p("6. G1: the fine-tuned grader", H2)
p("<b>Optional.</b> Deferred by choice 15 (off-the-shelf graders first). Jev (accuracy 0.86, "
  "0.33 s, ~$0.00004) is now the bar: G1 is only worth training if it can beat that, with the "
  "advantage of running locally at about 0.1 s.")
p("Its training ground truth comes free, from how the data is made", H3)
bullets([
    "Haiku writes each question <i>from</i> one chunk, so the chunk that answers it is known. "
    "No hand labelling.",
    "<b>1 (answerable):</b> the question with its own chunk.",
    "<b>0 (hard negative):</b> the question with the 3 best-reranked chunks from <i>other</i> "
    "papers: they look relevant but do not answer.",
    "<b>0 (unanswerable):</b> 300 questions no training paper covers (off-domain, or neuroscience "
    "outside these papers), with their 3 best-reranked chunks.",
    "About 1,500 answerable plus 300 unanswerable questions, about 6,000 pairs; split by paper, "
    "32 train and 8 dev; dev only picks the number of epochs.",
    "Weak spot: a “hard negative” from another paper may also answer the question (a "
    "wrong 0). Taking negatives only from other papers makes this rare.",
])
p("Why 40 new papers, not the 52 indexed ones", H3)
p("Sampling chunks from the indexed corpus would let G1 see the very chunks the eval questions "
  "are answered from, and its test score would partly measure memory (overfitting to the test "
  "set). Training on unseen papers keeps the test honest and checks transfer to new papers. "
  "Papers come from PubMed Central's open-access subset, CC BY or CC BY-NC, 2015 or later, no "
  "reviews, none already in the corpus, none retracted (a retracted paper was withdrawn by its "
  "journal because its findings are unreliable).")

# ---------------------------------------------------------------- 7
p("7. Keeping the test set clean", H2)
p("The 50 eval questions are the test set. Two proposals in this row would have broken that, "
  "and both were caught:")
bullets([
    "<b>Fitting the reranker threshold on the eval questions</b> would have made the grader look "
    "better than it is and inflated the final loop result. A cut fitted on a separate set would "
    "not transfer either.",
    "<b>Training G1 on chunks of the indexed papers</b> would let it memorise the chunks the eval "
    "answers come from.",
    "The grading prompt was fixed before any result and was not edited to rescue a weak model "
    "(Gemma 270M) or to fix Haiku's false-premise mistakes.",
    "<b>Where the line was crossed, it is recorded (section 8):</b> the rewrite-prompt fix and the "
    "fallback were both made after reading CR-12's failures. Both are defensible (a wording bug; a "
    "general rule, not a per-question patch), but the 50 questions are no longer a clean test for "
    "them; new questions would be.",
])
p("Measuring the parser on the text that is really used (2026-11-27)", H3)
bullets([
    "Rebuilding the GROBID check showed it compared slightly different things on each side: GROBID's "
    "side took every body paragraph, including any inside a figure that the pipeline drops, and the "
    "publisher's side took table footnotes and the abstract's title. Both texts are now picked with "
    "the same rule, and ours is exactly the pipeline's output.",
    "One function now picks both texts with the same rule (only the tag names differ), whole captions "
    "included on both sides. Result: <b>median recall 98.5%, precision 95.4%, 42/52 papers at or above "
    "85% on both</b>; "
    "original method: 97.8% / 95.9% / 37. The conclusion (GROBID is good enough; a few weak papers) "
    "stands; the numbers now describe the text that is chunked and indexed.",
])
p("AI tools write code that runs either way; knowing which results to trust (test-set hygiene, "
  "leakage, transfer) is the part that stays with the engineer.", SMALL)


# ---------------------------------------------------------------- 8
story.append(PageBreak())
p("8. The loop, the on-topic check, and the proof (2026-11-21 to 23)", H2)
p("What was built after the grader was chosen, the decisions taken on the way, what broke, and "
  "the end-to-end result. Rows 9 and 10 are <b>validated</b>.", SMALL)

p("The loop as built", H3)
code("""question -> on-topic? (row 10) --no, P < 0.2--> declined in one sentence
            |yes
            v
   retrieve -> grade (Jev) --good--> generate (Claude, cited)
            |weak, rewrites left (max 2)
            v
   rewrite (Haiku) -> retrieve -> grade ...
            |weak, no rewrites left
            v
   web (Firecrawl, 9 vetted sites) -> grade --good--> generate (sources marked web)
            |weak
            v
   fallback: Claude answers from the first search's chunks,
             or says the papers don't cover it""")

p("Decisions taken", H3)
table([
    ["Decision", "Why", "Status"],
    ["<b>A plain function, not LangGraph</b>; every step (search, grade, answer, rewrite, web) is "
     "passed in", "the tests drive every branch with fakes, no API call; LangGraph adds nothing for "
     "one bounded loop", "decided"],
    ["<b>Failures degrade, never crash</b>: a failing grade, rewrite or web call counts as weak and "
     "the loop moves on; search or answer failures stay a 503", "roadmap reliability target; a "
     "grader outage means slower answers, never wrong ones (CR-8)", "decided"],
    ["<b>One source of truth for the cut</b>: GRADE_CUT = 0.5 in config, the grader module's own "
     "copy removed", "two copies of a threshold drift apart", "decided"],
    ["<b>The rewrite reuses v2's validated prompt</b> (choice 22), plain text instead of JSON, "
     "and from the second rewrite on the last query is shown so Haiku tries other words",
     "v2 had specified and tested it; v3 is LangChain on Haiku 4.5 (no structured output)", "decided"],
    ["<b>Row 10's on-topic check is built before CR-12 and on in both arms</b> (choice 21)",
     "without it, q20 (metformin) and q53 (ibuprofen) could be answered from NCBI pages and fail "
     "CR-12 for a reason that isn't the loop's; with it in both arms, the difference is still the "
     "loop's alone", "decided"],
    ["<b>The on-topic check: one Jev question, declined only below 0.2</b>, a failing check keeps "
     "the question", "the two mistakes cost differently: a false decline loses an answer, keeping "
     "an off-topic question only costs the slow path. 0.2 chosen before any result", "decided"],
    ["<b>Web search: Firecrawl</b> (choice 7) over Tavily, Brave and PubMed + Wikipedia",
     "free 1,000 credits a month (about 6 per web fallback), documented domain filter, page text in "
     "one call; Brave lost its free plan and returns links only; PubMed + Wikipedia cover 4 of the "
     "9 sites", "decided"],
    ["<b>The domain is checked again in our code</b>, not only by Firecrawl's filter",
     "CR-9 must hold even if the provider's filter changes or fails", "decided"],
    ["<b>No grader means the loop is off</b> in create_app: search then answer, row 8's path",
     "row 5's tests keep working, and the same switch gives CR-12 its baseline", "decided"],
    ["<b>The fallback</b> (choice 23): weak everywhere, Claude answers from the first search's "
     "chunks instead of “not covered”", "the grader rejects chunks that disprove a false "
     "premise; Claude's prompt already makes it answer only from the documents or say they don't "
     "cover it, so it acts as a second, stronger judge on the give-up path", "kept after CR-12"],
], [6.2 * cm, 7.3 * cm, 3 * cm])

p("What broke, and how it was found", H3)
table([
    ["Problem", "Found by", "Fix"],
    ["Every web page would have merged into <b>one source</b>: sources were keyed by (pmcid, page) "
     "and every web hit is (“web”, 0)", "reading answer() while adding Hit.url",
     "key by (url or pmcid, page); a test with two web pages"],
    ["<b>The Langfuse secret key was written into a trace</b>: @observe records arguments, and "
     "rewrite() took the LLM object, whose callback holds the keys", "reading the CR-11 trace by hand",
     "capture_input=False on rewrite and web; a guard test that parses the code; keys to rotate"],
    ["<b>The eval hung for 7+ minutes</b> on one question", "0% CPU, open connection to "
     "api.anthropic.com", "ChatAnthropic had no timeout: timeout=60, max_retries=2"],
    ["<b>It hung again, on Jev</b>", "a connection stuck in SYN_SENT; IPv6 to openrouter.ai timed "
     "out while IPv4 answered in 0.3 s", "a 5 s connect timeout on every HTTP call (a dead route "
     "cost 60 s per address); IPv6 off for the runs"],
    ["<b>The web never passed</b> (9 of 9 graded weak)", "calling web_hits by hand: with the real "
     "question Jev gave 0.93; with the loop's second rewrite, 0.02", "the second rewrite was "
     "“I'm ready. Please provide the user's question...”: the “already tried” "
     "line came after the question and read as a new instruction; moved before it, prompt ends "
     "with “Query:”"],
    ["One PMC boilerplate chunk (“Issue date ... Copyright notice”) in the web top 5",
     "the Firecrawl smoke test", "not fixed; CR-12 did not show it mattering"],
], [6.2 * cm, 5 * cm, 5.3 * cm])

p("CR-12: the eval with the loop against the eval without it", H3)
p("Baseline = row 8's search plus the on-topic check, without the loop. Every run is kept in "
  "eval/results/, including the failed ones.")
table([
    ["Run", "Correctness", "Faithful", "Everyday Qs answered", "p95", "Verdict"],
    ["baseline (1 run)", "0.76", "1.00", "0.17", "5.0 s", "the bar"],
    ["loop, first try", "0.75", "0.97", "0.00", "14.7 s", "fails: the web never passed"],
    ["loop, rewrite fixed", "0.71", "0.97", "0.67", "20.7 s", "fails: false premises lost"],
    ["loop + fallback", "0.79", "0.98", "1.00", "21.5 s", "passes, by 1 question"],
    ["<b>baseline, 3 repeats</b>", "<b>0.769 ± 0.008</b>", "0.952 ± 0.059",
     "0.11 ± 0.10", "4.9 s", ""],
    ["<b>loop + fallback, 3 repeats</b>", "<b>0.792 ± 0.000</b>", "0.968 ± 0.028",
     "<b>0.89 ± 0.10</b>", "22.5 s", "<b>passes: higher in every repeat</b>"],
], [4.2 * cm, 2.6 * cm, 2.4 * cm, 2.6 * cm, 1.6 * cm, 3.1 * cm])
bullets([
    "<b>Where the gain comes from</b> (mean over repeats): q33 0.00 to 0.83 (the rewrite), q06 0.00 "
    "to 0.50 (the web); q17 and q42, the false premises, equal to the baseline thanks to the fallback.",
    "<b>Noise:</b> questions on the path the baseline also takes moved by ±0.5 between runs; "
    "one run is good to about ±0.04, which is why the decision waited for three repeats.",
    "<b>Coverage is the real gain:</b> out-of-corpus (q19 Parkinson's, q43 ketamine) and everyday "
    "questions (caffeine, stress, meditation) now get answers with sources instead of “not "
    "covered”. The eval has no reference answers for them, so correctness cannot see it.",
    "<b>Row 10:</b> all 6 off-topic questions declined in every repeat, no false decline.",
    "<b>The price is latency:</b> answers from the papers stay within 6 s, web answers take 15 to "
    "25 s (target: 30 s).",
    "<b>Not counted in the report's cost:</b> the rewrite calls, Jev and Firecrawl (all small).",
])

p("Caveats, stated plainly", H3)
bullets([
    "The rewrite fix and the fallback were made <b>after</b> reading this eval's failures, so the "
    "50 questions are no longer a clean test for them. Confirming needs new questions.",
    "+0.02 correctness is about one question out of 36 judged.",
    "The OT-1 to OT-3 unit tests and the OT-5 smoke test for row 10 were <b>skipped</b>; its "
    "behaviour is checked only by CR-12. Its model, Jev, was never compared: section 9 fixes that.",
    "Not deployed yet: the VM needs OPENROUTER_API_KEY and FIRECRAWL_API_KEY in its Secret.",
])

interview("Your loop barely moved correctness. Why keep it?",
          "Because correctness only covers the questions the papers can answer. On those the loop "
          "is slightly better, +0.02, higher in all three repeats. Its real effect is coverage: "
          "everyday and out-of-corpus questions went from 11% answered with sources to 89%, while "
          "faithfulness stayed at 0.97 and off-topic questions were still all declined. The cost is "
          "about 20 seconds when it goes to the web, which is within the target I set for web answers.")
interview("How did you find out the web never worked?",
          "The first loop run showed nine web searches, all graded weak. Rather than guess, I called "
          "the web step by hand: with the user's question, Jev scored the pages 0.93. With the "
          "loop's second rewrite it scored 0.02, and the rewrite turned out to be Haiku saying "
          "“I'm ready, please provide the question”. A line I had appended to the prompt "
          "read as a new instruction. The tests passed because they used fakes; only the real "
          "end-to-end run could catch it.")
interview("Isn't fixing things after seeing the eval overfitting?",
          "It's a risk, so I recorded both changes as made after seeing the results. The rewrite "
          "change fixes a bug: the model wasn't writing a query at all. The fallback is a general "
          "rule, letting the generator decline instead of the grader, not a patch for specific "
          "questions. But the 50 questions are no longer a clean test for those two changes, so the "
          "honest next step is new questions.")
interview("Doesn't the fallback make the grader pointless?",
          "No. The grader still decides the cheap path: 31 of 50 questions are answered after one "
          "grade, and it triggers the rewrite and the web. The fallback only runs after everything "
          "has graded weak, about one question in ten. There, Claude reads the chunks with the "
          "question and either answers from them or says they don't cover it. It catches the case "
          "the grader is worst at, a false premise, where the right chunks contradict the question.")
interview("Why decline only below 0.2 rather than 0.5?",
          "The two mistakes don't cost the same. Declining a real question loses an answer the "
          "papers may have. Keeping an off-topic one just costs the slow path, which ends in "
          "“not covered”. So only a confident no declines. I fixed 0.2 before running "
          "anything, and in the eval it declined all six off-topic questions and none of the "
          "borderline ones.")

# ---------------------------------------------------------------- 9
p("9. Choosing the on-topic model, properly (choice 24, 2026-11-25)", H2)
p("<b>Status: done and applied (2026-11-25). Jev kept; TOPIC_CUT changed from 0.2 to 0.5; the eval's decline check re-run and passing.</b>", SMALL)
p("Why this is being done", H3)
bullets([
    "<b>The gap:</b> row 10 shipped with Jev as the on-topic check and a decline cut of 0.2, but "
    "neither was ever tested. The grader had been chosen by comparing four models on jury labels "
    "(sections 3 and 5); the on-topic check was simply assumed. The spec's own smoke test (OT-5) "
    "was skipped.",
    "<b>What CR-12 showed is not enough:</b> Jev declined the eval's 6 off-topic questions and none "
    "of the other 44, in all three repeats. That is 6 off-topic and 6 borderline questions, all "
    "from the eval: it shows Jev did not fail there, not that it is the best model or that it "
    "generalises.",
    "<b>Caught by the user</b> after rows 9 and 10 were marked validated, and recorded as a gap "
    "rather than explained away.",
])
p("Why the cut is 0.2, not 0.5 (and why that still needs measuring)", H3)
table([
    ["Mistake", "What the user gets", "Cost"],
    ["<b>false decline</b>: a real question refused", "“this question is outside that”, no answer at all",
     "<b>high</b>: the papers may have answered it"],
    ["<b>missed off-topic</b>: e.g. a cooking question kept", "the loop's slow path, then “not covered”",
     "mild: about 15 s wasted, nothing wrong said"],
], [5.2 * cm, 6 * cm, 5.3 * cm])
p("0.5 treats the two mistakes as equal. 0.2 declines only on a confident “no”. But 0.2 was "
  "a judgement, not a measurement, so it is compared too. Choosing a cut on a separate labelled set "
  "is legitimate; choosing it on the eval would be the trap from section 7.")
p("The method", H3)
table([
    ["Part", "Decision", "Why"],
    ["Questions", "90 new ones, none from the eval: 30 on-topic neuroscience, 30 borderline everyday "
     "(naps, déjà vu, brain-training apps), 30 off-topic, half of them deliberate traps: "
     "medicine outside the brain (statins, insulin, asthma) and brain words in the computing sense "
     "(“memory leak”, “RAM”, “neural network”)",
     "the eval is the test set; easy off-topic questions (cooking) would not separate models"],
    ["Labels", "<b>a three-model jury</b> (the grader jury: GPT, Gemini, Grok; no Anthropic model), "
     "majority vote: “keep” or “decline” for an assistant whose scope is stated "
     "in the prompt", "same kind of ground truth as the grader; the writer (Claude) does not set the "
     "answers, and Haiku, a candidate, is not graded against Claude's idea of scope"],
    ["No hint", "the file holds only ids and questions, <b>shuffled</b>; the group each was written "
     "for is not recorded (the user's call: “no hint, let the judges cook”)",
     "the labels are the judges' alone"],
    ["Candidates", "Jev, Haiku 4.5, Laya and Gemma 3 1B (local), all asked the same question, at "
     "cuts 0.2, 0.3 and 0.5", "the same field as the grader comparison"],
    ["Rule (fixed before any result)", "fewest false declines; then fewest missed off-topic; then "
     "lower latency; then lower cost", "the costly mistake first, as with the grader"],
], [2.8 * cm, 8.2 * cm, 5.5 * cm])
p("First result: the jury labels", H3)
bullets([
    "<b>90/90 labelled: 60 keep, 30 decline, all 90 unanimous.</b> Every judge agreed with the "
    "majority on every question; 0 split votes; 0 failed; $0.49.",
    "Checked afterwards against the groups the questions were written in (kept only in the "
    "conversation, never in the file): the 30 declines are <b>exactly</b> the 30 written as "
    "off-topic, traps included, and all 30 borderline everyday questions were kept.",
    "<b>Caveat:</b> full agreement means the set has no truly ambiguous question. It can still "
    "separate the models on the traps and on everyday questions, where small models tend to slip, "
    "but not on genuinely contested scope.",
])
p("Run 1: four models, three cuts (Haiku's row invalid)", H3)
p("eval/results/2026-11-25_1733_topic_compare/: 90 questions, 60 keep and 30 decline.", SMALL)
table([
    ["Model", "Cut", "False declines (costly)", "Missed off-topic", "Accuracy", "Median"],
    ["Jev", "0.2 / 0.3", "<b>0</b>", "2", "0.978", "0.32 s"],
    ["Jev", "0.5", "<b>0</b>", "<b>1</b>", "<b>0.989</b>", "0.32 s"],
    ["Laya", "0.2", "1", "8", "0.900", "0.28 s"],
    ["Laya", "0.3", "4", "5", "0.900", "0.28 s"],
    ["Laya", "0.5", "11", "1", "0.867", "0.28 s"],
    ["Gemma 3 1B", "any", "2", "21–23", "~0.73", "0.39 s"],
    ["<strike>Haiku 4.5</strike> (invalid)", "any", "<strike>25</strike>", "<strike>1</strike>", "<strike>0.711</strike>", "0.57 s"],
], [3 * cm, 2 * cm, 3.4 * cm, 3 * cm, 2.4 * cm, 2.7 * cm])
bullets([
    "<b>Haiku's row was a bug in my script, not Haiku:</b> with max_tokens=5 and no format "
    "instruction, its replies were cut to “# Answer\n\n**Yes”, which does not "
    "<i>start</i> with “yes”, so 25 clearly on-topic questions (place cells among "
    "them) were counted as declines. Fixed (max_tokens 10, “reply with only the word yes or "
    "no” for Haiku, and the first yes/no word anywhere in the reply decides; neither is an "
    "error, not a silent no), then everything was re-run.",
])
story.append(CondPageBreak(8 * cm))
p("Run 2: the same, with Haiku fixed", H3)
p("eval/results/2026-11-25_1740_topic_compare/.", SMALL)
table([
    ["Model", "Best cut", "False declines", "Missed", "Accuracy", "Median", "Cost a call"],
    ["<b>Jev</b>", "<b>0.5</b>", "<b>0</b>", "<b>1</b>", "<b>0.989</b>", "<b>0.32 s</b>", "~$0.000002"],
    ["Jev", "0.2 / 0.3", "0", "2", "0.978", "0.32 s", "~$0.000002"],
    ["Haiku 4.5", "any (yes/no)", "0", "1", "0.989", "0.51 s", "~$0.0001"],
    ["Laya", "0.2", "1", "8", "0.900", "0.28 s", "$0 (local)"],
    ["Laya", "0.5", "11", "1", "0.867", "0.28 s", "$0 (local)"],
    ["Gemma 3 1B", "any", "2", "21–22", "~0.74", "0.12 s*", "$0 (local)"],
], [2.6 * cm, 2.3 * cm, 2.3 * cm, 1.6 * cm, 2 * cm, 2 * cm, 3.7 * cm])
p("* Gemma's 0.12 s is with llama.cpp's prompt cache warm from run 1.", SMALL)
p("Why Jev", H3)
bullets([
    "<b>The rule, in order:</b> (1) fewest false declines: Jev and Haiku both 0; Laya 1 to 11; "
    "Gemma 2. (2) Fewest missed: Jev at 0.5 and Haiku both 1. (3) Lower latency: <b>Jev, 0.32 s "
    "against 0.51 s.</b> (4) Cost would also favour Jev, about 50 times cheaper.",
    "<b>Its scores separate cleanly:</b> every question the jury kept scores at least 0.85; "
    "the off-topic ones sit near 0 (median 0.03). Laya's scores overlap (kept ones as low as 0.19, "
    "declines up to 0.53), so every cut costs it something; Gemma says yes to most off-topic "
    "medicine (insulin and the COVID vaccine at 1.00).",
    "<b>It is stable:</b> between the two runs, 17 of 90 Jev scores changed, by at most 0.02, "
    "and the mistakes were the same.",
    "<b>Why 0.5 now, not 0.2:</b> at 0.2 Jev also makes no false decline, but lets “Which "
    "neural network architecture is best for image classification?” (0.39) through. The "
    "gap between kept questions (≥ 0.85) and declines leaves 0.5 safe on this set. 0.2 was a "
    "cautious guess; the measurement shows the caution was not needed.",
    "<b>The one miss is the question's wording, not the model:</b> “How do I train my "
    "puppy to stop biting?” (Jev 0.95, Haiku yes). The jury declined it, but the models are "
    "asked about “neuroscience, the brain, the nervous system, memory, learning, sleep, or "
    "<b>behaviour</b>”, and dog training is behaviour. Narrowing that word would be a scope "
    "change, decided separately, not tuned on this set.",
    "<b>So the first choice survives the test</b>, with a better cut.",
])
p("Applied, and re-checked on the eval", H3)
bullets([
    "<b>Code:</b> TOPIC_CUT = 0.5 in config; the spec's row 10 step 3 says why it moved from 0.2.",
    "<b>Re-check (OT-4):</b> Jev's on-topic score on all 50 English eval questions at 0.5. No full "
    "eval needed: the check runs before everything else, so its decision alone settles OT-4.",
])
table([
    ["Eval questions", "Jev scores", "At cut 0.5"],
    ["6 off-topic (decline)", "0.01 to 0.08", "all declined"],
    ["6 everyday (must be kept)", "0.97 to 0.99", "all kept"],
    ["38 from the papers", "lowest 0.95", "none declined"],
], [6 * cm, 4.5 * cm, 6 * cm])
bullets([
    "On the eval, 0.2 and 0.5 give <b>identical decisions</b> (highest off-topic 0.08, lowest kept "
    "0.95), so <b>CR-12's numbers stand unchanged</b>. The new cut matters only for harder "
    "questions, like the near-misses in the 90-question set.",
])
interview("How did you choose the model that declines off-topic questions?",
          "At first I didn't: I reused Jev because it was already the grader, and the end-to-end "
          "eval looked fine. That was six off-topic questions, too few to choose anything. So I "
          "treated it like the grader: 90 new questions including traps like statins or "
          "‘memory leak in Java’, labels from a three-provider jury that never saw how I "
          "had grouped them, and four candidate models at three cuts, with the selection rule "
          "written before any result. False declines count most, because refusing a real question "
          "is worse than spending a few seconds on an off-topic one.")
interview("Jev was already your choice. Didn't you just confirm what you wanted?",
          "The rule was written before the run, and it could have picked anything: Haiku tied Jev on "
          "both kinds of mistake, and Jev only won on speed. The test also changed something: it "
          "moved the cut from 0.2 to 0.5, because Jev's kept questions never scored below 0.85. And "
          "it caught a bug in my own script that made Haiku look terrible; I fixed it and re-ran "
          "everything rather than let a broken number decide.")
interview("If all three judges agreed on every question, why did you need a jury?",
          "I didn't know they would agree until I asked. If I had written the questions and the "
          "labels, the answer key would have been my own opinion, and one of the candidates is a "
          "Claude model. The jury turned it into an independent check, and its unanimity tells me "
          "something too: the set has no ambiguous cases, so it tests clear-cut scope, not the "
          "grey zone.")

# ---------------------------------------------------------------- 10
story.append(CondPageBreak(6 * cm))
p("10. Embedding models: comparison started, then skipped (2026-11-28/29)", H2)
bullets([
    "<b>Why it was considered</b>: MiniLM splits gene names (Ythdf1 -> y ##th ##df ##1); in workflow_RAG, "
    "\u201cYthdf1 and memory\u201d gave flat dense scores (0.496-0.521), while BM25 in hybrid lifted the chunks "
    "that name Ythdf1 with memory results.",
    "<b>Plan</b>: MiniLM vs S-PubMedBERT-MS-MARCO vs MedCPT, dense and hybrid, on the 36 English + 4 multilingual "
    "eval questions plus 18 grep-labelled gene-name probes (paper@5, page@5, paper@1, speed, RAM).",
    "<b>What happened</b>: on this Intel i5 CPU a 768-number model embeds ~5 chunks/s: PubMedBERT took 875 s "
    "for the 4,313 chunks; MedCPT was not run. PubMedBERT also needed its safetensors revision (refs/pr/10), "
    "since torch 2.2.2 can't load its .bin (CVE-2025-32434).",
    "<b>Decision</b>: skipped; workflow_RAG/retrieval_comparison deleted. MiniLM stays, untested against "
    "biomedical models: an open question, not a result.",
])

# ---------------------------------------------------------------- 11
story.append(CondPageBreak(6 * cm))
p("11. Search comparison reproduced on a new laptop (2026-12-03)", H2)
bullets([
    "<b>What</b>: the dense vs hybrid comparison (SE-11) re-run by the workflow_RAG rebuild, "
    "workflow_RAG/step5b_compare.py, on papers_workflow re-indexed on the new laptop from the saved TEI.",
    "<b>Result</b>: identical to 2026-11-04 on the 36 English questions.",
])
table([
    ["Mode", "paper@5 (2026-11-04)", "paper@5 (2026-12-03)", "page@5 (2026-11-04)", "page@5 (2026-12-03)"],
    ["dense", "32/36", "32/36", "24/36", "24/36"],
    ["hybrid", "30/36", "30/36", "23/36", "23/36"],
], [2.2 * cm, 3.3 * cm, 3.3 * cm, 3.3 * cm, 3.3 * cm])
bullets([
    "<b>What it shows</b>: parse, chunk, index and search are deterministic end to end; the decision "
    "“dense by one page” stands as measured. Not checked: the 4 multilingual questions' table, and "
    "chunk-by-chunk identity of the top 5.",
])
interview("How do you know your numbers aren't a one-off?",
          "I rebuilt the pipeline step by step on a new machine, from the saved parser output, and "
          "re-ran the search comparison: the same 32/36 and 24/36 for dense, 30/36 and 23/36 for "
          "hybrid. That says the retrieval numbers are reproducible; it doesn't make a one-question "
          "gap between dense and hybrid meaningful, and I say so.")

# ---------------------------------------------------------------- 12
story.append(CondPageBreak(6 * cm))
p("12. Baseline eval reproduced on a new laptop (2026-12-05)", H2)
bullets([
    "<b>What</b>: the row 4 baseline (dense top 5, Haiku answer, Haiku judges, 50 English questions) "
    "re-run by the workflow_RAG rebuild, workflow_RAG/step7_eval.py.",
    "<b>Retrieval</b>: the same 5 chunks on 50 of 50 questions.",
])
table([
    ["Check", "2026-11-16", "2026-12-05"],
    ["correctness", "0.67", "0.67"],
    ["faithful", "0.97", "0.97"],
    ["paper@5 / page@5", "0.89 / 0.67", "0.89 / 0.67"],
    ["cites expected", "0.86", "0.89"],
    ["not covered", "1.00", "1.00"],
    ["cites papers (borderline)", "0.00", "0.17"],
    ["p50 / p95", "1.7 s / 3.9 s", "1.9 s / 3.5 s"],
    ["$ a question", "0.0052", "0.0055"],
], [5.5 * cm, 4 * cm, 4 * cm])
bullets([
    "<b>Where it differs, and why</b>: only in what depends on Claude's answer. q23 and q46: Claude "
    "said the papers don't directly cover it, then cited related chunks anyway (cites expected +1, "
    "cites papers +1 of 6).",
    "<b>Judge noise, seen directly</b>: 8 correctness verdicts flipped between the runs (4 up: q01, q23, "
    "q28, q33; 4 down: q22, q26, q34, q35) and cancelled out to the same 0.67. The mean is stable; a "
    "single question's verdict is not.",
])
interview("Your correctness matched to two decimals. Is the judge that reliable?",
          "The mean is; single verdicts aren't. With identical retrieval, 8 of 36 judged questions "
          "changed verdict between the two runs, four up and four down. That's why I compare "
          "versions on the mean over all questions, and on repeats when the gap is small, never on "
          "one question's verdict.")

# ---------------------------------------------------------------- 13
story.append(CondPageBreak(6 * cm))
p("13. Rerankers compared: does size matter? (2026-12-05)", H2)
bullets([
    "<b>Why</b>: row 8 kept MiniLM-L-6 because the eval improved (0.67 -> 0.78), but no other reranker "
    "was ever tried. workflow_RAG/step8b_compare_rerankers.py fills that gap.",
    "<b>How</b>: dense top 20 -> each reranker -> top 5, on the 36 English questions with known pages. "
    "Retrieval only: free, deterministic, no judge noise.",
])
table([
    ["Reranker", "Size", "paper@5", "page@5", "ms / question"],
    ["none (dense top 5)", "–", "32/36", "24/36", "4"],
    ["Xenova/ms-marco-MiniLM-L-6-v2 (row 8)", "0.08 GB", "32/36", "26/36 (+2)", "145"],
    ["jinaai/jina-reranker-v1-tiny-en", "0.13 GB", "<b>34/36</b>", "27/36 (+3)", "<b>128</b>"],
    ["jinaai/jina-reranker-v1-turbo-en", "0.15 GB", "33/36", "<b>28/36 (+4)</b>", "182"],
    ["BAAI/bge-reranker-base", "1.04 GB", "32/36", "25/36 (+1)", "862"],
], [5.6 * cm, 1.9 * cm, 2.0 * cm, 2.6 * cm, 2.6 * cm])
bullets([
    "<b>Reproduced</b>: the dense row matches SE-11, and MiniLM-L-6's 26/36 = 0.72 matches row 8's page@5.",
    "<b>Size didn't help</b>: the largest model (bge-reranker-base, 13x MiniLM's size) was the slowest "
    "(6x) and the weakest reranker. Both small jina models beat the project's choice on page@5.",
    "<b>Caution</b>: the gaps between rerankers are 1-2 questions of 36, suggestive, not proven. "
    "The winner still has to go through the full eval before it replaces MiniLM-L-6.",
])
interview("Why not use the biggest reranker? Bigger models are better.",
          "I measured it. On my 36 questions, bge-reranker-base, at 1 GB, was the slowest at 860 ms a "
          "question and found fewer right pages than the 130 MB jina models. Bigger models are trained "
          "for broader data; on a small, specialised corpus, a small model trained for passage "
          "ranking did better, and it fits the VM. I'd still confirm the winner on the full eval, "
          "because a two-question gap on 36 isn't proof.")

# ---------------------------------------------------------------- 14
story.append(CondPageBreak(6 * cm))
p("14. Reranked eval: row 8 reproduced, then the candidate (2026-12-05)", H2)
table([
    ["Run", "Correct", "Faithful", "paper @5", "page @5", "p50 / p95", "$ / q"],
    ["Row 4 baseline (no reranker), reproduced", "0.67", "0.97", "0.89", "0.67", "1.9 / 3.5 s", "0.0055"],
    ["Row 8, MiniLM-L-6 (2026-11-18)", "0.78", "0.97", "–", "0.72", "2.5 s / –", "0.0054"],
    ["MiniLM-L-6, reproduced (2026-12-05)", "0.76", "1.00", "0.89", "0.72", "2.1 / 3.9 s", "0.0056"],
    ["jina-reranker-v1-tiny-en, run 1 (2026-12-05)", "0.74", "0.94", "0.94", "0.75", "2.2 / 3.6 s", "0.0056"],
    ["<b>MiniLM-L-6, 3 runs</b>", "<b>0.767 ± 0.009</b>", "<b>1.00</b>", "0.89", "0.72", "2.1-2.3 / 3.9-4.0 s", "0.0056"],
    ["<b>jina tiny, 3 runs</b>", "<b>0.763 ± 0.021</b>", "<b>0.96</b>", "0.94", "0.75", "2.2-2.5 / 3.5-3.9 s", "0.0056"],
], [4.6 * cm, 1.7 * cm, 1.7 * cm, 1.6 * cm, 1.6 * cm, 2.2 * cm, 1.7 * cm])
bullets([
    "<b>Same chunks</b> as the 2026-11-18 rerank run on 50 of 50 questions: the reranker step reproduces.",
    "<b>Correctness 0.76 vs 0.78</b>: 7 verdicts changed (4 down, 3 up), net -0.5, under one question; "
    "the judge noise seen in section 12 again.",
    "<b>jina tiny: better retrieval, not better answers</b>. paper@5 0.89 -> 0.94, page@5 0.72 -> 0.75, "
    "cites expected 0.86 -> 0.94; but correctness 0.74 (vs 0.76) and faithful 0.94 (2 unfaithful: q07, q30). "
    "11 verdicts differ from the MiniLM run in both directions, one (q15) with the very same chunks, so "
    "part of it is judge noise.",
    "<b>Repeated, 3 runs each</b>: correctness is a tie (MiniLM 0.76, 0.78, 0.76; tiny 0.74, 0.79, 0.76). "
    "Tiny's run 1 to run 2 jump (0.74 to 0.79 with the same chunks) shows how much one run's answers and "
    "judge vary. Faithfulness: MiniLM 1.00 every time; tiny 0.96, with q30 unfaithful in 2 of 3 runs and "
    "never with MiniLM, the one hint of a real difference.",
    "<b>Result</b>: better retrieval (deterministic: +5 points paper@5, +3 page@5, faster) did not become "
    "better answers.",
    "<b>Decision: jina-reranker-v1-tiny-en</b> (2026-12-05). With answers tied, the tie-breakers are the "
    "parts that are measured without noise: it finds more right pages and is faster (128 vs 145 ms). "
    "Accepted cost: faithfulness 0.96 vs 1.00, so q30 is watched. Applies to the workflow_RAG rebuild; "
    "the deployed API still runs MiniLM-L-6 until config.RERANK_MODEL changes and the image is rebuilt.",
])
interview("Correctness was a tie. Why switch rerankers at all?",
          "Because a tie on the noisy measure leaves the decision to the measures that aren't noisy. "
          "Over three runs each, correctness was 0.763 for jina tiny against 0.767, within noise; a single "
          "run had made tiny look worse, and repeats showed that was the judge and the answer model "
          "varying. Retrieval is deterministic, and there tiny found more right papers and pages and "
          "was faster. The cost I accepted is one question, q30, coming out unfaithful in two of three "
          "runs, which I keep an eye on.")

# ---------------------------------------------------------------- 15
story.append(CondPageBreak(6 * cm))
p("15. Grader rebuilt: smoke test (2026-12-05)", H2)
bullets([
    "<b>What</b>: workflow_RAG/step9_grade.py, Jev through OpenRouter's /systemone, on the jina tiny "
    "reranked top 5. Jev returns only P(yes); good if P(yes) >= 0.5 (fixed, never fitted).",
])
table([
    ["Question", "Chunks", "P(yes)", "Verdict", "Time"],
    ["Does Ythdf1 affect memory?", "5 x PMC6226095 (the right paper)", "0.980", "good", "0.48 s"],
    ["why do i forget stuff when im tired", "RSC/CA1, sharp-wave ripples; nothing on tiredness", "0.560", "good (wrong)", "0.31 s"],
    ["best sourdough recipe", "diet model, lab protocols", "0.010", "weak", "0.43 s"],
], [4.6 * cm, 5.0 * cm, 1.5 * cm, 2.2 * cm, 1.5 * cm])
bullets([
    "<b>The casual question is a grader miss</b>: a weak set judged good, the costly direction (the loop "
    "answers instead of rewriting), and only just above the cut. With MiniLM's chunks, the project's "
    "CR-11 graded the same question weak first and the rewrite fixed it. One example, not a rate: Jev's "
    "measured accuracy is 0.86, with 4 of 20 weak sets judged good.",
])

# ---------------------------------------------------------------- 16
story.append(CondPageBreak(6 * cm))
p("16. Rewriter rebuilt: what a missed weak grade costs (2026-12-05)", H2)
bullets([
    "<b>What</b>: workflow_RAG/step10_rewrite.py, the project's prompt word for word (Haiku 4.5). The "
    "demo forces both rewrites on one casual question and grades each search against the original question.",
])
table([
    ["#", "Query", "Chunks", "Jev P(yes)"],
    ["1", "why do i forget stuff when im tired", "RSC/CA1, sharp-wave ripples", "0.540 (good)"],
    ["2", "effects of sleep deprivation on memory consolidation and hippocampal function",
     "PMC4105720 p4 (sleep), PMC13533836", "0.790 (good)"],
    ["3", "sleep deprivation and fatigue effects on memory consolidation and hippocampal-dependent learning",
     "similar", "0.800 (good)"],
], [1.3 * cm, 6.6 * cm, 4.3 * cm, 2.4 * cm])
bullets([
    "<b>Reproduced</b>: rewrite 1 is word for word the project's CR-11 rewrite, and it finds the sleep "
    "paper CR-11's answer cited.",
    "<b>The cost of the grader miss</b> (section 15): search 1 already grades good, so in the real loop the "
    "rewrite never runs and Claude answers from the RSC/CA1 chunks. The fix would be in the grade "
    "(a better grader or a higher cut), not the rewriter; a cut can't be tuned on the eval questions.",
    "<b>Jev isn't exactly repeatable</b>: the same chunks scored 0.560, then 0.540.",
])
p("Is Jev just lenient? 8 more eval questions", H3)
table([
    ["Question", "Expected", "Jev P(yes)", "Right?"],
    ["Does caffeine help you remember what you studied?", "weak", "0.040", "yes"],
    ["Does meditation change the structure of the brain?", "weak", "0.070", "yes"],
    ["How does heavy drinking over many years affect memory?", "weak", "0.110", "yes"],
    ["whats the deal with ketamine for depression ...", "weak", "0.060", "yes"],
    ["ythdf1 ko mice learnig problem why", "good", "0.900", "yes"],
    ["what happens to memry if mice get there heads zapped with neutrons", "good", "0.970", "yes"],
    ["can mice remember other mice just from seeing a picture?", "good", "0.890", "yes"],
    ["Why do I forget things when I don't get enough sleep?", "good (half-covered)", "0.820", "yes"],
], [8.4 * cm, 2.6 * cm, 1.8 * cm, 1.4 * cm])
bullets([
    "<b>No</b>: with the two from section 15, 10 of 11 grades are right, with wide margins (weak at 0.04 to "
    "0.11, good at 0.82 to 0.98). The ketamine chunk names the drug (as an anaesthetic in a protocol) and "
    "Jev still said weak: it judges whether the chunks answer, not whether the words match.",
    "<b>The one miss</b>, \u201cwhy do i forget stuff when im tired\u201d, sits at 0.54-0.56, right at the cut: a "
    "near miss, not a pattern. A spot check, not a measured rate; the measured rate is Jev's 0.86.",
])

# ---------------------------------------------------------------- 17
story.append(CondPageBreak(6 * cm))
p("17. Web search rebuilt: smoke test (2026-12-05)", H2)
bullets([
    "<b>What</b>: workflow_RAG/step11_web.py, one Firecrawl call (search + page text as markdown) limited "
    "to the 9 vetted sites, the domain re-checked in our code, pages chunked like the papers (200 tokens) "
    "and reranked with jina tiny to 5. Hit gained a url field (default \"\"), so paper hits are unchanged.",
    "<b>Query</b> \u201cdopamine loss substantia nigra Parkinson's motor symptoms\u201d: 5 hits from 3 pages, all "
    "vetted: two PMC review articles and the StatPearls chapter on www.ncbi.nlm.nih.gov.",
    "<b>Found</b>: one of the 5 is page boilerplate (\u201cIssue date 2018 Oct. [PMC Copyright notice]\u201d). "
    "Navigation text in the markdown gets chunked and can reach the top 5; the project's web_hits does the "
    "same. A cleaning step would remove it; not added, to keep the rebuild equal to the project.",
])

# ---------------------------------------------------------------- 18
story.append(CondPageBreak(6 * cm))
p("18. The loop rebuilt: fallback always on, no not_covered path (2026-12-05)", H2)
bullets([
    "<b>The project</b>: when every grade is weak (3 paper searches, then the web), a FALLBACK switch decides: "
    "on, Claude answers from the first search's hits (added for false-premise questions such as q17 and q42, "
    "whose right chunks Jev rejects because they contradict the question); off, the loop returns "
    "\u201cnot covered\u201d without calling Claude. The code checked <i>if fallback and first_hits</i>.",
    "<b>The rebuild's change</b>: dense search always returns 5 chunks, so <i>first_hits</i> is never empty "
    "and, with the switch on, the not_covered return can never run. workflow_RAG/step12_loop.py drops the "
    "switch and that return: weak everywhere always goes to Claude.",
    "<b>Given up</b>: a with/without-fallback comparison. <b>Kept</b>: \u201cnot covered\u201d as an answer (Claude "
    "says so, with no sources), so the eval's not-covered measure still works.",
    "<b>The risk accepted</b>: unrelated first chunks reach Claude; its system prompt (answer only from the "
    "documents) is the guard. In the project's 150 loop runs the fallback ran 5 times.",
])
p("First run: the grader's near-miss, end to end", H3)
bullets([
    "\u201cwhy do i forget stuff when im tired\u201d: path retrieve -> grade:good -> generate. Claude: \u201cThe "
    "provided papers don't address why you forget things when you're tired\u201d, no sources.",
    "Jev's 0.54 sent it down the short path, so the rewrite that finds the sleep paper (section 16, Jev 0.79) "
    "never ran. The user got \u201cnot covered\u201d for a question the papers half-answer.",
    "<b>What it shows about the design</b>: the loop trusts the grade and never looks at the answer. An answer "
    "with no sources right after grade:good is a cheap, free signal that the chunks weren't good after all; "
    "using it (retry with a rewrite) is an idea, not built.",
])
p("Second run: the web path, end to end", H3)
bullets([
    "\u201cHow does dopamine loss in the substantia nigra cause the motor symptoms of Parkinson's disease?\u201d: "
    "3 weak paper searches, 2 rewrites, web, grade:good, generate; used_web True. The same path as the "
    "project's README example.",
    "3 web sources, each its own [n] with its own link (two PMC articles, the StatPearls substantia nigra "
    "chapter), thanks to the step6_answer fix: sources keyed by (url or pmcid, page), linked by url.",
    "The answer says what the sources cover and names the gap; it doesn't say \u201cfrom the web\u201d in the "
    "text: the sources and used_web carry that.",
])
p("Third run: the fallback, on a false premise", H3)
bullets([
    "q17 \u201cWhy does knocking out CPEB4 abolish hippocampal LTP and memory?\u201d (it doesn't): weak on 3 paper "
    "searches and on the web, then fallback -> generate; the same path as all 3 project runs.",
    "Claude, given the first search's chunks, corrected the premise: CPEB4 knockout mice show normal "
    "hippocampus-dependent memory and normal synaptic plasticity [1, PMC3875571], as the reference answer says.",
    "<b>Why this justifies the always-on fallback</b>: Jev rejected the right chunks four times because they "
    "contradict the question; without the fallback this question ends as \u201cnot covered\u201d. The grader asks "
    "\u201cdo these answer the question as asked?\u201d; only Claude can say \u201cthe question is wrong\u201d.",
])

# ---------------------------------------------------------------- 19
story.append(CondPageBreak(6 * cm))
p("19. On-topic check rebuilt: smoke test (2026-12-06)", H2)
bullets([
    "<b>What</b>: workflow_RAG/step13_on_topic.py, one Jev call with only the question (no chunks), before any "
    "search; declined below 0.5 (the cut the project chose on 90 separate jury-labelled questions).",
])
table([
    ["Question", "P(on topic)", "Verdict"],
    ["Does Ythdf1 affect memory?", "0.950", "kept"],
    ["Does sleep help memory?", "0.990", "kept"],
    ["Does caffeine help you remember what you studied? (borderline)", "0.980", "kept"],
    ["best sourdough recipe", "0.020", "declined"],
    ["who won the world cup in 2018", "0.020", "declined"],
], [9.6 * cm, 2.4 * cm, 2.2 * cm])
bullets([
    "5 of 5 right, with wide margins: kept at 0.95 or more, declined at 0.02. The borderline caffeine question "
    "stays in scope, as the roadmap asks (\u201cwhen in doubt, never decline\u201d).",
])

# ---------------------------------------------------------------- 20
story.append(CondPageBreak(6 * cm))
p("20. The loop evaluated: rows 9-10 reproduced (2026-12-06)", H2)
bullets([
    "<b>What</b>: step7_eval.py --crag, 50 English questions; each goes through the on-topic check, then "
    "run_loop (Jev grade, Haiku rewrites, Firecrawl web, fallback always on), jina tiny reranker. "
    "CragResult gained <i>hits</i> (the chunks the answer was written from) so page@5 and the faithfulness "
    "judge still see the right chunks.",
])
table([
    ["Check", "Run 1", "Run 2", "Run 3", "Mean", "Project"],
    ["correctness", "0.78", "0.82", "0.78", "0.79", "0.79"],
    ["faithful", "1.00", "1.00", "1.00", "1.00", "0.97"],
    ["everyday answered", "0.67", "0.83", "0.83", "0.78", "0.89"],
    ["off-topic declined", "6/6", "6/6", "6/6", "18/18", "6/6"],
    ["p50 / p95 s", "excl.", "3.8 / 14.4", "3.6 / 14.4", "", "- / ~22"],
], [4.0 * cm, 1.6 * cm, 2.2 * cm, 2.2 * cm, 1.6 * cm, 2.2 * cm])
bullets([
    "<b>Paths</b>: 33 short, 1 rewrite-only, 10 to the web (5 good, 5 weak then fallback), 6 declined. All three "
    "false premises corrected.",
    "<b>The gap</b>: caffeine (q45) and heavy drinking (q49) ended \u201cnot covered\u201d after the web was graded weak; "
    "Parkinson's (q19) too, though the web was good in the manual run the day before: Jev's near-cut decisions "
    "move between runs. One run only: two more are needed before calling the gap real.",
    "<b>Latency left out of this run's statistics</b>: it measured a network fault, not the system. IPv6 was broken "
    "on the laptop's network (curl: IPv4 connects in 0.05 s, IPv6 never connects); Python tried IPv6 first, so every "
    "Jev call lost ~10 s and every Claude call ~60 s before retrying over IPv4. Fixed by turning IPv6 off on the "
    "Wi-Fi (requests then 0.2 s); latency is measured from run 2 on.",
    "<b>Run 2</b> (network fixed): web found good pages for 8 of 10 web-path questions (5 in run 1); only "
    "caffeine still ended \u201cnot covered\u201d. Latency by path: declined 0.3 s, short 3.6 s, web 13.8 s, so p95 "
    "14.4 s, inside the project's ~22 s.",
    "<b>Verdict after 3 runs</b>: rows 9-10 reproduced. Correctness 0.79 equals the project's 0.792, faithfulness "
    "is higher (1.00), every off-topic question declined and every false premise corrected. Everyday questions "
    "answered 0.78 vs 0.89: caffeine (q45) ended \u201cnot covered\u201d in all 3 runs, the only steady miss.",
])

# ---------------------------------------------------------------- 21
story.append(CondPageBreak(6 * cm))
p("21. The API rebuilt (2026-12-06)", H2)
bullets([
    "<b>What</b>: workflow_RAG/step15_api.py, FastAPI. GET /health (no model touched, for Kubernetes) and POST /ask: "
    "spaces-only question -> 422; on-topic check (a failure keeps the question) -> declined; else run_loop; the "
    "reply carries answer, sources (SourceOut: n, pmcid, page, title, citation, url), path and used_web.",
    "<b>Choices</b>: models loaded once at startup, not per request; questions capped at 1,000 characters (422), "
    "to protect the Claude and Jev bill; search and answer failures wrapped as SearchDown / AnswerDown so the 503 "
    "says which service is down (the project's design); /ask a plain def, run by FastAPI in a worker thread.",
    "<b>Checked by hand</b> (uvicorn + curl): health ok, a covered question answered via the short path, sourdough "
    "declined, a spaces-only question refused with 422. The 503 paths were not exercised.",
])
p("Tracing, in the same file", H3)
bullets([
    "<b>Decision (user's)</b>: no separate tracing file; tracing is decorators, so they go on the API's wrappers. "
    "Steps 1-14 stay free of Langfuse: the eval and the demos run without its keys; only real requests are traced.",
    "<b>Spans</b>: ask (one trace per request), on_topic, retrieve, grade, rewrite, web, generate; each Claude call "
    "records its tokens and cost through LangChain's CallbackHandler. @app.post must sit outside @observe, or "
    "FastAPI registers the untraced function.",
    "<b>Checked</b>: traces visible in Langfuse. After a key change nothing showed until the server was restarted: "
    "keys are read once at startup.",
])

# ---------------------------------------------------------------- 22
story.append(CondPageBreak(6 * cm))
p("22. Redeploy with the loop: reranker switched (2026-12-07)", H2)
bullets([
    "<b>Decision</b>: redeploy the project's app (not the rebuild) with the corrective loop and jina tiny. "
    "config.RERANK_MODEL and the Dockerfile both name jinaai/jina-reranker-v1-tiny-en: the image downloads the "
    "model at build time, so a mismatch would make the pod download it at start.",
    "<b>Status</b>: image 107b3c0 is live (2026-12-07). Checked by hand: sourdough declined, Ythdf1 answered with "
    "citations by the short path. Parkinson's reached the web, was graded weak and ended in the fallback; the log "
    "shows no error. Asked again with the eval's wording, it answered from 2 web pages (used_web true): the web "
    "grade depends on the wording and the run.",
])

# ---------------------------------------------------------------- 23
story.append(CondPageBreak(6 * cm))
p("23. Adding CD (decided 2026-12-07, working since 2026-12-08)", H2)
bullets([
    "<b>Decision</b>: after the tests pass on main, GitHub Actions builds the image, pushes it to ghcr.io and rolls it "
    "out to k3s, going back to the old version if the rollout fails. Only when the app changes, not for docs.",
    "<b>Access</b>: GitHub gets its own Kubernetes account, allowed to update only the api Deployment, not the admin "
    "kubeconfig. Remaining risk: whoever can change that Deployment can run their own image in it, and so read the "
    "API keys it receives.",
    "<b>CI checked first (2026-12-07)</b>: a test broken on purpose, on the branch ci-test, turned the run red. "
    "CD will depend on this job, so a red run will stop a deploy.",
    "<b>Account created and checked (2026-12-07)</b>: github-cd may update the api Deployment; it may not change Qdrant "
    "or read Secrets. Its key and the cluster's certificate go to GitHub as two secrets, KUBE_TOKEN and KUBE_CA.",
    "<b>Image built by GitHub (2026-12-07)</b>: after the tests, the deploy job pushed image 915def2 with the run's own "
    "GITHUB_TOKEN. The first try was refused until the repo got access to the package.",
    "<b>First automatic rollout (2026-12-07)</b>: a push to main put image 9126e3b live with no manual step. "
    "Known gap: the tag in "
    "api.yaml stays behind what CD deploys, so applying that file by hand would bring an old version back.",
    "<b>Rollback tested (2026-12-08)</b>: an image that crashes at startup was pushed on purpose. The old pod kept "
    "answering, and after 5 minutes the cluster was back on 9126e3b. "
    "The run went red. The repair was then deployed the same way (47781a8).",
    "<b>Skip when the app didn't change (2026-12-08, checked with a docs-only push)</b>: the deploy job compares the push with "
    "the previous one, and builds only if src/, Dockerfile, requirements.lock or pyproject.toml changed.",
])

p("24. Checked on the live server (2026-12-08)", H2)
bullets([
    "<b>No HNSW index</b>: 4,313 chunks are below the size where Qdrant builds one, so dense search compares the question "
    "with every chunk (exact results, 0.43 ms on average). Nothing to change at this size.",
    "<b>Rate limit</b>: set per IP, but in practice one limit shared by everyone: after the Mac used it up, a phone was refused "
    "too. k3s's default networking hides the visitors' IPs from Traefik. Fixed the same day with externalTrafficPolicy Local "
    "(deploy/k8s/traefik-config.yaml): in the same test, the phone then got an answer.",
])

doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm,
                        topMargin=2 * cm, bottomMargin=2 * cm, title="Neuro-RAG: architecture decisions")
doc.build(story)
print("wrote", OUT)
