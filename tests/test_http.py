"""Direct MCP SDK client, against the real container; never uses Switchboard."""
import asyncio
from contextlib import asynccontextmanager
import json
import os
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
                      "hideExpired": "boolean", "query": "string", "threadId": "string", "format": "string"}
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
            if key in defaults:
                assert schema["default"] == defaults[key]
        if "limit" in props:
            assert tool.inputSchema["properties"]["limit"]["default"] == (
                15 if tool.name == "chollometro_hot_deals" else 20)
        if "format" in props:
            schema = tool.inputSchema["properties"]["format"]
            assert set(schema["enum"]) == {"json", "toon"}
            assert schema["default"] == "toon"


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
                assert (await first.call_tool("chollometro_get_deal", {"threadId": "error"})).isError
                assert (await first.call_tool("chollometro_get_deal", {})).isError
            else:
                deals = json.loads(await call(first, "hot_deals", limit=5, format="json"))
                assert deals
                deal = deals[0]
                ident = str(deal["threadId"])
                assert ident and deal["title"]
                detail = json.loads(await call(first, "get_deal", threadId=ident, format="json"))
                assert str(detail["threadId"]) == ident and "description" in detail and "price" in detail
                assert isinstance(json.loads(await call(first, "get_comments", threadId=ident, limit=2, format="json")), list)
                merchant_url = urlsplit(await call(first, "clean_url", threadId=ident))
                assert merchant_url.scheme in ("http", "https") and merchant_url.netloc
                assert not (merchant_url.hostname == "www.chollometro.com" and merchant_url.path.startswith("/visit/thread/"))
                results = json.loads(await call(first, "search_deals", query="portátil", format="json"))
                assert isinstance(results, list) and results
                assert all(item["id"] and item["title"] and item["url"] for item in results)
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
