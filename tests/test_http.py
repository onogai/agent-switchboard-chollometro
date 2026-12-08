"""Direct MCP SDK client, against the real container; never uses Switchboard."""
import asyncio
from contextlib import asynccontextmanager
import json
import os
import re
import subprocess
from pathlib import Path
import tempfile
import time
import uuid
from urllib.parse import urlsplit

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from tests.fixtures import COMMENT, DEAL, DETAIL, SEARCH

TOOLS = {
    "chollometro_hot_deals": ({"limit", "minTemp", "format"}, set()),
    "chollometro_search_deals": ({"query", "page", "hideExpired", "format"}, {"query"}),
    "chollometro_get_deal": ({"threadId", "format"}, {"threadId"}),
    "chollometro_get_deals": ({"threadIds"}, {"threadIds"}),
    "chollometro_get_comments": ({"threadId", "limit", "format"}, {"threadId"}),
    "chollometro_clean_url": ({"threadId"}, {"threadId"}),
}


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


@pytest.fixture
def container():
    mode = os.getenv("CHOLLOMETRO_TEST_MODE")
    if mode not in ("offline", "live"):
        pytest.skip("set CHOLLOMETRO_TEST_MODE=offline or live")
    name = "chollometro-r1-" + uuid.uuid4().hex[:12]
    image = os.getenv("CHOLLOMETRO_TEST_IMAGE", "chollometro:r1-test")
    docker("build", "-t", image, ".")
    with tempfile.TemporaryDirectory(prefix="chollometro-fixtures-") as directory:
        extra = []
        if mode == "offline":
            # Mount only test inputs, with permissions independent of checkout umask.
            root = Path(directory)
            root.chmod(0o755)
            for filename in ("__init__.py", "fixtures.py", "mock_entrypoint.py"):
                target = root / filename
                target.write_bytes((Path("tests") / filename).read_bytes())
                target.chmod(0o644)
            extra = ["-v", directory + ":/app/tests:ro"]
        try:
            docker("run", "-d", "--name", name, "--read-only", "--tmpfs", "/tmp:rw,nosuid,noexec,size=128m",
                   "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "-p", "127.0.0.1::8777",
                   *extra, image, *(["python", "-m", "tests.mock_entrypoint"] if mode == "offline" else []))
            url = ready(name)
            yield name, url, mode
        finally:
            subprocess.run(["docker", "logs", name], check=False)
            subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)


def ready(name):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        state = docker("inspect", "-f", "{{.State.Status}}", name)
        if state in ("exited", "dead"):
            raise AssertionError(f"Container {name} {state}; see container logs")
        try:
            port = docker("port", name, "8777/tcp").rsplit(":", 1)[1]
            url = f"http://127.0.0.1:{port}"
            if httpx.get(url + "/healthz", timeout=1).status_code == 200:
                return url
        except (httpx.RequestError, subprocess.CalledProcessError, IndexError):
            pass
        time.sleep(0.2)
    raise AssertionError("Container did not become ready")


@asynccontextmanager
async def session(url):
    async with httpx.AsyncClient(timeout=30) as http:
        async with streamable_http_client(url + "/mcp", http_client=http) as (read, write, _):
            async with ClientSession(read, write) as client:
                await client.initialize()
                yield client


async def call(client, name, **args):
    result = await client.call_tool("chollometro_" + name, args)
    assert not result.isError, result
    assert result.structuredContent is None
    assert len(result.content) == 1 and result.content[0].type == "text"
    return result.content[0].text


async def contract(client):
    tools = (await client.list_tools()).tools
    assert {t.name for t in tools} == set(TOOLS)
    expected_types = {"limit": "number", "minTemp": "number", "page": "number",
                      "hideExpired": "boolean", "query": "string", "threadId": "string", "format": "string", "threadIds": "array"}
    defaults = {"page": 1, "hideExpired": True, "format": "toon"}
    for tool in tools:
        props, required = TOOLS[tool.name]
        assert set(tool.inputSchema["properties"]) == props
        assert set(tool.inputSchema.get("required", [])) == required
        assert tool.annotations.readOnlyHint is True
        assert tool.annotations.destructiveHint is False
        assert tool.annotations.openWorldHint is True
        assert tool.outputSchema is None
        assert tool.description
        for key in props:
            schema = tool.inputSchema["properties"][key]
            # SDK represents optional minTemp as number | null.
            if key == "minTemp":
                assert {item["type"] for item in schema["anyOf"]} == {"number", "null"}
            else:
                assert schema["type"] == expected_types[key]
            assert schema.get("description")
            if key == "threadIds":
                assert schema["minItems"] == 1 and schema["maxItems"] == 50
                assert schema["items"]["type"] == "string" and schema["items"]["minLength"] == 1
            if key in defaults:
                assert schema["default"] == defaults[key]
        if "limit" in props:
            assert tool.inputSchema["properties"]["limit"]["default"] == (
                15 if tool.name == "chollometro_hot_deals" else 20)
        if "format" in props:
            schema = tool.inputSchema["properties"]["format"]
            assert set(schema["enum"]) == {"json", "toon"}
            assert schema["default"] == "toon"


async def merchant_check(client, ident):
    result = await client.call_tool("chollometro_clean_url", {"threadId": ident})
    assert result.structuredContent is None
    assert len(result.content) == 1 and result.content[0].type == "text"
    value = result.content[0].text
    if result.isError:
        match = re.fullmatch(r"Error executing tool chollometro_clean_url: ([a-zA-Z0-9.-]+) HTTP 403", value)
        if match:
            host = match[1].lower().rstrip(".")
            if host != "chollometro.com" and not host.endswith(".chollometro.com"):
                return f"EXTERNAL LIMITATION ({host} HTTP 403)"
        raise AssertionError(value)
    url = urlsplit(value)
    assert url.scheme in ("http", "https") and url.netloc
    assert not (url.hostname == "www.chollometro.com" and url.path.startswith("/visit/thread/"))
    return "PASS"


async def live_checks(client, container_name):
    failures = []

    async def check(name, run):
        try:
            value = await run()
        except Exception as exc:
            failures.append(f"{name}: {exc}")
            print(f"{name}: FAIL")
            return None
        print(f"{name}: {value if name == 'clean_url' else 'PASS'}")
        return value

    async def hot():
        deals = json.loads(await call(client, "hot_deals", limit=5, format="json"))
        assert deals
        deal = deals[0]
        ident = str(deal["threadId"])
        assert deal["threadId"] and ident and deal["title"]
        return list(dict.fromkeys(str(d["threadId"]) for d in deals))

    async def detail():
        deal = json.loads(await call(client, "get_deal", threadId=ident, format="json"))
        assert str(deal["threadId"]) == ident
        assert deal["price"] is None or type(deal["price"]) in (int, float)
        assert deal["description"] is None or isinstance(deal["description"], str)
        assert isinstance(deal["isExpired"], bool) and isinstance(deal["status"], str)

    async def comments():
        assert isinstance(json.loads(await call(client, "get_comments", threadId=ident, limit=2, format="json")), list)

    async def search():
        results = json.loads(await call(client, "search_deals", query="portátil", format="json"))
        assert isinstance(results, list) and results
        assert all(item["id"] and item["title"] and item["url"] for item in results)

    async def merchant():
        return await merchant_check(client, ident)

    async def batch():
        selected = ids[:3]
        assert len(selected) >= 2
        def graphql_count():
            logs = subprocess.check_output(["docker", "logs", container_name], stderr=subprocess.STDOUT, text=True)
            return logs.count("HTTP Request: POST https://www.chollometro.com/graphql")
        before = graphql_count()
        raw = await call(client, "get_deals", threadIds=selected)
        batched = graphql_count() - before
        entries = json.loads(raw)["deals"]
        assert [d["threadId"] for d in entries] == selected
        assert all("error" not in d for d in entries), entries
        assert batched == 1, batched
        baseline_chars = 0
        before = graphql_count()
        for item in entries:
            single = await call(client, "get_deal", threadId=item["threadId"], format="json")
            baseline_chars += len(single)
            legacy = json.loads(single)
            assert str(legacy["threadId"]) == item["threadId"]
            assert legacy["title"] == item["title"]
            assert (legacy.get("merchant") or {}).get("merchantName") == item["merchant"]
        individual = graphql_count() - before
        assert individual == len(selected), individual
        print(f"batch comparison: {len(selected)} deals, HTTP {individual} -> {batched}, "
              f"characters {baseline_chars} -> {len(raw)}")

    ids = await check("hot_deals", hot)
    if ids:
        ident = ids[0]
        await check("get_deals", batch)
        await check("get_deal", detail)
        await check("get_comments", comments)
        await check("clean_url", merchant)
    else:
        for name in ("get_deal", "get_comments", "clean_url", "get_deals"):
            print(f"{name}: BLOCKED (no current thread ID)")
    await check("search_deals", search)
    assert not failures, "\n".join(failures)


def test_container(container):
    name, url, mode = container
    async def exercise():
        async with session(url) as first, session(url) as second:
            await contract(first)
            await contract(second)
            if mode == "offline":
                hot, detail = await asyncio.gather(call(first, "hot_deals", format="json"),
                                                   call(second, "get_deal", threadId="123", format="json"))
                assert json.loads(hot) == [DEAL]
                assert json.loads(detail) == DETAIL
                assert (await call(first, "hot_deals")).startswith("[CHOLLOS]: count=1")
                assert await call(first, "hot_deals", minTemp=100) == "[CHOLLOS]: count=0"
                assert json.loads(await call(first, "search_deals", query="café", page=2, hideExpired=False, format="json")) == [SEARCH]
                assert (await call(first, "search_deals", query="café")).endswith(SEARCH["url"])
                assert json.loads(await call(first, "search_deals", query="empty", format="json")) == []
                assert (await call(first, "get_deal", threadId="123")).endswith("x"*500)
                assert json.loads(await call(first, "get_comments", threadId="123", format="json")) == [COMMENT]
                assert await call(first, "get_comments", threadId="123", limit=0) == "[COMENTARIOS]: id=123 count=0"
                assert await call(first, "clean_url", threadId="123") == "https://merchant.example/item?sku=12"
                assert await call(first, "get_deal", threadId="removed", format="json") == "null"
                assert (await first.call_tool("chollometro_get_deal", {"threadId": "removed"})).isError
                assert (await first.call_tool("chollometro_get_deal", {"threadId": "missing", "format": "json"})).isError
                blocked = await first.call_tool("chollometro_clean_url", {"threadId": "blocked"})
                assert blocked.isError and "merchant.example HTTP 403" in blocked.content[0].text
                assert await merchant_check(first, "blocked") == "EXTERNAL LIMITATION (merchant.example HTTP 403)"
                assert await merchant_check(first, "123") == "PASS"
                with pytest.raises(AssertionError, match=r"www\.chollometro\.com HTTP 403"):
                    await merchant_check(first, "upstream-blocked")
                assert await call(first, "clean_url", threadId="location") == "https://shop.example/item?sku=12"
                assert (await first.call_tool("chollometro_get_deal", {"threadId": "error"})).isError
                assert (await first.call_tool("chollometro_get_deal", {})).isError
                ids = ["123", "removed", "mismatch", "alias-error", "123"]
                raw = await call(first, "get_deals", threadIds=ids)
                entries = json.loads(raw)["deals"]
                assert [d["threadId"] for d in entries] == ids
                assert entries[0] == entries[-1]
                assert entries[0]["description"] == "x" * 550
                assert entries[0]["url"] == SEARCH["url"]
                assert entries[0]["merchant"] == "Tienda"
                assert all("error" in d for d in entries[1:4])
                assert raw == json.dumps({"deals": entries}, ensure_ascii=False, separators=(",", ":"))
                ids = [str(i) for i in range(1, 51)]
                assert [d["threadId"] for d in json.loads(await call(first, "get_deals", threadIds=ids))["deals"]] == ids
                for invalid in ([], [""] , [" "] , ["123"] * 51, ["global"]):
                    assert (await first.call_tool("chollometro_get_deals", {"threadIds": invalid})).isError
                oversized = await first.call_tool("chollometro_get_deals", {"threadIds": ["huge"]})
                assert oversized.isError and "200000 characters" in oversized.content[0].text
            else:
                await live_checks(first, name)
    asyncio.run(exercise())
    if mode == "offline":
        processes = [line.split()[-1] for line in docker("top", name, "-eo", "pid,comm").splitlines()[1:]]
        assert processes == ["python"], processes
        docker("exec", name, "python", "-c", "import shutil; assert not shutil.which('node') and not shutil.which('supergateway')")
        docker("restart", "-t", "15", name)
        url = ready(name)
        asyncio.run(exercise())
        docker("stop", "-t", "15", name)
        assert docker("inspect", "-f", "{{.State.ExitCode}}", name) in ("0", "143")
        logs = subprocess.check_output(["docker", "logs", name], stderr=subprocess.STDOUT, text=True)
        assert logs.count("Application shutdown complete") >= 2, logs
