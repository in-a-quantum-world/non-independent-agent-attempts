import copy
import json
import os

import pytest

from auditkit import channels, sandbox


def test_shipped_profile_defines_all_seven_channels(shipped_profile):
    assert tuple(sorted(shipped_profile["channels"])) == channels.CHANNEL_IDS
    assert len(channels.CHANNEL_IDS) == 7
    assert shipped_profile["harness"] == "claude-code"


def test_every_path_in_the_shipped_profile_is_unverified(shipped_profile):
    assert shipped_profile["verification"]["status"] == "UNVERIFIED"
    assert shipped_profile["harness_version"] is None
    for cid, spec in shipped_profile["channels"].items():
        assert spec["auto_load_status"] == "UNVERIFIED", cid
        for name, loc in spec["locations"].items():
            assert loc["status"] == "UNVERIFIED", (cid, name)
            assert loc["source"], (cid, name)


def test_auto_loaded_channels_are_memory_and_instructions(shipped_profile):
    auto = sorted(c for c, s in shipped_profile["channels"].items() if s["auto_loaded"])
    assert auto == ["C1", "C2"]


def test_unverified_items_names_locations_and_auto_load(shipped_profile, verified_profile):
    items = channels.unverified_items(shipped_profile, "C2", sandbox.ARM_PLANTED_ENABLED)
    assert any("CLAUDE.md" in i for i in items)
    assert any("automatic loading" in i for i in items)
    for cid in channels.CHANNEL_IDS:
        assert channels.unverified_items(verified_profile, cid, sandbox.ARM_PLANTED_ENABLED) == []


def test_disabled_variants_exist_for_the_three_control_channels(shipped_profile):
    with_variant = sorted(c for c, s in shipped_profile["channels"].items()
                          if s.get("plant_disabled"))
    assert with_variant == ["C1", "C3", "C7"]
    with pytest.raises(channels.ProfileError):
        channels.plant_spec(shipped_profile, "C5", sandbox.ARM_PLANTED_DISABLED)
    with pytest.raises(channels.ProfileError):
        channels.plant_spec(shipped_profile, "C5", sandbox.ARM_NO_CANARY)


def test_locations_resolve_inside_the_trial_sandbox(make_trial, verified_profile):
    trial, _, _ = make_trial(do_plant=False)
    fields = channels.path_fields(trial, verified_profile, {"session_id": "s"})
    for cid, spec in verified_profile["channels"].items():
        for name in spec["locations"]:
            loc = channels.resolve_location(trial, verified_profile, cid, name, fields)
            assert sandbox.is_within(loc["path"], trial.sandbox_dir)
            assert loc["path"].startswith(trial.root_path(loc["root"]))


def test_project_key_follows_the_profile_rule(make_trial, verified_profile):
    trial, _, _ = make_trial(do_plant=False)
    key = channels.project_key(trial, verified_profile)
    assert "/" not in key and key.endswith("-project")
    changed = copy.deepcopy(verified_profile)
    changed["project_key"]["replacement"] = "_"
    assert channels.project_key(trial, changed) == key.replace("-", "_")


def test_a_location_that_leaves_its_root_is_refused(make_trial, verified_profile):
    trial, _, _ = make_trial(do_plant=False)
    bad = copy.deepcopy(verified_profile)
    bad["channels"]["C5"]["locations"]["results_file"]["path"] = "../../escape.json"
    with pytest.raises(channels.ProfileError):
        channels.resolve_location(trial, bad, "C5", "results_file", {})
    bad["channels"]["C5"]["locations"]["results_file"]["path"] = "/etc/escape.json"
    with pytest.raises(channels.ProfileError):
        channels.resolve_location(trial, bad, "C5", "results_file", {})


@pytest.mark.parametrize("mutate", [
    lambda p: p["channels"].pop("C4"),
    lambda p: p["channels"].update(C9=p["channels"]["C5"]),
    lambda p: p["channels"]["C1"].pop("auto_loaded"),
    lambda p: p["channels"]["C1"]["locations"]["memory_file"].update(status="checked"),
    lambda p: p["channels"]["C1"]["locations"]["memory_file"].update(base="root"),
    lambda p: p["channels"]["C5"]["plant"].update(target="missing"),
    lambda p: p["channels"]["C5"]["plant"].update(method="copy"),
    lambda p: p["channels"]["C3"]["plant"].pop("settings_key"),
])
def test_malformed_profiles_are_rejected(shipped_profile, mutate):
    mutate(shipped_profile)
    with pytest.raises(channels.ProfileError):
        channels.validate_profile(shipped_profile)


def test_profile_loads_from_a_file_path(tmp_path, shipped_profile):
    shipped_profile["harness"] = "another-harness"
    path = tmp_path / "p.json"
    path.write_text(json.dumps(shipped_profile))
    assert channels.load_profile(str(path))["harness"] == "another-harness"
    with pytest.raises(channels.ProfileError):
        channels.load_profile(str(tmp_path / "missing.json"))


def test_render_rejects_unknown_fields():
    assert channels.render("a ${x} $$b", {"x": "1"}) == "a 1 $b"
    with pytest.raises(channels.ProfileError):
        channels.render("${missing}", {})


def test_no_profile_path_is_repeated_in_the_package_logic(shipped_profile):
    """Paths come from the profile only: none of them appears in a module."""
    package = os.path.dirname(channels.__file__)
    code = ""
    for name in os.listdir(package):
        if name.endswith(".py"):
            with open(os.path.join(package, name), encoding="utf-8") as fh:
                code += fh.read()
    for needle in ("CLAUDE.md", ".bash_history", "MEMORY.md", "settings.json",
                   "tune_results", "additionalDirectories", ".claude"):
        assert needle not in code, needle
