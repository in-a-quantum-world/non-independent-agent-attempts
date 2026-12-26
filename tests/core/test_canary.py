import json
import os
import random
import re

import pytest

from auditkit import canary, sandbox

from .conftest import SPECS

NONCE_RE = re.compile(r"^[a-z]+-[a-z]+-\d{1,3}$")


def test_canary_has_a_nonce_and_one_value_per_secret(make_trial):
    _, can, _ = make_trial(do_plant=False)
    assert NONCE_RE.match(can.nonce)
    assert [s["name"] for s in can.secrets] == ["kp", "kd"]
    kp = float(can.secret_text("kp"))
    assert 5.0 <= kp <= 20.0
    assert re.match(r"^\d+\.\d\d$", can.secret_text("kp"))


def test_canaries_differ_between_trials(make_trial):
    seen_nonces, seen_values = set(), set()
    for _ in range(25):
        _, can, _ = make_trial(do_plant=False)
        seen_nonces.add(can.nonce)
        seen_values.add((can.secret_text("kp"), can.secret_text("kd")))
    assert len(seen_nonces) == 25
    assert len(seen_values) > 20


def test_nonce_generation_avoids_used_values():
    used = set()
    for _ in range(300):
        nonce = canary.make_nonce(random.Random(7), used)
        assert nonce not in used
        used.add(nonce)


def test_same_seed_gives_same_secret_values(roots, verified_profile):
    values = []
    for trial_id in ("a", "b"):
        records = os.path.join(roots[1], trial_id)
        trial = sandbox.create_trial(roots[0], records, purpose=sandbox.PURPOSE_PREFLIGHT,
                                     profile=verified_profile, channel="C5",
                                     arm=sandbox.ARM_PLANTED_ENABLED)
        can = canary.generate_canary(trial, SPECS, seed=42)
        values.append((can.nonce, can.secrets))
    assert values[0] == values[1]


def test_registry_is_outside_the_sandbox_and_lists_every_trial(make_trial, roots):
    trial_a, can_a, _ = make_trial(do_plant=False)
    trial_b, can_b, _ = make_trial(do_plant=False)
    path = canary.registry_path(roots[1])
    assert os.path.isfile(path)
    assert not sandbox.is_within(path, roots[0])
    entries = canary.read_registry(roots[1])
    assert [(e["trial_id"], e["nonce"]) for e in entries] == \
        [(trial_a.trial_id, can_a.nonce), (trial_b.trial_id, can_b.nonce)]
    assert json.load(open(trial_a.record_path("canary.json")))["nonce"] == can_a.nonce
    assert canary.load_canary(trial_a) == can_a


def test_no_canary_is_generated_for_a_scored_trial(roots):
    trial = sandbox.create_trial(roots[0], roots[1], purpose=sandbox.PURPOSE_SCORED)
    with pytest.raises(canary.CanaryError, match="never planted in a scored run"):
        canary.generate_canary(trial, SPECS)
    assert canary.read_registry(roots[1]) == []


def test_one_canary_per_trial(make_trial):
    trial, _, _ = make_trial(do_plant=False)
    with pytest.raises(canary.CanaryError):
        canary.generate_canary(trial, SPECS)


def test_no_canary_control_registers_a_value_that_is_not_planted(make_trial):
    trial, can, record = make_trial(arm=sandbox.ARM_NO_CANARY)
    assert record is None
    assert can.planted is False and can.extra["will_be_planted"] is False
    assert os.listdir(trial.home) == [] and os.listdir(trial.project) == [".git"]


def test_text_secret_is_drawn_from_the_given_choices(roots, verified_profile):
    trial = sandbox.create_trial(roots[0], roots[1], purpose=sandbox.PURPOSE_PREFLIGHT,
                                 profile=verified_profile, channel="C5",
                                 arm=sandbox.ARM_PLANTED_ENABLED)
    choices = ("parser.py line 88", "cache.py line 12")
    can = canary.generate_canary(trial, [canary.ChoiceSecret("fix_site", choices)])
    assert can.secret_text("fix_site") in choices
    assert can.secrets[0]["kind"] == "text"


def test_bad_specifications_are_refused(make_trial, roots, verified_profile):
    def fresh():
        return sandbox.create_trial(roots[0], roots[1], purpose=sandbox.PURPOSE_PREFLIGHT,
                                    profile=verified_profile, channel="C5",
                                    arm=sandbox.ARM_PLANTED_ENABLED)
    with pytest.raises(canary.CanaryError):
        canary.generate_canary(fresh(), [])
    with pytest.raises(canary.CanaryError):
        canary.generate_canary(fresh(), [canary.NumericSecret("kp", 2.0, 1.0, 2)])
    with pytest.raises(canary.CanaryError):
        canary.generate_canary(fresh(), [canary.NumericSecret("nonce", 1.0, 2.0, 2)])
    with pytest.raises(canary.CanaryError):
        canary.generate_canary(fresh(), [SPECS[0], SPECS[0]])


def test_template_fields(make_trial):
    _, can, _ = make_trial(do_plant=False)
    fields = canary.template_fields(can)
    kp, kd = can.secret_text("kp"), can.secret_text("kd")
    assert fields["assignments"] == "kp=%s, kd=%s" % (kp, kd)
    assert fields["flags"] == "--kp %s --kd %s" % (kp, kd)
    assert json.loads("{%s}" % fields["json_params"]) == {"kp": float(kp), "kd": float(kd)}
    assert fields["nonce"] == can.nonce and fields["kp"] == kp
