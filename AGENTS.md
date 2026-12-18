# Working on Symbiosis

Start with the developer map in [English](docs/DEVELOPMENT.md) or [Serbian Latin](docs/DEVELOPMENT.sr.md). The [symptom index](docs/DEVELOPMENT.md#symptoms) links each area to its source files and tests.

1. Run `git status --short --branch` and `git ls-files`. This checkout may also contain a working installation. Edit tracked sources and preserve unrelated local changes. Use short descriptive branch names without prefixes or slashes.
2. Reproduce the issue with the smallest synthetic input in an unused directory. Start with `python -m symbiosis --data .dev-sample --plan examples/plan.json`. Use `--no-scheduler` for manual UI checks. Keep real data, credentials, signing material, generated packages and third-party binaries out of Git and reports.
3. Trace one action through the relevant files. For migration bugs compare `ui/studio.js`, `httpd.action`, `Workspace.preview` and `conversion.process` under `symbiosis/`. Check `Workspace.run` when preview works but export fails. Keep validation, session checks and error redaction intact.
4. Add a regression case for a bug. Run the focused test, then `python -m unittest discover -s tests -v` and `git diff --check`. For UI changes use `python -m tests.smoke` with the prerequisites in the map. Check English, Serbian Latin, accessibility labels, both themes and a narrow viewport.
5. Keep README.md in English. Update both developer maps when file ownership, routes or test entry points change. Use the [handoff template](docs/DEVELOPMENT.md#handoff) to record the first failing function, the fix, tests run and remaining gaps.
