import os
import shutil
import re
from math import ceil

def extract_part_number(filename):
    """Extracts the number after 'part_' in the filename, returns 0 if not found."""
    match = re.search(r'part_(\d+)', filename)
    return int(match.group(1)) if match else 0

def extract_movie_title(filename):
    """Extracts the movie title prefix by stripping the standard suffix."""
    # Matches everything before '_movie_part_'
    match = re.search(r'^(.*?)_movie_part_\d+\.mp4$', filename)
    if match:
        return match.group(1)
    
    # Fallback to the original logic
    return filename.split("_")[0].strip()

def split_files_into_folders(source_folder, files_per_folder=15):
    if not os.path.exists(source_folder):
        print(f"❌ Source folder '{source_folder}' not found.")
        return

    # Get all .mp4 files (ignore subfolders)
    files = [f for f in os.listdir(source_folder) if os.path.isfile(os.path.join(source_folder, f)) and f.endswith(".mp4")]
    if not files:
        print(f"No .mp4 files found in '{source_folder}'.")
        return

    # Group files by extracted movie title prefix
    grouped = {}
    for file_name in files:
        prefix = extract_movie_title(file_name)
        grouped.setdefault(prefix, []).append(file_name)

    # Process each group separately
    for prefix, group_files in grouped.items():
        # Sort the files in ascending order based on part number
        group_files.sort(key=extract_part_number)
        total_files = len(group_files)
        total_folders = ceil(total_files / files_per_folder)
        print(f"\n📂 Processing '{prefix}' ({total_files} files):")

        for i in range(total_folders):
            folder_name = os.path.join(source_folder, f"{prefix}_batch_{i+1}")
            os.makedirs(folder_name, exist_ok=True)

            batch = group_files[i * files_per_folder:(i + 1) * files_per_folder]
            for file_name in batch:
                shutil.move(os.path.join(source_folder, file_name), os.path.join(folder_name, file_name))

            print(f"  Moved {len(batch)} files to {os.path.basename(folder_name)}")

    print("\n✅ All files have been grouped, sorted, and organized.")
