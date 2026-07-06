import os
import torch
from torch.utils.data import Dataset, DataLoader
from PIL import Image
from torchvision import transforms
from typing import List, Callable, Optional, Tuple
import numpy as np

from app.model import load_model
from app.database import bulk_upsert_photo_metrics

# Supported image file formats
SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

class PhotoDataset(Dataset):
    """
    PyTorch Dataset wrapper for a list of image paths.
    Loads and normalizes images for the EfficientNet backbone.
    """
    def __init__(self, file_paths: List[str]):
        self.file_paths = file_paths
        # Preprocessing transforms: Resize to 224x224 and normalize using ImageNet stats
        self.transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],
                std=[0.229, 0.224, 0.225]
            )
        ])

    def __len__(self) -> int:
        return len(self.file_paths)

    def __getitem__(self, idx: int) -> Tuple[str, Optional[torch.Tensor]]:
        file_path = self.file_paths[idx]
        try:
            # Load image and force conversion to 3-channel RGB
            with Image.open(file_path) as img:
                img_rgb = img.convert("RGB")
                tensor = self.transform(img_rgb)
                return file_path, tensor
        except Exception as e:
            # Log error and return None tensor to prevent crashing the batch
            print(f"Error loading image {file_path}: {e}")
            return file_path, None

def collate_fn(batch: List[Tuple[str, Optional[torch.Tensor]]]) -> Tuple[List[str], torch.Tensor]:
    """
    Custom collate function to filter out corrupted or unreadable images.
    """
    # Remove entries where tensor is None
    valid_batch = [item for item in batch if item[1] is not None]
    if not valid_batch:
        return [], torch.empty(0)
    
    paths = [item[0] for item in valid_batch]
    tensors = torch.stack([item[1] for item in valid_batch])
    return paths, tensors

def scan_directory(directory_path: str) -> List[str]:
    """
    Scans a directory for supported image formats.
    Validates the directory path to avoid unauthorized path traversal.
    """
    # Resolve absolute path and verify existence
    abs_dir = os.path.abspath(directory_path)
    if not os.path.exists(abs_dir) or not os.path.isdir(abs_dir):
        return []

    image_paths = []
    # Walk directory tree recursively
    for root, _, files in os.walk(abs_dir):
        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext in SUPPORTED_EXTENSIONS:
                full_path = os.path.join(root, file)
                # Keep path traversal verification: must start with the absolute target directory
                if os.path.abspath(full_path).startswith(abs_dir):
                    image_paths.append(full_path)
                    
    return image_paths

def process_photos_pipeline(
    directory_path: str,
    batch_size: int = 16,
    progress_callback: Optional[Callable[[int, int], None]] = None
) -> int:
    """
    Executes the batch photo aesthetic scoring pipeline.
    
    VRAM Optimization:
    - Sets device strictly to CUDA.
    - Operates under torch.no_grad() to avoid tracking gradients.
    - Deletes intermediate tensors and explicitly calls torch.cuda.empty_cache().
    - Uses batch_size parameter to prevent exceeding 6GB VRAM limit.
    """
    image_paths = scan_directory(directory_path)
    if not image_paths:
        return 0

    # Ensure device is set strictly to CUDA as per hardware requirements
    device = "cuda"
    if not torch.cuda.is_available():
        print("Critical Error: CUDA-enabled GPU is required but not available.")
        raise RuntimeError("CUDA is not available on this system.")

    # Load model and transfer to GPU
    model = load_model(device=device)

    dataset = PhotoDataset(image_paths)
    # Using num_workers=0 to avoid multiprocessing overhead and issues on Windows
    dataloader = DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=False,
        num_workers=0,
        collate_fn=collate_fn
    )

    processed_count = 0
    total_images = len(image_paths)

    with torch.no_grad():
        for paths, tensors in dataloader:
            if not paths or tensors.nelement() == 0:
                continue

            # Load tensors to GPU VRAM
            tensors = tensors.to(device)

            # Perform forward pass
            outputs = model(tensors)

            # Bring predictions back to CPU for DB insertion
            predictions = outputs.cpu().numpy()

            # Format records for database upsertion
            records = []
            for path, pred in zip(paths, predictions):
                # Mapping:
                # 0: score_aesthetic, 1: attr_sharpness, 2: attr_composition, 3: attr_exposure, 4: attr_color
                records.append((
                    path,
                    float(pred[0]),
                    float(pred[1]),
                    float(pred[2]),
                    float(pred[3]),
                    float(pred[4])
                ))

            # Commit batch to database inside a single transaction
            bulk_upsert_photo_metrics(records)

            # Update count and call progress updates
            processed_count += len(paths)
            if progress_callback:
                progress_callback(processed_count, total_images)

            # Strict VRAM cache clearing
            del tensors
            del outputs
            torch.cuda.empty_cache()

    return processed_count
