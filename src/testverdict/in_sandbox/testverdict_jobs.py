"""Run the same test file many times with different settings, and record which tests failed.

Usage: testverdict_jobs.py JOBS TEST_FILE RESULTS SECONDS
JOBS is a JSON list of environments. RESULTS gets one entry per job that ran: the failed tests,
or null if the job ran out of time or crashed.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ElementTree

REPORT = "/tmp/testverdict-junit.xml"


def run(test_file: str, environment: dict[str, str], seconds: float) -> list[str] | None:
    if os.path.exists(REPORT):
        os.remove(REPORT)
    command = [sys.executable, "-m", "pytest", test_file, "-o", "addopts=", "-q", "--tb=no"]
    command += ["-p", "no:cacheprovider", "-p", "testverdict_plugin", "--junitxml=" + REPORT]
    try:
        subprocess.run(
            command,
            env={**os.environ, **environment},
            timeout=seconds,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        cases = list(ElementTree.parse(REPORT).iter("testcase"))
    except (subprocess.TimeoutExpired, OSError, ElementTree.ParseError):
        return None
    return sorted(
        {
            case.get("name", "").split("[")[0]
            for case in cases
            if case.find("failure") is not None or case.find("error") is not None
        }
    )


def main() -> None:
    jobs_file, test_file, results_file, seconds = sys.argv[1:]
    deadline = time.monotonic() + float(seconds)
    with open(jobs_file) as file:
        jobs = json.load(file)
    results: list[list[str] | None] = []
    slowest = 0.0
    for job in jobs:
        started = time.monotonic()
        if deadline - started < slowest:
            break
        # A fault can cause an endless loop, so later jobs get a multiple of the usual time.
        allowed = min(deadline - started, max(10.0, slowest * 5) if results else 1e9)
        failed = run(test_file, job, allowed)
        results.append(failed)
        if failed is not None:
            slowest = max(slowest, time.monotonic() - started)
    with open(results_file, "w") as file:
        json.dump(results, file)


if __name__ == "__main__":
    main()
