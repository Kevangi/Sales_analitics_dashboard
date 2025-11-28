# verify_tables.py (run with: python verify_tables.py)
import sqlite3, pandas as pd
conn = sqlite3.connect("../data/warehouse.db")
print(pd.read_sql("SELECT name FROM sqlite_master WHERE type='table';", conn))
for t in ["FactSales","DimProduct","DimCustomer","DimRegion","DimDate"]:
    try:
        print(t, pd.read_sql(f"SELECT COUNT(*) AS cnt FROM {t}", conn).iloc[0,0])
    except Exception as e:
        print("Table missing:", t, e)
conn.close()
