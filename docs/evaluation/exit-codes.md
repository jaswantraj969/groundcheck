# Exit codes of the evaluation runners and long-run scripts

| Code | Name | Meaning | What to do |
|---|---|---|---|
| 0 | finished | The step or run completed. | — |
| 2 | PRE-FLIGHT FAILED | A pre-flight check failed (dirty tree, not on AC, free RAM below 2 GiB, missing file). | Fix the item named in the log and rerun. |
| 3 | RAM ABORT | Free RAM fell below a gate (0.4 GiB during a step, 2 GiB before a model step). Finished rows are kept. | Close other applications and rerun; the run resumes. |
| 4 | TIMEOUT | A step or the whole run exceeded its time limit. | Read the last lines of the log; rerun resumes. |
| 5 | UNHANDLED ERROR | An unexpected error; the traceback is in the log, followed by one STOPPED line. Also used for foreign exit codes of a step (for example 0xC000013A when the console is closed or Ctrl+C is pressed). | Report the log. |
| 6 | SETTINGS MISMATCH | A stage file holds rows made with other settings than the current ones. | `python -m evals.runners.check_stage_settings --archive`, then rerun. |
| 7 | FAILED CHECK | A precondition failed (for example a stage file is missing rows). | Read the STOPPED line. |

Codes 3, 5 and 7 are set by `groundcheck.runtime.memory.run_guarded`; the orchestrator
(`scripts/orchestrate.py`) reports each by name in the run log.
