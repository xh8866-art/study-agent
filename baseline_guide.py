"""Day 1 baseline: an UNGROUNDED tiered study guide.

No sources, no citations -- the model answers from its own knowledge.
This is the "before" picture that later days improve on.
"""
import sys

from llm import complete

topic = " ".join(sys.argv[1:]) or "gradient descent"

prompt = f"""Write a short study guide on: {topic}

Use exactly two sections:
## Must know
(4-5 bullets)
## If time
(3-4 bullets)
Be concise."""

print(complete([{"role": "user", "content": prompt}], max_tokens=600))
