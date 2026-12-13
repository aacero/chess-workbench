# Windows Quickstart: Self-Hosted Chess Workbench (No Linux, Docker, or Tailscale)

Want the core chess study workflow on a **Windows 10/11 laptop** without touching Linux, Docker, Tailscale, or `scid-web`? Both **[Blunderbase](https://github.com/philphilphil/blunderbase)** and **[scidCommunity](https://github.com/whelanh/scidCommunity)** ship one-click Windows `.exe` installers.

This guide gives you two free, open-source tools running natively on your own hardware — no subscriptions, no cloud limits, and full access to your laptop's CPU:

1. **Blunderbase** — Automatically downloads your Lichess & Chess.com games, analyzes them with Stockfish + Maia (a human-like chess model), and highlights your biggest blunders and opening leaks.
2. **scidCommunity** — A fast desktop chess study studio for deep game review, opening trees across millions of master games, repertoire study, and built-in tactics/Woodpecker training.

> **Important Windows 11 Tip (Read First):**  
> Create your chess folder directly in your user profile — for example **`C:\Users\<YourName>\Chess\`** — **NOT** inside `Documents` or `Desktop`. Windows 11 syncs `Documents` and `Desktop` to OneDrive by default, and live cloud syncing can corrupt multi-file SCID databases (`.si5`/`.sg5`/`.sn5`).

---

## Part 1 — Your Games & Automatic Blunder Review (10–15 min)

Start here — it's the fastest way to get your own games imported and analyzed automatically.

1. **Download Blunderbase for Windows:**
   - Open [Blunderbase Latest Release](https://github.com/philphilphil/blunderbase/releases/latest)
   - Download **`Blunderbase-…-Windows-x64-setup.exe`** and run it.
   - *(If Windows SmartScreen shows "Windows protected your PC," click **More info → Run anyway** — it's an unsigned open-source installer.)*
2. **Connect your chess accounts:**
   - Launch **Blunderbase**, choose a local password, and add your **Lichess** and/or **Chess.com** username.
   - Blunderbase will pull your game history automatically.
3. **Analyze your games:**
   - Queue your recent games for Stockfish + Maia analysis. Once finished, explore your opening win rates, filter by time control, and review your worst win-probability drops.

*(For many players, Part 1 alone is a huge upgrade — you can use Blunderbase for a few days and come back for Part 2 whenever you're ready.)*

---

## Part 2 — Deep Study Workbench: `scidCommunity` + Stockfish (15–20 min)

Add `scidCommunity` when you want a lightning-fast local database, opening trees across millions of master games, repertoire storage, and desktop-speed Stockfish analysis.

### Step 1: Create Your Local Folder Layout

In File Explorer, create these folders outside OneDrive:

```text
C:\Users\<YourName>\Chess\
├── databases\    (your own games & repertoires)
├── engines\      (Stockfish)
└── reference\    (master reference database)
```

### Step 2: Install `scidCommunity`

1. Open [scidCommunity Latest Release](https://github.com/whelanh/scidCommunity/releases/latest).
2. Download **`scidCommunity-…-windows-x64-setup-per-user.exe`** (installs cleanly without requiring administrator rights) and run it.
   *(Same SmartScreen note: **More info → Run anyway** if prompted.)*
3. Launch **scidCommunity** from the Start Menu.
   - *Tip:* Prefer dark mode? Switch under **Options → Theme**.

### Step 3: Add Native Desktop Stockfish

1. Open [Stockfish Windows Downloads](https://stockfishchess.org/download/windows/).
2. Download the **AVX2** build (works on virtually any Windows laptop built in the last 8+ years).
3. Unzip it and move `stockfish-windows-x86-64-avx2.exe` into `C:\Users\<YourName>\Chess\engines\`.
4. Inside **scidCommunity**:
   - Open **Tools → Analysis Engines → New**
   - **Name:** `Stockfish`
   - **Command:** Browse to `C:\Users\<YourName>\Chess\engines\stockfish-windows-x86-64-avx2.exe`
   - **Protocol:** `UCI`
   - Click **Configure UCI Options** and set **Threads** to roughly half your CPU cores (e.g., `4` or `6` so your laptop stays responsive and quiet) and **Hash** to `512` (MB).
   - Click **OK** to save.

### Step 4: Create Your First Personal Database

1. In `scidCommunity`, click **File → New…**, navigate to `C:\Users\<YourName>\Chess\databases\`, and name it `my_games`.
   - SCID creates a coupled trio of files (`my_games.si5`, `my_games.sg5`, `my_games.sn5`) — always keep all three together.
2. Import your games:
   - Export a `.pgn` file from **Blunderbase** (or directly from Lichess / Chess.com).
   - In `scidCommunity`, click **Database → Import File(s) of PGN Games…** and choose the `.pgn` file.
   - *(As your archive grows, it's handy to split databases by purpose: `online_rapid`, `otb_games`, `repertoire_white`, `repertoire_black`, and `my_blunders`.)*

### Step 5: Add a Free Master Reference Database (Optional, Recommended)

Want an instant Opening Tree across millions of over-the-board master games?

1. Open [LumbrasGigaBase — SCID Format Downloads](https://lumbrasgigabase.com/en/download-in-scid-format-en/).
2. Download the **OTB** database in **SCID5 (`.si5`)** format (the full archive is ~4.5 GB unzipped; smaller year-filtered packs are also available if you want a lighter download).
3. Unzip the `.si5`/`.sg5`/`.sn5` files into `C:\Users\<YourName>\Chess\reference\`.
4. Open it in `scidCommunity` (**File → Open**), then open **Windows → Tree Window** to view move frequencies, win/draw/loss bars, and top master games for any position on the board.

---

## Handy Day-to-Day Features to Try First

- **Analyze a game:** Open one of your games, click the **Engine** button (or **Tools → Analysis Engine**), and step through with the arrow keys.
- **Opening Explorer:** Pair your game with **Windows → Tree Window** (pointing at LumbrasGigaBase) or **Tools → Book Window** (`scidCommunity` already bundles Polyglot opening books).
- **Tactics & Woodpecker training:** Check the **Play** menu — `scidCommunity` includes built-in tactics and Woodpecker Method trainers.
- **Try the Web UI locally (optional, zero setup):** Anytime you're curious, click **Windows → Web Interface** inside `scidCommunity` to browse your databases in a modern browser tab on the same laptop.

---

## Later Upgrades (Only If You Ever Want Them)

- **Endgame Tablebases:** Download the 3–4–5 piece Syzygy tablebases (~1 GB) and point Stockfish's `SyzygyPath` UCI option at the folder for instant, mathematically exact endgame evaluations.
- **Automated Sync & Phone/Tablet Access:** When you're ready to automate weekly exports or access your databases from a phone/tablet over Tailscale, see the full blog series on [The Lapsed Academic's Workbench](https://aacero.github.io/blog/) and the scripts in this repository.
