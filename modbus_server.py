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

# Number of addresses allocated for each memory table.
NUM_REGISTERS = 257


class ModbusServerManager:
    """Manages a Modbus TCP server running in a dedicated background thread.

    The server is strictly passive: it only responds to Modbus TCP requests
    from remote clients and keeps its internal data-store synchronised with
    the GUI through the get_*/set_* helper methods.
    """

    def __init__(self):
        # Queue used to pass log messages to the GUI (thread-safe).
        self.log_queue: queue.Queue = queue.Queue()

        self._context: ModbusServerContext | None = None
        self._server: ModbusTcpServer | None = None
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self.is_running: bool = False

        self._create_context()
        self._setup_logging()

    # ── Initialisation ────────────────────────────────────────────────────────

    def _create_context(self) -> None:
        """Build fresh Modbus data-store blocks and wrap them in a context."""
        co = ModbusSequentialDataBlock(0, [False] * NUM_REGISTERS)  # Coils
        di = ModbusSequentialDataBlock(0, [False] * NUM_REGISTERS)  # Discrete Inputs
        hr = ModbusSequentialDataBlock(0, [0] * NUM_REGISTERS)      # Holding Registers
        ir = ModbusSequentialDataBlock(0, [0] * NUM_REGISTERS)      # Input Registers

        device = ModbusDeviceContext(co=co, di=di, hr=hr, ir=ir)
        self._context = ModbusServerContext(devices=device, single=True)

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

    def start(self, host: str = '0.0.0.0', port: int = 502) -> None:
        """Start the Modbus TCP server in a background daemon thread.

        Args:
            host: IP address to listen on (default: all interfaces).
            port: TCP port (default: 502; use 5020+ to avoid admin rights).
        """
        if self.is_running:
            return  # Prevent duplicate starts
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._run_loop,
            args=(host, port),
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

    # ── Coils (function code 1) — Booleans, R/W ──────────────────────────────

    def get_coils(self, start: int, count: int) -> list:
        """Return *count* coil values starting at address *start*."""
        return list(self._context[0x00].getValues(1, start, count))

    def set_coils(self, start: int, values: list) -> None:
        """Write boolean *values* into the coil table from address *start*."""
        self._context[0x00].setValues(1, start, values)

    # ── Discrete Inputs (function code 2) — Booleans, RO for clients ─────────

    def get_discrete_inputs(self, start: int, count: int) -> list:
        """Return *count* discrete-input values starting at address *start*."""
        return list(self._context[0x00].getValues(2, start, count))

    def set_discrete_inputs(self, start: int, values: list) -> None:
        """Write boolean *values* into the discrete-input table (GUI only)."""
        self._context[0x00].setValues(2, start, values)

    # ── Holding Registers (function code 3) — 16-bit words, R/W ─────────────

    def get_holding_registers(self, start: int, count: int) -> list:
        """Return *count* holding-register values starting at address *start*."""
        return list(self._context[0x00].getValues(3, start, count))

    def set_holding_registers(self, start: int, values: list) -> None:
        """Write 16-bit integer *values* into the holding-register table."""
        self._context[0x00].setValues(3, start, values)

    # ── Input Registers (function code 4) — 16-bit words, RO for clients ─────

    def get_input_registers(self, start: int, count: int) -> list:
        """Return *count* input-register values starting at address *start*."""
        return list(self._context[0x00].getValues(4, start, count))

    def set_input_registers(self, start: int, values: list) -> None:
        """Write 16-bit integer *values* into the input-register table (GUI only)."""
        self._context[0x00].setValues(4, start, values)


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
