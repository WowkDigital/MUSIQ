import os
import sys
import webbrowser
import time
import threading
import uvicorn

from app.database import init_db

def open_browser():
    """Waits for the server to spin up, then opens the web interface in the default browser."""
    time.sleep(1.5)  # Wait for uvicorn to initialize
    webbrowser.open("http://127.0.0.1:8000/")

if __name__ == "__main__":
    print("Initializing local photo aesthetic analysis database...")
    try:
        init_db()
        print("Database schema verified.")
    except Exception as e:
        print(f"Error: Failed to initialize SQLite database: {e}")
        sys.exit(1)

    print("Launching web interface thread...")
    browser_thread = threading.Thread(target=open_browser, daemon=True)
    browser_thread.start()

    print("Starting FastAPI app server on http://127.0.0.1:8000")
    # Launch Uvicorn server
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=False
    )
