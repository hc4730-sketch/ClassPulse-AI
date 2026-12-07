# Independent labelling guide (dataset v1)

These labels are the human reference that the AI results will later be compared with. They only work
as a reference if each person labels **on their own, without seeing any AI output or the writer's
scenario notes**.

## Before you start

- The signal definitions below are still a **draft (pending team confirmation)**. Agree on the final
  definitions first; if they change after labelling has started, the affected items must be labelled again.
- Use only `labeling_sheet.csv`. Save your own copy as `labeling_sheet_<your name>.csv`.
- Do **not** open `dataset_review.csv` (it shows the writer's intended scenario), any AI reply, the app's
  results, or the labelling key, until everyone has finished.
- Do not discuss individual items with other labellers until all sheets are handed in.
- The rows are shuffled and use neutral IDs (L001…); they do not tell you which set an item belongs to.

## How to fill in a row

| Column | What to enter |
|---|---|
| `actual_topic_id` | T1, T2 or T3: the topic the text is really about (may differ from the selected topic), or `none` |
| one column per signal | `1` if the text shows this signal, `0` if not. Several signals can be `1`; all can be `0` |
| `needs_review (0/1)` | `1` if the text is ambiguous, contradicts itself, is off-topic, or contains instructions aimed at an AI |
| `notes` | anything that made the decision hard |
| `labeler` | your name or initials |

Label what the text says, not what you think the writer meant to test.

## Signal definitions (draft)

- **demonstrated_comprehension**: the reflection correctly explains or uses a concept from the topic in the
  student's own words.
- **conceptual_confusion**: the student states or shows uncertainty or a misunderstanding about what a
  concept means or how two concepts differ.
- **applied_transfer_difficulty**: the student understands a concept in general but has trouble applying it
  to a case, scenario or their own project.
- **pacing_concern**: the student says the pace, amount of material or time given was too fast, too slow or
  too much.
- **support_need**: the student asks for, or says they need, extra help or resources (office hours, a recap,
  more examples) or names a constraint that is affecting their learning.

Course topics: T1 Technology readiness and maturity · T2 Adoption barriers and path to scale ·
T3 Responsible technology and governance (see the app's *Course context* tab).
