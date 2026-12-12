"""CLI entrypoint for scoresheet-validator."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

import chess.pgn

from .ocr import extract_scoresheet, ocr_to_plies
from .reconcile import format_reconcile_report, reconcile_scoresheet_with_pgn
from .solver import BeamState, solve_scoresheet
from .uscf import fetch_event_rounds, list_recent_sections


def _load_config_env() -> None:
    cfg = pathlib.Path(
        os.environ.get("CHESS_WORKBENCH_CONFIG", "~/.config/chess-workbench/config.env")
    ).expanduser()
    if not cfg.exists():
        return
    for raw_line in cfg.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        val = os.path.expandvars(val)
        os.environ.setdefault(key, val)


def beam_to_pgn(
    solved: BeamState,
    headers: dict[str, str],
    annotate_repairs: bool = True,
) -> str:
    game = chess.pgn.Game()
    for k in (
        "Event",
        "Site",
        "Date",
        "Round",
        "White",
        "Black",
        "Result",
        "WhiteElo",
        "BlackElo",
        "TimeControl",
    ):
        val = headers.get(k)
        if val:
            game.headers[k] = str(val)
    if "Result" not in game.headers:
        game.headers["Result"] = "*"

    notes_for_move = [n for n in solved.notes if n.kind != "skipped"]
    node = game
    for m, note in zip(solved.moves, notes_for_move):
        node = node.add_variation(m)
        if annotate_repairs and note.kind in ("repaired", "inserted"):
            node.comment = f"OCR {note.kind}: raw '{note.raw}' -> '{note.repaired_san}' (cost={note.cost})"

    exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=True)
    return game.accept(exporter).strip()


def cmd_uscf(args):
    if args.event:
        rounds = fetch_event_rounds(
            args.event, args.section, member_id=args.member_id, owner_name=args.owner
        )
        for r in rounds:
            print(
                f"Rd {r.round_num}: {r.white} ({r.white_elo}) vs {r.black} ({r.black_elo}) "
                f"[{r.result}] | {r.event_name} | {r.date} | {r.site} | TC={r.time_control}"
            )
    else:
        sections = list_recent_sections(member_id=args.member_id, size=args.limit)
        for s in sections:
            ev = s.get("event", {})
            recs = {
                r["ratingSource"]: (r.get("preRating"), r.get("postRating"))
                for r in s.get("ratingRecords", [])
            }
            reg = recs.get("R")
            reg_str = f"Reg {reg[0]}->{reg[1]}" if reg else ""
            print(
                f"{ev.get('startDate')} | event={ev.get('id')} sec={s.get('sectionNumber')} "
                f"({s.get('sectionName')}) | {ev.get('name')} | {reg_str}"
            )


def _apply_uscf_headers(
    headers: dict,
    event_id: str | None,
    section: int | None,
    round_num: int | None,
    member_id: str | None,
    owner: str | None,
):
    if not (event_id and section and round_num):
        return headers
    for r in fetch_event_rounds(event_id, section, member_id=member_id, owner_name=owner):
        if r.round_num == round_num:
            headers.update(
                {
                    "Event": r.event_name,
                    "Site": r.site,
                    "Date": r.date,
                    "Round": str(r.round_num),
                    "White": r.white,
                    "Black": r.black,
                    "Result": r.result,
                }
            )
            if r.white_elo:
                headers["WhiteElo"] = str(r.white_elo)
            if r.black_elo:
                headers["BlackElo"] = str(r.black_elo)
            if r.time_control:
                headers["TimeControl"] = r.time_control
            break
    return headers


def cmd_transcribe(args):
    ocr_data = extract_scoresheet(
        image_path=args.image,
        ocr_json_path=args.ocr_json,
        provider=args.provider,
        model=args.model,
    )
    if args.save_ocr_json:
        args.save_ocr_json.write_text(json.dumps(ocr_data, indent=2) + "\n", encoding="utf-8")

    plies = ocr_to_plies(ocr_data)
    solved = solve_scoresheet(plies)

    h_raw = ocr_data.get("headers") or {}
    headers = {
        "Event": h_raw.get("event") or "OTB Game",
        "Site": "OTB",
        "Date": h_raw.get("date") or "????.??.??",
        "Round": h_raw.get("round") or "?",
        "White": h_raw.get("white") or "Unknown",
        "Black": h_raw.get("black") or "Unknown",
        "Result": h_raw.get("result") or "*",
    }
    _apply_uscf_headers(
        headers, args.uscf_event, args.uscf_section, args.round, args.member_id, args.owner
    )

    pgn = beam_to_pgn(solved, headers, annotate_repairs=not args.no_repair_comments)
    repairs = [n for n in solved.notes if n.kind in ("repaired", "inserted", "skipped")]
    print(
        f"Solved {len(solved.moves)} plies (total beam cost={solved.cost:.2f}, repairs={len(repairs)})",
        file=sys.stderr,
    )
    for n in repairs:
        print(
            f"  Move {n.move_number} ({n.color}) [{n.kind}]: raw={n.raw!r} -> {n.repaired_san!r} (cost={n.cost})",
            file=sys.stderr,
        )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(pgn + "\n", encoding="utf-8")
        print(f"Wrote PGN to {args.output}", file=sys.stderr)
    else:
        print(pgn)


def cmd_reconcile(args):
    ocr_data = extract_scoresheet(
        image_path=args.image,
        ocr_json_path=args.ocr_json,
        provider=args.provider,
        model=args.model,
    )
    if args.save_ocr_json:
        args.save_ocr_json.write_text(json.dumps(ocr_data, indent=2) + "\n", encoding="utf-8")

    plies = ocr_to_plies(ocr_data)
    pgn_text = args.pgn.read_text(encoding="utf-8", errors="replace")
    solved, _, discrepancies = reconcile_scoresheet_with_pgn(
        plies, pgn_text, game_index=args.game_index
    )
    print(f"Scoresheet solved: {len(solved.moves)} plies (beam cost={solved.cost:.2f})")
    print(format_reconcile_report(discrepancies))


def main():
    _load_config_env()
    default_member = os.environ.get("USCF_MEMBER_ID") or None
    default_owner = os.environ.get("CHESS_OWNER_NAME") or None

    ap = argparse.ArgumentParser(
        prog="scoresheet-validator",
        description="Scoresheet OCR, legality solver, PGN reconciler & USCF enricher",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_uscf = sub.add_parser("uscf", help="List recent USCF events or fetch round-by-round crosstable")
    p_uscf.add_argument("--member-id", default=default_member, help="USCF member ID (or set USCF_MEMBER_ID)")
    p_uscf.add_argument("--owner", default=default_owner, help="Owner display name (defaults to USCF roster name)")
    p_uscf.add_argument("--event", help="USCF event ID (e.g. 202612050583)")
    p_uscf.add_argument("--section", type=int, default=1, help="Section number (default: 1)")
    p_uscf.add_argument("--limit", type=int, default=10)
    p_uscf.set_defaults(func=cmd_uscf)

    p_tr = sub.add_parser("transcribe", help="Transcribe & legality-repair a scoresheet photo (or OCR JSON) to PGN")
    p_tr.add_argument("image", nargs="?", type=pathlib.Path, help="Scoresheet photo path")
    p_tr.add_argument("--ocr-json", type=pathlib.Path, help="Use pre-extracted OCR JSON instead of calling Vision API")
    p_tr.add_argument("--save-ocr-json", type=pathlib.Path, help="Save raw OCR JSON to file")
    p_tr.add_argument("--provider", default="auto", choices=["auto", "agy", "openrouter", "gemini"])
    p_tr.add_argument("--model", help="Override vision model name")
    p_tr.add_argument("--uscf-event", help="Auto-enrich headers from USCF event ID")
    p_tr.add_argument("--uscf-section", type=int, help="USCF section number")
    p_tr.add_argument("--round", type=int, help="Round number inside USCF section")
    p_tr.add_argument("--member-id", default=default_member, help="USCF member ID (or set USCF_MEMBER_ID)")
    p_tr.add_argument("--owner", default=default_owner, help="Owner display name")
    p_tr.add_argument("--no-repair-comments", action="store_true")
    p_tr.add_argument("-o", "--output", type=pathlib.Path)
    p_tr.set_defaults(func=cmd_transcribe)

    p_rec = sub.add_parser("reconcile", help="Compare a scoresheet photo (or OCR JSON) against an existing PGN")
    p_rec.add_argument("image", nargs="?", type=pathlib.Path, help="Scoresheet photo path")
    p_rec.add_argument("--pgn", required=True, type=pathlib.Path, help="Existing PGN (e.g. Lichess Study export)")
    p_rec.add_argument("--game-index", type=int, default=0, help="0-based game index inside PGN (default: 0)")
    p_rec.add_argument("--ocr-json", type=pathlib.Path, help="Use pre-extracted OCR JSON instead of calling Vision API")
    p_rec.add_argument("--save-ocr-json", type=pathlib.Path, help="Save raw OCR JSON to file")
    p_rec.add_argument("--provider", default="auto", choices=["auto", "agy", "openrouter", "gemini"])
    p_rec.add_argument("--model", help="Override vision model name")
    p_rec.set_defaults(func=cmd_reconcile)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
