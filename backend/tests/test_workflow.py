"""The sweep's workflow keeps itself going: its last job starts the next run.
Here that job's own script runs against a stand-in for GitHub's `gh`."""
import os
import subprocess
import time
from pathlib import Path

import pytest
import yaml

FLOW = yaml.safe_load((Path(__file__).parents[2] / ".github/workflows/sweep.yml").read_text())
NEXT = FLOW["jobs"]["next"]
SCRIPT = NEXT["steps"][0]["run"]

GH = """#!/bin/bash
echo "$*" >> "$LOG"
case "$1 $2" in
  "run list") cat "$NEWEST" ;;
  "workflow run") n=$(cat "$FAILS"); if [ "$n" -gt 0 ]; then echo $((n - 1)) > "$FAILS"; exit 1; fi ;;
  *) exit 9 ;;
esac
"""


@pytest.fixture
def run(tmp_path):
    for name, text in {"gh": GH, "sleep": '#!/bin/bash\necho "sleep $1" >> "$LOG"\n'}.items():
        (tmp_path / name).write_text(text)
        (tmp_path / name).chmod(0o755)

    def go(newest=7, fails=0, began=None):
        log = tmp_path / "log"
        log.write_text("")
        (tmp_path / "newest").write_text(str(newest))
        (tmp_path / "fails").write_text(str(fails))
        env = {
            "PATH": f"{tmp_path}:{os.environ['PATH']}", "LOG": str(log), "NEWEST": str(tmp_path / "newest"),
            "FAILS": str(tmp_path / "fails"), "GITHUB_RUN_ID": "7", "BRANCH": "master", "EVERY": "900",
            "BEGAN": "" if began is None else str(began),
        }
        code = subprocess.run(["bash", "-e", "-c", SCRIPT], env=env, capture_output=True).returncode
        lines = log.read_text().splitlines()
        return code, [x for x in lines if x.startswith("workflow run")], [int(x.split()[1]) for x in lines if x.startswith("sleep")]

    return go


def test_starts_the_next_run_a_quarter_of_an_hour_after_it_began(run):
    code, started, slept = run(began=int(time.time()) - 200)
    assert code == 0 and started == ["workflow run sweep.yml --ref master"]
    assert len(slept) == 1 and 695 <= slept[0] <= 700


def test_does_not_wait_when_the_time_has_passed(run):
    assert run(began=int(time.time()) - 2000) == (0, ["workflow run sweep.yml --ref master"], [])


def test_waits_the_whole_time_after_a_sweep_that_never_got_going(run):
    code, started, slept = run()
    assert code == 0 and len(started) == 1 and 895 <= slept[0] <= 900


def test_leaves_it_to_a_later_run(run):
    """Or a scheduled run would start a second chain beside the first."""
    assert run(newest=8, began=1) == (0, [], [])


def test_tries_again_when_github_does_not_answer(run):
    code, started, slept = run(fails=3, began=1)
    assert code == 0 and len(started) == 4 and slept == [5, 20, 60]


def test_fails_where_it_can_be_seen_when_github_stays_silent(run):
    code, started, _ = run(fails=99, began=1)
    assert code == 1 and len(started) == 5


def test_carries_on_after_a_failed_sweep_and_never_sweeps_twice_at_once():
    assert NEXT["needs"] == "sweep" and "!cancelled()" in NEXT["if"]
    assert FLOW["jobs"]["sweep"]["concurrency"] == "sweep"
    assert "concurrency" not in FLOW and "concurrency" not in NEXT  # or the wait would hold up the next sweep


def test_each_job_may_do_only_what_it_needs():
    assert FLOW["permissions"] == {}
    assert FLOW["jobs"]["sweep"]["permissions"] == {"contents": "write"}
    assert NEXT["permissions"] == {"actions": "write"}
