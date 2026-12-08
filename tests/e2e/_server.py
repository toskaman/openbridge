"""Run a local HTTP server in a daemon thread for an E2E script."""
import threading
from contextlib import contextmanager


@contextmanager
def running(server):
    """Serve ``server`` for the duration of the block, then shut it down."""
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield server
    finally:
        try:
            server.shutdown()
        finally:
            try:
                server.server_close()
            finally:
                worker.join(timeout=5)
