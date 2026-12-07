"""Only mounted into the deterministic test container."""
import httpx
from chollometro.server import run
from tests.fixtures import response

run(httpx.MockTransport(response))
