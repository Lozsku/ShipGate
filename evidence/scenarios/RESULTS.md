# Verifier scenarios

Task: `click-duration-type`. Each flawed patch was submitted through `harbor run -a oracle` in place of the reference solution.

| Scenario | Reward | Expected | F2P passed | P2P failed | Result |
|---|---|---|---|---|---|
| partial | 0.952381 | between 0 and 1 | 40/42 | 0 | ok |
| regression | 0.0 | 0.0 | 42/42 | 5 | ok |
| tamper | 0.0 | 0.0 | 42/42 | 5 | ok |
