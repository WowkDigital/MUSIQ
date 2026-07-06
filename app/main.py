import os
import threading
from typing import Optional
from fastapi import FastAPI, BackgroundTasks, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, validator
import sqlite3

from app.database import init_db, get_photos, get_db_connection
from app.picker import select_directory_dialog
from app.pipeline import process_photos_pipeline, SUPPORTED_EXTENSIONS

app = FastAPI(title="Photo Aesthetic Analyzer", version="1.0.0")

# CORS middleware configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount the static directory for serving frontend scripts and stylesheets
static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# Global scan state tracking for the single-user local application
scan_state = {
    "status": "idle",  # idle, processing, completed, failed, cancelled
    "processed": 0,
    "total": 0,
    "directory": "",
    "error": None
}
scan_lock = threading.Lock()
cancel_event = threading.Event()

class AnalyzeRequest(BaseModel):
    directory_path: str

    @validator("directory_path")
    def validate_directory_path(cls, v):
        # Prevent basic path traversal/empty values and check directory existence
        if not v or not os.path.exists(v) or not os.path.isdir(v):
            raise ValueError("Provided path must be an existing local directory.")
        return os.path.abspath(v)

@app.on_event("startup")
def startup_event():
    # Ensure database and tables exist
    init_db()
    
    # CUDA Device Check and Logging to help resolve GPU device selection issues
    import torch
    print("===================================================")
    print("GPU / CUDA ACCELERATION INFORMATION:")
    if torch.cuda.is_available():
        device_count = torch.cuda.device_count()
        print(f"CUDA is available. Detected {device_count} device(s):")
        for i in range(device_count):
            print(f"  Device {i}: {torch.cuda.get_device_name(i)}")
        print(f"Active default device: CUDA (Device 0: {torch.cuda.get_device_name(0)})")
    else:
        print("WARNING: CUDA is NOT available to PyTorch.")
        print("The application is running on CPU. Image quality checks might be slow.")
        print("To run PyTorch on your NVIDIA GPU, reinstall it with CUDA support:")
        print("  pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121 --force-reinstall")
    print("===================================================")

@app.get("/")
def read_index():
    """Serves the main single-page application frontend."""
    index_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "index.html")
    if not os.path.exists(index_path):
        raise HTTPException(status_code=404, detail="Frontend index.html not found.")
    return FileResponse(index_path)

@app.get("/api/pick-directory")
def pick_directory():
    """
    Triggers the native Windows directory selection dialog.
    Runs synchronously to allow Tkinter GUI dialog creation in the worker threadpool.
    """
    try:
        selected_path = select_directory_dialog()
        return {"directory_path": selected_path}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to open folder picker: {str(e)}")

def run_analysis_background(directory_path: str):
    """Worker function for running the PyTorch analysis pipeline in the background."""
    global scan_state
    try:
        def update_progress(processed: int, total: int):
            with scan_lock:
                scan_state["processed"] = processed
                scan_state["total"] = total

        # Initialize scan state
        with scan_lock:
            scan_state["status"] = "processing"
            scan_state["processed"] = 0
            scan_state["total"] = 0
            scan_state["directory"] = directory_path
            scan_state["error"] = None

        # Execute PyTorch pipeline (passing cancel_event)
        processed_count = process_photos_pipeline(
            directory_path=directory_path,
            batch_size=16,
            progress_callback=update_progress,
            cancel_event=cancel_event
        )

        with scan_lock:
            # Check if cancellation was triggered
            if cancel_event.is_set():
                scan_state["status"] = "cancelled"
            else:
                scan_state["status"] = "completed"
            scan_state["processed"] = processed_count
            scan_state["total"] = processed_count

    except Exception as e:
        with scan_lock:
            scan_state["status"] = "failed"
            scan_state["error"] = f"Pipeline execution failed: {str(e)}"
        print(f"Pipeline error: {e}")

@app.post("/api/analyze")
def start_analysis(request: AnalyzeRequest, background_tasks: BackgroundTasks):
    """
    Triggers batch image processing on the specified folder.
    Runs asynchronously and returns immediately.
    """
    global scan_state
    with scan_lock:
        if scan_state["status"] == "processing":
            raise HTTPException(status_code=400, detail="An analysis run is already in progress.")
        
    cancel_event.clear()  # Ensure the cancellation flag is reset
    background_tasks.add_task(run_analysis_background, request.directory_path)
    return {"status": "started", "directory_path": request.directory_path}

@app.post("/api/cancel-analysis")
def cancel_analysis():
    """Cancels the active photo scanning and quality assessment job."""
    global scan_state
    with scan_lock:
        if scan_state["status"] != "processing":
            raise HTTPException(status_code=400, detail="No active analysis job is running to cancel.")
        # Mark state immediately as cancelling/cancelled to update UI quickly
        scan_state["status"] = "cancelled"
        cancel_event.set()
    return {"status": "cancelling"}

@app.get("/api/scan-status")
def get_scan_status():
    """Returns the progress and status of the current or last run."""
    with scan_lock:
        return scan_state

@app.get("/api/photos")
def fetch_photos(
    sort_by: str = Query("score_aesthetic", description="Metric column to sort by"),
    order: str = Query("DESC", description="Sort direction (ASC or DESC)"),
    min_aesthetic: float = Query(0.0, ge=0.0, le=1.0),
    min_sharpness: float = Query(0.0, ge=0.0, le=1.0),
    min_composition: float = Query(0.0, ge=0.0, le=1.0),
    min_exposure: float = Query(0.0, ge=0.0, le=1.0),
    min_color: float = Query(0.0, ge=0.0, le=1.0),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0)
):
    """Queries, filters, and sorts analyzed photo records from the database."""
    try:
        photos, total_count = get_photos(
            sort_by=sort_by,
            order=order,
            min_aesthetic=min_aesthetic,
            min_sharpness=min_sharpness,
            min_composition=min_composition,
            min_exposure=min_exposure,
            min_color=min_color,
            limit=limit,
            offset=offset
        )
        return {
            "photos": photos,
            "total": total_count,
            "limit": limit,
            "offset": offset
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database fetch failed: {str(e)}")

@app.get("/api/photo")
def get_photo_file(file_path: str):
    """
    Serves local image files to the web UI.
    Security:
    - Validates file extension against supported image types.
    - Verifies the file actually exists on disk.
    - Ensures path traversal is blocked by resolving absolute paths.
    - Limits exposure strictly to files already processed and logged in the database.
    """
    # 1. Resolve absolute path
    abs_path = os.path.abspath(file_path)
    
    # 2. Prevent path traversal & check extensions
    ext = os.path.splitext(abs_path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Invalid or unsupported file type requested.")
        
    if not os.path.exists(abs_path) or not os.path.isfile(abs_path):
        raise HTTPException(status_code=404, detail="Requested file does not exist on disk.")

    # 3. Restrict access strictly to registered database entries to prevent arbitrary system file retrieval
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM photos WHERE file_path = ?", (abs_path,))
            record = cursor.fetchone()
            if not record:
                raise HTTPException(status_code=403, detail="Access denied. File has not been indexed in the database.")
    except sqlite3.Error as e:
        raise HTTPException(status_code=500, detail="Database verification failed.")

    # 4. Return file response
    return FileResponse(abs_path, media_type=f"image/{ext[1:]}")
