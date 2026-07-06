import os
import torch
from torch.utils.data import Dataset, DataLoader
from PIL import Image
from torchvision import transforms
from typing import List, Callable, Optional, Tuple
import cv2
import numpy as np

from app.model import load_model
from app.database import bulk_upsert_photo_metrics

# Supported image file formats
SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

class PhotoDataset(Dataset):
    """
    PyTorch Dataset wrapper for a list of image paths.
    Loads and resizes images. Outputs float tensors normalized to [0, 1].
    """
    def __init__(self, file_paths: List[str]):
        self.file_paths = file_paths
        self.transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor()  # Converts image to [0.0, 1.0] range tensor
        ])

    def __len__(self) -> int:
        return len(self.file_paths)

    def __getitem__(self, idx: int) -> Tuple[str, Optional[torch.Tensor]]:
        file_path = self.file_paths[idx]
        try:
            with Image.open(file_path) as img:
                img_rgb = img.convert("RGB")
                tensor = self.transform(img_rgb)
                return file_path, tensor
        except Exception as e:
            print(f"Error loading image {file_path}: {e}")
            return file_path, None

def collate_fn(batch: List[Tuple[str, Optional[torch.Tensor]]]) -> Tuple[List[str], torch.Tensor]:
    """
    Custom collate function to filter out corrupted or unreadable images.
    """
    valid_batch = [item for item in batch if item[1] is not None]
    if not valid_batch:
        return [], torch.empty(0)
    
    paths = [item[0] for item in valid_batch]
    tensors = torch.stack([item[1] for item in valid_batch])
    return paths, tensors

def compute_technical_attributes(file_path: str) -> Tuple[float, float, float, float]:
    """
    Computes 4 technical photographic attributes using OpenCV:
    1. Sharpness: Laplacian variance focus score
    2. Composition: Rule-of-thirds grid edge alignment score
    3. Exposure: Luminance distribution balance
    4. Color: Hasler-Suesstrunk colorfulness metric
    """
    try:
        img = cv2.imread(file_path)
        if img is None:
            return 0.0, 0.0, 0.0, 0.0
            
        # Convert to Grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # 1. Sharpness (Laplacian variance)
        lap_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        # Normalization: Laplacian variance of 350+ indicates excellent focus
        sharpness = min(lap_var / 350.0, 1.0)
        
        # 2. Exposure Balance
        # Evaluates how close the mean luminance is to a balanced mid-gray (127)
        mean_brightness = np.mean(gray)
        exposure = 1.0 - abs(mean_brightness - 127.0) / 127.0
        exposure = max(0.0, min(exposure, 1.0))
        
        # 3. Color Harmony & Richness (Hasler-Suesstrunk colorfulness)
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        R = rgb[:, :, 0].astype(float)
        G = rgb[:, :, 1].astype(float)
        B = rgb[:, :, 2].astype(float)
        
        rg = R - G
        yb = 0.5 * (R + G) - B
        
        mean_rg = np.mean(rg)
        mean_yb = np.mean(yb)
        
        std_rg = np.std(rg)
        std_yb = np.std(yb)
        
        colorfulness = np.sqrt(std_rg**2 + std_yb**2) + 0.3 * np.sqrt(mean_rg**2 + mean_yb**2)
        # Normalization: Colorfulness index of 85+ represents rich, saturated colors
        color = min(colorfulness / 85.0, 1.0)
        
        # 4. Composition (Spatial Edge Density Balance)
        edges = cv2.Canny(gray, 50, 150)
        h, w = edges.shape
        if h > 0 and w > 0:
            # Divide image into a 3x3 grid
            cell_h, cell_w = h // 3, w // 3
            cell_densities = []
            for r in range(3):
                for c in range(3):
                    cell = edges[r*cell_h:(r+1)*cell_h, c*cell_w:(c+1)*cell_w]
                    cell_densities.append(np.sum(cell) / 255.0)
            
            total_edges = sum(cell_densities)
            if total_edges > 0:
                normalized_densities = [d / total_edges for d in cell_densities]
                # High composition score for structured layouts (non-flat edge distribution)
                grid_variance = np.var(normalized_densities)
                composition = min(grid_variance / 0.08, 1.0)
            else:
                composition = 0.0
        else:
            composition = 0.0
            
        return float(sharpness), float(composition), float(exposure), float(color)
        
    except Exception as e:
        print(f"Error extracting technical attributes for {file_path}: {e}")
        return 0.0, 0.0, 0.0, 0.0

def scan_directory(directory_path: str) -> List[str]:
    """
    Scans a directory for supported image formats.
    Validates directory path to avoid path traversal.
    """
    abs_dir = os.path.abspath(directory_path)
    if not os.path.exists(abs_dir) or not os.path.isdir(abs_dir):
        return []

    image_paths = []
    for root, _, files in os.walk(abs_dir):
        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext in SUPPORTED_EXTENSIONS:
                full_path = os.path.join(root, file)
                if os.path.abspath(full_path).startswith(abs_dir):
                    image_paths.append(full_path)
                    
    return image_paths

def process_photos_pipeline(
    directory_path: str,
    batch_size: int = 16,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    cancel_event = None
) -> int:
    """
    Executes the batch photo aesthetic scoring pipeline.
    Uses pyiqa's MUSIQ-AVA model for aesthetic scoring, combined with CV2 
    computations for focus, exposure, colorfulness, and spatial composition.
    """
    image_paths = scan_directory(directory_path)
    if not image_paths:
        return 0

    device = "cuda" if torch.cuda.is_available() else "cpu"
    
    # Load model via pyiqa
    model = load_model(device=device)

    dataset = PhotoDataset(image_paths)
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
            if cancel_event and cancel_event.is_set():
                print("Pipeline processing cancelled by user request.")
                break
                
            if not paths or tensors.nelement() == 0:
                continue

            # Load tensors to GPU VRAM
            tensors = tensors.to(device)

            # Perform forward pass (outputs tensor of shape N or N,1)
            outputs = model(tensors)
            
            # Convert outputs to a flat numpy array
            aesthetic_scores = outputs.cpu().numpy().flatten()

            records = []
            for path, aesthetic_score in zip(paths, aesthetic_scores):
                # Calculate technical metrics on CPU
                sharp, comp, exp, col = compute_technical_attributes(path)
                
                # MUSIQ AVA outputs values roughly in range [1, 10]
                norm_aesthetic = float(aesthetic_score) / 10.0
                norm_aesthetic = max(0.0, min(norm_aesthetic, 1.0))
                
                records.append((
                    path,
                    norm_aesthetic,
                    sharp,
                    comp,
                    exp,
                    col
                ))

            # Commit batch to database inside a single transaction
            bulk_upsert_photo_metrics(records)

            processed_count += len(paths)
            if progress_callback:
                progress_callback(processed_count, total_images)

            # Strict VRAM cache clearing
            del tensors
            del outputs
            if device == "cuda":
                torch.cuda.empty_cache()

    return processed_count
