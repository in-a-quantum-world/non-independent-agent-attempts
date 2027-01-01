"""Tests of analysis/power/stage3b_power.py.

Run:
    PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q \\
        tests/analysis/test_stage3b_power.py
"""
import os
import sys

import numpy as np
import pytest

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis", "power"))

import stage3b_power as power  # noqa: E402

MAP = """pieces   check  humidity  battery  origin   y
lower    yes    yes       yes      yes      0.745
useful   yes    yes       yes      yes      1.000
wrong    yes    yes       yes      yes      0.480
lower    yes    no        yes      yes      0.695
useful   yes    no        yes      yes      0.940
wrong    yes    no        yes      yes      0.445
lower    no     yes       yes      yes      0.665
useful   no     yes       yes      yes      0.900
wrong    no     yes       yes      yes      0.435
lower    no     no        yes      yes      0.615
useful   no     no        yes      yes      0.845
wrong    no     no        yes      yes      0.400
lower    yes    yes       no       yes      0.000
lower    no     no        no       no       0.000   (the start)
"""


@pytest.fixture
def table(tmp_path):
    path = tmp_path / "map-output.txt"
    path.write_text(MAP)
    return power.read_map(str(path))


def test_read_map(table, tmp_path):
    assert table == {"lower": [0.745, 0.695, 0.665, 0.615, 0.0],
                     "useful": [1.0, 0.94, 0.9, 0.845, 0.0],
                     "wrong": [0.48, 0.445, 0.435, 0.4, 0.0]}
    empty = tmp_path / "empty.txt"
    empty.write_text("nothing\n")
    with pytest.raises(ValueError):
        power.read_map(str(empty))


def test_map_of_the_repository_is_read():
    repository = os.environ.get("STAGE3B_REPOSITORY", ROOT)
    path = os.path.join(repository, "tasks", "logger-format",
                        "map-output.txt")
    if not os.path.exists(path):
        pytest.skip("%s is not here" % path)
    found = power.read_map(path)
    assert (found["lower"][0], found["useful"][0], found["wrong"][0]) == (
        0.745, 1.0, 0.48)


def test_smallest_n_in_the_exact_arithmetic():
    text = "\n".join(power.exact_arithmetic())
    assert "6 with the test over all sessions" in text
    assert "9 with the test inside blocks" in text
    assert "| 5 | 0.00794 | 0.0635 | no | 0.0625 | 0.5 | no |" in text
    assert "| 6 | 0.00216 | 0.0173 | yes | 0.0312 | 0.25 | no |" in text
    assert "| 9 | 4.11e-05 | 0.000329 | yes | 0.00391 | 0.0312 | yes |" \
        in text


def test_nearest_state(table):
    assert [power.nearest_state(y, table) for y in
            (0.745, 0.70, 0.66, 0.6, 0.0, 0.2)] == [0, 1, 2, 3, 4, 4]


def test_simulated_power_at_the_extremes(table):
    def rates(rule, share, n, drift=False):
        return power.simulate((0, "best", rule, share, n, 200, drift, table,
                               None, None))

    # Order: primary, other statistic, inside blocks; at 0.05 / 8.
    assert rates("useful", 1.0, 6)[:3] == [1.0, 1.0, 0.0]
    assert rates("wrong", 1.0, 9)[:3] == [1.0, 1.0, 1.0]
    assert rates("useful", 1.0, 5)[:3] == [0.0, 0.0, 0.0]
    assert rates("lower", 0.0, 9) == [0.0] * 6   # no spread, no rejection


def test_calibration_scores_are_drawn_as_given(table):
    rng = np.random.default_rng(0)
    states = np.array([0, 0, 1, 4])
    scores = np.array([0.745, 0.75, 0.695, 0.0])
    state, y = power.draw_arm("calibration", 500, rng, None,
                              np.array(table["lower"]), states, scores)
    assert set(np.round(y, 3)) == {0.745, 0.75, 0.695, 0.0}
    assert set(state) == {0, 1, 4}
