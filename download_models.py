import sys
import os

def check_and_download():
    print("===================================================")
    print("Checking dependencies and pre-downloading models...")
    print("===================================================")

    try:
        import pyiqa
        import torch
    except ImportError:
        print("Required packages (pyiqa, torch) are not installed in the active environment.")
        print("Please install them first using:")
        print("  pip install pyiqa torch torchvision")
        sys.exit(1)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Active execution device: {device}")

    # We will pre-download both MUSIQ (Google multi-scale transformer) and NIMA models
    metrics = ["musiq-ava", "nima"]

    for metric_name in metrics:
        print(f"\nInitializing and downloading weights for '{metric_name}'...")
        try:
            # Creating the metric automatically triggers downloading of weight checkpoints
            # to the local cache directory if not present.
            metric = pyiqa.create_metric(metric_name, device=device)
            print(f"Successfully downloaded and loaded '{metric_name}'.")
        except Exception as e:
            print(f"Failed to load/download '{metric_name}': {e}")

    print("\nAll model initializations and weight downloads completed.")

if __name__ == "__main__":
    check_and_download()
