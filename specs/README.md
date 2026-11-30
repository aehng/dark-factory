# Specs

One file per unit of work, in plain English. Copy `_template.md` to `specs/<slug>.md`.

Status values: `draft` (being written), `ready` (approved by the human; the builder may start), `built` (merged).
CI (`factory/check_specs.py`) rejects specs missing a required section or with an invalid status.
