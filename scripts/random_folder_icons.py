
#!/usr/bin/env python3

import os
import random
import subprocess
from pathlib import Path
from PIL import Image, ImageOps

# ==========================================
# CONFIGURATION
# ==========================================

HOME = Path.home()

SIZE = 256

CACHE = HOME / ".random_folder_icons"
CACHE.mkdir(exist_ok=True)

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp",
    ".heic", ".tiff", ".tif", ".bmp", ".gif"
}

EXCLUDED = {
    "Library",
    ".Trash",
    ".git",
    "node_modules",
    "__pycache__",
    ".Spotlight-V100",
    ".fseventsd",
    ".DocumentRevisions-V100",
    "System",
    "Volumes",
}

# ==========================================
# FIND ALL FOLDERS
# ==========================================

def collect_folders():

    folders = []

    print("Scanning entire home directory...")

    for current, dirs, files in os.walk(
        HOME,
        followlinks=False
    ):

        dirs[:] = [
            d for d in dirs
            if d not in EXCLUDED
            and not d.startswith(".")
            and not (Path(current) / d).is_symlink()
        ]

        for directory in dirs:

            folder = Path(current) / directory

            if folder.is_dir():
                folders.append(folder)

    print(f"Total folders discovered: {len(folders)}")

    return folders


# ==========================================
# FIND RANDOM IMAGES
# ==========================================

def collect_images():

    images = []

    print("Searching for images across your computer...")

    for current, dirs, files in os.walk(
        HOME,
        followlinks=False
    ):

        dirs[:] = [
            d for d in dirs
            if d not in EXCLUDED
            and not d.startswith(".")
            and not (Path(current) / d).is_symlink()
        ]

        for filename in files:

            path = Path(current) / filename

            if path.suffix.lower() in IMAGE_EXTENSIONS:
                images.append(path)

    print(f"Images discovered: {len(images)}")

    if not images:
        raise RuntimeError("No images found!")

    return images


# ==========================================
# RESIZE AND PREPARE IMAGES
# ==========================================

def make_icon(source, destination):

    try:

        with Image.open(source) as img:

            img = ImageOps.exif_transpose(img)
            img = img.convert("RGBA")

            img = ImageOps.fit(
                img,
                (SIZE, SIZE),
                method=Image.Resampling.LANCZOS
            )

            img.save(destination, format="PNG")

        return True

    except Exception as error:

        print(f"Skipping image: {source}: {error}")
        return False


# ==========================================
# NATIVE MACOS SWIFT ICON INSTALLER
# ==========================================

SWIFT_SOURCE = r'''
import AppKit
import Foundation

let manifest = CommandLine.arguments[1]

let contents = try String(
    contentsOfFile: manifest,
    encoding: .utf8
)

var success = 0
var failed = 0

for line in contents.components(separatedBy: "\n") {

    let fields = line.components(separatedBy: "\t")

    if fields.count != 2 {
        continue
    }

    let folderPath = fields[0]
    let iconPath = fields[1]

    guard let image = NSImage(contentsOfFile: iconPath) else {
        print("IMAGE ERROR: \(iconPath)")
        failed += 1
        continue
    }

    let result = NSWorkspace.shared.setIcon(
        image,
        forFile: folderPath,
        options: []
    )

    if result {
        success += 1
        print("OK: \(folderPath)")
    } else {
        failed += 1
        print("FAILED: \(folderPath)")
    }
}

print("")
print("==============================")
print("SUCCESS: \(success)")
print("FAILED: \(failed)")
print("==============================")
'''


# ==========================================
# MAIN
# ==========================================

def main():

    print("\n")
    print("RANDOM FINDER ICON GENERATOR")
    print("============================")

    folders = collect_folders()
    images = collect_images()

    random.shuffle(folders)

    manifest = CACHE / "manifest.tsv"
    swift_file = CACHE / "apply_icons.swift"
    executable = CACHE / "apply_icons"

    print("\nPreparing random icons...")

    entries = []

    for index, folder in enumerate(folders):

        source = random.choice(images)

        destination = CACHE / f"icon_{index:07}.png"

        if make_icon(source, destination):

            entries.append(
                f"{folder}\t{destination}\n"
            )

        if (index + 1) % 100 == 0:

            print(
                f"Prepared {index + 1}/{len(folders)} folders"
            )

    manifest.write_text("".join(entries))

    print(f"\nPrepared {len(entries)} icons.")

    # Compile Swift installer

    swift_file.write_text(SWIFT_SOURCE)

    print("\nCompiling native macOS installer...")

    subprocess.run(
        [
            "swiftc",
            str(swift_file),
            "-o",
            str(executable)
        ],
        check=True
    )

    # Apply icons

    print("\nApplying custom Finder icons...")
    print("This may take several minutes.\n")

    subprocess.run(
        [str(executable), str(manifest)],
        check=True
    )

    # Refresh Finder

    print("\nRefreshing Finder...")

    subprocess.run(
        ["killall", "Finder"],
        check=False
    )

    print("\nALL DONE!")
    print(f"Processed folders: {len(entries)}")
    print(f"Image cache: {CACHE}")


if __name__ == "__main__":
    main()

