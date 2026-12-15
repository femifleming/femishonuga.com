
#!/bin/bash

# Generate a formatted list of all HTML files
# in the current directory and its subdirectories.

OUTPUT="html-list.txt"

find . -type f -iname "*.html" \
    -not -path "*/.*/*" \
    | sed 's|^\./|/|' \
    | sort -f \
    | awk '{ print "            \"" $0 "\"," }' \
    > "$OUTPUT"

echo "HTML list generated: $OUTPUT"
echo "Found $(wc -l < "$OUTPUT" | tr -d ' ') HTML files."

