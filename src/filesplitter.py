import os
import re
import shutil

# Only files this tool produced are ever moved.
REEL_NAME = re.compile(r"^(.+)_movie_part_(\d+)\.mp4$")


def split_files_into_folders(source_folder, files_per_folder=15):
    """Moves reels into <title>_batch_N folders. Returns the number of files moved.

    Safe to run again: it tops up the last batch and never overwrites a file.
    """
    if files_per_folder <= 0:
        raise ValueError("Batch size must be greater than 0.")
    if not os.path.isdir(source_folder):
        print(f"Source folder '{source_folder}' not found.")
        return 0

    grouped = {}
    for name in os.listdir(source_folder):
        match = REEL_NAME.match(name)
        if match and os.path.isfile(os.path.join(source_folder, name)):
            grouped.setdefault(match.group(1), []).append((int(match.group(2)), name))

    if not grouped:
        print(f"No reels found in '{source_folder}'.")
        return 0

    moved = 0
    for title, reels in grouped.items():
        batches = _existing_batches(source_folder, title)
        taken = {name for names in batches.values() for name in names}
        number = max(batches, default=1)
        count = len(batches.get(number, ()))
        print(f"\nProcessing '{title}' ({len(reels)} files):")

        for _, name in sorted(reels):
            if name in taken:
                print(f"  Skipped {name}: already in a batch folder.")
                continue
            if count >= files_per_folder:
                number, count = number + 1, 0
            folder = os.path.join(source_folder, f"{title}_batch_{number}")
            os.makedirs(folder, exist_ok=True)
            shutil.move(os.path.join(source_folder, name), os.path.join(folder, name))
            print(f"  {name} -> {os.path.basename(folder)}")
            count += 1
            moved += 1

    print(f"\nOrganized {moved} file(s).")
    return moved


def _existing_batches(source_folder, title):
    pattern = re.compile(re.escape(title) + r"_batch_(\d+)")
    batches = {}
    for entry in os.listdir(source_folder):
        match = pattern.fullmatch(entry)
        path = os.path.join(source_folder, entry)
        if match and os.path.isdir(path):
            batches[int(match.group(1))] = [n for n in os.listdir(path) if REEL_NAME.match(n)]
    return batches
