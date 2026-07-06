# Photo Aesthetic Analysis Web Application

This is a local photo aesthetic analysis web application running on Windows 11, optimized for local execution with a 6GB VRAM GPU (such as the NVIDIA GTX 1660Ti).

## Core Technologies
- **Backend**: Python, FastAPI, Uvicorn
- **AI Engine**: PyTorch, Torchvision, pyiqa (MUSIQ-AVA model)
- **Image Analytics**: OpenCV (for sharpness, composition, exposure, colorfulness)
- **Database**: SQLite
- **Frontend**: Single-Page Application (Vanilla JS + Tailwind CSS)

---

## Project Structure
```
├── app/
│   ├── __init__.py
│   ├── database.py       # SQLite connection and parameterized queries
│   ├── picker.py         # Native Tkinter folder picker helper
│   ├── model.py          # pyiqa model loader
│   ├── pipeline.py       # PyTorch and OpenCV batch processing pipeline
│   └── main.py           # FastAPI endpoints
├── static/
│   ├── index.html        # SPA frontend layout
│   └── app.js            # Frontend gallery, filtering, and sorting logic
├── models/
│   └── .gitkeep          # Model weights storage directory
├── requirements.txt      # Python dependencies
├── download_models.py    # Script to pre-download pyiqa weights
├── run_server.bat        # Windows launcher script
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

To evaluate image aesthetics, the application uses the `pyiqa` library, which utilizes Google's pre-trained Multi-scale Image Quality Transformer (`musiq-ava`) model fine-tuned on the AVA dataset.

1. During backend server startup, the application loads the MUSIQ model on the GPU.
2. If weights are missing locally, `pyiqa` automatically connects to Hugging Face Hub to download and cache the weights.
3. You can run the utility script to pre-download all weights to local cache:
   ```powershell
   python download_models.py
   ```

---

## VRAM Optimization (6GB Limit)

To prevent Out-Of-Memory (OOM) errors on a 6GB GPU:
- **Resized Preprocessing**: High-resolution photos are scaled down to $224 \times 224$ prior to GPU loading, significantly reducing the memory footprint.
- **Batched Processing**: A PyTorch `DataLoader` yields batches of size 16 (or lower) to prevent memory spikes.
- **Evaluation Mode**: Operations run strictly within a `torch.no_grad()` context, which prevents tracking gradients.
- **Cache Disposal**: Active references are explicitly deleted, and `torch.cuda.empty_cache()` is called after each batch to free up memory fragments in VRAM.
