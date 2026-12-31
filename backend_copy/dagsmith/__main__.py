"""Start Dagsmith: python -m dagsmith [--no-browser]"""
import os
import socket
import sys
import threading
import webbrowser

import uvicorn

from . import config

HOST, PORT = "127.0.0.1", int(os.environ.get("DAGSMITH_PORT", 8765))  # another port is for tests


def only_one():
    """Lock the data folder. Two labs on one database would fail each other's work. The system drops the lock when this program ends, also in a crash."""
    config.DATA.mkdir(parents=True, exist_ok=True)
    file = open(config.DATA / "dagsmith.lock", "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("\n  Dagsmith is already running with this data folder. Use the window that is already open.\n  Nothing was started or changed.\n")
    return file  # keep it: closing it opens the lock


def own_port() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # On Windows, SO_REUSEADDR would let two programs share a port. This refuses that, in both directions.
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE if os.name == "nt" else socket.SO_REUSEADDR, 1)
    try:
        sock.bind((HOST, PORT))
    except OSError:
        sys.exit(f"\n  Port {PORT} is already in use, maybe by a Dagsmith window that is still open.\n  Close it first. Nothing was started or changed.\n")
    return sock


def main() -> None:
    lock, sock = only_one(), own_port()  # both before anything looks at the database
    # The token sits after "#", which browsers never send to servers or write to access logs.
    url = f"http://{HOST}:{PORT}/#token={config.api_token()}"
    print(f"\n  Dagsmith is starting. Open:\n  {url}\n", flush=True)
    if "--no-browser" not in sys.argv:
        threading.Timer(2, webbrowser.open, [url]).start()
    server = uvicorn.Server(uvicorn.Config("dagsmith.main:app", log_level="info"))
    try:
        server.run(sockets=[sock])
    except KeyboardInterrupt:
        pass
    lock.close()
    if not server.started:
        sys.exit(3)


if __name__ == "__main__":
    main()
