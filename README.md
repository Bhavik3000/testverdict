# testverdict

[![CI](https://github.com/Bhavik3000/testverdict/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Bhavik3000/testverdict/actions/workflows/ci.yml)

Writes pytest tests for your untested Python code, and flags likely bugs instead of hiding them.

> **Status: early, but measured.** On 12 modules from well-known libraries, its tests caught 84% of
> planted faults, and the projects' own tests for the same files caught 71%. On 10 real past bugs,
> with no hint, it reported 4 at least once in two tries. With the triage step switched off, it
> reported none. See the [benchmark](bench/README.md) for the method and its limits.

Here `discounted` should take a percentage off, but subtracts the percentage as a plain number. This
is from a real run on the [example](examples/shop/cart.py), shortened:

```text
$ testverdict write examples/shop/cart.py --diff main
Changed in cart.py: discounted
...
POSSIBLE BUGS IN YOUR CODE
  test_discounted_edges
    Your files say: Take a percentage off an amount.
    Taking 100% off any amount leaves 0, and any percentage off 0 is still 0. The module subtracts
    the percent itself, so it can return negative values such as -30. The inputs are within the
    documented range of 0 to 100.
    Failure: assert -30 == 0 ± 1.0e-12
...
Kept:      2 tests
Coverage:  100.0% of the lines in the changed functions
```

## Why


Tools that generate tests often edit or throw away a test that fails. Sometimes that test was right
and the code was wrong, so the tool hides the bug. In
[one study](https://arxiv.org/html/2412.14137v1), 68% of the tests one popular tool kept passed on
buggy code and failed on the correct version.

testverdict decides whether the test or the code is wrong before it repairs anything.

## How it works

1. **Draft.** The model writes tests and quotes the evidence for each expected value: a docstring,
   comment, signature or document. The quote must really be in your files. What the code does now
   doesn't count, since that can't show that the code is right.
2. **Read.** Every imported name, attribute and call is checked against the installed packages.
   Tests that assert nothing, are always true, or only check a mock are sent back.
3. **Run.** The tests run in a locked-down container.
4. **Triage.** If a test fails and the evidence supports the test, it is reported as a possible bug
   and left alone. If nothing says who is right, you are told that too.
5. **Repair.** Only tests judged wrong are rewritten, at most 3 times. A rewrite can't remove
   assertions, skip the test, or change what is expected without evidence.
6. **Prove.** Tests must pass 5 more times in different orders, and fail when a small fault is
   planted in the code they cover.

Tests that don't make it are never dropped silently. The report lists each one with the reason.

## Use it

You need Python 3.12 or later, Docker, and an Anthropic API key (or [a subscription](#use-a-subscription-instead-of-a-key)).

```sh
uv tool install git+https://github.com/Bhavik3000/testverdict
export ANTHROPIC_API_KEY=...   # or sign in with `ant auth login`
cd path/to/your/project        # a folder you can write to
testverdict write src/yourpackage/billing.py
```

It tells you which files it will send and the most it can spend, and asks before doing either. The
default limit is $1.00 per run; change it with `--max-cost`. It never edits your source code and
never overwrites a file. The exit code is 1 if it finds a possible bug or keeps no tests.

### Test only what your branch changed

```sh
testverdict write --diff main
```

This finds the functions you added or changed since your branch left `main`, including uncommitted
work, and writes tests for those alone. Changes to comments and formatting don't count. A test that
doesn't run any changed code is dropped, and so is one that can't catch a fault planted in it. Name
a module as well to limit it to that file. `--max-cost` covers the whole run, however many files.

Changes outside functions, such as constants and class attributes, are not tested. If those are a
file's only changes, you are told that it was skipped.

### Check pull requests

The GitHub Action does the same for each pull request. Possible bugs are marked on the changed
functions, and the run's page shows the full report with tests you can copy. It doesn't comment,
push or change your code.

```yaml
name: testverdict
on: pull_request
permissions:
  contents: read
concurrency:  # a new push replaces the run before it
  group: testverdict-${{ github.ref }}
  cancel-in-progress: true
jobs:
  test:
    # Pull requests from forks can't read your secrets.
    if: github.event.pull_request.head.repo.full_name == github.repository
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0  # to find where the branch started
          persist-credentials: false
      - uses: Bhavik3000/testverdict@main
        with:
          anthropic-api-key: ${{ secrets.ANTHROPIC_API_KEY }}
          arguments: --model claude-sonnet-5-6
```

Each push is a new run, billed to your key. `max-cost` limits one run, and is $0.50 unless you change
it. The check passes even if there is a possible bug; set `fail-on-bug: "true"` to change that. The
other settings are in [`action.yml`](action.yml).

### Try it on the example

`examples/shop/cart.py` is a small module with one bug in it. See whether the report finds it:

```sh
testverdict write examples/shop/cart.py
```

### Use a subscription instead of a key

If you have a paid Claude plan and are signed in to the `claude` command line tool, you can use that
for your own runs:

```sh
testverdict write src/yourpackage/billing.py --use-plan
```

testverdict runs the `claude` program you installed, with no tools and in an empty folder. It never
sees your sign-in, and it refuses to run if the program is signed in with a paid key. Nothing is
billed as API use, but the run counts toward your plan's limits. The report shows what the same use
would cost at API list prices, and `--max-cost` limits that figure approximately.

This is only for running testverdict yourself. Don't put it in a service or run it for other people;
[use an API key](https://code.claude.com/docs/en/legal-and-compliance) for that.

### Run tests you already have

To run a test file you already have in the same sandbox, without an API key:

```sh
testverdict check src/yourpackage/billing.py tests/test_billing.py
```

## What leaves your machine

`write` sends the module, your `conftest.py` files and one existing test file to Anthropic.
Nothing else is sent.

## The sandbox

Generated code is untrusted, so tests run in a Docker container with no network, no root user, a
read-only filesystem, and limits on time, memory, processes and file size. Your project is copied in,
so tests can't change the original. Files ignored by git, `.env*` files and private keys are not
copied. Your API key never enters the container.

Installing your project's dependencies does need the network, so that step runs without these limits.
Behind a proxy, pass extra `docker build` arguments in `TESTVERDICT_DOCKER_BUILD_ARGS`.

## Develop

```sh
uv sync
uv run pytest -n 4             # add -m "not docker" to skip the sandbox tests
uv run ruff check && uv run mypy
```
