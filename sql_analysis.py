from pathlib import Path
import sqlite3
import pandas as pd
BASE=Path(__file__).parent
if __name__=='__main__':
    with sqlite3.connect(':memory:') as con:
        pd.read_csv(BASE/'data/demo_sales.csv').to_sql('sales',con,index=False)
        for query in (BASE/'analytics.sql').read_text().split(';'):
            if query.strip(): print(pd.read_sql_query(query,con).to_string(index=False))
