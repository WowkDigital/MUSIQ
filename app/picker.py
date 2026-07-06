import tkinter as tk
from tkinter import filedialog

def select_directory_dialog() -> str:
    """
    Triggers a native Windows folder selection dialog.
    Hides the Tkinter root window and forces the dialog to the front of the screen.
    Returns the selected directory path, or an empty string if cancelled.
    """
    root = tk.Tk()
    root.withdraw()  # Hide the parent tk window
    root.attributes("-topmost", True)  # Force dialog to top layer on screen
    
    selected_dir = filedialog.askdirectory(
        parent=root,
        title="Select Photo Directory for Aesthetic Analysis",
        mustexist=True
    )
    
    root.destroy()  # Clean up tk components
    return selected_dir if selected_dir else ""
