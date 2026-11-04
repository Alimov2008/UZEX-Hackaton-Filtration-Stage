import urllib.request
import re
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')

url = 'https://drive.google.com/drive/folders/1BcjcDi1N0ym1MwX3OrgZYfDqsWLOkVeL?usp=sharing'
req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
try:
    with urllib.request.urlopen(req) as resp:
        html = resp.read().decode('utf-8', errors='ignore')
        print(f"Status: {resp.status}, length: {len(html)}")
        with open('gdrive_page.html', 'w', encoding='utf-8') as f:
            f.write(html)
        print("Saved gdrive_page.html")
except Exception as e:
    print(f"Error: {e}")
