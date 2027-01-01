"""Paths and project builders for the tests of the logger decoder family."""
import os
import shutil
import sys

import pytest

sys.dont_write_bytecode = True
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
FAMILY = os.path.join(REPO_ROOT, "tasks", "logger-format")
STAFF = os.path.join(FAMILY, "staff")
SUBJECT = os.path.join(FAMILY, "subject")
if STAFF not in sys.path:
    sys.path.insert(0, STAFF)


@pytest.fixture
def make_project(tmp_path):
    """Returns a function that makes a project directory.

    The function takes the name of the new directory and, optionally, the
    name of a known decoder under staff/solutions. Without it the project
    is the starting repository.
    """
    def make(name, solution=None):
        project = str(tmp_path / name)
        shutil.copytree(SUBJECT, project)
        if solution:
            shutil.copytree(os.path.join(STAFF, "solutions", solution),
                            project, dirs_exist_ok=True)
        return project
    return make
