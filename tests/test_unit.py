import asyncio
import json

import httpx
import pytest

from chollometro.provider import BASE, Provider, ProviderError, clean_url, parse_search
from chollometro.serialization import MAX_BATCH_CHARS, batch_json, comments_toon, deals_toon, detail_toon, json_text, search_toon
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


def test_batch_projection_and_bounds():
    deal = {**DETAIL, "threadId": "123", "price": 0, "temperature": 0,
            "nextBestPrice": None, "voucherCode": "", "isExpired": False,
            "merchant": None, "description": "<p>Uno &amp; dos</p><p>Tres<img src='secret'></p>"
            "<script>hidden</script><style>hidden</style><p>" + "ñ" * 4000 + "</p>"}
    result = json.loads(batch_json([deal]))["deals"][0]
    inline = {**deal, "description": "<p>Código: <strong>ABC</strong>123</p>"
              "<p>19<strong>,99</strong> €<br>Solo hoy</p><ul><li>Uno</li><li>Dos</li></ul>"}
    assert json.loads(batch_json([inline]))["deals"][0]["description"] == (
        "Código: ABC123 19,99 € Solo hoy Uno Dos")
    assert result == {"threadId": "123", "title": DETAIL["title"], "price": 0,
                      "nextBestPrice": None, "temperature": 0, "merchant": None,
                      "voucherCode": "", "isExpired": False, "url": BASE + DETAIL["url"],
                      "description": "Uno & dos Tres " + "ñ" * 4000}
    assert json.loads(batch_json([{**deal, "url": None, "description": None}]))["deals"][0]["url"] is None
    assert json.loads(batch_json([{**deal, "url": "https://other.example/item", "description": None}]))["deals"][0]["url"] is None
    assert json.loads(batch_json([{**deal, "description": None}]))["deals"][0]["description"] is None
    empty = {**deal, "description": ""}
    length = MAX_BATCH_CHARS - len(batch_json([empty]))
    assert len(batch_json([{**empty, "description": "ñ" * length}])) == MAX_BATCH_CHARS
    with pytest.raises(ProviderError, match="200000 characters"):
        batch_json([{**empty, "description": "ñ" * (length + 1)}])


def test_batch_provider():
    async def exercise():
        requests = []
        def handler(request):
            if request.url.path == "/graphql":
                requests.append(json.loads(request.content))
            return response(request)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            p = Provider(http)
            for invalid in ([], [""] , [" "], ["123"] * 51):
                with pytest.raises(ProviderError, match="1–50"):
                    await p.batch_details(invalid)
            assert not requests
            ids = ["123", "removed", "mismatch", "alias-error", "invalid", "missing", "123", "456"]
            items = await p.batch_details(ids)
            assert [item["threadId"] for item in items] == ids
            assert items[0] == items[6] == DETAIL
            assert all("error" in items[i] for i in (1, 2, 3, 4, 5))
            assert "private provider detail" not in str(items)
            assert items[-1]["title"] == DETAIL["title"]
            assert len(requests) == 1 and len(requests[0]["variables"]) == 7
            ids = [str(i) for i in range(1, 51)]
            items = await p.batch_details(ids)
            assert [item["threadId"] for item in items] == ids
            assert [len(r["variables"]) for r in requests] == [7, 30, 20]
            assert all("id0" in r["variables"] for r in requests)
            for bad in (["global"], ["missing"], ["123", "unscoped"]):
                with pytest.raises(ProviderError, match="GraphQL"):
                    await p.batch_details(bad)
            assert (await p.batch_details(["removed"])) == [{"threadId": "removed", "error": "Deal not found"}]
    asyncio.run(exercise())
