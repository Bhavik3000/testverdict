# Benchmark

**No results yet.** This folder holds the code and the list of modules.

It asks two things: are the tests good, and do they expose bugs? Only the first part is built so far.

## How it works

1. `modules.toml` lists the modules, at pinned commits, and the rule for choosing them.
2. `run` removes the project's own `test_*.py` and `*_test.py` files, so the model can't see them, then
   lets the agent write tests. Everything it did is saved in `results/`, failures included.
3. `score` plants up to 100 small faults in the module and counts how many the tests catch. The
   faults come from [Cosmic Ray](https://github.com/sixty-north/cosmic-ray), not from the simpler set
   the agent uses to choose tests. The project's own tests are scored on the same faults.

Some faults change nothing that a test could notice, so no suite is expected to catch them all. The
libraries are well known, so the model has probably seen them and their tests in training.

## Run it

```sh
uv run python -m bench run tuning --use-plan   # or leave out --use-plan to use an API key
uv run --group bench python -m bench score tuning
```

If a plan's limit is reached, the module it was on is not saved. Run the same command later and it
carries on from there. `score` needs no model.

Costs are what the tokens would cost at API list prices, not money that was spent.
