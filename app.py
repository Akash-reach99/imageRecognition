"""Start the local development server."""

import os

from app import app, initialize

if __name__ == "__main__":
    initialize()
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
