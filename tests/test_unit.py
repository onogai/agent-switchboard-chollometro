import asyncio
import json

import httpx
import pytest

from chollometro.provider import BASE, Provider, ProviderError, clean_url, parse_search
from chollometro.serialization import comments_toon, deals_toon, detail_toon, json_text, search_toon
from tests.fixtures import COMMENT, DEAL, DETAIL, HTML, SEARCH, response


def test_search_parsing():
    assert parse_search(HTML + HTML) == [SEARCH]
    assert parse_search("") == []
    fallback = '<article id="thread_42" class="is-expired"><a class="thread-title" href="/offer">Deal</a><span class="thread-price">0€</span></article>'
    assert parse_search(fallback) == [{"id": "42", "title": "Deal", "url": "/offer", "price": "0€",
                                      "temperature": "0°", "merchant": "Desconocido", "isExpired": True}]


def test_serialization():
    assert json.loads(json_text(DETAIL)) == DETAIL
    assert deals_toon([DEAL]) == "[CHOLLOS]: count=1\n123|N/A|43°|Tienda|-|Oferta / café [EXPIRADO]|" + BASE + DEAL["url"]
    assert search_toon([SEARCH], "café") == '[BUSQUEDA]: query="café" count=1\n123|N/A|43°|Tienda|Oferta / café [EXPIRADO]|' + SEARCH["url"]
    assert detail_toon(DETAIL).endswith("descripcion: " + "x" * 500)
    assert "estado: EXPIRADO" in detail_toon(DETAIL)
    assert comments_toon([COMMENT], "123") == "[COMENTARIOS]: id=123 count=1\n9|Anónimo|2026-01-01|Hola / mundo"
    assert clean_url("https://a.example/?url=https%3A%2F%2Fb.example%2Fitem%3Ftag%3Dx%26sku%3D1") == "https://b.example/item?sku=1"


def test_provider():
    async def exercise():
        requests = []
        async def handler(request):
            requests.append(request)
            await asyncio.sleep(0)
            return response(request)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True, timeout=10) as http:
            p = Provider(http)
            assert requests == []
            assert await asyncio.gather(p.hot(), p.detail("123"), p.comments("123")) == [[DEAL], DETAIL, [COMMENT]]
            assert sum(r.url.path == "/" for r in requests) == 1
            assert await p.hot(15, 50) == []
            assert await p.comments("123", 0) == []
            assert await p.search("café", 2, False) == [SEARCH]
            assert requests[-1].url.params == httpx.QueryParams("q=caf%C3%A9&page=2&hide_expired=0")
            assert await p.merchant_url("123") == "https://merchant.example/item?sku=12"
            assert await p.detail("removed") is None
            for ident in ("missing", "invalid"):
                with pytest.raises(ProviderError, match="Invalid deal response"):
                    await p.detail(ident)
            with pytest.raises(ProviderError, match=r"www\.chollometro\.com HTTP 503"):
                await p.detail("error")
            with pytest.raises(ProviderError, match=r"^merchant\.example HTTP 403$"):
                await p.merchant_url("blocked")
            assert await p.merchant_url("location") == "https://shop.example/item?sku=12"
        assert http.is_closed
    asyncio.run(exercise())


def test_initialization_failure_can_retry():
    async def exercise():
        count = 0
        async def handler(request):
            nonlocal count
            if request.url.path == "/":
                count += 1
                if count == 1:
                    raise httpx.ReadTimeout("timeout", request=request)
            return response(request)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            p = Provider(http)
            with pytest.raises(ProviderError, match="ReadTimeout"):
                await p.hot()
            assert await p.hot() == [DEAL]
            assert count == 2
    asyncio.run(exercise())


def test_graphql_error():
    async def exercise():
        def handler(request):
            if request.url.path == "/":
                return response(request)
            return httpx.Response(200, json={"errors": [{"message": "failure"}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            with pytest.raises(ProviderError, match="GraphQL"):
                await Provider(http).hot()
    asyncio.run(exercise())
