# Benchmark

It asks two things: are the tests good, and do they expose bugs or hide them?

## Results

Sonnet 5.6, 28 and 29 December 2026, on 12 modules and 10 real past bugs from well-known libraries.

- **Tests:** the generated tests caught 674 of 802 planted faults (84%). The projects' own tests for
  the same files caught 566 (71%). The generated tests did better on 9 modules, the same on 1 and
  worse on 2.
- **Bugs:** in 20 runs on code with a real bug, 7 reported the bug and 3 more showed the failing test
  but left the decision to the user. The other 10 never tested it. Of the 10 bugs, 4 were reported
  at least once.
- **Without triage:** from the same drafts, no bug was reported. All 9 failing tests that had found
  one were repaired three times and then dropped.
- **Hidden bugs:** none, with or without triage. No kept test expected the bug.

### The 12 modules

| Module | Kept | Possible bugs | Coverage | Faults caught | Own tests catch | Cost* |
|---|---|---|---|---|---|---|
| click-formatting | 18 | 1 | 99.0% | 82 of 100 | 62 of 100 | $0.35 |
| werkzeug-proxy_fix | 10 | 1 | 100.0% | 30 of 30 | 24 of 30 | $0.10 |
| boltons-formatutils | 19 | 1 | 99.0% | 91 of 100 | 55 of 100 | $0.12 |
| marshmallow-decorators | 16 | 0 | 97.4% | 15 of 21 | 13 of 21 | $0.14 |
| arrow-factory | 22 | 3 | 98.5% | 67 of 80 | 68 of 80 | $0.18 |
| cachetools-func | 14 | 1 | 100.0% | 49 of 50 | 38 of 50 | $0.11 |
| attrs-cmp | 11 | 1 | 100.0% | 54 of 60 | 45 of 60 | $0.10 |
| structlog-base | 18 | 0 | 97.5% | 19 of 31 | 19 of 31 | $0.06 |
| tomlkit-api | 31 | 0 | 98.8% | 45 of 57 | 42 of 57 | $0.10 |
| sqlparse-utils | 16 | 3 | 99.1% | 79 of 100 | 59 of 100 | $0.12 |
| validators-card | 8 | 0 | 100.0% | 94 of 100 | 89 of 100 | $0.14 |
| toolz-dicttoolz | 20 | 1 | 100.0% | 49 of 73 | 52 of 73 | $0.10 |

\* What the tokens would cost at API list prices. They ran on a subscription, so nothing was billed.

"Own tests" are the ones in the project's test file for that module. Its other test files may catch
more, so this does not show that the projects are poorly tested.

### The 10 bugs

| Bug | With triage | Without |
|---|---|---|
| boltons | reported, reported | thrown away, thrown away |
| mistune | reported, reported | thrown away, thrown away |
| werkzeug | reported, reported | thrown away, stalled |
| sqlparse | reported, not tested | thrown away, not tested |
| validators | left to the user, left to the user | thrown away, thrown away |
| markdown | left to the user, not tested | thrown away, not tested |
| click, gunicorn, tomlkit, w3lib | not tested | not tested |

Each has two runs. Over the 18 pairs without Werkzeug, triage also cost less: $2.17 against $3.41 at
list prices, because it doesn't try to repair a test that is right.

The one stalled run is not counted. It hit the 120-second limit, but the same tests take under two
seconds and ran normally in the paired run, so the computer had probably paused. The tool now tries
again after a pause like that, and stops with a message if Docker no longer responds.

### The other reports

The agent also reported 12 possible bugs in the 12 modules, which nobody had planted, and 41 more in
the 10 with a known bug. Many of the 41 share a cause. All were read one by one, but not confirmed by
the maintainers. Most look like real gaps between the code and its documentation, usually in rare cases. For
example, click's option lists run past the set width when they are indented. At least one is a false
alarm: the project's own tests expect the `TypeError` that was reported in toolz.

### What this doesn't show

- Ten bugs are few, and which ones get tested varies between runs.
- "Without triage" is this tool with that step switched off. Its other guards stay on, which may be
  why it hid nothing. It does not stand for other tools.
- The libraries are well known, so the model has probably seen them and their tests in training. That
  could include some of the bugs, although most were fixed in the second half of 2026.
- Each module was run once.

## How it works

`modules.toml` lists the modules, at pinned commits, and the rules for choosing them. Before each run
the project's own `test_*.py` and `*_test.py` files are removed, so the model can't see them.
Everything the agent did is saved in `results/`, failures included. Those files quote the projects'
code, under [their own licences](results/licenses/README.md). They also say "testwarden", which was
this tool's name when the runs were made.

**Are the tests good?** On 12 modules, `score` plants up to 100 small faults and counts how many the
tests catch. The faults come from [Cosmic Ray](https://github.com/sixty-north/cosmic-ray), not from
the simpler set the agent uses to choose tests. The project's own tests are scored on the same ones.

**Do they expose bugs?** For 10 real bugs that were later fixed, the agent gets the version before the
fix and no hint. Its tests then run on the fixed version. A kept test that fails there expects the
bug, so it hides it. A reported test that passes there found it. Each bug is run with triage, and
again from the same draft without it, so that any difference comes from triage. All of that is done
twice.

Some faults change nothing that a test could notice, so no suite is expected to catch them all.

## Practice runs

These four modules are for tuning the tool, so they are not the final result. Sonnet 5.6, one run
each, 28 December 2026:

| Module | Kept | Possible bugs | Coverage | Faults caught | Own tests catch | Cost* |
|---|---|---|---|---|---|---|
| requests-structures | 17 | 0 | 96.4% | 15 of 15 | 15 of 15 | $0.08 |
| dotenv-parser | 12 | 0 | 96.7% | 75 of 100 | 70 of 100 | $0.05 |
| humanize-filesize | 9 | 1 | 100.0% | 98 of 100 | 96 of 100 | $0.06 |
| packaging-utils | 14 | 0 | 99.1% | 93 of 100 | 86 of 100 | $0.07 |

The possible bug in humanize is real: `naturalsize(3000, format="[%.1f]")` worked up to version 4.15
and raises `ValueError` since 4.16. Someone had
[already reported it](https://github.com/python-humanize/humanize/issues/366).

## Run it

```sh
uv run python -m bench all --use-plan   # or leave out --use-plan to use an API key
uv run --group bench python -m bench score modules
uv run --group bench python -m bench score bugs --label triage-1   # and blind-1, triage-2, blind-2
```

If a plan's limit is reached, the module it was on is not saved. Run the same command later and it
carries on from there. `score` needs no model.

Costs are what the tokens would cost at API list prices, not money that was spent.
