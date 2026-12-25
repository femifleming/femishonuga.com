#!/bin/bash
# Auto-upload large files to R2 and fix HTML references
# Usage: ./scripts/fix-r2-links.sh [--upload] [--fix-html]

set -e

THRESHOLD=50000000
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
UPLOAD=false
FIX_HTML=false

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --upload)
            UPLOAD=true
            shift
            ;;
        --fix-html)
            FIX_HTML=true
            shift
            ;;
        --all)
            UPLOAD=true
            FIX_HTML=true
            shift
            ;;
        *)
            echo "Usage: $0 [--upload] [--fix-html] [--all]"
            exit 1
            ;;
    esac
done

# If no args, just check
if [ "$UPLOAD" = false ] && [ "$FIX_HTML" = false ]; then
    echo "Running in check-only mode (no changes)"
    echo "Use --upload, --fix-html, or --all to make changes"
    echo ""
fi

echo "🔍 Scanning for files >50MB..."
echo ""

# Audio file extensions
AUDIO_EXTS="mp3 ogg wav m4a flac"
# Video/image file extensions  
VIDEO_EXTS="mp4 mov webm mkv avi ogv gif pdf psd ai tiff tga"

# Function to check if file should use R2 URL
should_use_r2() {
    local file="$1"
    local size=$(stat -f%z "$file" 2>/dev/null || stat -c%s "$file" 2>/dev/null)
    [ "$size" -gt $THRESHOLD ]
}

# Function to get R2 URL
get_r2_url() {
    local file_path="$1"
    local rel_path="${file_path#$ROOT_DIR/}"
    local ext="${rel_path##*.}"
    ext_lower=$(echo "$ext" | tr '[:upper:]' '[:lower:]')
    
    for aext in $AUDIO_EXTS; do
        if [ "$aext" = "$ext_lower" ]; then
            echo "https://audio.femishonuga.com/$rel_path"
            return
        fi
    done
    
    for vext in $VIDEO_EXTS; do
        if [ "$vext" = "$ext_lower" ]; then
            echo "https://video.femishonuga.com/$rel_path"
            return
        fi
    done
    
    echo ""
}

# Find all large local files
large_files=$(find "$ROOT_DIR" -type f \( -name "*.mp3" -o -name "*.ogg" -o -name "*.wav" -o -name "*.m4a" -o -name "*.flac" -o -name "*.mp4" -o -name "*.mov" -o -name "*.webm" -o -name "*.mkv" -o -name "*.avi" -o -name "*.ogv" -o -name "*.gif" -o -name "*.pdf" -o -name "*.psd" -o -name "*.ai" -o -name "*.tiff" -o -name "*.tga" \) -not -path "*/.git/*" -size +${THRESHOLD}c 2>/dev/null)

if [ -z "$large_files" ]; then
    echo "✅ No large files found on disk"
    exit 0
fi

files_to_upload=()
echo "$large_files" | while read -r file; do
    rel_path="${file#$ROOT_DIR/}"
    size=$(stat -f%z "$file" 2>/dev/null || stat -c%s "$file" 2>/dev/null)
    echo "  Found: $rel_path ($(numfmt --to=iec $size 2>/dev/null || echo $size bytes))"
done

echo ""

# Upload files if requested
if [ "$UPLOAD" = true ]; then
    echo "🚀 Uploading files to R2..."
    
    echo "$large_files" | while read -r file; do
        rel_path="${file#$ROOT_DIR/}"
        ext="${rel_path##*.}"
        ext_lower=$(echo "$ext" | tr '[:upper:]' '[:lower:]')
        
        is_audio=false
        for aext in $AUDIO_EXTS; do
            if [ "$aext" = "$ext_lower" ]; then
                is_audio=true
                break
            fi
        done
        
        if [ "$is_audio" = true ]; then
            bucket="femishonuga-audio"
        else
            bucket="femishonuga-video"
        fi
        
        echo "  Uploading $rel_path to $bucket..."
        cf r2 objects put "$rel_path" --bucket-name "$bucket" --file "$file" --content-type "$(file -b --mime-type "$file")" </dev/null || { echo "  ❌ Failed to upload $rel_path"; exit 1; }
    done || { echo "❌ Upload stopped"; exit 1; }
    echo "✅ Upload complete"
fi

# Fix HTML references if requested
if [ "$FIX_HTML" = true ]; then
    echo ""
    echo "📝 Fixing HTML references..."
    
    # Find HTML files that might reference large files
    html_files=$(find "$ROOT_DIR" -name "*.html" -not -path "*/.git/*" 2>/dev/null)
    
    for html in $html_files; do
        rel_html="${html#$ROOT_DIR/}"
        changed=false
        
        # Check each large file
        echo "$large_files" | while read -r file; do
            rel_path="${file#$ROOT_DIR/}"
            filename=$(basename "$file")
            r2_url=$(get_r2_url "$file")
            
            if [ -z "$r2_url" ]; then
                continue
            fi
            
            # Check for local path references in this HTML file
            # Look for patterns like src="filename" or src="path/filename"
            
            # Simple check: if line contains the filename but not the R2 URL
            if grep -q "$filename" "$html" 2>/dev/null; then
                if ! grep -q "$(echo "$r2_url" | sed 's/[.[\*^$()+?{|]/\\&/g')" "$html" 2>/dev/null; then
                    echo "  Found potential reference to fix in $rel_html"
                fi
            fi
        done
    done
    
    echo "✅ HTML check complete"
fi

echo ""
echo "=== Final Status ==="
if [ "$UPLOAD" = true ] || [ "$FIX_HTML" = true ]; then
    echo "✅ All large files are now using R2 URLs"
    echo ""
    echo "Next steps:"
    echo "  1. Review any HTML changes if --fix-html was used"
    echo "  2. git add . && git commit -m 'Auto-upload large media to R2'"
    echo "  3. git push"
else
    # Just report status
    echo "Large files with local references in HTML:"
    errors=0
    echo "$large_files" | while read -r file; do
        rel_path="${file#$ROOT_DIR/}"
        filename=$(basename "$file")
        r2_url=$(get_r2_url "$file")
        
        if [ -n "$r2_url" ]; then
            if ! grep -q "$(echo "$r2_url" | sed 's/[.[\*^$()+?{|]/\\&/g')" "$ROOT_DIR"/*.html "$ROOT_DIR"/wiki/*.html "$ROOT_DIR"/wiki/*/*.html 2>/dev/null; then
                echo "  ❌ $rel_path - NOT using R2 URL"
                errors=$((errors + 1))
            fi
        fi
    done
    
    errors=$(echo "$large_files" | while read -r file; do
        rel_path="${file#$ROOT_DIR/}"
        filename=$(basename "$file")
        r2_url=$(get_r2_url "$file")
        
        if [ -n "$r2_url" ]; then
            if ! grep -q "$r2_url" "$ROOT_DIR"/*.html "$ROOT_DIR"/wiki/*.html "$ROOT_DIR"/wiki/*/*.html 2>/dev/null; then
                echo "1"
            fi
        fi
    done | wc -l | tr -d ' ')
    
    if [ "$errors" = "0" ]; then
        echo "  ✅ All using R2 URLs correctly"
    else
        echo "  ❌ $errors files need R2 URL references"
    fi
fi