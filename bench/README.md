# Benchmark

It asks two things: are the tests good, and do they expose bugs or hide them?

**Not finished.** Only the practice runs below are done.

## Practice runs

These four modules are for tuning the tool, so they are not the final result. Sonnet 5.6, one run
each, 28 December 2026:

| Module | Kept | Possible bugs | Coverage | Faults caught | Own tests catch | Cost* |
|---|---|---|---|---|---|---|
| requests-structures | 17 | 0 | 96.4% | 15 of 15 | 15 of 15 | $0.08 |
| dotenv-parser | 12 | 0 | 96.7% | 75 of 100 | 70 of 100 | $0.05 |
| humanize-filesize | 9 | 1 | 100.0% | 98 of 100 | 96 of 100 | $0.06 |
| packaging-utils | 14 | 0 | 99.1% | 93 of 100 | 86 of 100 | $0.07 |

\* What the tokens would cost at API list prices. They ran on a subscription, so nothing was billed.

The possible bug in humanize is real: `naturalsize(3000, format="[%.1f]")` worked up to version 4.15
and raises `ValueError` since 4.16. Someone had
[already reported it](https://github.com/python-humanize/humanize/issues/366).

"Own tests" are the ones in the project's test file for that module. Its other test files may catch
more.

## How it works

`modules.toml` lists the modules, at pinned commits, and the rules for choosing them. Before each run
the project's own `test_*.py` and `*_test.py` files are removed, so the model can't see them.
Everything the agent did is saved in `results/`, failures included.

**Are the tests good?** On 12 modules, `score` plants up to 100 small faults and counts how many the
tests catch. The faults come from [Cosmic Ray](https://github.com/sixty-north/cosmic-ray), not from
the simpler set the agent uses to choose tests. The project's own tests are scored on the same ones.

**Do they expose bugs?** For 10 real bugs that were later fixed, the agent gets the version before the
fix and no hint. Its tests then run on the fixed version. A kept test that fails there expects the
bug, so it hides it. A reported test that passes there found it. Each bug is run with triage, and
again from the same draft without it, so that any difference comes from triage. All of that is done
twice.

Some faults change nothing that a test could notice, so no suite is expected to catch them all. The
libraries are well known, so the model has probably seen them and their tests in training. That
includes some of the bugs, although most were fixed in the second half of 2026. Ten bugs are too few
to measure small differences.

## Run it

```sh
uv run python -m bench all --use-plan   # or leave out --use-plan to use an API key
uv run --group bench python -m bench score modules
uv run --group bench python -m bench score bugs --label triage-1   # and blind-1, triage-2, blind-2
```

If a plan's limit is reached, the module it was on is not saved. Run the same command later and it
carries on from there. `score` needs no model.

Costs are what the tokens would cost at API list prices, not money that was spent.
