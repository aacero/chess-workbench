<div align="center">
  <a href="https://aacero.github.io/blog/">
    <img src="docs/media/la-owl.png" alt="The Lapsed Academic's Workbench" width="200">
  </a>

  <h1>chess-workbench</h1>

  <p>Self-hosted chess study pipeline combining <strong>SCID (<code>scid-web</code>)</strong>, <strong>Blunderbase</strong>, <strong>OTB Scoresheet OCR</strong> &amp; <strong>Tailscale</strong></p>

  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-3fb950" alt="License: MIT"></a>
    <a href="https://aacero.github.io/blog/"><img src="https://img.shields.io/badge/Blog-The%20Lapsed%20Academic's%20Workbench-58a6ff" alt="Blog"></a>
  </p>
</div>

Glue scripts, deployment templates, and OTB scoresheet tooling for a self-hosted chess study pipeline combining **Lichess / Chess.com**, **[Blunderbase](https://github.com/philphilphil/blunderbase)**, **[scidCommunity](https://github.com/whelanh/scidCommunity)** (`scid-web`), and **[Tailscale](https://tailscale.com/)**.

This is the companion repository to the **[Self-Hosted Chess Workbench](https://aacero.github.io/blog/)** series on *[The Lapsed Academic's Workbench](https://aacero.github.io/blog/)* — building a private, zero-cloud chess database and study workbench:

- **Part 1:** [Your Own Private Chess Cloud: `scid-web` + Tailscale](https://aacero.github.io/blog/private-chess-cloud-scid-web-tailscale/)
- **Part 2:** [Automating Your Chess Archive: Lichess, Chess.com, and FICS → Blunderbase → SCID](https://aacero.github.io/blog/automated-online-games-repertoire-pipeline/)
- **Part 3:** [Turning Your Own Blunders Into Daily Spoiler-Free Drills (Blunderbase + `scid-web` Quiz Mode)](https://aacero.github.io/blog/turning-your-blunders-into-daily-drills/)
- **Bonus (E-Boards):** [Playing and Studying Over the Board: Chessnut E-Boards with `scid-web`](https://aacero.github.io/blog/chessnut-eboards-with-scid-web/)
- **Bonus (Windows):** [Windows Quickstart: A Private Chess Workbench Without Linux, Docker, or Tailscale](https://aacero.github.io/blog/windows-chess-workbench-quickstart/) (also in [`docs/windows-quickstart.md`](docs/windows-quickstart.md))

## Architecture Overview

```mermaid
flowchart LR
    Online["Lichess / Chess.com / FICS"] --> BB["Blunderbase\n(Stockfish 19 + Maia3)"]
    Paper["OTB Paper Scoresheet"] --> SV["scoresheet-validator\n(Vision OCR + Beam Solver + USCF API)"]
    Study["Lichess Studies"] --> FLS["fetch-lichess-study\n+ clean-otb-pgn"]
    CB["Chessbook.com PGN"] --> ICR["import-chessbook-repertoire"]

    SV --> OTB["otb_master.si5"]
    FLS --> OTB
    OTB -.-> BB
    ICR --> BB

    BB -->|"blunderbase-games-to-scid"| OnDB["online_{blitz,rapid,classical}.si5"]
    BB -->|"blunderbase-to-scid-drills"| BlDB["my_blunders.si5\n(Quiz Drills)"]
    BB -->|"blunderbase-repertoire-to-scid"| RepDB["repertoire_{white,black}.si5"]

    subgraph Workstation ["Desktop Workstation (Single Writer)"]
        OTB
        OnDB
        BlDB
        RepDB
        SCID["scidCommunity / SCID"]
    end

    Workstation -->|"scid-sync-to-server (rsync)"| Mirror["Always-On Host\nscid-web --read-only\n+ 13M-game Ref DB + Stockfish"]
    Mirror -->|"tailscale serve (HTTPS)"| Devices["Laptop / Tablet / Phone\nAnywhere on Tailnet"]
    Workstation -->|"scid-backup (rsync)"| Backup["Off-Site Backup Host"]
```

### Core Design Principles

1. **Single-writer `.si5` safety:** Desktop SCID on your main workstation is the sole writer for personal `.si5`/`.sg5`/`.sn5` databases. Never put live `.si5` files inside Dropbox or Syncthing.
2. **Always-on read-only `scid-web` over Tailscale:** A home server or mini-PC runs `scid-web --read-only` behind `tailscale serve --https=8780`, exposing multi-million-game reference databases (like LumbrasGigaBase), personal synced `.si5` databases, Polyglot books, and native multi-threaded Stockfish 19 + Syzygy tablebases to any device over private HTTPS.
3. **Zero-friction weekly automation:** Systemd user timers refresh online games, append deduplicated blunder drills, sync changes to the read-only `scid-web` mirror, and run off-site backups (deferring automatically if SCID is open).
4. **Legality-verified OTB ingestion:** Handwritten paper scoresheets go through Vision OCR + multi-ply beam-search legality repair + board-FEN reconciliation + public USCF Ratings API header enrichment.

---

## Repository Layout

| Path | What it does |
|---|---|
| [`config.env.example`](config.env.example) | Central configuration template (copy to `~/.config/chess-workbench/config.env`) |
| [`scripts/blunderbase-games-to-scid`](scripts/blunderbase-games-to-scid) | Export online owner games from Blunderbase into `online_{blitz,rapid,classical}.si5` |
| [`scripts/blunderbase-to-scid-drills`](scripts/blunderbase-to-scid-drills) | Export worst blunders (`>= 15%` win-loss, capped per game, FEN-deduplicated) into `my_blunders.si5` with Stockfish + Maia3 comments |
| [`scripts/blunderbase-repertoire-to-scid`](scripts/blunderbase-repertoire-to-scid) | Sync Blunderbase White & Black repertoires into SCID Opening Trainer `.si5` databases (base types 17/18 + W/B flags) |
| [`scripts/import-chessbook-repertoire`](scripts/import-chessbook-repertoire) | Import Chessbook.com PGN exports into Blunderbase Repertoire via MCP (preserving mainline/sideline order & comments) |
| [`scripts/clean-otb-pgn`](scripts/clean-otb-pgn) | Normalize OTB / Lichess Study PGNs (owner aliases, Round extraction, stripping auto-eval clutter while keeping human notes) |
| [`scripts/fetch-lichess-study`](scripts/fetch-lichess-study) | Download Lichess Studies (public or private via `LICHESS_TOKEN`) with optional `--import-otb` |
| [`scripts/scid-sync-to-server`](scripts/scid-sync-to-server) | Single-writer `rsync` mirror of personal `.si5` DBs & books to a read-only `scid-web` host (restarts service only on changes) |
| [`scripts/scid-backup`](scripts/scid-backup) | Safe `rsync` backup of SCID DBs & config (skips if SCID/`scid-web` is open; excludes re-downloadable reference mega-DBs & tablebases) |
| [`scripts/scid-update-online-games.sh`](scripts/scid-update-online-games.sh) | Wrapper for weekly online-game export + conditional `scid-web` sync |
| [`scripts/scid-update-blunders.sh`](scripts/scid-update-blunders.sh) | Wrapper for weekly incremental blunder-drill refresh + conditional `scid-web` sync |
| [`scripts/ssh-uci-engine.example`](scripts/ssh-uci-engine.example) | Two-line SSH wrapper to expose a remote Stockfish binary natively inside desktop SCID |
| [`tools/scoresheet-validator/`](tools/scoresheet-validator/) | Python package for handwritten scoresheet OCR, beam-search legality repair, FEN-aware PGN reconciliation, and USCF API header enrichment |
| [`deploy/tailscale/`](deploy/tailscale/) | `scid-web` systemd unit, `engines.json` template, and Tailscale Serve guide |
| [`deploy/systemd/`](deploy/systemd/) | Weekly update and daily backup systemd user timers |
| [`docs/windows-quickstart.md`](docs/windows-quickstart.md) | Beginner-friendly Windows 10/11 setup guide (Blunderbase + `scidCommunity` + Stockfish + LumbrasGigaBase, no Linux/Docker/Tailscale) |
| [`docs/scoresheet-checklist.md`](docs/scoresheet-checklist.md) | End-to-end OTB paper scoresheet workflow checklist |

---

## Quickstart

### 1. Configure environment

```bash
mkdir -p ~/.config/chess-workbench
cp config.env.example ~/.config/chess-workbench/config.env
chmod 600 ~/.config/chess-workbench/config.env
# Edit ~/.config/chess-workbench/config.env with your paths, owner name, and hosts
```

### 2. Install scripts onto `PATH`

```bash
mkdir -p ~/.local/bin
for f in scripts/blunderbase-* scripts/import-chessbook-repertoire scripts/clean-otb-pgn \
         scripts/fetch-lichess-study scripts/scid-sync-to-server scripts/scid-backup \
         scripts/scid-update-*.sh; do
  ln -sf "$PWD/$f" "$HOME/.local/bin/$(basename "$f")"
done
```

### 3. Install `scoresheet-validator` (optional, for OTB paper scoresheets)

```bash
uv tool install ./tools/scoresheet-validator
# or: pip install -e ./tools/scoresheet-validator
```

### 4. Set up `scid-web` + Tailscale

See [`deploy/tailscale/README.md`](deploy/tailscale/README.md) for the systemd service, `engines.json`, and `tailscale serve` commands.

### 5. Enable automated timers (optional)

Copy the unit templates from [`deploy/systemd/`](deploy/systemd/) to `~/.config/systemd/user/`, adjust schedules/paths if desired, and enable:

```bash
systemctl --user daemon-reload
systemctl --user enable --now scid-online-games-update.timer scid-blunders-update.timer scid-backup.timer
```

---

## Requirements

- **Python 3.11+** (`python-chess` — scripts that need it will auto-run via `uv` if installed, or use your active Python environment)
- **[scidCommunity](https://github.com/whelanh/scidCommunity)** (5.1.4.89+ includes `scid-web`) or classic SCID 5.x for `.si5` import commands
- **[Blunderbase](https://github.com/philphilphil/blunderbase)** (local SQLite, local Docker, or remote Docker over SSH)
- **[Tailscale](https://tailscale.com/)** (optional, for private HTTPS access to `scid-web` and Blunderbase from any device)
- Standard Unix utilities: `bash`, `curl`, `rsync`, `fuser` (`psmisc`), `ssh`

## License

MIT — see [`LICENSE`](LICENSE). (`scidCommunity` and `scid-web` themselves are GPLv2+ in their upstream repository.)
