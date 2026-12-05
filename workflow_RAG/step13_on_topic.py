"""Stage 12: on-topic check: decline a question outside neuroscience before any search runs.

A rebuild of on_topic() in src/neuro_rag/crag/graders.py (row 10), for understanding. One Jev call
with only the question (no chunks), so an off-topic question ("What's a good recipe for sourdough
bread?") costs no search, no grade and no Claude call: it is declined in one sentence.
"""
import os                                           # OPENROUTER_API_KEY, read from the environment
import sys                                          # main(): the question from the command line

import requests                                     # the one HTTP call to OpenRouter

from step9_grade import JEV_MODEL, OPENROUTER_SYSTEMONE, TIMEOUT   # the same model, endpoint, timeouts as the grader
                                                    # (importing step9_grade also runs load_dotenv: the key is in the environment)

# the yes/no question Jev answers about the user's question, word for word the project's. Broad on
# purpose: borderline questions (psychology of memory, sleep, brain health) must stay in scope.
TOPIC_QUESTION = ("Is this question about neuroscience, the brain, the nervous system, memory, "
                  "learning, sleep, or behaviour?")
# declined if P(on topic) < 0.5. Chosen in the project (choice 24) on a SEPARATE set of 90
# jury-labelled questions, not the eval's: 0 false declines, 1 off-topic missed (it was 0.2 before)
TOPIC_CUT = 0.5
# the one-sentence reply to a declined question, the project's word for word
DECLINED = "This assistant answers questions about neuroscience, the brain and memory; this question is outside that."


def on_topic(question: str) -> float:
    """Asks Jev whether the question is inside the assistant's scope; returns P(on topic).

    The same request as step9_grade.jev_grade, but the state is only the question: no passages, so
    it runs before any search.
      body: {"model": "typesafe/jev-1.14", "state": "Question: <question>",
             "questions": {"on_topic": {"type": "noul", "instructions": TOPIC_QUESTION}}}
      reply: {"answers": {"on_topic": {"type": "noul", "noul": 0.97}}, ...} -> 0.97
    The caller declines below TOPIC_CUT.

    e.g. "How do place cells encode location?" -> close to 1 (kept);
         "Does sleep help memory?" -> high (kept: sleep is named in TOPIC_QUESTION);
         "What's a good recipe for sourdough bread?" -> close to 0 (declined).   (illustrative)

    Args: question, the user's question as asked.
    Returns: P(on topic) in [0, 1].
    Raises: KeyError if OPENROUTER_API_KEY isn't set; requests.RequestException (network, timeout,
      non-200 such as 402). Not caught here: the caller must KEEP the question when the check fails,
      never decline because a service is down.
    About 30 input tokens: about $0.000002 a call, about 0.3 s.
    """
    body = {
        "model": JEV_MODEL,
        "state": f"Question: {question}",
        "questions": {"on_topic": {"type": "noul", "instructions": TOPIC_QUESTION}},
    }
    headers = {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"}
    response = requests.post(OPENROUTER_SYSTEMONE, json=body, headers=headers, timeout=TIMEOUT)
    response.raise_for_status()                     # an HTTP error raises here, not later
    return response.json()["answers"]["on_topic"]["noul"]


def main() -> None:
    """Prints P(on topic) and kept/declined for each question given on the command line.

    Usage: python workflow_RAG/step13_on_topic.py "Does sleep help memory?" "best sourdough recipe"
    One line per question. Exits with a usage message if no question is given.
    Needs: OPENROUTER_API_KEY in .env. About $0.000002 a question.
    """
    if len(sys.argv) < 2:
        sys.exit('usage: python workflow_RAG/step13_on_topic.py "<question>" ["<question>" ...]')
    for question in sys.argv[1:]:
        p = on_topic(question)
        verdict = "kept" if p >= TOPIC_CUT else "declined"
        print(f"{p:.3f}  {verdict:<8}  {question}")


if __name__ == "__main__":
    main()
