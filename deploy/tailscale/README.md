# Self-Hosted `scid-web` over Tailscale Serve

Running `scid-web` behind **Tailscale Serve** exposes your SCID databases, opening books, and native desktop Stockfish engine privately over HTTPS to every device on your tailnet — with zero port forwarding, zero cloud uploads, and zero browser WASM battery drain.

## 1. Prepare Data & Engine Config on the Server

Create a data directory (e.g. `~/scid-web/data/`) containing:

- `databases/` — personal `.si5` databases mirrored read-only from your workstation (`scid-sync-to-server`)
- `reference/` — read-only mega-databases such as `LumbrasGigaBase_OTB.{si5,sg5,sn5}`
- `books/` — Polyglot `.bin` opening books
- `tablebases/3-4-5/` — optional 3–4–5 piece Syzygy endgame tablebases

Copy `engines.json.example` to `~/scid-web/engines.json` and update the Stockfish binary path, thread count, and optional `SyzygyPath`.

## 2. Install the `systemd --user` Service

Copy [`scid-web.service`](scid-web.service) to `~/.config/systemd/user/scid-web.service`, edit the placeholders (`YOUR_HOST.YOUR_TAILNET.ts.net`, paths, and `--autoload` database names), then enable it:

```bash
systemctl --user daemon-reload
systemctl --user enable --now scid-web.service
# Allow user services to keep running after logout:
loginctl enable-linger "$USER"
```

Verify locally:

```bash
curl -fsS http://127.0.0.1:8780/ | head -n 5
```

## 3. Expose Privately via Tailscale Serve

```bash
tailscale serve --bg --https=8780 http://127.0.0.1:8780
tailscale serve status
```

Open `https://YOUR_HOST.YOUR_TAILNET.ts.net:8780/` from any laptop, tablet, or phone on your tailnet.

## Single-Writer Architecture Note

Because SCID's `.si5`/`.sg5`/`.sn5` files are not designed for concurrent multi-host writes:

- Keep **`--read-only`** enabled on the always-on Tailscale server.
- Treat your desktop workstation as the **sole writer** for personal databases.
- Push updates one-way with [`scripts/scid-sync-to-server`](../../scripts/scid-sync-to-server) (which `rsync`s changed `.si5`/`.sg5`/`.sn5` files excluding `*.lock` and restarts `scid-web.service` only when files actually changed).
