import os
import torch
import pyiqa

def ensure_model_weights():
    """
    Triggers the download of pre-trained weights for MUSIQ to the local cache.
    Runs on CPU during initial setup to verify availability.
    """
    print("Verifying and preparing MUSIQ model weights...")
    try:
        # Initializing the metric will check local cache and download if missing
        pyiqa.create_metric("musiq-ava", device=torch.device("cpu"))
        print("MUSIQ weights prepared successfully.")
    except Exception as e:
        print(f"Warning: Failed to pre-download model weights: {e}")

def load_model(device: str = "cuda") -> pyiqa.DefaultMetric:
    """
    Instantiates the pre-trained MUSIQ model on the specified CUDA device.
    """
    if device == "cuda" and not torch.cuda.is_available():
        device = "cpu"
    
    # Load and return the metric model
    model = pyiqa.create_metric("musiq-ava", device=torch.device(device))
    model.eval()
    return model
