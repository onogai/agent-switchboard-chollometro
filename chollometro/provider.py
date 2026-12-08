"""Anonymous Chollometro provider; no dependency on MCP."""
import asyncio
import json
import math
import re
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit

import httpx
from bs4 import BeautifulSoup

BASE = "https://www.chollometro.com"
HEADERS = {
    "user-agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "accept-language": "es-ES,es;q=0.9",
}
HTML = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
COMMON = """
    threadId title url price nextBestPrice temperature voucherCode isExpired
    commentCount merchant { merchantName merchantPageUrl }
"""
HOT = "query HottestWidget($filter: ThreadFilter!, $limit: Int) { hottestWidget(filter: $filter, limit: $limit) { threads {" + COMMON + " mainImage { path name } } } }"
DETAIL = "query getThread($threadId: IDFilter!) { thread(threadId: $threadId) {" + COMMON + " description status shareCount publishedAt user { username } } }"
COMMENTS = """query GetThreadComments($threadId: IDFilter!, $limit: Int) {
    comments(filter: { threadId: $threadId }, limit: $limit) {
        items { commentId content createdAt user { username } }
    }
}"""
BATCH_SIZE = 30
MAX_DEALS = 50
BATCH_FIELDS = "threadId title url price nextBestPrice temperature voucherCode isExpired merchant { merchantName } description"
TRACKING = set("tag ascsubtag smid ref ref_ affid click_id utm_source utm_medium utm_campaign utm_content utm_term fbclid gclid".split())


class ProviderError(RuntimeError):
    pass


def number(value):
    """Match JS rendering of integer-valued numbers."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def price(value):
    return "N/A" if value is None else number(value) + "€"


def temperature(value):
    return str(math.floor((value or 0) + 0.5)) + "°"


def parse_search(html):
    soup = BeautifulSoup(html, "html.parser")
    results = []
    seen = set()
    for element in soup.select("[data-vue3]"):
        try:
            data = json.loads(element["data-vue3"])
            if data.get("name") != "ThreadMainListItemNormalizer":
                continue
            t = data["props"]["thread"]
            ident = str(t.get("threadId") or "")
            if not ident or ident in seen:
                continue
            results.append({
                "id": ident, "title": t.get("title") or "Sin título",
                "price": price(t.get("price")),
                "temperature": temperature(t.get("temperature")),
                "merchant": (t.get("merchant") or {}).get("merchantName") or t.get("linkHost") or "Online",
                "url": f"{BASE}/ofertas/{t.get('titleSlug') or ident}-{ident}",
                "isExpired": bool(t.get("isExpired")),
            })
            seen.add(ident)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            continue
    if results:
        return results

    def content(node, selector, fallback):
        element = node.select_one(selector)
        return (element.get_text().strip() if element else "") or fallback

    for article in soup.select('article[id^="thread_"]'):
        match = re.match(r"thread_(\d+)", article["id"])
        if not match:
            continue
        ident = match[1]
        link = article.select_one("a.thread-title, a.cept-tt")
        results.append({
            "id": ident,
            "title": ((link.get("title") or link.get_text()) if link else "").strip(),
            "price": content(article, ".thread-price", "N/A"),
            "temperature": content(article, ".cept-vote-temp", "0°"),
            "merchant": content(article, ".cept-merchant-link, .text--color-charcoal", "Desconocido"),
            "url": (link.get("href") if link else None) or f"{BASE}/ofertas/{ident}",
            "isExpired": "is-expired" in article.get("class", []),
        })
    return results


def clean_url(raw):
    try:
        # Nested URLs shrink with each decode; cap pathological input.
        for _ in range(10):
            parsed = urlsplit(raw)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                return raw
            pairs = parse_qsl(parsed.query, keep_blank_values=True)
            params = {}
            for key, value in pairs:
                params.setdefault(key, value)
            nested = next((params[k] for k in ("url", "dest", "target", "redirect", "destination")
                           if params.get(k, "").startswith(("http://", "https://"))), None)
            if nested is None:
                return urlunsplit((parsed.scheme, parsed.netloc, parsed.path or "/",
                                   urlencode([(k, v) for k, v in pairs if k not in TRACKING]), parsed.fragment))
            raw = unquote(nested)
    except ValueError:
        pass
    return raw


class Provider:
    def __init__(self, http: httpx.AsyncClient):
        self.http = http
        self._session_lock = asyncio.Lock()
        self._xsrf = None

    async def request(self, method, url, **kwargs):
        try:
            response = await self.http.request(method, url, **kwargs)
            response.raise_for_status()
            return response
        except httpx.HTTPStatusError as exc:
            raise ProviderError(f"{exc.response.url.host} HTTP {exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            raise ProviderError(f"Chollometro request failed: {type(exc).__name__}") from exc

    async def init_session(self):
        if self._xsrf:
            return
        async with self._session_lock:
            if self._xsrf:
                return
            await self.request("GET", BASE, headers={"accept": HTML})
            token = next((c.value for c in self.http.cookies.jar
                          if c.name == "xsrf_t" and c.domain.lstrip(".") in ("www.chollometro.com", "chollometro.com")), "")
            self._xsrf = unquote(token).replace('"', "")

    async def _graphql_response(self, query, variables):
        await self.init_session()
        response = await self.request("POST", BASE + "/graphql", json={"query": query, "variables": variables},
                                      headers={"accept": "application/json, text/plain, */*",
                                               "x-requested-with": "XMLHttpRequest",
                                               "x-xsrf-token": self._xsrf,
                                               "origin": BASE, "referer": BASE + "/",
                                               "sec-fetch-dest": "empty", "sec-fetch-mode": "cors",
                                               "sec-fetch-site": "same-origin"})
        try:
            body = response.json()
        except ValueError as exc:
            raise ProviderError("Invalid GraphQL JSON response") from exc
        if not isinstance(body, dict) or not isinstance(body.get("data"), dict):
            raise ProviderError("GraphQL returned errors or no data")
        return body

    async def graphql(self, query, variables):
        body = await self._graphql_response(query, variables)
        if body.get("errors"):
            raise ProviderError("GraphQL returned errors or no data")
        return body["data"]

    async def hot(self, limit=15, min_temp=None):
        data = await self.graphql(HOT, {"filter": {}, "limit": limit})
        deals = data["hottestWidget"]["threads"]
        if not isinstance(deals, list):
            raise ProviderError("Invalid hot deals response")
        return [d for d in deals if (d.get("temperature") or 0) >= min_temp] if min_temp else deals

    async def detail(self, thread_id):
        data = await self.graphql(DETAIL, {"threadId": {"eq": thread_id}})
        deal = data.get("thread")
        if "thread" not in data or (deal is not None and not isinstance(deal, dict)):
            raise ProviderError("Invalid deal response")
        return deal

    async def batch_details(self, thread_ids):
        """One or two sequential alias queries, preserving request order."""
        if not 1 <= len(thread_ids) <= MAX_DEALS or any(not ident.strip() for ident in thread_ids):
            raise ProviderError(f"Supply 1–{MAX_DEALS} nonempty thread IDs")
        unique = list(dict.fromkeys(thread_ids))
        results = {}
        for start in range(0, len(unique), BATCH_SIZE):
            ids = unique[start:start + BATCH_SIZE]
            variables = {f"id{i}": {"eq": ident} for i, ident in enumerate(ids)}
            declarations = ", ".join(f"$id{i}: IDFilter!" for i in range(len(ids)))
            aliases = {f"d{i}": ident for i, ident in enumerate(ids)}
            fields = " ".join(f"{alias}: thread(threadId: $id{i}) {{ {BATCH_FIELDS} }}"
                              for i, alias in enumerate(aliases))
            body = await self._graphql_response(f"query BatchDetails({declarations}) {{ {fields} }}", variables)
            data = body["data"]
            failed = set()
            errors = body.get("errors") or []
            if not isinstance(errors, list):
                raise ProviderError("Invalid GraphQL batch errors")
            for error in errors:
                path = error.get("path") if isinstance(error, dict) else None
                if not isinstance(path, list) or not path or not isinstance(path[0], str) or path[0] not in aliases:
                    raise ProviderError("GraphQL batch query failed")
                failed.add(path[0])
            if not any(alias in data for alias in aliases):
                raise ProviderError("Invalid GraphQL batch response")
            for alias, ident in aliases.items():
                deal = data.get(alias)
                if alias in failed:
                    results[ident] = {"threadId": ident, "error": "Provider error for deal"}
                elif alias not in data:
                    results[ident] = {"threadId": ident, "error": "Missing deal response"}
                elif deal is None:
                    results[ident] = {"threadId": ident, "error": "Deal not found"}
                elif not isinstance(deal, dict) or str(deal.get("threadId")) != ident:
                    results[ident] = {"threadId": ident, "error": "Invalid or mismatched deal response"}
                else:
                    results[ident] = deal
        return [results[ident] for ident in thread_ids]

    async def comments(self, thread_id, limit=20):
        data = await self.graphql(COMMENTS, {"threadId": {"eq": thread_id}, "limit": limit})
        items = data["comments"]["items"]
        if not isinstance(items, list):
            raise ProviderError("Invalid comments response")
        return items

    async def search(self, query, page=1, hide_expired=True):
        response = await self.request("GET", BASE + "/search", params={
            "q": query, "page": number(page or 1), "hide_expired": int(hide_expired),
        }, headers={"accept": HTML})
        return parse_search(response.text)

    async def merchant_url(self, thread_id):
        try:
            response = await self.request("GET", BASE + "/visit/thread/" + quote(thread_id, safe=""))
        except ProviderError as exc:
            cause = exc.__cause__
            if isinstance(cause, httpx.HTTPStatusError):
                location = cause.response.headers.get("location")
                if location:
                    return clean_url(location)
            raise
        return clean_url(str(response.url))
