
#!/usr/bin/env python3

import os
import random
import subprocess
import tempfile
import time
from pathlib import Path
from PIL import Image, ImageOps

# ==========================================
# CONFIGURATION
# ==========================================

HOME = Path.home()

# Main folders to process recursively
ROOTS = [
    HOME / "Desktop",
    HOME / "Documents",
    HOME / "Downloads",
    HOME / "Music",
    HOME / "Movies",
    HOME / "Pictures",
]

ICON_SIZE = 256

# Image formats to collect
IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp",
    ".heic", ".tiff", ".tif", ".bmp",
    ".gif"
}

# Directories never to enter
EXCLUDED_NAMES = {
    "Library",
    ".Trash",
    ".Spotlight-V100",
    ".fseventsd",
    ".DocumentRevisions-V100",
    "node_modules",
    ".git",
    "__pycache__",
    "Caches",
    "Application Support",
    "Containers",
    "Group Containers",
    "Mobile Documents",
}

# Store generated icons separately
ICON_CACHE = HOME / ".random_folder_icons"

# ==========================================
# FIND RANDOM IMAGES
# ==========================================

def find_images():

    images = []

    print("Searching for images across your home directory...")

    for root, dirs, files in os.walk(HOME):

        dirs[:] = [
            d for d in dirs
            if d not in EXCLUDED_NAMES
            and not d.startswith(".")
        ]

        for filename in files:

            path = Path(root) / filename

            if path.suffix.lower() in IMAGE_EXTENSIONS:
                images.append(path)

    print(f"Found {len(images)} images.")

    if not images:
        raise RuntimeError("No usable images found.")

    return images


# ==========================================
# CREATE MACOS FOLDER ICON
# ==========================================

def create_icon(source, destination):

    try:

        with Image.open(source) as image:

            image = ImageOps.exif_transpose(image)
            image = image.convert("RGB")

            # Square crop
            image = ImageOps.fit(
                image,
                (ICON_SIZE, ICON_SIZE),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5)
            )

            image.save(
                destination,
                format="PNG",
                optimize=True
            )

        return True

    except Exception as error:

        print(f"Image skipped: {source}: {error}")
        return False


# ==========================================
# APPLY CUSTOM FINDER ICON
# ==========================================

def apply_icon(folder, icon_path):

    # Use AppleScript to apply a custom Finder icon
    script = '''
    on run argv
        set folderPath to item 1 of argv
        set iconPath to item 2 of argv

        tell application "Finder"
            set folderItem to POSIX file folderPath as alias
            set iconItem to POSIX file iconPath as alias
            set icon of folderItem to icon of iconItem
        end tell
    end run
    '''

    subprocess.run(
        [
            "osascript",
            "-e",
            script,
            str(folder),
            str(icon_path)
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True
    )


# ==========================================
# RECURSIVE FOLDER COLLECTION
# ==========================================

def find_folders():

    folders = []

    for root in ROOTS:

        if not root.exists():
            continue

        for current, dirs, files in os.walk(root):

            dirs[:] = [
                d for d in dirs
                if d not in EXCLUDED_NAMES
                and not d.startswith(".")
            ]

            for directory in dirs:

                folder = Path(current) / directory

                if folder.is_dir():
                    folders.append(folder)

    return folders


# ==========================================
# MAIN
# ==========================================

def main():

    ICON_CACHE.mkdir(exist_ok=True)

    images = find_images()
    folders = find_folders()

    random.shuffle(images)
    random.shuffle(folders)

    print()
    print(f"Folders found: {len(folders)}")
    print("Starting icon assignment...")
    print()

    successful = 0
    failed = 0

    for index, folder in enumerate(folders):

        source = random.choice(images)

        icon_path = ICON_CACHE / f"icon_{index}.png"

        if not create_icon(source, icon_path):
            failed += 1
            continue

        try:

            apply_icon(folder, icon_path)
            successful += 1

            print(
                f"[{index + 1}/{len(folders)}] "
                f"Updated: {folder}"
            )

        except Exception as error:

            failed += 1
            print(f"Failed: {folder}: {error}")

        time.sleep(0.05)

    print()
    print("================================")
    print("FINISHED")
    print("================================")
    print(f"Successfully updated: {successful}")
    print(f"Failed: {failed}")
    print(f"Icon cache: {ICON_CACHE}")


if __name__ == "__main__":
    main()

