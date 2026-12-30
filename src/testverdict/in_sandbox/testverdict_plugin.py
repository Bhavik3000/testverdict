"""A pytest plugin: loads the module with a planted fault, or runs the tests in another order.

The files in this folder run inside the sandbox, on the project's Python version. They use only
the standard library.
"""

import importlib.machinery
import os
import random
from typing import Any

MODULE = os.environ.get("TESTVERDICT_MODULE", "")
MUTANT = os.environ.get("TESTVERDICT_MUTANT", "")
SEED = os.environ.get("TESTVERDICT_SEED", "")

if MUTANT:
    original = importlib.machinery.SourceFileLoader.get_code

    def get_code(self: Any, fullname: str) -> Any:
        if os.path.realpath(self.path) != MODULE:
            return original(self, fullname)
        with open(MUTANT, "rb") as file:
            return compile(file.read(), self.path, "exec")

    importlib.machinery.SourceFileLoader.get_code = get_code  # type: ignore[method-assign]


def pytest_collection_modifyitems(items: "list[Any]") -> None:
    if SEED:
        random.Random(SEED).shuffle(items)
