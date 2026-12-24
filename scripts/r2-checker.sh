#!/bin/bash
# Quick checker for files >50MB that need R2 URLs
# Usage: ./scripts/r2-checker.sh

set -e

THRESHOLD=50000000
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"

echo "🔍 Checking for files >50MB and R2 URL references..."
echo ""

# Find large local files
echo "=== Large Files on Disk (>50MB) ==="
local_large=$(find "$ROOT_DIR" -type f \( -name "*.mp3" -o -name "*.ogg" -o -name "*.wav" -o -name "*.m4a" -o -name "*.flac" -o -name "*.mp4" -o -name "*.mov" -o -name "*.webm" -o -name "*.mkv" -o -name "*.avi" -o -name "*.ogv" -o -name "*.gif" -o -name "*.pdf" -o -name "*.psd" -o -name "*.ai" -o -name "*.tiff" -o -name "*.tga" \) -not -path "*/.git/*" -size +${THRESHOLD}c 2>/dev/null)

if [ -z "$local_large" ]; then
    echo "  ✅ No large files on disk"
else
    echo "$local_large" | while read -r f; do
        size=$(stat -f%z "$f" 2>/dev/null || stat -c%s "$f" 2>/dev/null)
        rel="${f#$ROOT_DIR/}"
        echo "  📁 $rel ($(numfmt --to=iec $size 2>/dev/null || echo $size bytes))"
    done
fi

echo ""
echo "=== Files >50MB with LOCAL PATHS in HTML (ERROR!) ==="

# Check for local paths to large files in HTML
errors=0
for file in $(find "$ROOT_DIR" -type f \( -name "*.mp3" -o -name "*.ogg" -o -name "*.wav" -o -name "*.m4a" -o -name "*.flac" -o -name "*.mp4" -o -name "*.mov" -o -name "*.webm" -o -name "*.mkv" -o -name "*.avi" -o -name "*.ogv" -o -name "*.gif" -o -name "*.pdf" -o -name "*.psd" -o -name "*.ai" -o -name "*.tiff" -o -name "*.tga" \) -not -path "*/.git/*" -size +${THRESHOLD}c 2>/dev/null); do
    rel_path="${file#$ROOT_DIR/}"
    filename=$(basename "$file")
    
    # Check if any HTML has a LOCAL reference (not R2 URL) to this file
    if grep -q "src=\"${rel_path}\"\|src=\"${filename}\"\|href=\"${rel_path}\"\|href=\"${filename}\"" "$ROOT_DIR"/*.html "$ROOT_DIR"/wiki/*.html "$ROOT_DIR"/wiki/*/*.html 2>/dev/null; then
        # Check if it's actually using R2 URL
        if ! grep -q "src=\"https://audio\.femishonuga\.com/.*${filename}\|src=\"https://video\.femishonuga\.com/.*${filename}\|href=\"https://audio\.femishonuga\.com/.*${filename}\|href=\"https://video\.femishonuga\.com/.*${filename}\|embed src=\"https://.*${filename}\|img src=\"https://.*${filename}" "$ROOT_DIR"/*.html "$ROOT_DIR"/wiki/*.html "$ROOT_DIR"/wiki/*/*.html 2>/dev/null; then
            echo "  ❌ $rel_path - has local path reference!"
            echo "     Should be: https://audio.femishonuga.com/$rel_path or https://video.femishonuga.com/$rel_path"
            errors=$((errors + 1))
        fi
    fi
done

if [ $errors -eq 0 ]; then
    echo "  ✅ All large files correctly use R2 URLs in HTML"
fi

echo ""
echo "=== R2 Audio Bucket Contents ==="
cf r2 objects list --bucket-name femishonuga-audio 2>&1 | jq -r '.[].key' 2>/dev/null | sort || echo "  (Unable to fetch)"

echo ""
echo "=== R2 Video Bucket Contents ==="
cf r2 objects list --bucket-name femishonuga-video 2>&1 | jq -r '.[].key' 2>/dev/null | sort || echo "  (Unable to fetch)"

echo ""
if [ $errors -gt 0 ]; then
    echo "❌ Found $errors errors that need fixing"
    exit 1
else
    echo "✅ All clean! No broken links detected."
    exit 0
fi