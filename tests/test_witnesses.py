"""Test claims about the complete export, including feasible impostors."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch

from blindintervals.check import check
from blindintervals.reconstruct import generate, solve, verify
from blindintervals.witnesses import audit, decode


class Witnesses(unittest.TestCase):
    def setUp(self):
        self.cases = decode(Path("examples.json").read_bytes())
        self.answers = decode(Path("results/histories.json").read_bytes())

    def test_no_solver_in_check_mode(self):
        with patch("blindintervals.reconstruct.solve", side_effect=AssertionError), \
             patch("blindintervals.reconstruct._publish", side_effect=AssertionError), \
             redirect_stdout(StringIO()) as report:
            generate("examples.json", "results/histories.json", check=True)
        self.assertEqual(len(report.getvalue().splitlines()), 7)

    def test_feasible_but_not_optimal(self):
        for case in ("slope_only", "overlap", "gap", "snapshots"):
            for role in ("lower", "upper"):
                with self.subTest(case=case, role=role):
                    answers = self.answers[case].copy()
                    self.assertEqual(verify(self.cases[case], answers["target"]),
                                     self.cases[case]["target"])
                    answers[role] = answers["target"]
                    with self.assertRaisesRegex(ValueError, f"{case} / {role}"):
                        audit({case: self.cases[case]}, {case: answers})

    def test_equal_endpoints_can_hide_a_nonoptimal_interior(self):
        # Both observed knots sit on lower cones. The unattached middle has slack.
        case = {"hours": 2, "slope": 1, "points": [[0, 1, 1], [2, 1, 1]]}
        answer = solve(case)
        answer["lower"] = {"knots": [[0, 1], [2, 1]], "kg": 2}
        with self.assertRaisesRegex(ValueError, "not extremal"):
            audit({"both": case}, {"both": answer})

    def test_alternate_optimum_and_partial_exposure(self):
        case = {"hours": 2, "points": [], "windows": [[0, 2, 4, 4], [0, 1, 0, 3]]}
        answer = solve(case)
        # Different cells from the solver, including a split across hour 1.
        answer["lower"] = {"edges": [0, "1/2", 2], "rates": [5, 1], "overrides": [], "kg": 4}
        self.assertEqual(audit({"new": case}, {"new": answer})["new"]["lower"], "4")

    def test_repeated_bands_and_open_upper(self):
        for case in [
            {"hours": 2, "points": [[1, 2, None], [1, 3, None]], "slope": 0, "target": 8},
            {"hours": 2, "points": [[1, 2, 5], [1, 3, 4]], "windows": [[0, 2, 5, None]]},
            {"hours": 2, "points": [], "cap": 0, "slope": 0},
        ]:
            audit({"item": case}, {"item": solve(case)})

    def test_incomplete_or_misrepresented_claims(self):
        for change in [
            lambda h: h.pop("snapshots"),
            lambda h: h["gap"].pop("target"),
            lambda h: h["peak_only"]["upper"].update(kg="72.0000000000000001"),
            lambda h: h["slope_and_peak"].update(upper=None),
            lambda h: h["overlap"].update(upper=None),
            lambda h: h["overlap"].update(target=h["overlap"]["lower"]),
            lambda h: h["slope_only"]["lower"].update(edges=[]),
            lambda h: h["peak_only"]["upper"]["overrides"].insert(0, ["1", "6"]),
            lambda h: h["peak_only"]["upper"].update(edges="02"),
        ]:
            with self.subTest(change=change):
                data = decode(Path("results/histories.json").read_bytes())
                change(data)
                with self.assertRaises(ValueError):
                    audit(self.cases, data)

    def test_reject_ambiguous_input(self):
        for token in ['{"upper": null, "upper": 3}', '{"x": NaN}']:
            with self.assertRaises(ValueError):
                decode(token)
        for case in [{"hours": 2, "points": [], "sloep": 0},
                     {"hours": 2, "points": [], "windows": [[1, 1, 0, 0]]}]:
            with self.assertRaises(ValueError):
                solve(case)

    def test_study_audits_both_inputs_before_tolerance_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"results"
            shutil.copytree("results", folder)
            # The usual floating comparison would consider these integrals equal.
            self.answers["peak_only"]["upper"]["kg"] = "72.0000000000000001"
            (folder/"histories.json").write_text(json.dumps(self.answers))
            with self.assertRaisesRegex(ValueError, "peak_only / upper"):
                check(folder)
            with self.assertRaisesRegex(ValueError, "peak_only / upper"):
                check(Path("results"), against=folder)

    def test_no_overwrite_or_unchecked_output(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            src, dst = Path(tmp)/"input", Path(tmp)/"output"
            original = Path("examples.json").read_bytes()
            src.write_bytes(original)
            with self.assertRaisesRegex(ValueError, "choose a new path"):
                generate(src, src)
            self.assertEqual(src.read_bytes(), original)
            with patch("blindintervals.reconstruct.solve", return_value={}):
                with self.assertRaises(ValueError):
                    generate(src, dst)
            self.assertFalse(dst.exists())
            generate(src, dst)
            generate(src, dst)
            self.assertEqual(dst.read_bytes(), Path("results/histories.json").read_bytes())
