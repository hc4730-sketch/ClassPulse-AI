# Dataset changelog (data/classpulse/reflections_v1.json)

Each entry is appended by `scripts/classpulse_dataset_revision.py`. Snapshots of every version are in
`data/classpulse/versions/`. The development / evaluation assignment of each item is kept across
revisions; adding or removing items requires a new dataset and a new split.

## v1 (2026-10-20)

120 fictional reflections (40 per topic) drafted by Claude Code for team review. Split 60/60 into
development and final evaluation sets, stratified by scenario then topic (seed 20261020). A first split
attempt was discarded before any analysis because it put all embedded-instruction items in the evaluation
set and all topic-mismatch items in the development set (recorded in `split_v1.json`).
