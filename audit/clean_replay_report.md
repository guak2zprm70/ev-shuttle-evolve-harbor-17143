# Clean isolated replay report

Each stage ran in a fresh temporary copy of this tree with no
network use. Live sidecar checks run through docker compose verify.
The starter copy received no patch, the oracle copy received
solution/reference.patch, and the alternative copy received
solution/alt_impl.patch. Solve script stages exercised the no
argument form and the ALT target path form. Milestone replay ran
every checkpoint script inside the oracle copy.

stage nop exit 1 at 2026-12-30T17:49:09.774083Z
stage oracle exit 0 at 2026-12-30T17:49:09.774083Z
stage alt exit 0 at 2026-12-30T17:49:09.774083Z
stage solve_reference exit 0 at 2026-12-30T17:49:09.774083Z
stage solve_alt_target exit 0 at 2026-12-30T17:49:09.774083Z
stage milestone_replay exit 0 at 2026-12-30T17:49:09.774083Z

Recorded outputs sit beside this report in audit/nop_result.txt,
audit/oracle_result.txt, audit/alt_impl_result.txt and
audit/milestone_replay.txt. Mutation and negative control
outcomes are recorded by their own scripts in the same folder.
