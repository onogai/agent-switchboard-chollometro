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
        if "BatchDetails" in query:
            assert len(variables) <= 30
            data, errors = {}, []
            for i, (name, value) in enumerate(variables.items()):
                assert name == f"id{i}" and f"d{i}: thread(threadId: $id{i})" in query
                ident = value["eq"]
                alias = f"d{i}"
                if ident == "global":
                    return httpx.Response(200, json={"data": None, "errors": [{"message": "query failed"}]})
                if ident == "missing":
                    continue
                if ident == "alias-error":
                    data[alias] = None
                    errors.append({"path": [alias, "description"], "message": "private provider detail"})
                elif ident == "removed":
                    data[alias] = None
                elif ident == "invalid":
                    data[alias] = []
                elif ident == "mismatch":
                    data[alias] = DETAIL
                elif ident == "huge":
                    data[alias] = {**DETAIL, "threadId": ident, "description": "x" * 200001}
                else:
                    data[alias] = {**DETAIL, "threadId": ident}
            if "unscoped" in [v["eq"] for v in variables.values()]:
                errors.append({"message": "query failed"})
            return httpx.Response(200, json={"data": data, "errors": errors})
        if "HottestWidget" in query:
            assert variables["filter"] == {}
            return httpx.Response(200, json={"data": {"hottestWidget": {"threads": [DEAL][:variables["limit"]]}}})
        if variables["threadId"]["eq"] == "error":
            return httpx.Response(503)
        if "getThread(" in query:
            ident = variables["threadId"]["eq"]
            data = {} if ident == "missing" else {"thread": None if ident == "removed" else [] if ident == "invalid" else DETAIL}
            return httpx.Response(200, json={"data": data})
        assert "GetThreadComments" in query
        return httpx.Response(200, json={"data": {"comments": {"items": [COMMENT][:variables["limit"]]}}})
    if path == "/search":
        assert request.url.params["page"] in ("1", "2")
        assert request.url.params["hide_expired"] in ("0", "1")
        return httpx.Response(200, text="" if request.url.params["q"] == "empty" else HTML + HTML)
    if path == "/visit/thread/123":
        return httpx.Response(302, headers={"location": "https://merchant.example/item?tag=affiliate&sku=12"})
    if path == "/visit/thread/upstream-blocked":
        return httpx.Response(403)
    if path == "/visit/thread/blocked":
        return httpx.Response(302, headers={"location": "https://merchant.example/blocked?tag=affiliate"})
    if path == "/visit/thread/location":
        return httpx.Response(302, headers={"location": "https://merchant.example/location"})
    if request.url.host == "merchant.example":
        if path == "/blocked":
            return httpx.Response(403)
        if path == "/location":
            return httpx.Response(403, headers={"location": "https://shop.example/item?tag=affiliate&sku=12"})
        return httpx.Response(200)
    raise AssertionError(f"Unexpected provider request: {request.url}")
