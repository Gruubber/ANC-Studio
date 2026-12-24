"""Open ANC Studio locally in your default browser once Uvicorn is ready."""

import socket
import threading
import time
import webbrowser

import uvicorn

from main import app


def launch():
    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", 8000))
        except OSError:
            listener.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1"))

        def open_browser():
            for _ in range(100):
                if server.started:
                    print(f"ANC Studio is available at {url}", flush=True)
                    webbrowser.open(url)
                    return
                time.sleep(0.1)

        threading.Thread(target=open_browser, daemon=True).start()
        server.run(sockets=[listener])


if __name__ == "__main__":
    launch()
