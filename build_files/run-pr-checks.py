#!/usr/bin/python3
"""Runs the pull request checks on a branch and puts each result on its commit, where the merge lock counts it."""
# GitHub doesn't count checks a workflow starts for a pull request; a commit status with the check's name counts.
import datetime
import json
import os
import subprocess
import sys
import time

CHECKS = (
    ("rules.yml", "Code checks"),
    ("docs.yml", "Check the README and the guides"),
    ("translations.yml", "Check the translatable text"),
    ("build.yml", "Image build"),
)
TRIES = 60
PAUSE = 10
REPO = os.environ.get("GITHUB_REPOSITORY", "")
SITE = f"{os.environ.get('GITHUB_SERVER_URL', '')}/{REPO}"


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def set_status(sha, state, name, text, link):
    gh("api", "-X", "POST", f"repos/{REPO}/statuses/{sha}", "-f", f"state={state}", "-f", f"context={name}",
       "-f", f"description={text}", "-f", f"target_url={link}")


def passed_already(sha):
    """Whether every check already passed on this commit, so a daily run with nothing new builds nothing."""
    found = json.loads(gh("api", f"repos/{REPO}/commits/{sha}/status"))
    states = {status["context"]: status["state"] for status in found["statuses"]}
    return all(states.get(name) == "success" for _flow, name in CHECKS)


def time_now():
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def find_run(flow, branch, sha, since):
    """The id of this workflow's run started on this commit since then, or None when none shows up in time."""
    for _try in range(TRIES):
        listed = json.loads(gh("run", "list", "--workflow", flow, "--branch", branch, "--event", "workflow_dispatch",
                               "--commit", sha, "--json", "databaseId,createdAt"))
        started = [found["databaseId"] for found in listed if found["createdAt"] >= since]
        if started:
            return started[0]
        time.sleep(PAUSE)
    return None


def wait_for(flow, name, branch, sha, since):
    """Waits for one check and puts its result on the commit; whether it passed."""
    run_id = find_run(flow, branch, sha, since)
    if run_id is None:
        set_status(sha, "error", name, "The check did not start", f"{SITE}/actions/workflows/{flow}")
        return False
    watched = subprocess.run(["gh", "run", "watch", str(run_id), "--exit-status", "--interval", "60"],
                             stdout=subprocess.DEVNULL, check=False)
    passed = watched.returncode == 0
    set_status(sha, "success" if passed else "failure", name, "Passed" if passed else "Failed: see the run",
               f"{SITE}/actions/runs/{run_id}")
    return passed


def main(argv):
    branch, sha = argv[1:3]
    if passed_already(sha):
        print("Every check already passed on this commit.")
        return 0
    since = time_now()
    for flow, name in CHECKS:
        set_status(sha, "pending", name, "Running", f"{SITE}/actions/workflows/{flow}")
        gh("workflow", "run", flow, "--ref", branch)
    results = [wait_for(flow, name, branch, sha, since) for flow, name in CHECKS]
    for (_flow, name), passed in zip(CHECKS, results, strict=True):
        print(f"{name}: {'passed' if passed else 'did not pass'}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
