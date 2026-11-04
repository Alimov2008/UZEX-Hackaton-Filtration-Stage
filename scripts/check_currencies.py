import sys
import pandas as pd

sys.stdout.reconfigure(encoding='utf-8')

contracts = pd.read_csv('data/raw/uzex_spot_data/contracts.csv', low_memory=False)
print("Contract types vs currencies:")
print(contracts[['Тип контракта', 'Валюта']].drop_duplicates())
