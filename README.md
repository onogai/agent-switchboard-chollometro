# Switchboard Chollometro
Independent Python implementation of the five legacy read-only MCP tools. Native FastMCP Streamable HTTP on port 8777, /mcp. No CLI, database, scanner or gateway. See [R1 CR](docs/change-requests/python-reimplementation-r1.md).

Reference: [gek0v/chollometro-cli 56892d88183c6fcef2834abe7873393f1e43c4a6](https://github.com/gek0v/chollometro-cli/tree/56892d88183c6fcef2834abe7873393f1e43c4a6), v0.3.2; [Switchboard fork 7d928ba604e2dab2fe67b1eb378ce7ed443abd0a](https://github.com/onogai/chollometro-cli/tree/7d928ba604e2dab2fe67b1eb378ce7ed443abd0a). Original MIT notice retained.

## Tests (Linux Python 3.12 and Docker, same commands on Lima ARM64)
```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-test.txt
python -m pytest -q tests/test_unit.py
CHOLLOMETRO_TEST_MODE=offline python -m pytest -q tests/test_http.py
# Explicitly opt in to live external calls:
CHOLLOMETRO_TEST_MODE=live python -m pytest -q tests/test_http.py
```
Offline tests stage only the required test fixtures/entrypoint in a temporary directory with explicit read permissions and mount it read-only in the test container; the production image excludes tests. Tests bind only an ephemeral loopback port and remove the container in finally. Live tests use the unmodified production entrypoint. Health is local and does not contact the provider.

## Staging and release
Use the schema-2 manifest with the current Core installer in a disposable environment. Verify source ID chollometro, existing grants, routing, five tools and get_deal(format="json"). Record whether the installer supports changing repository origin for an existing managed add-on. Before any separately authorized production cutover, verify replacement and rollback on staging (restore previous pinned origin/commit and source registration, or restore the pre-cutover VM snapshot). Do not run a production Task as a smoke test. Independent review, successful ARM64 offline/live tests and Core smoke are release gates.
