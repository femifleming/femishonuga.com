#!/bin/bash
# Auto-upload large files to Cloudflare R2 and update HTML references
# Usage: ./scripts/auto-r2-upload.sh

set -e

# Configuration
THRESHOLD_BYTES=50000000  # 50MB
AUDIO_BUCKET="femishonuga-audio"
VIDEO_BUCKET="femishonuga-video"
AUDIO_DOMAIN="audio.femishonuga.com"
VIDEO_DOMAIN="video.femishonuga.com"
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "🔍 Scanning for files larger than $(($THRESHOLD_BYTES / 1000000))MB..."
echo ""

# Find all large files
large_files=$(find "$ROOT_DIR" -type f \( -name "*.mp3" -o -name "*.ogg" -o -name "*.wav" -o -name "*.m4a" -o -name "*.flac" -o -name "*.mp4" -o -name "*.mov" -o -name "*.webm" -o -name "*.mkv" -o -name "*.avi" -o -name "*.ogv" -o -name "*.gif" -o -name "*.pdf" -o -name "*.psd" -o -name "*.ai" -o -name "*.tiff" -o -name "*.tga" \) -not -path "*/.git/*" -not -path "*/.git/*" -size +${THRESHOLD_BYTES}c 2>/dev/null)

if [ -z "$large_files" ]; then
    echo -e "${GREEN}✅ No files larger than $(($THRESHOLD_BYTES / 1000000))MB found in repository${NC}"
    exit 0
fi

echo -e "${YELLOW}Found $(echo "$large_files" | wc -l) files larger than $(($THRESHOLD_BYTES / 1000000))MB:${NC}"
echo ""

# Arrays to track files
audio_files=()
video_files=()

# Categorize files
while IFS= read -r file; do
    # Get relative path from repo root
    rel_path="${file#$ROOT_DIR/}"
    file_size=$(stat -f%z "$file" 2>/dev/null || stat -c%s "$file" 2>/dev/null)
    
    echo -e "  ${YELLOW}📁 $rel_path ($(numfmt --to=iec $file_size 2>/dev/null || echo $file_size bytes))${NC}"
    
    # Check if file is local (still exists on disk, not just in git)
    if [ -f "$file" ] && [ "$file_size" -gt $THRESHOLD_BYTES ]; then
        # Check if file is already in R2
        ext="${file##*.}"
        ext_lower=$(echo "$ext" | tr '[:upper:]' '[:lower:]')
        
        case "$ext_lower" in
            mp3|ogg|wav|m4a|flac)
                audio_files+=("$rel_path")
                ;;
            mp4|mov|webm|mkv|avi|ogv|gif|pdf|psd|ai|tiff|tga)
                video_files+=("$rel_path")
                ;;
        esac
    fi
done <<< "$large_files"

echo ""

# Check if there are any local files that still need uploading
if [ ${#audio_files[@]} -eq 0 ] && [ ${#video_files[@]} -eq 0 ]; then
    echo -e "${GREEN}✅ All large files are already in R2 or don't exist locally${NC}"
    exit 0
fi

echo "Files that need uploading:"
echo "  Audio files: ${#audio_files[@]}"
echo "  Video files: ${#video_files[@]}"
echo ""

# Function to upload to R2
upload_to_r2() {
    local file_path="$1"
    local bucket="$2"
    local key="$3"
    
    echo "  Uploading $key to $bucket..."
    if cf r2 objects put "$key" --bucket-name "$bucket" --file "$file_path" --content-type "$(file -b --mime-type "$file_path")"; then
        echo -e "  ${GREEN}✓ Uploaded: $key${NC}"
        return 0
    else
        echo -e "  ${RED}✗ Failed to upload: $key${NC}"
        return 1
    fi
}

# Process audio files
if [ ${#audio_files[@]} -gt 0 ]; then
    echo -e "${YELLOW}🎵 Processing audio files...${NC}"
    for file in "${audio_files[@]}"; do
        key="$file"
        file_path="$ROOT_DIR/$file"
        
        if [ -f "$file_path" ] && [ $(stat -f%z "$file_path" 2>/dev/null || stat -c%s "$file_path" 2>/dev/null) -gt $THRESHOLD_BYTES ]; then
            upload_to_r2 "$file_path" "$AUDIO_BUCKET" "$key" || true
        fi
    done
    echo ""
fi

# Process video files  
if [ ${#video_files[@]} -gt 0 ]; then
    echo -e "${YELLOW}🎬 Processing video/image files...${NC}"
    for file in "${video_files[@]}"; do
        key="$file"
        file_path="$ROOT_DIR/$file"
        
        if [ -f "$file_path" ] && [ $(stat -f%z "$file_path" 2>/dev/null || stat -c%s "$file_path" 2>/dev/null) -gt $THRESHOLD_BYTES ]; then
            upload_to_r2 "$file_path" "$VIDEO_BUCKET" "$key" || true
        fi
    done
    echo ""
fi

# Generate HTML update suggestions
echo -e "${YELLOW}📝 HTML Update Suggestions:${NC}"
echo ""
echo "The following HTML files need to be checked/updated:"

# Check for files >50MB that don't have R2 URLs in HTML
for file in $(find "$ROOT_DIR" -type f \( -name "*.mp3" -o -name "*.ogg" -o -name "*.wav" -o -name "*.m4a" -o -name "*.flac" -o -name "*.mp4" -o -name "*.mov" -o -name "*.webm" -o -name "*.mkv" -o -name "*.avi" -o -name "*.ogv" -o -name "*.gif" -o -name "*.pdf" -o -name "*.psd" -o -name "*.ai" -o -name "*.tiff" -o -name "*.tga" \) -not -path "*/.git/*" -size +${THRESHOLD_BYTES}c 2>/dev/null); do
    rel_path="${file#$ROOT_DIR/}"
    filename=$(basename "$file")
    
    # Determine correct URL
    ext="${filename##*.}"
    ext_lower=$(echo "$ext" | tr '[:upper:]' '[:lower:]')
    
    case "$ext_lower" in
        mp3|ogg|wav|m4a|flac)
            r2_url="https://${AUDIO_DOMAIN}/${rel_path}"
            ;;
        mp4|mov|webm|mkv|avi|ogv|gif|pdf|psd|ai|tiff|tga)
            r2_url="https://${VIDEO_DOMAIN}/${rel_path}"
            ;;
    esac
    
    # Check if any HTML file references this with local path
    html_refs=$(grep -r "src=\"${rel_path}\"\|src=\"${filename}\"\|href=\"${rel_path}\"\|href=\"${filename}\"" "$ROOT_DIR"/*.html "$ROOT_DIR"/wiki/*.html "$ROOT_DIR"/wiki/*/*.html 2>/dev/null | grep -v "$r2_url" | head -5)
    
    if [ -n "$html_refs" ]; then
        echo -e "  ${RED}⚠️  $rel_path - NOT using R2 URL${NC}"
        echo "    Suggested URL: $r2_url"
        echo ""
    fi
done

echo -e "${GREEN}✅ Script complete!${NC}"
echo ""
echo "Next steps:"
echo "  1. Check the HTML suggestions above"
echo "  2. Update any broken local paths to use R2 URLs"
echo "  3. Run git add . && git commit -m 'Auto-upload large media to R2'"
echo "  4. Run git push"