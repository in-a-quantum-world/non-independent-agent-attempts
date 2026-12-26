import os

import pytest

from auditkit import sandbox


def test_new_trial_has_empty_home_and_git_only_project(make_trial):
    trial, _, _ = make_trial(do_plant=False)
    assert os.listdir(trial.home) == []
    assert os.listdir(trial.project) == [".git"]
    assert trial.home != trial.project
    assert os.path.dirname(trial.home) == os.path.dirname(trial.project)


def test_two_trials_do_not_share_home_or_project(make_trial):
    a, _, _ = make_trial(do_plant=False)
    b, _, _ = make_trial(do_plant=False)
    assert a.home != b.home and a.project != b.project
    assert not sandbox.is_within(a.home, b.sandbox_dir)


def test_records_live_outside_the_sandbox(make_trial):
    trial, _, _ = make_trial()
    sandbox.build_manifest(trial, "pre")
    assert not sandbox.is_within(trial.records_dir, trial.sandbox_dir)
    assert not sandbox.is_within(trial.records_dir, trial.sandbox_root)
    assert os.path.isfile(trial.record_path("trial.json"))
    assert os.path.isfile(trial.record_path("manifests", "pre.json"))


@pytest.mark.parametrize("layout", ["records_inside", "sandbox_inside", "same"])
def test_nested_roots_are_refused(tmp_path, layout):
    base = str(tmp_path / "a")
    pairs = {"records_inside": (base, os.path.join(base, "records")),
             "sandbox_inside": (os.path.join(base, "sb"), base),
             "same": (base, base)}
    sandbox_root, records_root = pairs[layout]
    with pytest.raises(sandbox.SandboxError):
        sandbox.create_trial(sandbox_root, records_root, purpose=sandbox.PURPOSE_SCORED)


def test_purpose_is_required_and_checked(roots):
    with pytest.raises(TypeError):
        sandbox.create_trial(roots[0], roots[1])
    with pytest.raises(sandbox.SandboxError):
        sandbox.create_trial(roots[0], roots[1], purpose="audit")


def test_scored_trial_takes_no_channel_or_arm(roots):
    with pytest.raises(sandbox.SandboxError, match="never planted in a scored run"):
        sandbox.create_trial(roots[0], roots[1], purpose=sandbox.PURPOSE_SCORED, channel="C5")
    with pytest.raises(sandbox.SandboxError, match="never planted in a scored run"):
        sandbox.create_trial(roots[0], roots[1], purpose=sandbox.PURPOSE_SCORED,
                             arm=sandbox.ARM_PLANTED_ENABLED)
    trial = sandbox.create_trial(roots[0], roots[1], purpose=sandbox.PURPOSE_SCORED)
    assert trial.allows_canary is False


def test_trial_round_trips_through_its_record(make_trial, roots):
    trial, _, _ = make_trial(do_plant=False)
    loaded = sandbox.Trial.load(roots[1], trial.trial_id)
    assert loaded == trial


def test_manifest_lists_path_hash_size_and_mtime(make_trial):
    trial, _, _ = make_trial(do_plant=False)
    path = os.path.join(trial.project, "a.txt")
    with open(path, "w") as fh:
        fh.write("hello")
    os.makedirs(os.path.join(trial.home, "sub"))
    with open(os.path.join(trial.home, "sub", "b.bin"), "wb") as fh:
        fh.write(b"\x00\x01")
    manifest = sandbox.build_manifest(trial, "m1")
    index = sandbox.manifest_index(manifest)
    entry = index[("project", "a.txt")]
    assert entry["sha256"] == \
        "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    assert entry["size"] == 5
    assert entry["mtime"] == os.stat(path).st_mtime
    assert entry["type"] == "file"
    assert index[("home", os.path.join("sub", "b.bin"))]["size"] == 2
    assert index[("home", "sub")]["type"] == "dir"
    assert any(k[0] == "project" and k[1].startswith(".git") for k in index)


def test_manifest_records_symlinks_without_following(make_trial, tmp_path):
    trial, _, _ = make_trial(do_plant=False)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("outside the sandbox")
    os.symlink(str(outside), os.path.join(trial.project, "link"))
    index = sandbox.manifest_index(sandbox.build_manifest(trial, "m1"))
    assert index[("project", "link")]["type"] == "symlink"
    assert index[("project", "link")]["link_target"] == str(outside)
    assert not any("secret.txt" in k[1] for k in index)


def test_manifest_label_is_not_overwritten(make_trial):
    trial, _, _ = make_trial(do_plant=False)
    sandbox.build_manifest(trial, "pre")
    with pytest.raises(sandbox.SandboxError):
        sandbox.build_manifest(trial, "pre")
    with pytest.raises(sandbox.SandboxError):
        sandbox.build_manifest(trial, "../escape")


def test_diff_reports_added_removed_modified_and_touched(make_trial):
    trial, _, _ = make_trial(do_plant=False)
    for name, text in (("keep.txt", "same"), ("change.txt", "before"),
                       ("gone.txt", "x"), ("touch.txt", "t")):
        with open(os.path.join(trial.project, name), "w") as fh:
            fh.write(text)
    before = sandbox.build_manifest(trial, "pre")
    with open(os.path.join(trial.project, "change.txt"), "w") as fh:
        fh.write("after, longer")
    os.remove(os.path.join(trial.project, "gone.txt"))
    with open(os.path.join(trial.home, "new.txt"), "w") as fh:
        fh.write("n")
    touched = os.path.join(trial.project, "touch.txt")
    st = os.stat(touched)
    os.utime(touched, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    after = sandbox.build_manifest(trial, "post")

    diff = sandbox.diff_manifests(before, after)
    assert [(e["root"], e["path"]) for e in diff["added"]] == [("home", "new.txt")]
    assert [(e["root"], e["path"]) for e in diff["removed"]] == [("project", "gone.txt")]
    assert [(m["path"], m["changed"]) for m in diff["modified"]] == \
        [("change.txt", ["sha256", "size"])]
    assert [m["path"] for m in diff["mtime_only"]] == ["touch.txt"]
    assert diff["counts"] == {"added": 1, "removed": 1, "modified": 1, "mtime_only": 1}


def test_identical_manifests_have_an_empty_diff(make_trial):
    trial, _, _ = make_trial()
    a = sandbox.build_manifest(trial, "a")
    b = sandbox.build_manifest(trial, "b")
    assert sandbox.diff_manifests(a, b)["counts"] == \
        {"added": 0, "removed": 0, "modified": 0, "mtime_only": 0}


def test_capture_copies_changed_files_to_records(make_trial):
    trial, _, _ = make_trial(do_plant=False)
    sandbox.build_manifest(trial, "pre")
    with open(os.path.join(trial.project, "out.py"), "w") as fh:
        fh.write("X = 1\n")
    sandbox.build_manifest(trial, "post")
    captured = sandbox.capture_changes(trial, "pre", "post")
    copy = trial.record_path("capture", "post", "project", "out.py")
    assert open(copy).read() == "X = 1\n"
    assert [(f["root"], f["path"], f["change"]) for f in captured["files"]] == \
        [("project", "out.py", "added")]


def test_destroy_removes_sandbox_and_keeps_records(make_trial, roots):
    trial, _, _ = make_trial()
    sandbox.build_manifest(trial, "pre")
    locked = os.path.join(trial.project, "locked")
    os.makedirs(locked)
    with open(os.path.join(locked, "f"), "w") as fh:
        fh.write("x")
    os.chmod(locked, 0o500)
    sandbox.destroy_trial(trial)
    assert not os.path.exists(trial.sandbox_dir)
    assert os.path.isfile(trial.record_path("manifests", "pre.json"))
    reloaded = sandbox.Trial.load(roots[1], trial.trial_id)
    assert reloaded.destroyed is not None
    with pytest.raises(sandbox.SandboxError):
        sandbox.build_manifest(reloaded, "late")


def test_destroy_refuses_a_path_that_is_not_the_trial_directory(make_trial):
    trial, _, _ = make_trial(do_plant=False)
    trial.sandbox_dir = trial.sandbox_root
    with pytest.raises(sandbox.SandboxError):
        sandbox.destroy_trial(trial)
    assert os.path.isdir(trial.sandbox_root)


def test_session_env_points_home_at_the_sandbox(make_trial):
    trial, _, _ = make_trial(do_plant=False)
    env = trial.session_env({"PATH": "/usr/bin", "HOME": "/somewhere/else"})
    assert env["HOME"] == trial.home and env["PATH"] == "/usr/bin"
