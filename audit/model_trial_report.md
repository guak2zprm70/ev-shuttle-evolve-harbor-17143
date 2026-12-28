# Model trial report

One isolated trial was run in this sandbox before delivery. A clean
temporary workspace received only the environment folder. The tests,
solution and audit folders were not copied, no network was used, and a
V1 dispatch probe ran against the starter engine and returned status
200. The machine readable record is audit/model_trial_log.jsonl with
timestamps and measured wait time. Token counts are recorded as null
because the sandbox harness does not expose them, rather than estimated.

Honest limitation: the trial was a clean room probe by the same builder
that authored the task, not an independent model attempt with a scored
patch. Scoring of the reference and alternative implementations happens
separately in audit/verify_all.sh, which applies each patch in its own
clean copy and runs the full behavior suite. The starter failing that
suite is recorded in audit/nop_result.txt.
