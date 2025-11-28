# export_to_csv.py
import sqlite3, pandas as pd
conn = sqlite3.connect("../data/warehouse.db")

tables = ["FactSales","DimProduct","DimCustomer","DimRegion","DimDate"]
for t in tables:
    try:
        df = pd.read_sql(f"SELECT * FROM {t}", conn)
        df.to_csv(f"../data/{t}.csv", index=False)
        print("Exported", t)
    except Exception as e:
        print("Skipped", t, e)
conn.close()
