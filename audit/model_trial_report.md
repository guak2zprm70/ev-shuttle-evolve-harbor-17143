# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gpt-6.3-astra | 19688 / 99 | 6.201 s | edited 0 file(s) |
| 2 | blind_model_attempt_M2 | gpt-6.3-astra | 18663 / 90 | 5.832 s | edited 0 file(s) |
| 3 | blind_model_attempt_M3 | gpt-6.3-astra | 18884 / 1051 | 24.845 s | edited 1 file(s) |
| 4 | blind_model_attempt_M4 | gpt-6.3-astra | 20237 / 63 | 6.765 s | edited 0 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 58.744 s | exit 1; Ran 100 tests in 2.520s / FAILED (failures=12) |

## Calibration Summary

- Total API-metered tokens consumed: `77472` input tokens, `1303` output tokens.
- Distinct files modified autonomously by the blind model: `1` (`environment/app/geofence.py`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`925` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; Ran 100 tests in 2.520s | FAILED (failures=12)`).
