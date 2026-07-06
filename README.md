# Photo Aesthetic Analysis Web Application

This is a local photo aesthetic analysis web application running on Windows 11, optimized for local execution with a 6GB VRAM GPU (such as the NVIDIA GTX 1660Ti).

## Core Technologies
- **Backend**: Python, FastAPI, Uvicorn
- **AI Engine**: PyTorch, Torchvision, TIMM (EfficientNet-B0 backbone)
- **Database**: SQLite
- **Frontend**: Single-Page Application (Vanilla JS + Tailwind CSS)

---

## Project Structure
```
C:/Users/wowkd/Desktop/Antigraviti Condes/MUSIQ/
├── app/
│   ├── __init__.py
│   ├── database.py       # SQLite connection and parameterized queries
│   ├── picker.py         # Native Tkinter folder picker helper (pending approval)
│   ├── model.py          # PyTorch model definition and weights downloading
│   ├── pipeline.py       # Batch image processing pipeline (DataLoader + CUDA)
│   └── main.py           # FastAPI endpoints (pending approval)
├── static/
│   ├── index.html        # SPA frontend layout (pending approval)
│   └── app.js            # Frontend logic (pending approval)
├── models/
│   └── .gitkeep          # Model weights storage directory
├── requirements.txt      # Python dependencies
└── README.md             # Project documentation
```

---

## Setup & Installation

### 1. Environment Configuration
Ensure you have Python 3.10+ installed on your system. It is highly recommended to run this project within a Python Virtual Environment (`venv`):

```powershell
# Create virtual environment
python -m venv venv

# Activate virtual environment
.\venv\Scripts\Activate.ps1
```

### 2. PyTorch CUDA Installation
To ensure PyTorch strictly utilizes your NVIDIA GTX 1660Ti (`device='cuda'`), run the custom PyTorch wheel installation matching your CUDA version (CUDA 11.8 or 12.1 is typical for modern setups):

```powershell
# Install PyTorch with CUDA 11.8 support
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118

# Alternatively, for CUDA 12.1
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
```

### 3. Install Core Dependencies
Install the remaining packages using `requirements.txt`:

```powershell
pip install -r requirements.txt
```

---

## Database Schema (SQLite)

The database schema stores paths to analyzed files alongside the aesthetic and technical metrics. Indexes are set on the metrics to ensure sub-millisecond retrieval speeds during filtering and sorting:

- **`score_aesthetic`**: Overall aesthetic value.
- **`attr_sharpness`**: Focus and edge definitions.
- **`attr_composition`**: Subject placing and layout structure.
- **`attr_exposure`**: Dynamic range and luminance balance.
- **`attr_color`**: Color harmony and saturation balance.

---

## Automated Weights Download Logic

During the first initialization of the pipeline:
1. `app/model.py` checks if the weights file (`./models/efficientnet_b0_aesthetic.pth`) is present.
2. If missing, it securely connects to Hugging Face Hub using `huggingface_hub` to download the checkpoint.
3. **Offline Fallback**: If the download fails (no internet connection, or repository is unreachable), the application instantiates the model with pre-trained feature extractor layers (cached via `timm`) and a freshly initialized multi-task classification head, saving it as a valid `.pth` checkpoint in the local directory. This ensures the app initializes and functions without crashing.

---

## VRAM Optimization (6GB Limit)

To prevent Out-Of-Memory (OOM) errors on a 6GB GPU:
- **Resized Preprocessing**: High-resolution photos are scaled down to $224 \times 224$ prior to GPU loading, significantly reducing the memory footprint.
- **Batched Processing**: A PyTorch `DataLoader` yields batches of size 16 (or lower) to prevent memory spikes.
- **Evaluation Mode**: Operations run strictly within a `torch.no_grad()` context, which prevents tracking gradients.
- **Cache Disposal**: Active references are explicitly deleted, and `torch.cuda.empty_cache()` is called after each batch to free up memory fragments in VRAM.
