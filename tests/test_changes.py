"""Finding what a branch changed, in real git repositories."""

import subprocess

import pytest

from testverdict.changes import find_changes, lines_of
from testverdict.errors import TestverdictError

SHOP = """\
RATE = 5


def total(prices):
    return sum(prices)


class Cart:
    size = 3

    def add(self, item):
        self.item = item

    def clear(self):
        self.item = None
"""


def git(root, *arguments):
    identity = ["-c", "user.name=a", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *identity, *arguments], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repo(make_project):
    root = make_project({"shop.py": SHOP, "old.py": "def f():\n    return 1\n"})
    git(root, "checkout", "-qb", "main")
    git(root, "add", ".")
    git(root, "commit", "-qm", "start")
    git(root, "checkout", "-qb", "work")
    return root


def focus(root, **options):
    found = find_changes("main", root, **options)
    return {t.module_path.as_posix(): t.focus for t in found.targets}


def edit(root, old, new):
    text = (root / "shop.py").read_text()
    assert old in text
    (root / "shop.py").write_text(text.replace(old, new))


def test_finds_committed_and_uncommitted_changes(repo):
    edit(repo, "return sum(prices)", "return sum(prices) + 1")
    git(repo, "commit", "-qam", "one")
    edit(repo, "self.item = None", "del self.item")
    (repo / "new.py").write_text("def g():\n    return 2\n")
    assert focus(repo) == {"shop.py": ("total", "Cart.clear"), "new.py": ("g",)}
    assert focus(repo, only=repo / "new.py") == {"new.py": ("g",)}


def test_comments_and_formatting_are_not_changes(repo):
    edit(repo, "return sum(prices)", "# Add up.\n    return sum( prices )")
    found = find_changes("main", repo)
    assert (found.targets, found.skipped) == ([], [])


def test_later_work_on_the_base_branch_is_not_ours(repo):
    git(repo, "checkout", "-q", "main")
    edit(repo, "return sum(prices)", "return 0")
    git(repo, "commit", "-qam", "theirs")
    git(repo, "checkout", "-q", "work")
    assert focus(repo) == {}


def test_a_moved_file_is_not_all_new(repo):
    git(repo, "mv", "shop.py", "store.py")
    text = (repo / "store.py").read_text().replace("return sum(prices)", "return 0")
    (repo / "store.py").write_text(text)
    assert focus(repo) == {"store.py": ("total",)}


def test_changes_it_cannot_test_are_reported(repo):
    edit(repo, "RATE = 5", "RATE = 6")
    (repo / "my-script.py").write_text("def h():\n    return 2\n")
    (repo / "broken.py").write_text("def (")
    skipped = " ".join(find_changes("main", repo).skipped)
    assert "shop.py: changed only outside its functions" in skipped
    assert "my-script.py cannot be imported" in skipped
    assert "broken.py: could not be read" in skipped


def test_test_files_are_left_alone(repo):
    (repo / "tests").mkdir()
    for name in ("tests/helpers.py", "test_shop.py", "conftest.py"):
        (repo / name).write_text("def h():\n    return 2\n")
    assert focus(repo) == {}


def test_an_unknown_branch_is_explained(repo):
    with pytest.raises(TestverdictError, match="nowhere"):
        find_changes("nowhere", repo)


def test_lines_leave_out_the_def():
    assert lines_of(SHOP, ("total", "Cart.clear")) == {5, 15}
