"""Run the private synthetic target and the public loopback API together."""

import os
import signal
import subprocess
import sys
import time


def interrupt(_signal, _frame):
    raise KeyboardInterrupt


def main():
    signal.signal(signal.SIGTERM, interrupt)
    demo_port = os.getenv("SENTINEL_DEMO_PORT", "8101")
    api_port = os.getenv("SENTINEL_API_PORT", "8100")
    demo_url = f"http://127.0.0.1:{demo_port}"
    environment = {**os.environ, "DEMO_URL": demo_url, "DEMO_SELF_URL": demo_url}
    workers = []
    try:
        for module, port in (
            ("services.demo.main:app", demo_port),
            ("apps.api.main:app", api_port),
        ):
            workers.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        module,
                        "--host",
                        "127.0.0.1",
                        "--port",
                        port,
                        "--log-level",
                        "warning",
                    ],
                    env=environment,
                )
            )
        while all(worker.poll() is None for worker in workers):
            time.sleep(0.2)
        return (
            next(worker.returncode for worker in workers if worker.poll() is not None)
            or 1
        )
    except KeyboardInterrupt:
        return 0
    finally:
        for worker in workers:
            if worker.poll() is None:
                worker.terminate()
        for worker in workers:
            try:
                worker.wait(5)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait()


if __name__ == "__main__":
    raise SystemExit(main())
