import re
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')

with open('gdrive_page.html', 'r', encoding='utf-8', errors='ignore') as f:
    html = f.read()

# In Google Drive folder pages, file metadata is often in JavaScript arrays:
# e.g., ["item_id", "filename", ...] or window['_DRIVE_ivd'] or similar
patterns = [
    r'(\b[a-zA-Z0-9_-]{28,35}\b)',
]

# Let's search for filenames with extensions like .csv, .xlsx, .zip, .md, .txt, .json
extensions = [r'\.csv', r'\.xlsx', r'\.xls', r'\.zip', r'\.parquet', r'\.json', r'\.txt', r'README']
for ext in extensions:
    matches = re.findall(rf'([^\"]*{ext}[^\"]*)', html, re.IGNORECASE)
    if matches:
        print(f"Found matches for {ext}: {set(matches)}")

# Also look for any data arrays in the HTML
scripts = re.findall(r'<script nonce="[^"]*">(.*?)</script>', html, re.DOTALL)
for s in scripts:
    if 'AF_initDataCallback' in s:
        # find keys and data
        for m in re.finditer(r'data:\s*(\[.*?\])\s*\}\);', s, re.DOTALL):
            data_str = m.group(1)
            # find strings ending in common extensions
            for ext in ['.csv', '.xlsx', '.zip', '.parquet', '.txt', '.md', 'README']:
                if ext.lower() in data_str.lower():
                    print(f"Found {ext} in data block")
