# Paper Scoresheet → SCID → Blunderbase Checklist

A practical workflow for getting handwritten OTB tournament scoresheets into a clean SCID archive (`otb_master.si5`) and Blunderbase with zero manual typing errors.

## 1. Capture & Drop Photos

Photograph each scoresheet page after the round (phone camera is plenty — even lighting and flat paper help most) and drop the image into a staging folder (e.g. `~/chess/scid/pgn/scoresheets/2026-12-06-rd1.jpg`, or symlink a phone-synced Dropbox/Syncthing folder as `scoresheets/inbox`).

## 2. Look Up Exact USCF Tournament Headers (Optional)

If it was a USCF-rated event, query the public USCF Ratings API to get exact opponent names, pre-ratings, site, date, result, and time control:

```bash
# List your recent rated events and section numbers
scoresheet-validator uscf --member-id "$USCF_MEMBER_ID" --limit 5

# Inspect round-by-round pairings for a specific event and section
scoresheet-validator uscf --member-id "$USCF_MEMBER_ID" --event 202612050583 --section 2
```

## 3. Transcribe & Legality-Repair to PGN

Run Vision OCR + beam-search legality repair (with automatic USCF header enrichment if applicable):

```bash
scoresheet-validator transcribe ~/chess/scid/pgn/scoresheets/2026-12-06-rd1.jpg \
  --uscf-event 202612050583 --uscf-section 2 --round 1 \
  --save-ocr-json ~/chess/scid/pgn/scoresheets/2026-12-06-rd1.ocr.json \
  -o ~/chess/scid/pgn/scoresheets/2026-12-06-rd1.pgn
```

Every move that required a handwriting repair (`N↔K`, `b↔d`, missing `x`/`+`) or time-trouble ply insertion is printed to stderr and annotated with an inline PGN comment (`{OCR repaired: ...}`) so you can spot-check only the uncertain moves.

## 4. Or Reconcile Against an Existing Lichess Study

If you already entered the game into a Lichess Study and want to double-check it against the physical scoresheet:

```bash
fetch-lichess-study https://lichess.org/study/<study-id>

scoresheet-validator reconcile ~/chess/scid/pgn/scoresheets/2026-12-06-rd1.jpg \
  --pgn ~/chess/scid/pgn/studies/<study-id>.pgn \
  --game-index 0
```

`reconcile` compares board FENs rather than raw SAN strings, flagging move-order transpositions and classifying each divergence as either a likely PGN entry mistake or a likely scoresheet typo.

## 5. Normalize, Verify in SCID, and Upload to Blunderbase

```bash
# Normalize owner aliases, Round tags, and strip auto-eval noise
clean-otb-pgn ~/chess/scid/pgn/scoresheets/2026-12-06-rd1.pgn \
  -o ~/chess/scid/pgn/scoresheets/2026-12-06-rd1.clean.pgn
```

1. Open `otb_master.si5` in SCID / `scidCommunity`, import the clean PGN, spot-check any `{OCR repaired}` comments, and save.
2. Upload the verified PGN to your Blunderbase `OTB` collection so Stockfish + Maia3 analyze it alongside your online games (and surface any serious blunders in your weekly `my_blunders.si5` drill deck).
3. Sync to your read-only `scid-web` mirror (`scid-sync-to-server`) if you use one.
