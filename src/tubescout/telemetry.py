import time

from fastmcp.server.middleware import Middleware

from tubescout.operations import metric


class Diagnostics(Middleware):
    async def on_call_tool(self, context, call_next):
        start = time.perf_counter()
        error = None
        try:
            result = await call_next(context)
            if getattr(result, "isError", False):
                error = "ToolError"
            return result
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            metric("mcp", context.message.name, start, error)
