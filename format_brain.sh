#!/bin/bash

FILE="femi-brain-3d.html"

if [ ! -f "$FILE" ]; then
    echo "Cannot find $FILE"
    echo "Current directory: $(pwd)"
    exit 1
fi

# Check Node.js and npm
if ! command -v npm >/dev/null 2>&1; then
    echo "Node.js/npm is required."
    echo "Install with: brew install node"
    exit 1
fi

# Install Prettier if necessary
if ! command -v prettier >/dev/null 2>&1; then
    echo "Installing Prettier..."
    npm install -g prettier
fi

# Backup original file
cp "$FILE" "$FILE.backup"

# Format HTML, CSS and JavaScript
prettier --write "$FILE" \
    --parser html \
    --tab-width 2 \
    --print-width 100 \
    --html-whitespace-sensitivity css

echo ""
echo "SUCCESS: $FILE formatted."
echo "Backup: $FILE.backup"
