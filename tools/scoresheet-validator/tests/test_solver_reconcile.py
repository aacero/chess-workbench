"""Unit tests for beam-search legality repair and FEN-aware PGN reconciliation."""

import unittest

from scoresheet_validator.reconcile import reconcile_scoresheet_with_pgn
from scoresheet_validator.solver import solve_scoresheet


def _plies_from_tokens(tokens: list[str]) -> list[dict]:
    out = []
    for i, t in enumerate(tokens):
        out.append({"move_number": (i // 2) + 1, "color": "white" if i % 2 == 0 else "black", "raw": t, "alts": []})
    return out


class TestSolverAndReconcile(unittest.TestCase):
    def test_repairs_handwriting_confusions_and_smudges(self):
        # Classic OCR errors: c5->e5? No, downstream Nf3/cxd4 confirms c5; 0-0 -> O-O; Bf5->8f5; Qxd4->Qd4
        raw = ["e4", "c5", "Kf3", "e6", "d4", "cxd4", "Nxd4", "a6", "Nc3", "Qc7", "Bd3", "Nf6", "0-0"]
        solved = solve_scoresheet(_plies_from_tokens(raw))
        self.assertEqual(solved.sans[:4], ["e4", "c5", "Nf3", "e6"])
        self.assertEqual(solved.sans[-1], "O-O")

    def test_recovers_missing_ply_in_time_trouble(self):
        # Missing White move 3. d4 before 3...cxd4 4. Nxd4 a6 5. Nc3 Qc7
        raw = ["e4", "c5", "Nf3", "e6", "cxd4", "Nxd4", "a6", "Nc3", "Qc7"]
        solved = solve_scoresheet(_plies_from_tokens(raw))
        self.assertEqual(solved.sans, ["e4", "c5", "Nf3", "e6", "d4", "cxd4", "Nxd4", "a6", "Nc3", "Qc7"])
        self.assertTrue(any(n.kind == "inserted" and n.repaired_san == "d4" for n in solved.notes))

    def test_catches_round2_lichess_move_order_transposition(self):
        sheet_tokens = (
            "e4 c6 d4 d5 e5 Bf5 g4 Bd7 c4 e6 Nf3 c5 Nc3 Bc6 cxd5 exd5 Be3 cxd4 Nxd4 Bb4 "
            "Qd3 Ne7 O-O-O Qa5 Kb1 Na6 Nb3 Qd8 Bd4 O-O f4 Ng6 f5 Nh8 f6 Re8 Qf5 Nc7 Bd3 Ng6 "
            "Rhe1 Ne6 Re3 Nef4 Rf3 Bd7 Rxf4 Bxf5 gxf5 Nxf4 Rg1 g6 Bc2 Bxc3 bxc3 Ne2 fxg6 Nxg1 "
            "gxh7+ Kh8 Bxg1 Rxe5 Bd4 Re1+ Kb2 Re2"
        ).split()
        lichess_pgn = """[Event "Test"]
[Result "0-1"]

1. e4 c6 2. d4 d5 3. e5 Bf5 4. g4 Bd7 5. c4 e6 6. Nf3 c5 7. Nc3 Bc6 8. cxd5 exd5
9. Be3 cxd4 10. Nxd4 Bb4 11. Qd3 Ne7 12. O-O-O Qa5 13. Kb1 Na6 14. Nb3 Qd8
15. Bd4 O-O 16. f4 Ng6 17. f5 Nh8 18. f6 Re8 19. Qf5 Nc7 20. Bd3 Ng6 21. Rhe1 Ne6
22. Re3 Nef4 23. Rf3 Bd7 24. Rxf4 Bxf5 25. gxf5 Nxf4 26. Rg1 g6 27. Bc2 Ne2
28. fxg6 Nxg1 29. gxh7+ Kh8 30. Bxg1 Rxe5 31. Bd4 Bxc3 32. bxc3 Re1+ 33. Kb2 Re2 0-1
"""
        _, _, diffs = reconcile_scoresheet_with_pgn(_plies_from_tokens(sheet_tokens), lichess_pgn)
        self.assertEqual(len(diffs), 1)
        self.assertTrue(diffs[0].reconverged)
        self.assertIn("MOVE-ORDER", diffs[0].verdict)
        self.assertEqual(diffs[0].sheet_sans[:3], ["Bxc3", "bxc3", "Ne2"])
        self.assertEqual(diffs[0].pgn_sans[0], "Ne2")


if __name__ == "__main__":
    unittest.main()
