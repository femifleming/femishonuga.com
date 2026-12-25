# R2 Auto-Upload Scripts

Scripts to automatically find, upload, and link large media files (>50MB) to Cloudflare R2.

## Overview

When you accidentally add large files (>50MB) to your repository, these scripts will:
1. Find files over 50MB
2. Upload them to the appropriate R2 bucket (audio or video)
3. Suggest or fix HTML references to use R2 URLs

## Scripts

### `r2-checker.sh` - Check Current State
Quickly scan for files >50MB and verify they have correct R2 URL references.

```bash
./scripts/r2-checker.sh
```

**Output:**
- Lists all files >50MB on disk
- Reports any HTML files with incorrect local path references
- Shows contents of R2 audio/video buckets
- Final status: ✅ clean or ❌ errors found

### `auto-r2-upload.sh` - Upload & Suggest
Scan for files that need uploading and suggest HTML updates needed.

```bash
./scripts/auto-r2-upload.sh
```

**Features:**
- Finds all large files and categorizes as audio/video
- Shows what would be uploaded
- Lists HTML files that might need updates
- Does NOT make changes (dry run mode)

### `fix-r2-links.sh` - Full Automation
Upload files AND fix HTML references in one command.

```bash
# Recommended workflow:
./scripts/fix-r2-links.sh            # First, check what needs fixing
./scripts/fix-r2-links.sh --all      # Then upload and fix

# Or just check:
./scripts/fix-r2-links.sh
```

**Options:**
- `--upload` - Upload large files to R2
- `--fix-html` - Show HTML files that need URL updates  
- `--all` - Do everything (upload + check HTML)

## How It Works

1. **File Detection**: Finds files >50MB with audio/video extensions
2. **Categorization**: Routes files to correct R2 bucket based on extension
3. **Upload**: Uses `cf r2 objects put` to upload to R2
4. **HTML Fix**: Scans HTML files for local path references and reports what needs updating

## File Classification

| Extension | Category | R2 Bucket | URL Prefix |
|-----------|----------|-----------|------------|
| .mp3, .ogg, .wav, .m4a, .flac | Audio | femishonuga-audio | audio.femishonuga.com |
| .mp4, .mov, .webm, .mkv, .avi, .ogv, .gif, .pdf, .psd, .ai, .tiff, .tga | Video/Image | femishonuga-video | video.femishonuga.com |

## Example Workflow

```bash
# You add a new large file and try to push
git add .
git commit -m "Add new project"
git push  # This might fail with large files

# Run the checker to see what's wrong
./scripts/r2-checker.sh

# Upload and fix everything
./scripts/fix-r2-links.sh --all

# Verify it's clean
./scripts/r2-checker.sh

# Now you can push safely
git add .
git commit -m "Upload large media to R2"
git push
```

## R2 Bucket Configuration

**Audio Bucket**: `femishonuga-audio`
- URL: `https://audio.femishonuga.com/`

**Video Bucket**: `femishonuga-video`  
- URL: `https://video.femishonuga.com/`

Make sure you're authenticated with the `cf` CLI:
```bash
cf auth
```