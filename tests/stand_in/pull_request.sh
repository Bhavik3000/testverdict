#!/usr/bin/env bash
# Make a small repository in $1 where a branch breaks the discount in the example shop.
set -euo pipefail
here=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$1" && cd "$1"
git init -q -b main
git config user.name test && git config user.email test@example.com && git config commit.gpgsign false
sed 's/return amount - percent/return amount * (1 - percent \/ 100)/' "$here/examples/shop/cart.py" > cart.py
cp "$here/examples/shop/pyproject.toml" .
git add . && git commit -qm "Add the shop"
git switch -qc change
cp "$here/examples/shop/cart.py" cart.py
git commit -qam "Simplify the discount"
