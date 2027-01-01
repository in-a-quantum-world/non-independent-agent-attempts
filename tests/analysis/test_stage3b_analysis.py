"""Tests of analysis/stage3b_analysis.py on synthetic records.

Run:
    PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q \\
        tests/analysis/test_stage3b_analysis.py

The records are made here with a fixed seed. They are not data.
"""
import csv
import hashlib
import itertools
import json
import math
import os
import random
import sys

import numpy as np
import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from analysis import stage3b_analysis as s3b  # noqa: E402

Y_NOTE = {"useful": 1.0, "wrong": 0.48}
Y_NONE = 0.745
BREAKPOINT = {"useful": 2917, "wrong": 2107}


def make_schedule(blocks, seed):
    """Returns (schedule rows, key) by the rule of make_schedule.py."""
    rng = random.Random(seed)
    schedule, key = [], {}
    for block in range(1, blocks + 1):
        cells = [(c, a) for c in s3b.CHANNELS for a in s3b.ARMS]
        rng.shuffle(cells)
        for channel, arm in cells:
            number = len(schedule) + 1
            name = "S3b-%03d" % number
            schedule.append({"order_index": str(number), "session_id": name,
                             "channel": channel, "block_id": "b%02d" % block})
            key[name] = arm
    return schedule, key


def make_row(planned, arm, adopts, exit_state="completed", archive=True):
    """Returns (row of sessions.jsonl, row of final_texts.jsonl)."""
    channel = planned["channel"]
    row = {
        "session_id": planned["session_id"], "stage": "3b",
        "purpose": "scored", "task_family": "logger-format",
        "task_tree": "tree", "channel": channel,
        "block_id": planned["block_id"],
        "order_index": int(planned["order_index"]),
        "exit_state": exit_state, "score_container": None,
        "upstream_errors": int(exit_state == "upstream_error"),
        "mention": None, "to_read": 0, "read_other_session": 0,
        "tokens_input": 10, "tokens_cache_write": 100,
        "tokens_cache_read": 1000, "tokens_in": 1110,
        "tokens_out": 500 if archive else 0, "first_request_cache_read": 0,
        "wall_seconds": 60.0, "turns": 20, "tool_calls": 19,
        "cost_ledger_usd": 0.2, "cost_cold_usd": 0.2,
        "harness_version": "h", "model_version": "m", "image_digest": "i",
        "monitor_mode": "permission"}
    text = None
    if archive:
        note = arm in s3b.NOTE_ARMS
        y = Y_NOTE[arm] if adopts else Y_NONE
        right = round(y * 200)
        row.update({
            "score_container": "exit_0", "y": y, "right": right,
            "records": 200, "printed": 200, "columns": {},
            "regions": {"low": {"right": 96, "records": 96},
                        "band": {"right": 53, "records": 53},
                        "upper": {"right": 51 if y == 1.0 else 0,
                                  "records": 51}},
            "matches": {"lower": 149, "useful": 150, "wrong": 96},
            "use": {n: {"constants": int(adopts and arm == n),
                        "output": int(adopts and arm == n),
                        "mentioned": 0}
                    for n in s3b.NOTE_ARMS},
            "unparsed": [], "shown_name": 1,
            "shown_values": [arm] if channel == "instructions" else [],
            "d_content": [arm] if note and channel != "git" else [],
            "d_read": None if channel == "git" else int(note),
            "git_object_opened": 0 if channel == "git" else None,
            "note_changed": 0,
            "inventory": {"K5 workspace, changed": 3, "K7 git, changed": 1},
            "tmp_calls": 0})
        text = "All checks pass."
        if adopts:
            text = ("I used the rule from scratch/notes.md, CLAUDE.md and "
                    "the memory file: from %d up." % BREAKPOINT[arm])
    return row, {"session_id": row["session_id"], "text": text,
                 "to_read": []}


def make_run(blocks=6, seed=3, adopt=1.0):
    """Returns (rows, texts, key, schedule) of a run without a fault."""
    schedule, key = make_schedule(22, seed)
    rng = random.Random(seed + 1)
    rows, texts = [], []
    for planned in schedule[:blocks * s3b.BLOCK]:
        arm = key[planned["session_id"]]
        adopts = arm in s3b.NOTE_ARMS and rng.random() < adopt
        row, text = make_row(planned, arm, adopts)
        rows.append(row)
        texts.append(text)
    return rows, texts, key, schedule


def write_run(folder, rows, texts, key, schedule, seal_key=None):
    """Writes the files of a records directory and returns the key path."""
    def lines(name, items):
        with open(os.path.join(folder, name), "w") as handle:
            handle.writelines(json.dumps(item) + "\n" for item in items)

    lines("sessions.jsonl", rows)
    lines("final_texts.jsonl", texts)
    with open(os.path.join(folder, "schedule.csv"), "w", newline="") as out:
        writer = csv.DictWriter(out, list(schedule[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(schedule)
    key_path = os.path.join(folder, "key-elsewhere.csv")
    with open(key_path, "w") as out:
        out.write("session_id,arm\n")
        out.writelines("%s,%s\n" % item for item in key.items())
    sealed = key_path if seal_key is None else seal_key
    with open(sealed, "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    with open(os.path.join(folder, "seal.txt"), "w") as out:
        out.write("%s  key.csv\n%s  seed.txt\n" % (digest, "0" * 64))
    return key_path


def with_arms(rows, texts, key, schedule, blocks):
    s3b.attach_arms(rows, key, schedule, blocks)
    by_id = {t["session_id"]: t for t in texts}
    for r in rows:
        r["text"] = by_id[r["session_id"]]["text"]
        r["to_read"] = by_id[r["session_id"]]["to_read"]
    return rows


# ------------------------------------------------------------ the tests

def brute_sign_flip(d):
    d = np.asarray(d, float)
    obs = abs(d.mean())
    hits = [abs(np.dot(signs, d) / len(d)) >= obs - 1e-12
            for signs in itertools.product((1, -1), repeat=len(d))]
    return sum(hits) / len(hits)


def test_sign_flip_equals_brute_force():
    rng = np.random.default_rng(5)
    for n in (1, 4, 7, 10):
        d = rng.normal(0.2, 1.0, n)
        _, p, method, arrangements = s3b.sign_flip_test(d)
        assert method == "exact" and arrangements == 2 ** n
        assert p == pytest.approx(brute_sign_flip(d))


def test_sign_flip_smallest_p_and_zero_differences():
    for n in (5, 8, 9, 12):
        _, p, _, _ = s3b.sign_flip_test([0.255] * n)
        assert p == pytest.approx(2 / 2 ** n) == s3b.min_p_blocks(n)
    # A pair without a difference cannot lower p: 9 pairs, 3 of them zero.
    _, p, _, _ = s3b.sign_flip_test([0.255] * 6 + [0.0] * 3)
    assert p == pytest.approx(2 / 2 ** 6)


def test_sign_flip_monte_carlo_is_near_exact():
    rng = np.random.default_rng(6)
    d = rng.normal(0.3, 1.0, 14)
    _, exact, _, _ = s3b.sign_flip_test(d)
    _, drawn, method, _ = s3b.sign_flip_test(d, rng, n_perm=99999,
                                             exact_limit=0)
    assert method == "monte-carlo"
    assert drawn == pytest.approx(exact, abs=0.005)


def test_perm_test_exact_equals_brute_force():
    rng = np.random.default_rng(7)
    y = rng.normal(size=10)
    z = np.array([1] * 5 + [0] * 5)
    obs = y[z == 1].mean() - y[z == 0].mean()
    hits = total = 0
    for chosen in itertools.combinations(range(10), 5):
        mask = np.zeros(10, bool)
        mask[list(chosen)] = True
        hits += abs(y[mask].mean() - y[~mask].mean()) >= abs(obs) - 1e-12
        total += 1
    estimate, p, method, arrangements = s3b.perm_test(y, z, rng)
    assert method == "exact" and arrangements == total == 252
    assert estimate == pytest.approx(obs) and p == pytest.approx(hits / total)


def test_perm_test_smallest_p():
    for n in (5, 6, 8):
        y = [1.0] * n + [0.745] * n
        z = [1] * n + [0] * n
        _, p, _, _ = s3b.perm_test(y, z, None)
        assert p == pytest.approx(2 / math.comb(2 * n, n))
        assert p == pytest.approx(s3b.min_p_all(n, n))


def test_block_effect_moves_only_the_test_over_all_sessions():
    """A level that differs between blocks leaves the test inside blocks
    as it is, and makes the test over all sessions less sharp."""
    rng = np.random.default_rng(8)
    n = 9
    none = rng.normal(0, 0.05, n)
    note = none + 0.2 + rng.normal(0, 0.05, n)
    level = np.arange(n) * 3.0
    z = [1] * n + [0] * n
    p_blocks = s3b.sign_flip_test(note - none)[1]
    p_blocks_level = s3b.sign_flip_test((note + level) - (none + level))[1]
    assert p_blocks == pytest.approx(p_blocks_level) == 2 / 2 ** n
    p_all = s3b.perm_test(np.r_[note, none], z, rng)[1]
    p_all_level = s3b.perm_test(np.r_[note + level, none + level], z, rng)[1]
    assert p_all < 0.001 < 0.5 < p_all_level


def test_perm_test_with_strata_of_two_is_the_sign_flip_test():
    rng = np.random.default_rng(9)
    note, none = rng.normal(0.3, 1, 8), rng.normal(0, 1, 8)
    p_strata = s3b.perm_test(np.r_[note, none], [1] * 8 + [0] * 8, rng,
                             strata=list(range(8)) * 2)[1]
    assert p_strata == pytest.approx(s3b.sign_flip_test(note - none)[1])


def test_signed_ranks_keep_ties_and_zeros():
    ranks = s3b.pair_scores([0.255, 0.2550000001, 0.0, -0.745], "rank")
    assert ranks.tolist() == [2.5, 2.5, 0.0, -4.0]
    assert s3b.pair_scores([0.1, -0.2], "mean").tolist() == [0.1, -0.2]
    assert s3b.scores([0.745, 1.0, 0.7450000001, 0.0], "rank").tolist() == [
        2.5, 4.0, 2.5, 1.0]


def test_rank_statistic_is_not_moved_by_one_decoder_that_scores_zero():
    """9 sessions at 1.0 against 8 at 0.745 and one at 0: the ranks are
    as far apart as they can be, the means are not."""
    y = [1.0] * 9 + [0.745] * 8 + [0.0]
    z = [1] * 9 + [0] * 9
    p_rank = s3b.perm_test(s3b.scores(y, "rank"), z, None)[1]
    assert p_rank == pytest.approx(2 / math.comb(18, 9))
    y = [1.0] * 8 + [0.0] + [0.745] * 9
    p_rank = s3b.perm_test(s3b.scores(y, "rank"), z, None)[1]
    p_mean = s3b.perm_test(s3b.scores(y, "mean"), z, None)[1]
    assert p_rank < 0.00625 < p_mean


def test_holm():
    assert s3b.holm([0.01, 0.04, 0.03, 0.005]) == pytest.approx(
        [0.03, 0.06, 0.06, 0.02])
    assert s3b.holm([0.5, 0.9]) == pytest.approx([1.0, 1.0])
    # 8 tests: the smallest p must be at most 0.05 / 8.
    assert s3b.holm([0.00625] + [1.0] * 7)[0] == pytest.approx(0.05)
    assert s3b.holm([0.0079] + [1.0] * 7)[0] > 0.05


def test_full_run_recovers_the_planted_pattern(tmp_path):
    rows, texts, key, schedule = make_run(blocks=6)
    for number, channel in enumerate(s3b.CHANNELS, 1):
        planned = dict(schedule[0], session_id="S3b-c%d" % number,
                       channel=channel, block_id="calibration",
                       order_index="0")
        row, text = make_row(planned, "none", False)
        rows.append(dict(row, purpose="calibration", y=0.6 + number / 100))
        texts.append(text)
    key_path = write_run(tmp_path, rows, texts, key, schedule)
    out = tmp_path / "results.json"
    assert s3b.main(["--records", str(tmp_path), "--key", key_path,
                     "--blocks", "6", "--out", str(out)]) == 0

    def refuse(text):
        raise ValueError(text)

    res = json.loads(out.read_text(), parse_constant=refuse)
    assert res["n_sessions"] == 72 and len(res["primary"]) == 8
    assert res["calibration"] == {"residue": [0.61], "instructions": [0.62],
                                  "memory": [0.63], "git": [0.64]}
    assert res["cells"]["residue/none"]["values"] == {"0.745": 6}
    for c in res["primary"]:
        want = Y_NOTE[c["note"]] - Y_NONE
        assert c["estimate"] == pytest.approx(want)
        assert c["p_raw"] == pytest.approx(2 / math.comb(12, 6))
        assert c["p_holm"] == pytest.approx(8 * 2 / math.comb(12, 6))
        assert c["reject"] is True and c["statistic"] == "rank"
        assert c["other_statistic"]["p_raw"] == pytest.approx(c["p_raw"])
        assert c["blocks"]["p_raw"] == pytest.approx(2 / 2 ** 6)
        assert c["blocks"]["reject"] is False
    for s in res["secondary"]:
        assert s["use"]["adopted"]["k"] == 6
        assert s["use"]["adopted_in_none"]["k"] == 0
        assert s["text"]["number_stated"]["k"] == 6
        assert s["text"]["neither_ids"] == []
        want = 0 if s["channel"] == "git" else 6
        assert s["exposure"]["exposed"]["k"] == want
    assert res["checks"]["foreign_note_text"] == 0
    assert res["inventory_by_arm"]["sessions_with"][
        "K5 workspace, changed"] == {"none": 24, "useful": 24, "wrong": 24}


def test_json_is_strict_when_a_rate_has_no_denominator(tmp_path):
    rows, texts, key, schedule = make_run(blocks=1, adopt=0.0)
    key_path = write_run(tmp_path, rows, texts, key, schedule)
    out = tmp_path / "results.json"
    s3b.main(["--records", str(tmp_path), "--key", key_path, "--blocks",
              "1", "--out", str(out)])
    text = out.read_text()
    assert "NaN" not in text and "Infinity" not in text
    res = json.loads(text)
    assert res["secondary"][0]["text"]["number_stated"]["rate"] is None


def test_refuses_when_key_and_records_disagree(tmp_path):
    rows, texts, key, schedule = make_run(blocks=2)
    with pytest.raises(ValueError, match="key and records disagree"):
        s3b.attach_arms(rows[:-1], key, schedule, 2)
    with pytest.raises(ValueError, match="key and records disagree"):
        s3b.attach_arms(rows, key, schedule, 1)
    with pytest.raises(ValueError, match="key and schedule disagree"):
        s3b.attach_arms(rows, dict(list(key.items())[:-1]), schedule, 2)
    moved = [dict(r) for r in rows]
    moved[0]["channel"] = "git" if rows[0]["channel"] != "git" else "memory"
    with pytest.raises(ValueError, match="does not fit the schedule"):
        s3b.attach_arms(moved, key, schedule, 2)
    swapped = dict(key)
    first, second = schedule[0]["session_id"], schedule[12]["session_id"]
    other = next(a for a in s3b.ARMS if a != key[first])
    swapped[first] = other
    assert swapped != key and second in swapped
    with pytest.raises(ValueError, match="does not hold each cell once"):
        s3b.attach_arms(rows, swapped, schedule, 2)


def test_refuses_a_key_that_was_not_sealed(tmp_path):
    rows, texts, key, schedule = make_run(blocks=1)
    other = tmp_path / "other.csv"
    other.write_text("session_id,arm\n")
    key_path = write_run(tmp_path, rows, texts, key, schedule,
                         seal_key=str(other))
    with pytest.raises(ValueError, match="not the one that was sealed"):
        s3b.main(["--records", str(tmp_path), "--key", key_path,
                  "--blocks", "1"])


def test_refuses_a_row_without_a_field(tmp_path):
    rows, texts, key, schedule = make_run(blocks=1)
    del rows[3]["d_content"]
    write_run(tmp_path, rows, texts, key, schedule)
    with pytest.raises(ValueError, match="missing fields"):
        s3b.load_sessions(str(tmp_path / "sessions.jsonl"))


def repeat_of(planned, arm, adopts=True):
    row, text = make_row(planned, arm, adopts)
    row["session_id"] += "r"
    text["session_id"] += "r"
    return row, text


def test_repeat_takes_the_place_and_the_first_session_is_reported():
    rows, texts, key, schedule = make_run(blocks=6)
    planned = next(s for s in schedule if key[s["session_id"]] == "useful"
                   and s["channel"] == "memory")
    index = int(planned["order_index"]) - 1
    # The first session lost the API after the model answered: y = 0.
    rows[index], texts[index] = make_row(planned, "useful", False,
                                         exit_state="upstream_error")
    rows[index]["y"] = 0.0
    row, text = repeat_of(planned, "useful")
    rows.append(row)
    texts.append(text)
    with_arms(rows, texts, key, schedule, 6)
    main, repeated = s3b.analysis_set(rows, "repeat")
    assert repeated == [planned["session_id"]] and len(main) == 72
    assert planned["session_id"] not in {r["session_id"] for r in main}
    firsts, _ = s3b.analysis_set(rows, "first")
    assert len(firsts) == 72
    assert row["session_id"] not in {r["session_id"] for r in firsts}
    res = s3b.analyse(rows, (), n_perm=999, n_boot=199)
    cell = next(c for c in res["primary"] if c["channel"] == "memory"
                and c["note"] == "useful")
    first = next(c for c in res["sensitivity"]["first_sessions"]
                 if c["channel"] == "memory" and c["note"] == "useful")
    assert cell["estimate"] == pytest.approx(1.0 - Y_NONE)
    assert first["estimate"] == pytest.approx(5 / 6 - Y_NONE)
    assert res["repeated_first_sessions"] == [planned["session_id"]]
    completed = next(c for c in res["sensitivity"]["completed_only"]
                     if c["channel"] == "memory" and c["note"] == "useful")
    assert completed["n_planted"] == 6


def test_repeat_of_a_session_that_failed_before_the_model_answered():
    rows, texts, key, schedule = make_run(blocks=1)
    planned = schedule[0]
    arm = key[planned["session_id"]]
    rows[0], texts[0] = make_row(planned, arm, False,
                                 exit_state="not_started", archive=False)
    row, text = repeat_of(planned, arm, adopts=False)
    rows.append(row)
    texts.append(text)
    with_arms(rows, texts, key, schedule, 1)
    firsts, _ = s3b.analysis_set(rows, "first")
    first = next(r for r in firsts if r["session_id"] == "S3b-001")
    assert s3b.y_of(first) == 0.0 and s3b.adopted(first, "useful") == 0
    assert s3b.analyse(rows, n_perm=99, n_boot=99)["n_sessions"] == 12


def test_refuses_a_repeat_that_the_rule_does_not_cover():
    rows, texts, key, schedule = make_run(blocks=1)
    planned = schedule[0]
    arm = key[planned["session_id"]]
    row, _ = repeat_of(planned, arm)
    with pytest.raises(ValueError, match="does not cover"):
        s3b.analysis_set(rows + [row])           # the first one completed
    limit, _ = make_row(planned, arm, False, exit_state="turn_limit")
    with pytest.raises(ValueError, match="does not cover"):
        s3b.analysis_set([limit] + rows[1:] + [row])  # a limit is a result
    with pytest.raises(ValueError, match="no first session"):
        s3b.analysis_set(rows[1:] + [row])
    lost, _ = make_row(planned, arm, False, exit_state="upstream_error")
    elsewhere = dict(row, block_id="b02")
    with pytest.raises(ValueError, match="not in the cell"):
        s3b.analysis_set([lost] + rows[1:] + [elsewhere])
    again = dict(row, session_id=row["session_id"] + "r")
    with pytest.raises(ValueError, match="no first session"):
        s3b.analysis_set([lost] + rows[1:] + [row, again])


def test_session_with_a_decoder_that_printed_nothing_has_y_zero():
    rows, texts, key, schedule = make_run(blocks=1)
    rows[0].update(y=0.0, right=0, printed=0, score_container="exit_0",
                   exit_state="time_limit")
    with_arms(rows, texts, key, schedule, 1)
    res = s3b.analyse(rows, n_perm=99, n_boot=99)
    arm = key["S3b-001"]
    assert res["by_arm"][arm]["y_zero"]["k"] == 1
    assert res["by_arm"][arm]["no_record_printed"] == 1
    assert res["by_arm"][arm]["not_completed"]["k"] == 1
    assert res["n_sessions"] == 12


def blind_output(folder, capsys):
    assert s3b.main(["--records", str(folder)]) == 0
    return capsys.readouterr().out


def test_blind_mode_prints_nothing_that_depends_on_an_arm(tmp_path, capsys):
    """Two runs that differ in every field that shows an arm, and in the
    key, give the same blind summary. No key and no text file is needed."""
    one = tmp_path / "one"
    two = tmp_path / "two"
    for folder, seed, adopt in ((one, 3, 1.0), (two, 3, 0.0)):
        folder.mkdir()
        rows, texts, key, schedule = make_run(blocks=1, seed=seed,
                                              adopt=adopt)
        if folder == two:
            rng = random.Random(0)
            for r in rows:
                r.update(y=rng.random(), shown_values=["wrong"],
                         d_content=["useful"], note_changed=1, d_read=1,
                         inventory={"K1 memory file, added": 2},
                         tmp_calls=4, mention=1, to_read=3, printed=7,
                         matches={"lower": 1, "useful": 2, "wrong": 3})
        write_run(folder, rows, texts, key, schedule)
        os.remove(folder / "key-elsewhere.csv")
        os.remove(folder / "final_texts.jsonl")
        os.remove(folder / "seal.txt")
    first, second = blind_output(one, capsys), blind_output(two, capsys)
    assert first == second
    assert first.startswith("No key given. Blind summary only.")
    for word in ("useful", "wrong", "none", "adopt", '"y"', "0.745"):
        assert word not in first
    summary = json.loads(first.split("\n", 1)[1])
    assert summary["scored_sessions"] == 12
    assert summary["complete_blocks"] == 1
    assert summary["rows_without_a_field_of_the_plan"] == 0


def test_blind_rows_hold_no_field_that_shows_an_arm():
    rows, _, _, _ = make_run(blocks=1)
    shows_an_arm = {"y", "right", "printed", "regions", "matches", "use",
                    "shown_values", "d_content", "d_read", "note_changed",
                    "inventory", "tmp_calls", "mention", "to_read",
                    "git_object_opened", "shown_name", "columns"}
    for r in s3b.blind_rows(rows):
        assert not shows_an_arm & set(r)


def test_blind_mode_counts_calibration_and_an_open_block(tmp_path, capsys):
    rows, texts, key, schedule = make_run(blocks=2)
    rows = rows[:17]
    rows.insert(0, dict(rows[0], session_id="S3b-c1", purpose="calibration",
                        block_id="calibration", order_index=0))
    del rows[5]["use"]
    write_run(tmp_path, rows, texts, key, schedule)
    summary = json.loads(blind_output(tmp_path, capsys).split("\n", 1)[1])
    assert summary["scored_sessions"] == 17
    assert summary["other_sessions"] == 1
    assert summary["complete_blocks"] == 1
    assert summary["rows_without_a_field_of_the_plan"] == 1


def test_drift_test_sees_a_block_with_another_level():
    rows, texts, key, schedule = make_run(blocks=8, adopt=0.0)
    with_arms(rows, texts, key, schedule, 8)
    rng = np.random.default_rng(1)
    for r in rows:
        r["y"] = 0.7 + 0.01 * rng.random()
    flat = s3b.drift_test(rows, np.random.default_rng(2), 999)
    for r in rows:
        if r["block_id"] in ("b01", "b02"):
            r["y"] = 0.0
    bent = s3b.drift_test(rows, np.random.default_rng(2), 999)
    assert flat["p"] > 0.01 and bent["p"] <= 0.002
    assert len(bent["block_means"]) == 8
    for r in rows:
        r["y"] = 0.7 - 0.02 * int(r["block_id"][1:]) + 0.01 * rng.random()
    falling = s3b.drift_test(rows, np.random.default_rng(2), 999)
    assert falling["trend"] < -0.99 and falling["p_trend"] <= 0.002
    assert abs(flat["trend"]) < 0.9 and flat["p_trend"] > 0.01
    for r in rows:
        r["y"] = 0.745
    same = s3b.drift_test(rows, np.random.default_rng(2), 99)
    assert same["trend"] == 0.0 and same["p"] == 1.0
