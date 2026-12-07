# R1 implementation notes
Baseline CR: revision 2, 5b9f48c. Fork: 7d928ba. 
SDK inspected: modelcontextprotocol/python-sdk v1.26.0, FastMCP constructor, tool(structured_output=False), custom_route, streamable_http_app and streamablehttp_client. Stateless JSON transport; wrap the ASGI router lifespan (rather than a per-MCP-session lifespan) to own one AsyncClient for the entire server. No I/O at import/discovery.
Risks: live GraphQL/session and HTML behavior, merchant redirects and Core schema normalization require empirical validation. SDK adds titles/defaults and an optional nullable minTemp schema; errors are MCP tool errors, not handwritten JSON-RPC errors. No output schema/structured content intended. Number input preserved; integral limits converted to integers for GraphQL.
