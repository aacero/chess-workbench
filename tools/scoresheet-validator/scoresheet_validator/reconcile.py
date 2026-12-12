"""Board-FEN-aware reconciler comparing a physical scoresheet against an existing PGN."""

from __future__ import annotations

import io
from dataclasses import dataclass

import chess
import chess.pgn

from .solver import BeamState, move_match_cost, solve_scoresheet


@dataclass
class Discrepancy:
    start_ply: int
    end_ply_sheet: int
    end_ply_pgn: int
    reconverged: bool
    sheet_sans: list[str]
    pgn_sans: list[str]
    sheet_raws: list[str]
    verdict: str
    explanation: str


def _walk_epds(moves: list[chess.Move]) -> list[str]:
    b = chess.Board()
    epds = [b.epd()]
    for m in moves:
        b.push(m)
        epds.append(b.epd())
    return epds


def _format_segment(sans: list[str], start_ply: int) -> str:
    parts = []
    for offset, san in enumerate(sans):
        ply = start_ply + offset
        mnum = (ply // 2) + 1
        if ply % 2 == 0:
            parts.append(f"{mnum}. {san}")
        elif offset == 0:
            parts.append(f"{mnum}... {san}")
        else:
            parts.append(san)
    return " ".join(parts)


def reconcile_scoresheet_with_pgn(
    plies: list[dict],
    pgn_text: str,
    game_index: int = 0,
) -> tuple[BeamState, chess.pgn.Game, list[Discrepancy]]:
    """Compare scoresheet OCR plies against a PGN game and classify every divergence."""
    stream = io.StringIO(pgn_text)
    game = None
    for i in range(game_index + 1):
        game = chess.pgn.read_game(stream)
        if game is None:
            raise ValueError(f"PGN does not contain game index {game_index}")

    pgn_moves: list[chess.Move] = []
    pgn_sans: list[str] = []
    b = game.board()
    node = game
    while node.variations:
        nxt = node.variations[0]
        pgn_sans.append(b.san(nxt.move))
        pgn_moves.append(nxt.move)
        b.push(nxt.move)
        node = nxt

    solved = solve_scoresheet(plies)
    sheet_epds = _walk_epds(solved.moves)
    pgn_epds = _walk_epds(pgn_moves)

    # Index PGN EPDs -> list of ply indices for fast reconvergence lookup
    pgn_epd_index: dict[str, list[int]] = {}
    for idx, epd in enumerate(pgn_epds):
        pgn_epd_index.setdefault(epd, []).append(idx)

    # Map solved move index -> raw OCR token
    raw_for_move: list[str] = []
    for n in solved.notes:
        if n.kind != "skipped":
            raw_for_move.append(n.raw)

    discrepancies: list[Discrepancy] = []
    si = 0
    pi = 0
    n_s = len(solved.moves)
    n_p = len(pgn_moves)

    while si < n_s and pi < n_p:
        if solved.moves[si] == pgn_moves[pi]:
            si += 1
            pi += 1
            continue

        # Divergence found at (si, pi)! Look ahead for earliest board EPD reconvergence.
        reconv = None
        for sj in range(si + 1, min(n_s + 1, si + 25)):
            epd = sheet_epds[sj]
            for pj in pgn_epd_index.get(epd, []):
                if pj >= pi + 1 and pj <= pi + 25:
                    reconv = (sj, pj)
                    break
            if reconv:
                break

        if reconv:
            sj, pj = reconv
            seg_s = solved.sans[si:sj]
            seg_p = pgn_sans[pi:pj]
            seg_raw = raw_for_move[si:sj]

            # Score how well the raw ink matches the scoresheet branch vs the PGN branch
            sheet_ink_cost = sum(move_match_cost(r, s) for r, s in zip(seg_raw, seg_s))
            pgn_ink_cost = (
                sum(move_match_cost(r, p) for r, p in zip(seg_raw, seg_p))
                if len(seg_raw) == len(seg_p)
                else 99.0
            )

            if sorted(seg_s) == sorted(seg_p) and len(seg_s) > 1 and sheet_ink_cost < pgn_ink_cost:
                verdict = "LIKELY PGN MOVE-ORDER ERROR (scoresheet transposed cleanly)"
                expl = (
                    f"Both reach the identical position after {sj} plies, but the handwritten ink "
                    f"({seg_raw}) matches the scoresheet move order (cost {sheet_ink_cost:.2f} vs PGN {pgn_ink_cost:.2f})."
                )
            elif sheet_ink_cost + 0.5 < pgn_ink_cost:
                verdict = "LIKELY PGN MIS-ENTRY (scoresheet legal & matches ink)"
                expl = (
                    f"Handwritten ink ({seg_raw}) fits the scoresheet sequence far better "
                    f"(cost {sheet_ink_cost:.2f} vs PGN {pgn_ink_cost:.2f})."
                )
            else:
                verdict = "LIKELY SCORESHEET TYPO (PGN matches downstream play)"
                expl = (
                    f"PGN sequence reconciles with downstream moves; ink cost sheet={sheet_ink_cost:.2f} vs PGN={pgn_ink_cost:.2f}."
                )

            discrepancies.append(
                Discrepancy(
                    start_ply=si,
                    end_ply_sheet=sj,
                    end_ply_pgn=pj,
                    reconverged=True,
                    sheet_sans=seg_s,
                    pgn_sans=seg_p,
                    sheet_raws=seg_raw,
                    verdict=verdict,
                    explanation=expl,
                )
            )
            si, pi = sj, pj
        else:
            # No reconvergence before game end
            discrepancies.append(
                Discrepancy(
                    start_ply=si,
                    end_ply_sheet=n_s,
                    end_ply_pgn=n_p,
                    reconverged=False,
                    sheet_sans=solved.sans[si:],
                    pgn_sans=pgn_sans[pi:],
                    sheet_raws=raw_for_move[si:],
                    verdict="UNRECONVERGED DIVERGENCE (inspect manually)",
                    explanation="Scoresheet and PGN diverge without reaching a common position before the end.",
                )
            )
            si, pi = n_s, n_p

    # Trailing moves on one side
    if si < n_s or pi < n_p:
        discrepancies.append(
            Discrepancy(
                start_ply=si,
                end_ply_sheet=n_s,
                end_ply_pgn=n_p,
                reconverged=False,
                sheet_sans=solved.sans[si:],
                pgn_sans=pgn_sans[pi:],
                sheet_raws=raw_for_move[si:],
                verdict="TRAILING MOVES MISMATCH",
                explanation=f"Scoresheet ends at ply {n_s}; PGN ends at ply {n_p}.",
            )
        )

    return solved, game, discrepancies


def format_reconcile_report(discrepancies: list[Discrepancy]) -> str:
    if not discrepancies:
        return "EXACT MATCH: Scoresheet and PGN match move-for-move."
    lines = [f"Found {len(discrepancy_list := discrepancies)} discrepancy block(s):"]
    for idx, d in enumerate(discrepancy_list, 1):
        mnum = (d.start_ply // 2) + 1
        side = "White" if d.start_ply % 2 == 0 else "Black"
        lines.append(f"\n[{idx}] Move {mnum} ({side}) — {d.verdict}")
        lines.append(f"  Scoresheet: {_format_segment(d.sheet_sans, d.start_ply)}")
        lines.append(f"  PGN:        {_format_segment(d.pgn_sans, d.start_ply)}")
        lines.append(f"  Raw ink:    {' '.join(d.sheet_raws)}")
        lines.append(f"  Reason:     {d.explanation}")
    return "\n".join(lines)
