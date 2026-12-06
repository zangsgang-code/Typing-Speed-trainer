import os

from trainer import create_app

app = create_app()

if __name__ == "__main__":
    # Debug mode is for local development only: set FLASK_DEBUG=1 to turn it on.
    debug = os.environ.get("FLASK_DEBUG", "").strip().lower() in ("1", "true", "yes", "on")
    app.run(host="127.0.0.1", port=8000, debug=debug)
