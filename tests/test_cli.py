"""The command line's contract: results on stdout, everything else on stderr."""

import json
import os
import signal
import subprocess
import sys
import time

import pytest

from ordrett import jobs


def run(tmp_path, *args):
    env = {
        **os.environ,
        "LC_ALL": "en_US.US-ASCII",
        "ORDRETT_LIBRARY": str(tmp_path / "l"),
        "ORDRETT_MODELS": str(tmp_path / "m"),
    }
    return subprocess.run(
        [sys.executable, "-m", "ordrett.cli", *args], env=env, capture_output=True, encoding="utf-8"
    )


def test_results_are_on_stdout(tmp_path):
    for args in (["models", "--json"], ["models", "list", "--json"]):
        r = run(tmp_path, *args)
        assert [m["installed"] for m in json.loads(r.stdout)] == [False, False] and not r.stderr
    assert json.loads(run(tmp_path, "list", "--json").stdout) == []
    assert run(tmp_path, "--help").returncode == 0


@pytest.mark.parametrize(
    "args",
    [
        ["subtitles", "/nowhere"],
        ["subtitles", "/nowhere", "--words", "99"],
        ["models", "download", "nope"],
        ["models", "add", "not a repo"],
        ["transcribe"],
    ],
)  # transcribe stops at the missing model, before Resolve
def test_errors(tmp_path, args):
    r = run(tmp_path, *args)
    assert r.returncode == 1 and r.stdout == "" and "Traceback" not in r.stderr and r.stderr.strip()
    event = json.loads(run(tmp_path, *args, "--events").stdout.splitlines()[-1])
    assert event["stage"] == "error" and event["message"]


@pytest.mark.parametrize("sent", [signal.SIGTERM, signal.SIGHUP])
def test_cancelling_runs_cleanup(tmp_path, sent):
    code = (
        "import sys, time\nfrom ordrett import cli, models\n"
        'def slow(*_):\n    print(\'{"stage": "download", "progress": 0}\', flush=True)\n'
        "    try:\n        time.sleep(20)\n    finally:\n        print('cleaned', file=sys.stderr)\n"
        "models.download = slow\nsys.argv = ['ordrett', 'models', 'download', '--events']\ncli.main()"
    )
    p = subprocess.Popen(
        [sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8"
    )
    assert p.stdout
    p.stdout.readline()
    p.send_signal(sent)
    out, err = p.communicate(timeout=10)
    assert p.returncode == 130 and json.loads(out)["stage"] == "cancelled" and "cleaned" in err


def test_jobs_report_the_end_when_the_process_is_gone(tmp_path):
    j = jobs.Jobs(log=tmp_path / "log" / "tui.log")
    for _ in range(2):  # the second starts at once after the first
        j.start("download", ["models", "download", "nope"])
        for _ in range(200):
            if j.state["stage"] in jobs.FINAL:
                break
            time.sleep(0.05)
        assert j.state["stage"] == "error" and "Unknown model" in j.state["message"] and not j.running()
