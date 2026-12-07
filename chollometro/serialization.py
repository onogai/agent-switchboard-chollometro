"""Legacy JSON and TOON text layout."""
import json
import re

from .provider import BASE, price, temperature


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2)


def text(value):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", value or "")).strip()


def title(deal):
    return deal["title"].replace("|", "/").strip() + (" [EXPIRADO]" if deal.get("isExpired") else "")


def merchant(deal):
    return (deal.get("merchant") or {}).get("merchantName") or "Online"


def url(deal):
    value = deal.get("url") or f"/ofertas/{deal['threadId']}"
    return value if value.startswith("http") else BASE + value


def deals_toon(deals):
    return "\n".join([f"[CHOLLOS]: count={len(deals)}"] + [
        "|".join((str(d["threadId"]), price(d.get("price")), temperature(d.get("temperature")),
                  merchant(d), d.get("voucherCode") or "-", title(d), url(d))) for d in deals
    ])


def search_toon(items, query):
    return "\n".join([f'[BUSQUEDA]: query="{query}" count={len(items)}'] + [
        "|".join((d["id"], d["price"], d["temperature"], d["merchant"], title(d), d["url"])) for d in items
    ])


def detail_toon(d):
    previous = price(d.get("nextBestPrice") or None)
    return "\n".join([
        f"[CHOLLO_DETALLE]: id={d['threadId']}",
        f"titulo: {d['title']}",
        f"precio: {price(d.get('price'))} (anterior: {previous})",
        f"temperatura: {temperature(d.get('temperature'))}",
        f"tienda: {merchant(d)}",
        f"cupon: {d.get('voucherCode') or '-'}",
        f"estado: {'EXPIRADO' if d.get('isExpired') else 'ACTIVO'}",
        f"comentarios: {d.get('commentCount') or 0}",
        f"url: {url(d)}",
        f"descripcion: {text(d.get('description'))[:500]}",
    ])


def comments_toon(items, thread_id):
    return "\n".join([f"[COMENTARIOS]: id={thread_id} count={len(items)}"] + [
        "|".join((str(c["commentId"]), (c.get("user") or {}).get("username") or "Anónimo",
                  c.get("createdAt") or "", text(c.get("content")).replace("|", "/"))) for c in items
    ])
