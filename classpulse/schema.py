"""Learning-signal labels a model may assign to one reflection.

The label set follows the course brief (Final Group Project PDF, p. 3, "C. Intelligence Layer").
The one-line definitions are the team's draft, pending team confirmation; they are also the
guide for manual labelling later. "Recurring class-level issues" is not a per-reflection label:
it is computed from many reflections in aggregate.py.
"""

SIGNALS = {
    "demonstrated_comprehension": "The reflection correctly explains or uses a concept from the topic in the student's own words.",
    "conceptual_confusion": "The student states or shows uncertainty or a misunderstanding about what a concept means or how two concepts differ.",
    "applied_transfer_difficulty": "The student understands a concept in general but has trouble applying it to a case, scenario or their own project.",
    "pacing_concern": "The student says the pace, amount of material or time given was too fast, too slow or too much.",
    "support_need": "The student asks for, or says they need, extra help or resources (office hours, a recap, more examples) or names a constraint that is affecting their learning.",
}
SIGNAL_TITLES = {
    "demonstrated_comprehension": "Demonstrated comprehension",
    "conceptual_confusion": "Conceptual confusion",
    "applied_transfer_difficulty": "Applied-transfer difficulty",
    "pacing_concern": "Pacing concern",
    "support_need": "Support need",
}
DEFINITIONS_STATUS = "Draft definitions - pending team confirmation"

# Where a pasted reply came from (chosen by the user at import time).
ASSISTANTS = ("Claude", "ChatGPT", "Other", "Ollama (local)")

# Fields every result item must contain (see prompts/analyze_batch.md).
RESULT_FIELDS = ("reflection_id", "topic_id", "objective_ids", "signals", "paraphrase",
                 "needs_review", "review_reason")
MAX_PARAPHRASE_CHARS = 300
