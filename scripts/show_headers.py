import sys
import os
import glob
import pandas as pd

sys.stdout.reconfigure(encoding='utf-8')

raw_dir = 'data/raw/uzex_spot_data'
for f in sorted(glob.glob(f'{raw_dir}/*.csv')):
    fname = os.path.basename(f)
    cols = pd.read_csv(f, nrows=1).columns.tolist()
    print(f"FILE: {fname}")
    print(f"COLUMNS ({len(cols)}): {cols}")
    print("-" * 50)
