"""One-off R2 evidence: standard GraphQL aliases using the existing provider."""
import asyncio
import json

import httpx
from bs4 import BeautifulSoup

from chollometro.provider import HEADERS, Provider, ProviderError

FIELDS = "threadId title url price nextBestPrice temperature voucherCode isExpired merchant { merchantName } description"


async def report_response(response):
    if response.request.url.path != "/graphql":
        return
    await response.aread()
    try:
        body = response.json()
        errors = body.get("errors") or []
        print("GraphQL", response.status_code, "keys", list((body.get("data") or {}).keys()),
              "errors", json.dumps([{"path": e.get("path"), "message": str(e.get("message", ""))[:200]}
                                     for e in errors]))
    except (ValueError, AttributeError, TypeError):
        print("GraphQL", response.status_code, "non-JSON or unexpected response")


async def probe(provider, ids):
    variables = {f"id{i}": {"eq": ident} for i, ident in enumerate(ids)}
    declarations = ", ".join(f"$id{i}: IDFilter!" for i in range(len(ids)))
    fields = " ".join(f"d{i}: thread(threadId: $id{i}) {{ {FIELDS} }}" for i in range(len(ids)))
    query = f"query BatchProbe({declarations}) {{ {fields} }}"
    try:
        data = await provider.graphql(query, variables)
    except ProviderError as exc:
        print(f"aliases={len(ids)} FAIL: {exc}")
        return False
    ok = all(isinstance(data.get(f"d{i}"), dict) and str(data[f"d{i}"].get("threadId")) == ident
             for i, ident in enumerate(ids))
    print(f"aliases={len(ids)} {'PASS' if ok else 'FAIL'} chars={len(json.dumps(data, ensure_ascii=False))}")
    for i, ident in enumerate(ids):
        item = data.get(f"d{i}")
        if not isinstance(item, dict) or str(item.get("threadId")) != ident:
            print("mismatch", ident, "returned", item.get("threadId") if isinstance(item, dict) else type(item).__name__)
    cleaned = {}
    for key, item in data.items():
        if isinstance(item, dict):
            item = dict(item)
            if isinstance(item.get("description"), str):
                soup = BeautifulSoup(item["description"], "html.parser")
                for tag in soup(["script", "style"]):
                    tag.decompose()
                item["description"] = " ".join(soup.get_text(" ", strip=True).split())
        cleaned[key] = item
    print("approximate compact cleaned characters", len(json.dumps(cleaned, ensure_ascii=False, separators=(",", ":"))))
    return ok


async def main():
    async with httpx.AsyncClient(headers=HEADERS, timeout=10, follow_redirects=True, max_redirects=5,
                                 event_hooks={"response": [report_response]}) as http:
        provider = Provider(http)
        deals = await provider.hot(50)
        ids = list(dict.fromkeys(str(d["threadId"]) for d in deals))
        print("hot(50) returned", len(ids), "unique IDs")
        if not ids:
            raise RuntimeError("No current IDs")
        # A clearly out-of-range positive ID; no assumption about null/error.
        await probe(provider, [ids[0], "999999999"])
        for page in (1, 2):
            if len(ids) >= 50:
                break
            try:
                search = await provider.search("portátil", page)
            except ProviderError as exc:
                print("Search unavailable:", exc)
                break
            ids = list(dict.fromkeys(ids + [d["id"] for d in search]))
        print("Distinct current IDs available", len(ids))
        for size in (30, 50):
            if len(ids) >= size and not await probe(provider, ids[:size]):
                break



if __name__ == "__main__":
    asyncio.run(main())
