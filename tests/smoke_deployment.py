#!/usr/bin/env python3
"""Real native installers and unmodified HTTP server, without external calls."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
LABEL = "com.switchboard.addon.state"
CLIENT = """
import asyncio,sys
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

async def main():
    async with streamable_http_client(sys.argv[1]) as (read,write,_):
        async with ClientSession(read,write) as client:
            await client.initialize()
            tools=(await client.list_tools()).tools
            assert {t.name for t in tools}=={"chollometro_"+n for n in
                ("hot_deals","search_deals","get_deal","get_deals","get_comments","clean_url")}
            for tool in tools:
                assert tool.annotations.readOnlyHint is True
                assert tool.annotations.destructiveHint is False
                assert tool.annotations.openWorldHint is True
            batch=next(t for t in tools if t.name=="chollometro_get_deals")
            assert batch.inputSchema["properties"]["threadIds"]["maxItems"]==50
            # Valid schema, rejected by provider before any outbound request.
            result=await client.call_tool("chollometro_get_deals",{"threadIds":[" "]})
            assert result.isError and "nonempty thread IDs" in result.content[0].text
asyncio.run(main())
"""


def run(*args, env=None):
    p = subprocess.run([str(x) for x in args], cwd=ROOT, env=env,
                       text=True, capture_output=True, timeout=600)
    if p.returncode:
        print(p.stderr)
        raise RuntimeError(f"{Path(args[0]).name} exit {p.returncode}")
    return p.stdout.strip()


def containers(name, state):
    return run("docker", "ps", "-aq", "--filter", f"label=com.docker.compose.project={name}",
               "--filter", f"label={LABEL}={state}").split()


def deploy(name, state, network, standalone=False):
    env = os.environ | {"SWITCHBOARD_ADDON_INSTANCE_NAME": name,
                        "SWITCHBOARD_ADDON_STATE_DIR": str(state),
                        "SWITCHBOARD_NETWORK": network,
                        "HOST_UID": str(os.getuid()), "HOST_GID": str(os.getgid())}
    run(ROOT / ("install_standalone.sh" if standalone else "install_addon.sh"), env=env)


def check(name, state, network, standalone=False):
    container, = containers(name, state)
    row, = json.loads(run("docker", "inspect", container))
    assert row["State"]["Health"]["Status"] == "healthy"
    assert row["Config"]["User"] == f"{os.getuid()}:{os.getgid()}"
    assert row["Config"]["Labels"]["com.docker.compose.service"] == name
    host = row["HostConfig"]
    assert host["ReadonlyRootfs"] and not host["Privileged"] and host["CapDrop"] == ["ALL"]
    assert "no-new-privileges:true" in host["SecurityOpt"]
    mount, = [m for m in row["Mounts"] if m["Type"] != "tmpfs"]
    assert mount["Destination"] == "/data" and mount["Source"] == str(state / "config")
    assert mount["Type"] == "bind" and not mount["RW"]
    assert name in row["NetworkSettings"]["Networks"][network]["Aliases"]
    ports = row["NetworkSettings"]["Ports"]
    if standalone:
        assert ports["8777/tcp"] == [{"HostIp": "127.0.0.1", "HostPort": "8777"}]
    else:
        assert not any(ports.values())
    run("docker", "exec", container, "python", "-c", CLIENT, f"http://{name}:8777/mcp")
    assert not (state / "secrets").exists()


def main():
    assert os.environ.get("SWITCHBOARD_TEST_DEPLOYMENT_DOCKER") == "1"
    assert os.getuid() > 0 and os.getgid() > 0
    assert not run("docker", "ps", "-aq") and not run("docker", "volume", "ls", "-q")
    name = "cholloci" + uuid4().hex[:8]
    local = name + "s"
    network, local_network = name + "net", local + "net"
    with tempfile.TemporaryDirectory(prefix="chollometro-deploy-") as directory:
        state, standalone = Path(directory) / name, Path(directory) / local
        run("docker", "network", "create", network)
        try:
            deploy(name, state, network)
            check(name, state, network)
            print("PASS native installer, six MCP contracts, local batch validation", flush=True)
            fixture = state / "config/fixture"
            fixture.write_text("retained")
            run("docker", "stop", *containers(name, state))
            deploy(name, state, network)
            check(name, state, network)
            assert fixture.read_text() == "retained"
            deploy(local, standalone, local_network, standalone=True)
            check(local, standalone, local_network, standalone=True)
            assert not (standalone / "config/fixture").exists()
            print("PASS retained configuration and standalone isolation", flush=True)
        finally:
            for n, s in ((name, state), (local, standalone)):
                ids = containers(n, s)
                if ids:
                    run("docker", "rm", "-f", "-v", *ids)
            networks = run("docker", "network", "ls", "--format", "{{.Name}}").splitlines()
            for n in (network, local_network):
                if n in networks:
                    run("docker", "network", "rm", n)
            assert not run("docker", "ps", "-aq") and not run("docker", "volume", "ls", "-q")


if __name__ == "__main__":
    main()
