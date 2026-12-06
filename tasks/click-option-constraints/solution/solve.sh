#!/bin/bash
# Oracle: apply the reference implementation to the repository.
set -euo pipefail
cd /app
git apply --whitespace=nowarn /solution/solution.patch
echo "Applied reference solution."
