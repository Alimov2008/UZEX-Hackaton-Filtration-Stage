import os
import sys
import urllib.request
import urllib.parse
import re

sys.stdout.reconfigure(encoding='utf-8')

os.makedirs('data/raw', exist_ok=True)
dest_path = os.path.join('data', 'raw', 'uzex_spot_data.zip')
file_id = '1Ez2AC63SAN3eiALCpsDmNKufKMDzlOsO'

print(f"Downloading file_id: {file_id} to {dest_path}...")

# Direct download strategy for Google Drive large files:
# Usually: https://drive.google.com/uc?export=download&id=FILE_ID
# or https://drive.usercontent.google.com/download?id=FILE_ID&export=download&confirm=t
session = urllib.request.build_opener()
session.addheaders = [('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)')]

url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
try:
    print(f"Trying direct link: {url}")
    with session.open(url) as response:
        content_type = response.headers.get('Content-Type', '')
        print(f"Content-Type: {content_type}")
        print(f"Content-Length: {response.headers.get('Content-Length', 'unknown')}")
        
        with open(dest_path, 'wb') as f:
            total = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                total += len(chunk)
                print(f"Downloaded {total / (1024*1024):.2f} MB...", end='\r')
        print(f"\nFinished! Total size: {os.path.getsize(dest_path)} bytes")
except Exception as e:
    print(f"Download failed: {e}")
