import sqlite3
import pandas as pd
import os

def load_queries(filepath):
    queries = {}
    current_name = None
    current_query_lines = []

    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            if line.startswith('-- name:'):
                if current_name:
                    queries[current_name] = "".join(current_query_lines).strip()
                current_name = line.replace('-- name:', '').strip()
                current_query_lines = []
            else:
                current_query_lines.append(line)
        if current_name:
            queries[current_name] = "".join(current_query_lines).strip()

    return queries

def execute_and_save():
    db_path = "data/care.db"
    queries = load_queries("queries.sql")

    con = sqlite3.connect(db_path)

    # Execute queries and print sample/shapes
    for name, sql in sorted(queries.items()):
        df = pd.read_sql_query(sql, con)
        print(f"=== Query: {name} | Shape: {df.shape} ===")
        print(df.head(3).to_string())
        print()

        # Copy q09 output to outputs/subscriber_features.csv
        if name == 'q09_features':
            os.makedirs("outputs", exist_ok=True)
            df.to_csv("outputs/subscriber_features.csv", index=False)
            print("Saved outputs/subscriber_features.csv\n")

    con.close()

if __name__ == "__main__":
    execute_and_save()
