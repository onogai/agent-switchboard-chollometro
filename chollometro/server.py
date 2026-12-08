"""Native FastMCP Streamable HTTP. Application lifespan owns one HTTP pool."""
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import httpx
import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field
from starlette.responses import JSONResponse

from .provider import HEADERS, MAX_DEALS, Provider, ProviderError
from .serialization import batch_json, comments_toon, deals_toon, detail_toon, json_text, search_toon

FORMAT = Annotated[Literal["json", "toon"], Field(description="Formato de salida ('json' o 'toon').")]
HOT_FORMAT = Annotated[Literal["json", "toon"], Field(description="Formato de serialización: 'json' estructurado o 'toon' ultra-compacto.")]
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True)


def create_app(transport=None):
    provider = None
    mcp = FastMCP("chollometro-mcp", host="0.0.0.0", port=8777,
                  stateless_http=True, json_response=True)

    @mcp.tool(annotations=READ_ONLY, structured_output=False)
    async def chollometro_hot_deals(
        limit: Annotated[float, Field(description="Número máximo de ofertas a retornar (por defecto 15).")] = 15,
        minTemp: Annotated[float | None, Field(description="Filtrar por temperatura mínima.")] = None,
        format: HOT_FORMAT = "toon",
    ) -> str:
        """Consulta las ofertas más destacadas y calientes en Chollometro ordenadas por temperatura."""
        deals = await provider.hot(int(limit) if float(limit).is_integer() else limit, minTemp)
        return json_text(deals) if format == "json" else deals_toon(deals)

    @mcp.tool(annotations=READ_ONLY, structured_output=False)
    async def chollometro_search_deals(
        query: Annotated[str, Field(description="Palabra clave o término de búsqueda (ej. 'rtx 4070', 'nintendo switch').")],
        page: Annotated[float, Field(description="Número de página a consultar.")] = 1,
        hideExpired: Annotated[bool, Field(description="Ocultar ofertas marcadas como caducadas o agotadas.")] = True,
        format: FORMAT = "toon",
    ) -> str:
        """Busca ofertas en Chollometro por palabra clave o producto."""
        items = await provider.search(query, page, hideExpired)
        return json_text(items) if format == "json" else search_toon(items, query)

    @mcp.tool(annotations=READ_ONLY, structured_output=False)
    async def chollometro_get_deal(
        threadId: Annotated[str, Field(description="ID del chollo en Chollometro (ej. '2048812').")],
        format: FORMAT = "toon",
    ) -> str:
        """Obtiene el detalle completo de un chollo incluyendo cupones, descripción y enlace."""
        deal = await provider.detail(threadId)
        if deal is None and format == "toon":
            raise ProviderError("Deal not found")
        return json_text(deal) if format == "json" else detail_toon(deal)

    @mcp.tool(annotations=READ_ONLY, structured_output=False)
    async def chollometro_get_deals(
        threadIds: Annotated[list[Annotated[str, Field(min_length=1)]],
                             Field(min_length=1, max_length=MAX_DEALS, description="IDs de los chollos (1–50).")],
    ) -> str:
        """Obtiene varios chollos en un JSON compacto con descripciones completas en texto plano.
        Conserva el orden; los chollos no disponibles incluyen un error individual."""
        return batch_json(await provider.batch_details(threadIds))

    @mcp.tool(annotations=READ_ONLY, structured_output=False)
    async def chollometro_clean_url(
        threadId: Annotated[str, Field(description="ID del chollo cuya URL de tienda se desea desenrollar.")],
    ) -> str:
        """Resuelve el enlace de salto de Chollometro a la tienda final purgando rastreadores y afiliados."""
        return await provider.merchant_url(threadId)

    @mcp.tool(annotations=READ_ONLY, structured_output=False)
    async def chollometro_get_comments(
        threadId: Annotated[str, Field(description="ID del chollo del que obtener comentarios (ej. '2051494').")],
        limit: Annotated[float, Field(description="Número máximo de comentarios a consultar (por defecto 20).")] = 20,
        format: FORMAT = "toon",
    ) -> str:
        """Lee los comentarios y opiniones de la comunidad de Chollometro sobre una oferta."""
        items = await provider.comments(threadId, int(limit) if float(limit).is_integer() else limit)
        return json_text(items) if format == "json" else comments_toon(items, threadId)

    @mcp.custom_route("/healthz", methods=["GET"])
    async def health(request):
        return JSONResponse({"status": "ok"})

    app = mcp.streamable_http_app()
    sdk_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app):
        nonlocal provider
        async with httpx.AsyncClient(headers=HEADERS, timeout=10, follow_redirects=True,
                                     max_redirects=5, transport=transport) as http:
            provider = Provider(http)
            try:
                async with sdk_lifespan(app) as state:
                    yield state
            finally:
                provider = None

    app.router.lifespan_context = lifespan
    return app


def run(transport=None):
    uvicorn.run(create_app(transport), host="0.0.0.0", port=8777, workers=1,
                lifespan="on", timeout_graceful_shutdown=5)


if __name__ == "__main__":
    run()
