import html
import json

import httpx

DEAL = {"threadId": "123", "title": "Oferta | café", "url": "/ofertas/cafe-123",
        "price": None, "nextBestPrice": 20, "temperature": 42.5, "voucherCode": None,
        "isExpired": True, "commentCount": 1, "merchant": {"merchantName": "Tienda"}}
DETAIL = {**DEAL, "description": "<p>" + "x" * 550 + "</p>", "status": "Expired",
          "user": None, "publishedAt": 123456}
COMMENT = {"commentId": "9", "content": "<p>Hola | mundo</p>", "createdAt": "2026-01-01", "user": None}
SEARCH = {"id": "123", "title": DEAL["title"], "price": "N/A", "temperature": "43°",
          "merchant": "Tienda", "url": "https://www.chollometro.com/ofertas/cafe-123", "isExpired": True}
NODE = {"name": "ThreadMainListItemNormalizer", "props": {"thread": {**DEAL, "titleSlug": "cafe"}}}
HTML = '<div data-vue3="' + html.escape(json.dumps(NODE), quote=True) + '"></div>'


def response(request):
    path = request.url.path
    if path == "/":
        return httpx.Response(200, headers={"set-cookie": "xsrf_t=%22test%22; Path=/"}, text="home")
    if path == "/graphql":
        assert request.headers["x-xsrf-token"] == "test"
        assert "xsrf_t=" in request.headers["cookie"]
        body = json.loads(request.content)
        query, variables = body["query"], body["variables"]
        if "HottestWidget" in query:
            assert variables["filter"] == {}
            return httpx.Response(200, json={"data": {"hottestWidget": {"threads": [DEAL][:variables["limit"]]}}})
        if variables["threadId"]["eq"] == "error":
            return httpx.Response(503)
        if "getThread(" in query:
            return httpx.Response(200, json={"data": {"thread": DETAIL}})
        assert "GetThreadComments" in query
        return httpx.Response(200, json={"data": {"comments": {"items": [COMMENT][:variables["limit"]]}}})
    if path == "/search":
        assert request.url.params["page"] in ("1", "2")
        assert request.url.params["hide_expired"] in ("0", "1")
        return httpx.Response(200, text="" if request.url.params["q"] == "empty" else HTML + HTML)
    if path == "/visit/thread/123":
        return httpx.Response(302, headers={"location": "https://merchant.example/item?tag=affiliate&sku=12"})
    if request.url.host == "merchant.example":
        return httpx.Response(200)
    raise AssertionError(f"Unexpected provider request: {request.url}")
