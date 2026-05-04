"""
modbus_server.py
~~~~~~~~~~~~~~~~
Wraps a pymodbus 3.x ModbusTcpServer inside a background thread so the
asyncio event-loop never blocks the GUI thread.

All four standard Modbus memory tables are exposed through a simple
get/set API that is safe to call from any thread.
"""

import asyncio
import logging
import queue
import threading

from pymodbus.datastore import (
    ModbusDeviceContext,
    ModbusSequentialDataBlock,
    ModbusServerContext,
)
from pymodbus.server import ModbusTcpServer


class ModbusServerManager:
    """Manages a Modbus TCP server running in a dedicated background thread.

    The server is strictly passive: it only responds to Modbus TCP requests
    from remote clients and keeps its internal data-store synchronised with
    the GUI through the get_*/set_* helper methods.

    Configuration (unit_id, start_address, quantity) is applied at start()
    time and persists until stop() resets the context.
    """

    def __init__(self):
        # Queue used to pass log messages to the GUI (thread-safe).
        self.log_queue: queue.Queue = queue.Queue()

        self._context: ModbusServerContext | None = None
        self._server: ModbusTcpServer | None = None
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self.is_running: bool = False

        # Default configuration
        self._unit_id: int = 1
        self._start_address: int = 0
        self._quantity: int = 64

        self._create_context()
        self._setup_logging()

    # ── Initialisation ────────────────────────────────────────────────────────

    def _create_context(self) -> None:
        """Build fresh Modbus data-store blocks using the current configuration.

        Allocates quantity+2 slots per table: +1 for pymodbus 3.12.x internal
        address offset, +1 extra so a 32-bit read at the last configured address
        can fetch two consecutive words without going out of bounds.
        """
        n = self._quantity + 2  # +1 pymodbus offset, +1 32-bit lookahead guard
        addr = self._start_address

        co = ModbusSequentialDataBlock(addr, [False] * n)  # Coils
        di = ModbusSequentialDataBlock(addr, [False] * n)  # Discrete Inputs
        hr = ModbusSequentialDataBlock(addr, [0] * n)      # Holding Registers
        ir = ModbusSequentialDataBlock(addr, [0] * n)      # Input Registers

        device = ModbusDeviceContext(co=co, di=di, hr=hr, ir=ir)
        # single=False: only respond to requests addressed to self._unit_id.
        self._context = ModbusServerContext(devices={self._unit_id: device}, single=False)

    def _setup_logging(self) -> None:
        """Attach a queue-based log handler to the pymodbus logger.

        Replaces any existing _QueueLogHandler so that a new instance of
        ModbusServerManager always has its own queue connected, even when
        multiple instances are created in the same process.
        """
        handler = _QueueLogHandler(self.log_queue)
        handler.setFormatter(logging.Formatter('[%(levelname)s] %(message)s'))

        logger = logging.getLogger('pymodbus')
        # Remove any existing QueueLogHandler before adding the new one
        logger.handlers = [h for h in logger.handlers if not isinstance(h, _QueueLogHandler)]
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)

    # ── Server lifecycle ──────────────────────────────────────────────────────

    def start(
        self,
        host: str = '0.0.0.0',
        port: int = 502,
        unit_id: int = 1,
        start_address: int = 0,
        quantity: int = 64,
    ) -> None:
        """Start the Modbus TCP server in a background daemon thread.

        Args:
            host:          IP address to listen on ('' or '0.0.0.0' = all interfaces).
            port:          TCP port (use 5020+ to avoid admin rights on Windows).
            unit_id:       Modbus slave identifier the server responds to (1..247).
            start_address: First Modbus address in the data-store.
            quantity:      Number of addresses in the data-store.
        """
        if self.is_running:
            return  # Prevent duplicate starts

        # Apply new configuration and rebuild the data-store.
        self._unit_id = unit_id
        self._start_address = start_address
        self._quantity = quantity
        self._create_context()

        # Use '' as alias for 0.0.0.0 (all interfaces) to avoid bind errors.
        bind_host = host if host else '0.0.0.0'

        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._run_loop,
            args=(bind_host, port),
            daemon=True,  # Thread exits automatically when the main program ends.
        )
        self._thread.start()
        self.is_running = True

    def _run_loop(self, host: str, port: int) -> None:
        """Entry point executed inside the background thread."""
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._serve(host, port))

    async def _serve(self, host: str, port: int) -> None:
        """Async coroutine that creates and runs the ModbusTcpServer."""
        self._server = ModbusTcpServer(
            context=self._context,
            address=(host, port),
        )
        await self._server.serve_forever()

    def stop(self) -> None:
        """Stop the Modbus TCP server and reset the data-store to zeros.

        After calling stop() the manager can be restarted via start().
        Note: the data-store is cleared (reset to zeros/False) on every stop
        so that a subsequent start() always begins with clean state.
        """
        if self._server and self._loop and self._loop.is_running():
            future = asyncio.run_coroutine_threadsafe(
                self._server.shutdown(), self._loop
            )
            try:
                future.result(timeout=5)
            except Exception:
                # If shutdown times out or raises, we still mark as stopped.
                pass

        self.is_running = False
        # Reset the data-store so a subsequent start() begins with clean state.
        self._create_context()

    # ── Internal context accessor ─────────────────────────────────────────────

    @property
    def _device(self):
        """Return the ModbusDeviceContext for the configured unit ID."""
        return self._context[self._unit_id]

    def _safe_read(self, fc: int, start: int, count: int, default) -> list:
        """Read *count* values from function-code table *fc*, returning a safe list.

        If pymodbus returns an ExcCodes error (out-of-bounds or other fault)
        instead of an iterable, fall back to a list of *default* values so the
        GUI never receives a non-iterable and crashes.
        """
        try:
            result = self._device.getValues(fc, start, count)
            values = list(result)
            if len(values) == count:
                return values
        except TypeError:
            pass
        return [default] * count

    # ── Coils (function code 1) — Booleans, R/W ──────────────────────────────

    def get_coils(self, start: int, count: int) -> list:
        """Return *count* coil values starting at address *start*."""
        return self._safe_read(1, start, count, False)

    def set_coils(self, start: int, values: list) -> None:
        """Write boolean *values* into the coil table from address *start*."""
        self._device.setValues(1, start, values)

    # ── Discrete Inputs (function code 2) — Booleans, RO for clients ─────────

    def get_discrete_inputs(self, start: int, count: int) -> list:
        """Return *count* discrete-input values starting at address *start*."""
        return self._safe_read(2, start, count, False)

    def set_discrete_inputs(self, start: int, values: list) -> None:
        """Write boolean *values* into the discrete-input table (GUI only)."""
        self._device.setValues(2, start, values)

    # ── Holding Registers (function code 3) — 16-bit words, R/W ─────────────

    def get_holding_registers(self, start: int, count: int) -> list:
        """Return *count* holding-register values starting at address *start*."""
        return self._safe_read(3, start, count, 0)

    def set_holding_registers(self, start: int, values: list) -> None:
        """Write 16-bit integer *values* into the holding-register table."""
        self._device.setValues(3, start, values)

    # ── Input Registers (function code 4) — 16-bit words, RO for clients ─────

    def get_input_registers(self, start: int, count: int) -> list:
        """Return *count* input-register values starting at address *start*."""
        return self._safe_read(4, start, count, 0)

    def set_input_registers(self, start: int, values: list) -> None:
        """Write 16-bit integer *values* into the input-register table (GUI only)."""
        self._device.setValues(4, start, values)


# ── Internal helper ───────────────────────────────────────────────────────────

class _QueueLogHandler(logging.Handler):
    """Custom logging handler that posts formatted records to a Queue.

    This allows the GUI thread to drain the queue and display log messages
    without any cross-thread Tkinter/Qt calls from the asyncio thread.
    """

    def __init__(self, log_queue: queue.Queue):
        super().__init__()
        self._q = log_queue

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._q.put_nowait(self.format(record))
        except Exception:
            # Never let logging errors propagate into the server loop.
            pass
