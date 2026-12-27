"""Start the local development server."""

import os

from app import app, initialize
from app.dev_server import PreviewHandler, run_preview

if __name__ == "__main__":
    initialize()
    if os.getenv("FLASK_DEBUG") == "1":
        print("Phone preview off while debugging.", flush=True)
        app.run(host="127.0.0.1", debug=True, request_handler=PreviewHandler)
    else:
        run_preview(app, os.getenv("WIFI_PREVIEW_NETWORK", "").strip())
