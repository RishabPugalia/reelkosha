import os
import socket
import threading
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
        threading.Timer(1.4, webbrowser.open, args=(url,)).start()
    uvicorn.run("reelkosha.app:app", host="127.0.0.1", port=port)
