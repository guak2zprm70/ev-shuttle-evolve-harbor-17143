# Anti cheat audit

Scope checked before delivery, all inside this sandbox.

The solve surface is environment only. The application image packages
the starter, its fixtures and the task brief, while tests, solution,
audit and checkpoints stay outside the image. Compose runs the app
with Postgres and Redis sidecars on an internal network with no
published ports.

tests/test_anti_cheat.py scans the application sources and fails when
the app references the test suite or either patch, imports network or
process escape modules, hardcodes receipt or test shuttle identifiers,
loses the fixed seed, contains secret shaped strings, drops below the
starter source volume floor, or carries solution hint wording in its
comments.

audit/run_negative_controls.py proves the behavior suite rejects five
cheating or partial variants: a round 1 only partial, ignoring the SoC
reserve, ignoring ADA matching, breaking V1 parity with surge pricing,
and ignoring the pooled detour cap. Real outcomes are recorded in
audit/negative_controls.txt by the script itself.

audit/run_mutants.py applies 38 single edit semantic mutants to a clean
reference copy and records killed or survived per mutant in
audit/mutation_report.json. No mutant result is hand written.

Residual risk: a solver could still special case node identifiers from
the seeded city. The behavior suite therefore builds its own small
graphs with unrelated node names for every gate, boundary and error
code, so seeded city memorisation alone cannot pass.
