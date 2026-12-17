"""Start a service with uvicorn, and exit 0 after a clean shutdown on SIGTERM.

Why not plain `uvicorn`: after its graceful shutdown, uvicorn re-sends the signal it caught
to its own process (`signal.raise_signal`) so the exit looks like "killed by SIGTERM". In
our pods that call is refused: the containerd AppArmor profile on Ubuntu 26.04 denies a
process signalling itself (the same denial Postgres hit in M4 step 5), so the process dies
with PermissionError, exit code 1, and Kubernetes shows every stopped pod as `Error`.
Here the shutdown is the same (requests drained, lifespan shutdown run), but a shutdown
asked for by a signal ends with exit code 0: Kubernetes shows `Completed`.

Usage (Dockerfile): python -m agentbazaar_common.serve app.main:create_app --port 8000
"""

import argparse
import contextlib
import sys
from collections.abc import Generator

import uvicorn


class GracefulServer(uvicorn.Server):
    @contextlib.contextmanager
    def capture_signals(self) -> Generator[None, None, None]:
        with super().capture_signals():
            yield
            # handled: shutdown is complete, do not re-raise the signal on exit
            self._captured_signals.clear()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run an app factory with uvicorn.")
    parser.add_argument("factory", help="import path of the app factory, e.g. app.main:create_app")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    config = uvicorn.Config(args.factory, factory=True, host=args.host, port=args.port)
    server = GracefulServer(config)
    server.run()
    if not server.started:
        sys.exit(3)  # same code as uvicorn when the app fails to start


if __name__ == "__main__":
    main()
