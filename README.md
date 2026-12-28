# testwarden

Writes pytest tests for your untested Python code, and flags likely bugs instead of hiding them.

> **Status: early.** It drafts tests, runs them in a sandbox and reports the result. It does not yet
> repair failing tests or decide whether the test or your code is wrong. No benchmark has been run.

## Why

Tools that generate tests often edit or throw away a test that fails. Sometimes that test was right
and the code was wrong, so the tool hides the bug. In
[one study](https://arxiv.org/html/2412.14137v1), 68% of the tests one popular tool kept passed on
buggy code and failed on the correct version.

testwarden asks for the evidence behind each expected value, and never discards a failing test
without showing it to you.

## Use it

You need Python 3.12 or later, Docker, and an Anthropic API key.

```sh
uv tool install git+https://github.com/Bhavik3000/testwarden
export ANTHROPIC_API_KEY=...   # or sign in with `ant auth login`
testwarden write src/yourpackage/billing.py
```

It tells you which files it will send and the most it can cost, and asks before doing either. The
default limit is $1.00 per run; change it with `--max-cost`. It never edits your source code and
never overwrites a file.

To run a test file you already have in the same sandbox, without an API key:

```sh
testwarden check src/yourpackage/billing.py tests/test_billing.py
```

## What leaves your machine

`write` sends the module, your `conftest.py` files and one existing test file to the Anthropic API.
Nothing else is sent.

## The sandbox

Generated code is untrusted, so tests run in a Docker container with no network, no root user, a
read-only filesystem, and limits on time, memory, processes and file size. Your project is copied in,
so tests can't change the original. Files ignored by git, `.env*` files and private keys are not
copied. Your API key never enters the container.

Installing your project's dependencies does need the network, so that step runs without these limits.
Behind a proxy, pass extra `docker build` arguments in `TESTWARDEN_DOCKER_BUILD_ARGS`.

## Develop

```sh
uv sync
uv run pytest                  # add -m "not docker" to skip the sandbox tests
uv run ruff check && uv run mypy
```
