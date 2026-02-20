import asyncio
import json
import logging
import pathlib

logger = logging.getLogger("aios.system.bus.ipc_client")

SOCKET_PATH = pathlib.Path("/tmp/aios_ipc.sock")


class IPCClient:
    """
    Lightweight Unix socket client for inter-layer communication.
    All layers talk to each other through this bus — not direct imports.
    This keeps layers independently restartable and testable.

    Usage:
        async with IPCClient() as client:
            result = await client.call("driver_oracle.generate_interface", {...})
    """

    def __init__(self):
        self._reader = None
        self._writer = None

    async def __aenter__(self):
        try:
            self._reader, self._writer = await asyncio.open_unix_connection(str(SOCKET_PATH))
        except FileNotFoundError:
            raise RuntimeError(f"AIOS IPC socket not found at {SOCKET_PATH}. Is the system bus running?")
        return self

    async def __aexit__(self, *args):
        if self._writer:
            self._writer.close()
            await self._writer.wait_closed()

    async def call(self, method: str, params: dict = None, timeout: float = 10.0) -> dict:
        """Send a JSON-RPC style call and await the response."""
        payload = json.dumps({"method": method, "params": params or {}}) + "\n"
        self._writer.write(payload.encode())
        await self._writer.drain()

        try:
            raw = await asyncio.wait_for(self._reader.readline(), timeout=timeout)
        except asyncio.TimeoutError:
            return {"error": f"IPC call '{method}' timed out after {timeout}s"}

        try:
            return json.loads(raw.decode())
        except json.JSONDecodeError:
            return {"error": "Malformed response from IPC server"}


class IPCServer:
    """
    The AIOS system bus server. Listens on Unix socket and routes
    method calls to registered handlers from all layers.
    """

    def __init__(self):
        self._handlers = {}

    def register(self, method: str, handler):
        """Register a handler for a method name (e.g., 'driver_oracle.generate_interface')."""
        self._handlers[method] = handler
        logger.info(f"[BUS] Registered handler for: {method}")

    async def start(self):
        """Start the IPC server on the shared Unix socket."""
        if SOCKET_PATH.exists():
            SOCKET_PATH.unlink()

        server = await asyncio.start_unix_server(self._handle_connection, str(SOCKET_PATH))
        logger.info(f"[BUS] AIOS IPC Server listening on {SOCKET_PATH}")
        async with server:
            await server.serve_forever()

    async def _handle_connection(self, reader, writer):
        peer = writer.get_extra_info("peername", "unknown")
        try:
            async for line in reader:
                try:
                    request = json.loads(line.decode())
                    method = request.get("method")
                    params = request.get("params", {})

                    if method not in self._handlers:
                        response = {"error": f"Unknown method '{method}'"}
                    else:
                        result = await self._handlers[method](params)
                        response = result if isinstance(result, dict) else {"result": result}

                except json.JSONDecodeError:
                    response = {"error": "Malformed JSON request"}
                except Exception as e:
                    logger.exception(f"[BUS] Handler error for method: {method}")
                    response = {"error": str(e)}

                writer.write((json.dumps(response) + "\n").encode())
                await writer.drain()
        finally:
            writer.close()
