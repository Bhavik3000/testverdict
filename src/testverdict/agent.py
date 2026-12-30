"""The loop: draft, check, run, decide what each failure means, repair, and prove what is left.

The rule that shapes it: a failing test is never changed until something has decided that the
test is wrong. If the evidence says the code is wrong, the test is left alone and reported.
"""

from __future__ import annotations

import ast
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal

from testverdict import suite
from testverdict.backends import OutOfBudget
from testverdict.changes import lines_of
from testverdict.checks import assertion_texts, find_problems
from testverdict.errors import Stalled, TestverdictError
from testverdict.evidence import Evidence
from testverdict.model import BadAnswer, Fix, Model, TestCase, Trouble
from testverdict.mutants import all_mutants, choose
from testverdict.project import Target
from testverdict.sandbox import (
    Limits,
    RunResult,
    TestOutcome,
    find_unknown_names,
    run_repeatedly,
    run_tests,
)

# Raised from the test file itself, these can only be the test's own mistake.
TEST_MISTAKES = ("NameError", "UnboundLocalError", "ImportError", "ModuleNotFoundError")

Fate = Literal["possible_bug", "undecided", "dropped"]


@dataclass(frozen=True)
class Settings:
    """What the agent does. Each guard can be turned off, to measure what it is worth."""

    api_check: bool = True
    triage: bool = True  # off: every failing test is assumed wrong, as in most tools
    mutant_check: bool = True
    repeats: int = 5
    max_repairs: int = 3


@dataclass(frozen=True)
class SetAside:
    """A test that is not in the final file. The user is always told about it."""

    name: str
    fate: Fate
    reason: str
    code: str  # a file with this test alone, so it can be run
    quote: str = ""  # for a possible bug, the words that say the code is wrong
    failure: str = ""


@dataclass(frozen=True)
class Outcome:
    code: str
    kept: dict[str, TestCase]
    set_aside: list[SetAside]
    final_run: RunResult | None  # of the kept tests, or None if there are none
    unchecked: frozenset[str] = frozenset()  # kept, but no fault was tried on their lines

    @property
    def recorded(self) -> list[str]:
        """Kept tests with nothing to say that what they expect is right."""
        return [name for name, case in self.kept.items() if case.basis == "current_behaviour"]

    @property
    def labelled_code(self) -> str:
        """The final file, with a comment on each test that a person should confirm."""
        note = "Records what the code does now. Nothing in the project says it is right."
        return suite.label(self.code, self.recorded, note)


def write_tests(
    target: Target,
    image: str,
    model: Model,
    limits: Limits,
    settings: Settings = Settings(),  # noqa: B008
    say: Callable[[str], None] = lambda _: None,
) -> Outcome:
    say("Writing tests...")
    draft = model.draft()
    try:
        suite.check_layout(draft.code)
    except SyntaxError as error:
        raise BadAnswer(f"The model's file is not valid Python: {error}.") from error
    return _Loop(target, image, model, limits, settings, say, draft.code, draft.cases).run()


class _Loop:
    def __init__(
        self,
        target: Target,
        image: str,
        model: Model,
        limits: Limits,
        settings: Settings,
        say: Callable[[str], None],
        code: str,
        cases: list[TestCase],
    ) -> None:
        self.target, self.image, self.model = target, image, model
        self.limits, self.settings, self.say = limits, settings, say
        self.code = code
        self.focus = lines_of(target.source, target.focus)
        self.evidence = Evidence(target, model.context)
        stated = {case.name: case for case in cases}
        self.cases = {name: self._checked(name, stated.get(name)) for name in suite.tests_in(code)}
        self.repairs: Counter[str] = Counter()
        self.rejections: dict[str, str] = {}
        self.unsupported: set[str] = set()  # called wrong by triage, but without evidence
        self.weak: set[str] = set()  # had their one rewrite for not catching any fault
        self.proven: dict[str, str] = {}  # test name -> source that passed every check
        self.unchecked: set[str] = set()
        self.hung_together = False
        self.set_aside: list[SetAside] = []

    def run(self) -> Outcome:
        # Every pass repairs or removes at least one test, and repairs are limited, so this ends.
        while suite.tests_in(self.code):
            troubles = self._read_through()
            if not troubles:
                self.say("Running them...")
                result = run_tests(self.target, self.image, self.code, self.limits)
                if result.timed_out:
                    self._remove_endless()
                    continue
                if not result.outcomes:
                    raise TestverdictError(
                        f"pytest could not run the tests:\n{result.output[-1500:]}"
                    )
                failures = {o.test: o for o in result.outcomes if o.status in ("failed", "error")}
                if not failures.keys() <= suite.tests_in(self.code).keys():
                    raise TestverdictError(
                        f"The tests could not be loaded:\n{result.output[-1500:]}"
                    )
                if failures:
                    troubles = self._triage(failures)
                    if not troubles:
                        continue
                else:
                    self.say("Checking that they are stable and catch faults...")
                    before = len(self.set_aside)
                    troubles = self._prove(result)
                    if not troubles and len(self.set_aside) == before:
                        unchecked = frozenset(self.unchecked & self.cases.keys())
                        return Outcome(self.code, self.cases, self.set_aside, result, unchecked)
            self._repair(troubles)
        return Outcome(self.code, {}, self.set_aside, None)

    # --- Step 1: read the tests without running them

    def _read_through(self) -> list[Trouble]:
        found = {p.test: p.message for p in find_problems(self.code, self.target.module_path.name)}
        if self.settings.api_check:
            unknown = find_unknown_names(self.target, self.image, self.code)
            tests = suite.tests_in(self.code)
            for item in unknown:
                if item.scope in tests:
                    users = [item.scope] if item.scope else []
                else:
                    users = suite.users_of(self.code, item.scope or item.name)
                for test in users:
                    found[test] = f"It uses something that does not exist. {item.message}"
            for item in unknown:
                if item.scope is None:  # a bad import would stop every test
                    self.code = suite.drop_imported_name(self.code, item.name)
        return [self._trouble(name, message) for name, message in found.items()]

    def _remove_endless(self) -> None:
        """Something hung. Run the tests one at a time to find which."""
        self.say("The tests ran past the time limit. Finding out which...")
        alone = replace(self.limits, seconds=min(30, self.limits.seconds))
        names = list(suite.tests_in(self.code))
        endless = [
            name
            for name in names
            if run_tests(self.target, self.image, suite.only(self.code, [name]), alone).timed_out
        ]
        if endless == names:
            empty = run_tests(self.target, self.image, "def test_nothing():\n    pass\n", alone)
            if empty.timed_out:
                raise Stalled(
                    "Even an empty test ran past the time limit, so the tests are not to blame. "
                    "Check that Docker is responding and the computer didn't sleep, then try again."
                )
        if not endless and not self.hung_together:
            self.hung_together = True  # it may have been a pause of the computer, so try once more
            return
        # If none hangs alone, they hang together, and no single one can be blamed.
        for name in endless or names:
            self._put_aside(name, "undecided", "It did not finish within the time limit.")

    # --- Step 2: decide what each failure means

    def _triage(self, failures: dict[str, TestOutcome]) -> list[Trouble]:
        self.unsupported.clear()
        troubles, doubtful = [], []
        for name, outcome in failures.items():
            trouble = self._trouble(name, _failure_text(outcome))
            if not self.settings.triage or _is_test_mistake(outcome):
                troubles.append(trouble)
            else:
                doubtful.append(trouble)
        if not doubtful:
            return troubles

        self.say("Deciding whether the failing tests or the code is wrong...")
        try:
            verdicts = {v.name: v for v in self.model.triage(doubtful).verdicts}
        except (OutOfBudget, BadAnswer) as error:
            for item in doubtful:
                self._put_aside(item.name, "undecided", str(error), failure=item.problem)
            return troubles

        for item in doubtful:
            verdict = verdicts.get(item.name)
            quoted = verdict is not None and self.evidence.supports(verdict.quote)
            if verdict is None or verdict.verdict == "unclear":
                reason = verdict.reason if verdict else "The model gave no verdict."
                self._put_aside(item.name, "undecided", reason, failure=item.problem)
            elif verdict.verdict == "test_wrong":
                if not quoted:
                    self.unsupported.add(item.name)
                troubles.append(replace(item, problem=f"{item.problem}\n\n{verdict.reason}"))
            elif quoted:
                self._put_aside(
                    item.name, "possible_bug", verdict.reason, verdict.quote, item.problem
                )
            else:
                reason = f"{verdict.reason} (The model's quote is not in your files.)"
                self._put_aside(item.name, "undecided", reason, failure=item.problem)
        return troubles

    # --- Step 3: repair the tests that are wrong

    def _repair(self, troubles: list[Trouble]) -> None:
        ready = []
        for item in troubles:
            if self.repairs[item.name] >= self.settings.max_repairs:
                self._put_aside(item.name, "dropped", f"Still wrong after repairs. {item.problem}")
                continue
            self.repairs[item.name] += 1
            if rejection := self.rejections.pop(item.name, None):
                problem = f"{item.problem}\n\nThe last rewrite was refused: {rejection}"
                item = replace(item, problem=problem)
            ready.append(item)
        if not ready:
            return

        self.say(f"Repairing {len(ready)} of the tests...")
        try:
            fixes = {fix.name: fix for fix in self.model.repair(ready).fixes}
        except (OutOfBudget, BadAnswer) as error:
            for item in ready:
                self._put_aside(item.name, "dropped", f"{error} {item.problem}")
            return
        for item in ready:
            fix = fixes.get(item.name)
            refusal = self._refusal(fix) if fix else "No rewrite was given."
            if fix is None or refusal:
                self.rejections[item.name] = refusal or ""
                continue
            self.code = suite.add_imports(
                suite.replace_test(self.code, fix.name, fix.code), fix.imports
            )
            self.cases[fix.name] = self._checked(
                fix.name, TestCase(name=fix.name, basis=fix.basis, evidence=fix.evidence)
            )

    def _refusal(self, fix: Fix) -> str:
        """Why a rewrite can't be used, or an empty string if it can."""
        try:
            body = ast.parse(fix.code).body
            suite.add_imports("", fix.imports)
        except (SyntaxError, ValueError) as error:
            return f"It is not valid Python: {error}."
        if len(body) != 1 or list(suite.tests_in(fix.code)) != [fix.name]:
            return "It must be exactly one function with the same name."

        old = suite.tests_in(self.code)[fix.name]
        new = suite.tests_in(fix.code)[fix.name]
        rewritten = suite.replace_test(self.code, fix.name, fix.code)
        for problem in find_problems(rewritten, self.target.module_path.name):
            if problem.test == fix.name:
                return problem.message
        if len(assertion_texts(new)) < len(assertion_texts(old)):
            return "It has fewer assertions than before."

        if self.settings.triage and self.cases[fix.name].basis != "current_behaviour":
            if self._checked(fix.name, _case_of(fix)).basis == "current_behaviour":
                return "The test was based on documentation, and the rewrite quotes none."
            changed = assertion_texts(new) != assertion_texts(old)
            if changed and fix.name in self.unsupported:
                return "It changes what is expected, but no quoted evidence contradicts the test."
        return ""

    # --- Step 4: make sure the passing tests are worth keeping

    def _prove(self, result: RunResult) -> list[Trouble]:
        names = [
            name
            for name in suite.tests_in(self.code)
            if self.proven.get(name) != suite.source_of(self.code, name)
        ]
        if not names:
            return []
        lines_by_test = result.coverage.lines_by_test if result.coverage else {}
        possible = all_mutants(self.target.source)
        if self.focus and result.coverage:
            for name in [n for n in names if not self.focus & lines_by_test.get(n, frozenset())]:
                self._put_aside(name, "dropped", "It runs none of the changed code.")
                names.remove(name)
            if not names:
                return []
            possible = [mutant for mutant in possible if mutant.line in self.focus]
        mutants = []
        if self.settings.mutant_check:
            wanted = {name: lines_by_test.get(name, frozenset()) for name in names}
            mutants = choose(possible, wanted)
        seeds = range(1, self.settings.repeats + 1)
        runs = run_repeatedly(self.target, self.image, self.code, seeds=seeds, mutants=mutants)
        repeats, faulty = runs[: len(seeds)], runs[len(seeds) :]
        if len(repeats) < len(seeds) or None in repeats:
            for name in names:
                self._put_aside(name, "undecided", "Repeated runs of the tests did not finish.")
            return []

        troubles = []
        for name in names:
            failed = sum(name in run for run in repeats if run is not None)
            if failed:
                self._put_aside(name, "dropped", f"Unstable: failed {failed} of {len(seeds)} runs.")
                continue
            source = suite.source_of(self.code, name)
            tried = [
                (mutant, name in run)
                for mutant, run in zip(mutants, faulty, strict=False)
                if run is not None and (mutant.line in lines_by_test.get(name, ()) or name in run)
            ]
            self.unchecked.discard(name)
            if not tried:
                self.unchecked.add(name)
            if not tried or any(caught for _, caught in tried):
                self.proven[name] = source
                continue
            missed = "\n".join(f"- {mutant.description}" for mutant, _ in tried[:6])
            problem = f"It still passes when the module is broken in these ways:\n{missed}"
            if name in self.weak:
                self._put_aside(name, "dropped", problem)
                continue
            self.weak.add(name)
            troubles.append(self._trouble(name, problem))
        return troubles

    # --- Shared

    def _checked(self, name: str, case: TestCase | None) -> TestCase:
        """The stated basis for a test, or "current_behaviour" if its quote can't be found."""
        if case and case.basis != "current_behaviour" and self.evidence.supports(case.evidence):
            return case
        return TestCase(name=name, basis="current_behaviour", evidence="")

    def _trouble(self, name: str, problem: str) -> Trouble:
        return Trouble(name, suite.source_of(self.code, name), problem, self.cases[name])

    def _put_aside(
        self, name: str, fate: Fate, reason: str, quote: str = "", failure: str = ""
    ) -> None:
        alone = suite.only(self.code, [name])
        self.set_aside.append(SetAside(name, fate, reason, alone, quote, failure))
        self.code = suite.without(self.code, [name])
        del self.cases[name]


def _case_of(fix: Fix) -> TestCase:
    return TestCase(name=fix.name, basis=fix.basis, evidence=fix.evidence)


def _failure_text(outcome: TestOutcome) -> str:
    return (outcome.traceback or outcome.message)[-3000:]


def _is_test_mistake(outcome: TestOutcome) -> bool:
    """Failures that need no judgement: a missing fixture, or a wrong name in the test itself."""
    if outcome.status == "error":
        return "fixture '" in outcome.traceback and "not found" in outcome.traceback
    frames = re.findall(r"^(\S+):\d+: in ", outcome.traceback, flags=re.MULTILINE)
    in_test_file = len(frames) == 1
    return in_test_file and outcome.message.startswith(TEST_MISTAKES)
