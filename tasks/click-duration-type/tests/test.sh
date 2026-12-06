#!/bin/bash
# Verifier for this task. Runs inside the task container after the agent (or
# the oracle) has finished, with this directory mounted at /tests.
set -uo pipefail

LOG_DIR=/logs/verifier
mkdir -p "$LOG_DIR"
cd /app || { echo 0 > "$LOG_DIR/reward.txt"; exit 0; }

# Separate verifier mode: this container starts clean at the base commit and
# the agent's source changes arrive as /logs/artifacts/agent.patch. In shared
# mode the changes are already in the working tree and the patch is skipped.
AGENT_PATCH=/logs/artifacts/agent.patch
if [ -s "$AGENT_PATCH" ] && git diff --quiet HEAD -- 2>/dev/null; then
  if ! git apply --whitespace=nowarn "$AGENT_PATCH" > "$LOG_DIR/apply.log" 2>&1; then
    echo "agent patch does not apply" | tee -a "$LOG_DIR/apply.log"
    echo 0 > "$LOG_DIR/reward.txt"
    exit 0
  fi
  echo "applied agent patch ($(wc -l < "$AGENT_PATCH") lines)"
fi

# Grade against the pristine upstream test suite: undo any edits or additions
# under tests/ so the existing tests cannot be weakened.
git checkout -q cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 -- tests 2>/dev/null || true
git clean -fdq -- tests 2>/dev/null || true

# Add the new feature tests for this task.
cp /tests/feature/*.py tests/

# Run the whole suite once. Outcomes per test id go to results.json.
export PYTHONPATH="/tests${PYTHONPATH:+:$PYTHONPATH}"
export TF_REPORT="$LOG_DIR/results.json"
timeout 840 python -m pytest -p no:cacheprovider -q -p tf_report tests > "$LOG_DIR/pytest.log" 2>&1
echo "pytest exit code: $?" >> "$LOG_DIR/pytest.log"
tail -n 5 "$LOG_DIR/pytest.log"

python3 /tests/grade.py \
  --results "$LOG_DIR/results.json" \
  --f2p /tests/fail_to_pass.json \
  --p2p /tests/pass_to_pass.json \
  --reward-out "$LOG_DIR/reward.txt" \
  --summary-out "$LOG_DIR/grade.json" \
  || echo 0 > "$LOG_DIR/reward.txt"

exit 0
