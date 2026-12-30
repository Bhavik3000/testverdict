from pathlib import Path

import pytest

from testverdict.errors import TestverdictError
from testverdict.project import gather_context, install_commands, load_target, snapshot_files


def test_finds_import_name_in_src_layout(make_project):
    root = make_project({"src/shop/__init__.py": "", "src/shop/cart.py": "", "pyproject.toml": ""})
    target = load_target(root / "src/shop/cart.py")
    assert target.import_name == "shop.cart"
    assert target.import_root == Path("src")
    assert target.module_path == Path("src/shop/cart.py")


def test_finds_import_name_of_single_file_module(make_project):
    root = make_project({"cart.py": ""})
    target = load_target(root / "cart.py")
    assert (target.import_name, target.import_root) == ("cart", Path("."))


def test_package_init_is_tested_as_the_package(make_project):
    root = make_project({"shop/__init__.py": "X = 1\n"})
    assert load_target(root / "shop/__init__.py").import_name == "shop"


@pytest.mark.parametrize("name", ["notes.txt", "missing.py", "not-a-name.py"])
def test_rejects_what_cannot_be_imported(make_project, name):
    root = make_project({"notes.txt": "", "not-a-name.py": ""})
    with pytest.raises(TestverdictError):
        load_target(root / name)


def test_suggested_path_never_points_at_an_existing_file(make_project):
    root = make_project({"cart.py": "", "tests/test_cart.py": ""})
    assert load_target(root / "cart.py").suggested_test_path == Path("tests/test_cart_2.py")


def test_snapshot_leaves_out_secrets_ignored_files_and_links(make_project, tmp_path):
    root = make_project(
        {
            "cart.py": "",
            ".env": "KEY=1",
            ".env.local": "KEY=1",
            "certs/server.pem": "",
            "build/big.bin": "",
            ".gitignore": "build/\n",
        }
    )
    outside = tmp_path / "outside.txt"
    outside.write_text("private")
    (root / "link.txt").symlink_to(outside)
    assert snapshot_files(root) == [Path(".gitignore"), Path("cart.py")]


def test_installs_test_extra_when_there_is_one(make_project):
    root = make_project(
        {
            "pyproject.toml": '[project]\nname="a"\nversion="1"\n'
            '[project.optional-dependencies]\ntest=["x"]\n',
            "requirements.txt": "",
        }
    )
    assert install_commands(root) == ["pip install -e '.[test]'", "pip install -r requirements.txt"]


def test_tool_only_pyproject_is_not_installed(make_project):
    root = make_project({"pyproject.toml": "[tool.ruff]\nline-length = 100\n"})
    assert install_commands(root) == []


def test_context_has_fixtures_and_a_test_of_another_module(make_project):
    filler = "# filler\n" * 40
    root = make_project(
        {
            "cart.py": "",
            "tests/conftest.py": "import pytest\n",
            "tests/test_cart.py": filler,
            "tests/test_user.py": filler + filler,
        }
    )
    paths = [str(item.path) for item in gather_context(load_target(root / "cart.py"))]
    assert paths == ["tests/conftest.py", "tests/test_user.py"]


def test_works_without_git(make_project, monkeypatch, tmp_path):
    root = make_project({"cart.py": "X = 1\n"})
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    assert Path("cart.py") in snapshot_files(root)


def test_pip_is_new_enough_before_it_installs_a_group(make_project):
    root = make_project({"pyproject.toml": '[dependency-groups]\ntest = ["pytest"]\n'})
    upgrade, install = install_commands(root)
    assert "pip>=25.1" in upgrade
    assert install == "pip install --group test"
