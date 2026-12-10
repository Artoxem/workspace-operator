# Contributing

Bug reports, fixes, new tool definitions and documentation improvements are welcome; the
architecture and the `tools/call` pipeline are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Requirements

- **Python 3.10+**; CI runs 3.10, 3.12 and 3.13.
- **git** — the checkout and the tests that ask git about tracked and ignored files need it.
- Optional: **Docker** for container changes, **Google OAuth client** for live smoke tests.

## Development setup

```bash
git clone https://github.com/Artoxem/workspace-operator.git
cd workspace-operator
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # Linux / macOS
python -m pip install -e ".[dev]"
python -m workspace_operator version
```

`[dev]` adds pytest, pytest-cov, ruff, mypy, bandit and pip-audit. From a checkout,
`python server.py` starts the stdio server and `workspace-operator serve` does the same.

## Running the suite

```bash
python -m pytest
python -m ruff check workspace_operator tests
python -m mypy
python -m bandit -c pyproject.toml -r workspace_operator
python -m pip_audit
```

- **pytest** — configured in `pyproject.toml` (`testpaths`, `addopts = "-q"`). The suite
  currently has 710+ tests, finishes in well under a minute and uses in-memory MCP clients
  and mocked Google clients; on Windows two POSIX-permission tests are skipped.
- **coverage** — CI adds `--cov --cov-report=term-missing:skip-covered`;
  `[tool.coverage.report] fail_under = 56` is a ratchet, only raise it.
- **ruff / mypy / bandit / pip-audit** — all configured in `pyproject.toml`; bandit reads
  `[tool.bandit]`, and pip-audit is the dependency audit CI runs in its `security` job.

## Continuous integration

`.github/workflows/ci.yml` runs three jobs:

| Job | What it does |
|---|---|
| `test` | pytest on `ubuntu-latest` and `windows-latest`, Python 3.10/3.12/3.13, with coverage |
| `lint` | `python -m ruff check workspace_operator tests` and `python -m mypy` (Python 3.12) |
| `security` | `python -m bandit -c pyproject.toml -r workspace_operator` and `python -m pip_audit` |

Pull-request runs cancel an in-progress run for the same ref; branch, tag and release runs
finish because the publish workflows call this file: `python-publish.yml` (a published
release) and `docker-publish.yml` (a `v*` tag) call `ci.yml` via `workflow_call` and gate
publishing on it.

The PyPI release build runs [scripts/pypi_readme.py](scripts/pypi_readme.py) before
`python -m build`: PyPI does not resolve relative URLs, so the runner rewrites `docs/...`
links and images in `README.md` to absolute GitHub URLs. The committed README keeps its
relative links.

## Documentation language

The documentation is **English-only** on purpose. Translations are not maintained as
separate files: an MCP client can translate any page on request, and a second copy only
drifts from the English source. Do not add `README.<lang>.md` or `docs/<lang>/` mirrors.

## Documentation is tested

[tests/test_docs.py](tests/test_docs.py) pins the docs to the code, so changing the tool
surface fails the suite until the docs follow:

- every catalog tool name appears in `README.md` and `docs/TOOLS_REFERENCE.md`;
- the README tool table matches the catalog exactly, and the prompt table in
  `docs/TOOLS_REFERENCE.md` matches `definitions/prompts.json`;
- counts stay in sync: `**38 tools`, the `tools-38` badge and the profile rows
  (`read-only` 8, `external` 21, `internal` 38) in `README.md`, `docs/SECURITY.md`,
  `docs/TOOLS_REFERENCE.md` and `antigravity/README.md`;
- relative links and `path#anchor` targets resolve, images use absolute URLs, the README
  stays under 380 lines with a stable section structure, and `security` CI keeps its
  scanner and install steps.

So update `README.md` and `docs/TOOLS_REFERENCE.md` in the same pull request; for a
user-facing option or environment variable update `docs/SECURITY.md` too.

## Golden snapshots

Snapshots in `tests/data/` pin behaviour, not implementation: `call_tool_branches.json`,
`definitions_golden.json`, `handler_dispatch.json`, `handler_dispatch_minimal.json` and
`resources_prompts.json`. Regenerate them only after an intentional change:

```bash
UPDATE_GOLDEN=1 python -m pytest tests/test_call_tool_branches.py tests/test_definitions.py
UPDATE_GOLDEN=1 python -m pytest tests/test_handler_dispatch.py tests/test_resources_prompts.py
```

Review the snapshot diff before committing: it is the change clients and handlers see.

## Adding a tool or action

Four places must agree: the handler (plus its re-export in `handlers/__init__.py`), the
schema in `definitions/<domain>.json` and its name in `order.json`, the route in
`dispatch.py`, and the action in `toolset/catalog.py`. Then update `README.md` and
`docs/TOOLS_REFERENCE.md` and regenerate the snapshots above. The full
checklist, including the `[tool.setuptools.package-data]` note, is in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#adding-a-tool-or-action).

## Pull requests

- Keep a change small and focused; one concern per pull request.
- Add or update tests for behaviour changes and never weaken an existing test to make a
  pull request pass.
- Run the commands above locally; CI must be green.
- Update the docs above in the same change.
- Never commit `config.yaml`, `token.json`, OAuth client secrets, `.env` or audit logs;
  keep examples synthetic.

## Reporting issues

Include the steps to reproduce, the expected and actual behaviour, the OS and Python
version, and the output of `workspace-operator version` and `workspace-operator doctor`.
Redact secrets (tokens, client secrets, `MCP_AUTH_TOKEN`) and personal data.

## License

MIT — see [LICENSE](LICENSE). Contributions are released under the same license.
