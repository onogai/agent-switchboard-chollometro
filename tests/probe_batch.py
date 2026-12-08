"""One-off R2 evidence: standard GraphQL aliases using the existing provider."""
import asyncio
import json

import httpx

from chollometro.provider import BASE, HEADERS, Provider, ProviderError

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
    return ok


async def main():
    async with httpx.AsyncClient(headers=HEADERS, timeout=10, follow_redirects=True, max_redirects=5,
                                 event_hooks={"response": [report_response]}) as http:
        provider = Provider(http)
        deals = await provider.hot(15)
        ids = list(dict.fromkeys(str(d["threadId"]) for d in deals))
        if len(ids) < 2:
            raise RuntimeError("Not enough current IDs for probe")
        for size in (2, 5, 15):
            if len(ids) >= size and not await probe(provider, ids[:size]):
                return
        # Test a nullable/missing ID alongside a valid ID. Report separately;
        # existing strict R1 graphql() rejects any GraphQL errors by design.
        await probe(provider, [ids[0], "0"])
        try:
            more = await provider.hot(50)
        except ProviderError as exc:
            print("hot(50) unavailable:", exc)
            return
        ids = list(dict.fromkeys(str(d["threadId"]) for d in more))
        print("hot(50) returned", len(ids), "unique IDs")
        for size in (30, 50):
            if len(ids) >= size and not await probe(provider, ids[:size]):
                return


if __name__ == "__main__":
    asyncio.run(main())
