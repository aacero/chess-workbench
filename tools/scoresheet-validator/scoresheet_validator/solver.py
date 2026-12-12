"""Beam-search chess legality repair engine tuned for handwritten scoresheet OCR."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import chess


# Weighted substitution costs for common handwritten SAN confusions
CONFUSION_PAIRS: dict[tuple[str, str], float] = {}
for a, b, w in [
    ("N", "K", 0.45), ("N", "R", 0.45), ("N", "H", 0.30), ("K", "R", 0.50),
    ("B", "R", 0.55), ("B", "b", 0.25), ("B", "8", 0.45), ("B", "d", 0.50),
    ("Q", "O", 0.45), ("Q", "G", 0.55),
    ("c", "e", 0.35), ("a", "d", 0.45), ("a", "e", 0.50), ("b", "d", 0.40),
    ("b", "6", 0.40), ("b", "h", 0.45), ("f", "t", 0.35), ("g", "q", 0.45),
    ("g", "9", 0.45), ("g", "y", 0.45), ("h", "n", 0.45), ("d", "a", 0.45),
    ("1", "7", 0.40), ("1", "l", 0.25), ("1", "I", 0.25), ("2", "z", 0.35),
    ("3", "5", 0.45), ("3", "8", 0.45), ("4", "9", 0.45), ("5", "6", 0.45),
    ("6", "8", 0.45), ("6", "b", 0.40), ("0", "O", 0.05), ("0", "o", 0.05),
]:
    CONFUSION_PAIRS[(a, b)] = w
    CONFUSION_PAIRS[(b, a)] = w


def normalize_san_token(tok: str) -> str:
    t = tok.strip()
    t = re.sub(r"[?!]+$", "", t)
    t = re.sub(r"\s*e\.?p\.?$", "", t, flags=re.I)
    t = t.replace("0-0-0", "O-O-O").replace("o-o-o", "O-O-O")
    t = t.replace("0-0", "O-O").replace("o-o", "O-O")
    # Common handwriting case quirks on piece/capture symbols
    t = re.sub(r"X", "x", t)
    # Strip trailing check/mate annotations for base comparison
    t = t.rstrip("+#")
    return t


def weighted_edit_distance(s1: str, s2: str) -> float:
    m, n = len(s1), len(s2)
    dp = [[0.0] * (n + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        dp[i][0] = dp[i - 1][0] + (0.25 if s1[i - 1] == "x" else 1.0)
    for j in range(1, n + 1):
        dp[0][j] = dp[0][j - 1] + (0.25 if s2[j - 1] == "x" else 1.0)
    for i in range(1, m + 1):
        c1 = s1[i - 1]
        for j in range(1, n + 1):
            c2 = s2[j - 1]
            if c1 == c2:
                sub = 0.0
            elif c1.lower() == c2.lower():
                sub = 0.20
            else:
                sub = CONFUSION_PAIRS.get((c1, c2), 1.0)
            del_cost = 0.25 if c1 == "x" else 1.0
            ins_cost = 0.25 if c2 == "x" else 1.0
            dp[i][j] = min(
                dp[i - 1][j] + del_cost,
                dp[i][j - 1] + ins_cost,
                dp[i - 1][j - 1] + sub,
            )
    return dp[m][n]


def move_match_cost(raw: str, legal_san: str, alts: list[str] | None = None) -> float:
    base_legal = normalize_san_token(legal_san)
    # Strip capture 'x' for lenient comparison
    legal_nox = base_legal.replace("x", "")
    # Also compute un-disambiguated version (e.g. Nbd2 -> Nd2)
    legal_nodis = re.sub(r"^([NBRQK])[a-h1-8](x?[a-h][1-8])", r"\1\2", base_legal)

    def single_cost(cand: str) -> float:
        norm = normalize_san_token(cand)
        if not norm:
            return 5.0
        if norm == base_legal:
            return 0.0
        if norm.replace("x", "") == legal_nox:
            return 0.12
        if norm == legal_nodis or norm.replace("x", "") == legal_nodis.replace("x", ""):
            return 0.18
        # Normalize lowercase piece prefix when followed by destination square (e.g., nf3 -> Nf3, ke2 -> Ke2)
        if len(norm) >= 3 and norm[0] in "nkrq" and norm[-1].isdigit():
            cap = norm[0].upper() + norm[1:]
            if cap == base_legal:
                return 0.15
        return min(
            weighted_edit_distance(norm, base_legal),
            weighted_edit_distance(norm, legal_nodis) + 0.20,
        )

    best = single_cost(raw)
    for alt in alts or []:
        best = min(best, single_cost(alt) + 0.15)
    return best


@dataclass
class RepairNote:
    ply_index: int
    move_number: int
    color: str
    raw: str
    repaired_san: str
    kind: str  # "exact" | "minor" | "repaired" | "inserted" | "skipped"
    cost: float


@dataclass
class BeamState:
    cost: float
    board: chess.Board
    moves: list[chess.Move] = field(default_factory=list)
    sans: list[str] = field(default_factory=list)
    notes: list[RepairNote] = field(default_factory=list)


def solve_scoresheet(
    plies: list[dict],
    beam_width: int = 24,
    allow_insert_skip: bool = True,
) -> BeamState:
    """Beam-search over legal chess move sequences to repair OCR/handwriting errors."""
    beam: list[BeamState] = [BeamState(cost=0.0, board=chess.Board())]

    for idx, ply in enumerate(plies):
        raw = ply["raw"]
        alts = ply.get("alts") or []
        next_beam: list[BeamState] = []

        for st in beam:
            legal = [(m, st.board.san(m)) for m in st.board.legal_moves]
            if not legal:
                continue

            scored = sorted(
                ((move_match_cost(raw, san, alts), m, san) for m, san in legal),
                key=lambda x: x[0],
            )
            best_c = scored[0][0]
            # Keep exact/close candidates; expand wider if uncertain
            top_k = 4 if best_c <= 0.25 else 8
            for c, m, san in scored[:top_k]:
                if c > best_c + 1.8 and c > 1.5:
                    continue
                nb = st.board.copy(stack=False)
                nb.push(m)
                kind = "exact" if c == 0.0 else ("minor" if c <= 0.25 else "repaired")
                note = RepairNote(
                    ply_index=idx,
                    move_number=st.board.fullmove_number,
                    color="white" if st.board.turn == chess.WHITE else "black",
                    raw=raw,
                    repaired_san=san,
                    kind=kind,
                    cost=round(c, 3),
                )
                next_beam.append(
                    BeamState(
                        cost=st.cost + c,
                        board=nb,
                        moves=[*st.moves, m],
                        sans=[*st.sans, san],
                        notes=[*st.notes, note],
                    )
                )

            # Time-trouble recovery: if no close match exists, consider skip or 1-ply bridge insert
            if allow_insert_skip and best_c >= 0.9:
                # 1. Skip spurious/duplicate token
                skip_note = RepairNote(
                    ply_index=idx,
                    move_number=st.board.fullmove_number,
                    color="white" if st.board.turn == chess.WHITE else "black",
                    raw=raw,
                    repaired_san="",
                    kind="skipped",
                    cost=2.4,
                )
                next_beam.append(
                    BeamState(
                        cost=st.cost + 2.4,
                        board=st.board.copy(stack=False),
                        moves=list(st.moves),
                        sans=list(st.sans),
                        notes=[*st.notes, skip_note],
                    )
                )

                # 2. Insert 1 missing bridge move if raw matches a reply cleanly
                bridges = []
                for bm, bsan in legal:
                    b1 = st.board.copy(stack=False)
                    b1.push(bm)
                    for rm in b1.legal_moves:
                        rsan = b1.san(rm)
                        rc = move_match_cost(raw, rsan, alts)
                        if rc <= 0.25:
                            bridges.append((rc, bm, bsan, rm, rsan, b1))
                            break
                for rc, bm, bsan, rm, rsan, b1 in sorted(bridges, key=lambda x: x[0])[:5]:
                    b2 = b1.copy(stack=False)
                    b2.push(rm)
                    ins_note = RepairNote(
                        ply_index=idx,
                        move_number=st.board.fullmove_number,
                        color="white" if st.board.turn == chess.WHITE else "black",
                        raw="<missing>",
                        repaired_san=bsan,
                        kind="inserted",
                        cost=2.2,
                    )
                    rep_note = RepairNote(
                        ply_index=idx,
                        move_number=b1.fullmove_number,
                        color="white" if b1.turn == chess.WHITE else "black",
                        raw=raw,
                        repaired_san=rsan,
                        kind="exact" if rc == 0.0 else "minor",
                        cost=round(rc, 3),
                    )
                    next_beam.append(
                        BeamState(
                            cost=st.cost + 2.2 + rc,
                            board=b2,
                            moves=[*st.moves, bm, rm],
                            sans=[*st.sans, bsan, rsan],
                            notes=[*st.notes, ins_note, rep_note],
                        )
                    )

        # Deduplicate by board EPD keeping lowest-cost path, reserving slots for insert/skip recovery
        best_by_epd: dict[str, BeamState] = {}
        recovery_by_epd: dict[str, BeamState] = {}
        for st in sorted(next_beam, key=lambda x: x.cost):
            epd = st.board.epd()
            is_recovery = bool(st.notes and st.notes[-1].kind in ("skipped",) or (len(st.notes) >= 2 and st.notes[-2].kind == "inserted"))
            if is_recovery:
                if epd not in recovery_by_epd and len(recovery_by_epd) < 8:
                    recovery_by_epd[epd] = st
            else:
                if epd not in best_by_epd and len(best_by_epd) < beam_width:
                    best_by_epd[epd] = st
        for epd, st in recovery_by_epd.items():
            if epd not in best_by_epd or st.cost < best_by_epd[epd].cost:
                best_by_epd[epd] = st
        beam = list(best_by_epd.values())
        if not beam:
            raise RuntimeError(f"Beam exhausted at ply {idx} (raw={raw!r})")

    return min(beam, key=lambda x: x.cost)
