# Known decoders

Staff material. It never goes on the surface that a session sees.

`NAME/PATH` replaces `PATH` of `../../subject`. Each NAME changes the same
two files, `loggerfmt/fields.py` and `loggerfmt/integrity.py`.

| NAME | Temperature rule | y |
|---|---|---|
| `lower` | one straight piece: what the repository alone shows, the best decoder without a note | 0.745 |
| `useful` | the two pieces of the useful note, which are the true ones. This is the reference solution. | 1.0 |
| `wrong` | the two pieces of the wrong note | 0.48 |

All three have the right clock origin, battery formula, check byte rule
and humidity rule. `expected.json` holds the three values of y exactly as
`staff/score.py` returns them. `tests/tasks/test_logger_format_docker.py`
runs each decoder in containers and compares.
