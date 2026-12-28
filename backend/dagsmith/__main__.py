"""Start Dagsmith: python -m dagsmith [--no-browser]"""
import sys
import threading
import webbrowser

import uvicorn

from . import config

PORT = 8765
# The token sits after "#", which browsers never send to servers or write to access logs.
url = f"http://127.0.0.1:{PORT}/#token={config.api_token()}"
print(f"\n  Dagsmith is starting. Open:\n  {url}\n", flush=True)
if "--no-browser" not in sys.argv:
    threading.Timer(2, webbrowser.open, [url]).start()
uvicorn.run("dagsmith.main:app", host="127.0.0.1", port=PORT, log_level="info")
