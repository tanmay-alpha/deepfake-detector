import zipfile
import os
from pathlib import Path

def create_clean_zip(output_filename="Deepfake_Project_Clean.zip"):
    project_root = Path.cwd()
    
    # Folders we DO NOT want to include in the zip to keep it small
    exclude_dirs = {".venv310", ".venv", "__pycache__", "reports", "data", "weights", ".git"}
    exclude_exts = {".zip", ".pyc"}
    
    print(f"Creating {output_filename} (excluding virtual environments and cache)...")
    
    with zipfile.ZipFile(output_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(project_root):
            # Modify dirs in-place to prevent os.walk from visiting excluded directories
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            
            for file in files:
                file_path = Path(root) / file
                if file_path.suffix in exclude_exts or file_path.name == output_filename:
                    continue
                
                # Write file directly into the zip with relative path
                arcname = file_path.relative_to(project_root)
                zipf.write(file_path, arcname)
                
    print(f"\nSuccess! Project safely zipped to: {output_filename}")

if __name__ == "__main__":
    create_clean_zip()
