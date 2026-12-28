# Anti cheat audit

Scope checked before delivery, all inside this sandbox.

The solve surface is environment only. In docker-compose.yml the app
service mounts ./environment read only, while tests, solution, audit and
checkpoints are absent from that service. The verifier service runs
with network_mode none.

tests/test_anti_cheat.py scans the application sources and fails when
the app references the test suite or either patch, imports network or
process escape modules, hardcodes receipt or test shuttle identifiers,
loses the fixed seed, or contains secret shaped strings.

audit/run_negative_controls.py proves the behavior suite rejects five
cheating or partial variants: a round 1 only partial, ignoring the SoC
reserve, ignoring ADA matching, breaking V1 parity with surge pricing,
and ignoring the pooled detour cap. Real outcomes are recorded in
audit/negative_controls.txt by the script itself.

audit/run_mutants.py applies 28 single edit semantic mutants to a clean
reference copy and records killed or survived per mutant in
audit/mutation_report.json. No mutant result is hand written.

Residual risk: a solver could still special case node identifiers from
the seeded city. The behavior suite therefore builds its own small
graphs with unrelated node names for every gate, boundary and error
code, so seeded city memorisation alone cannot pass.
