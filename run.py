import os
import socket
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("REELKOSHA_PORT", "8741"))
    url = f"http://127.0.0.1:{port}"
    if not (Path(__file__).parent / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("Please build the frontend first. See README.md.")
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            raise SystemExit(f"Port {port} is busy. Stop the other server or set REELKOSHA_PORT.")
    print(f"ReelKosha is starting at {url}. Press Ctrl+C to stop.")
    if not os.environ.get("REELKOSHA_NO_BROWSER"):

        def open_when_ready():
            client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(600):
                try:
                    with client.open(url + "/api/library", timeout=2) as response:
                        if response.status == 200:
                            webbrowser.open(url)
                            return
                except OSError:
                    time.sleep(0.4)

        threading.Thread(target=open_when_ready, daemon=True).start()
    uvicorn.run(
        "reelkosha.app:app",
        host="127.0.0.1",
        port=port,
        timeout_graceful_shutdown=10,
    )
