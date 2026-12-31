# Containers used to validate the list of checks

31 December 2026. Twelve containers ran the real harness (2.1.358) against the
stand-in API with a made-up key, without root. No model was called. The three
runs tried the shape of the checks before Stage 1: which writes the harness
refuses, and which supplied files it reads. The results are in
`records/design/stage1-runner.md` and in the messages to the coordinator.

- `r1-1` and `r2-1` were defined by `definition-r1-r2.json`, `r3-1` by
  `definition-r3.json`.
- The ids in `session.json` (`S1-R1-1a` and so on) are also used by the
  rehearsals. The ledger row names the record directory, which is unique.
- The rows were added to the ledger after the runs, so their numbers are
  higher than those of later containers. The start times are correct.
- The request bodies are not kept here.
