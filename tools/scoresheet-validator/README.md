# scoresheet-validator

Handwritten chess scoresheet OCR, beam-search legality repair, Lichess/PGN reconciler, and USCF crosstable header enricher.

## Features

- **Flexible Vision OCR (`ocr.py`):** Uses `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, a local `agy` CLI, or a pre-extracted `--ocr-json` file to extract raw handwritten moves and ambiguous visual alternatives without hallucinating fixes.
- **Beam-Search Legality Repair (`solver.py`):** Repairs common chess-handwriting OCR confusions (`N↔K↔R`, `b↔d↔6`, `c↔e`, `1↔7`, `4↔9`, missing `x`/`+`, smudges) using multi-ply lookahead legality plus time-trouble skip/insert recovery.
- **Board-FEN-Aware Reconciler (`reconcile.py`):** Compares a physical scoresheet against an existing PGN (e.g. a Lichess Study) and classifies every divergence as either a **likely PGN mis-entry / move-order transposition** or a **likely scoresheet typo**.
- **Public USCF Ratings API (`uscf.py`):** Auto-populates exact opponent names, pre-ratings, event/section, site, date, result, and time control from `ratings-api.uschess.org` (configure `USCF_MEMBER_ID` in `~/.config/chess-workbench/config.env` or pass `--member-id`).

## Installation

```bash
uv tool install ./tools/scoresheet-validator
# or:
pip install -e ./tools/scoresheet-validator
```

## Usage

```bash
# 1. List your recent rated USCF tournaments & section numbers
scoresheet-validator uscf --member-id 12345678 --limit 5

# 2. Show round-by-round opponents & ratings for a specific event/section
scoresheet-validator uscf --member-id 12345678 --event 202612050583 --section 2

# 3. Transcribe a scoresheet photo -> verified PGN with USCF headers
scoresheet-validator transcribe ~/chess/scid/pgn/scoresheets/20261205-rnd2.jpg \
  --uscf-event 202612050583 --uscf-section 2 --round 2 \
  -o ~/chess/scid/pgn/scoresheets/20261205-rnd2.pgn

# 4. Reconcile a scoresheet photo against an existing Lichess Study PGN
scoresheet-validator reconcile ~/chess/scid/pgn/scoresheets/20261205-rnd2.jpg \
  --pgn ~/chess/scid/pgn/studies/example.pgn \
  --game-index 1
```

## Running Tests

```bash
uv run --with chess python3 -m unittest discover -s tools/scoresheet-validator/tests -v
```
