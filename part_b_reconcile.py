# Why the two engines can differ by 0.01 on an exact half: SQL rounds a half away from zero while pandas rounds it to the even digit.

import os
import time
import sqlite3
import numpy as np
import pandas as pd
import duckdb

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

def main():
    db_path = "data/care.db"
    queries = load_queries("queries.sql")
    con_sql = sqlite3.connect(db_path)

    # 1. Unpaged q01 check
    q01_full_sql = """
    SELECT subscriber_id, name, city, monthly_charges_inr
    FROM subscribers
    WHERE city IN ('Delhi', 'Pune')
      AND monthly_charges_inr BETWEEN 600 AND 900
      AND name LIKE 'A%'
    """
    df_q01_full = pd.read_sql_query(q01_full_sql, con_sql)
    os.makedirs("outputs", exist_ok=True)
    with open("outputs/q01_unpaged_rows.txt", "w") as f:
        f.write(str(len(df_q01_full)))

    # Load local DataFrames for Pandas/DuckDB logic
    plans = pd.read_sql_query("SELECT * FROM plans", con_sql)
    subs = pd.read_sql_query("SELECT * FROM subscribers", con_sql)
    agents = pd.read_sql_query("SELECT * FROM agents", con_sql)
    tickets = pd.read_sql_query("SELECT * FROM tickets", con_sql)
    usage = pd.read_sql_query("SELECT * FROM monthly_usage", con_sql)

    recon_rows = []
    performance_rows = []

    def is_close_with_tol(a, b, tol=0.01 + 1e-9):
        return np.isclose(a, b, atol=tol, rtol=0)

    # --- Q02 RECONCILIATION ---
    t0 = time.time()
    df_q02_sql = pd.read_sql_query(queries['q02_plan_summary'], con_sql)
    t_q02_sql = time.time() - t0

    t0 = time.time()
    # Pandas implementation
    q02_merged = plans.merge(subs, on='plan_id', how='inner')
    df_q02_pd = q02_merged.groupby('plan_id').agg(
        subscribers=('subscriber_id', 'count'),
        avg_charges_inr=('monthly_charges_inr', 'mean'),
        churn_rate_pct=('churned', lambda x: x.mean() * 100.0)
    ).reset_index().sort_values('plan_id').reset_index(drop=True)
    t_q02_pd = time.time() - t0

    q02_match = len(df_q02_sql) == len(df_q02_pd) and \
                np.all(df_q02_sql['subscribers'] == df_q02_pd['subscribers']) and \
                np.all(is_close_with_tol(df_q02_sql['avg_charges_inr'], df_q02_pd['avg_charges_inr'])) and \
                np.all(is_close_with_tol(df_q02_sql['churn_rate_pct'], df_q02_pd['churn_rate_pct']))
    recon_rows.append({"query": "q02", "engine": "pandas", "rows_sql": len(df_q02_sql), "rows_other": len(df_q02_pd), "match": q02_match})

    # --- Q03 RECONCILIATION ---
    t0 = time.time()
    df_q03_sql = pd.read_sql_query(queries['q03_plan_leftjoin'], con_sql)
    t_q03_sql = time.time() - t0

    t0 = time.time()
    q03_merged = plans.merge(subs, on='plan_id', how='left')
    df_q03_pd = q03_merged.groupby(['plan_id', 'plan_name'], dropna=False).agg(
        subscribers=('subscriber_id', 'count')
    ).reset_index().sort_values('plan_id').reset_index(drop=True)
    t_q03_pd = time.time() - t0

    q03_match = len(df_q03_sql) == len(df_q03_pd) and \
                np.all(df_q03_sql['plan_id'] == df_q03_pd['plan_id']) and \
                np.all(df_q03_sql['subscribers'] == df_q03_pd['subscribers'])
    recon_rows.append({"query": "q03", "engine": "pandas", "rows_sql": len(df_q03_sql), "rows_other": len(df_q03_pd), "match": q03_match})

    # --- Q05 RECONCILIATION ---
    t0 = time.time()
    df_q05_sql = pd.read_sql_query(queries['q05_set_operations'], con_sql)
    t_q05_sql = time.time() - t0

    t0 = time.time()
    billing_subs = set(tickets[tickets['category'] == 'billing']['subscriber_id'])
    router_subs = set(tickets[tickets['category'] == 'router']['subscriber_id'])

    n_union_all = len(tickets[tickets['category'] == 'billing']['subscriber_id'].unique()) + len(tickets[tickets['category'] == 'router']['subscriber_id'].unique())
    n_union = len(billing_subs.union(router_subs))
    n_intersect = len(billing_subs.intersection(router_subs))
    n_billing_only = len(billing_subs.difference(router_subs))

    df_q05_pd = pd.DataFrame([{
        "n_union_all": n_union_all,
        "n_union": n_union,
        "n_intersect": n_intersect,
        "n_billing_only": n_billing_only
    }])
    t_q05_pd = time.time() - t0

    q05_match = len(df_q05_sql) == len(df_q05_pd) and \
                int(df_q05_sql.loc[0, 'n_union']) == n_union and \
                int(df_q05_sql.loc[0, 'n_intersect']) == n_intersect and \
                int(df_q05_sql.loc[0, 'n_billing_only']) == n_billing_only
    recon_rows.append({"query": "q05", "engine": "pandas", "rows_sql": len(df_q05_sql), "rows_other": len(df_q05_pd), "match": q05_match})

    # --- Q07 RECONCILIATION ---
    t0 = time.time()
    df_q07_sql = pd.read_sql_query(queries['q07_top_per_city'], con_sql)
    t_q07_sql = time.time() - t0

    # Pandas Window Function replication
    t0 = time.time()
    subs_sorted = subs.sort_values(by=['city', 'monthly_charges_inr', 'subscriber_id'], ascending=[True, False, True]).copy()
    subs_sorted['row_num'] = subs_sorted.groupby('city').cumcount() + 1
    subs_sorted['rnk'] = subs_sorted.groupby('city')['monthly_charges_inr'].rank(method='min', ascending=False).astype(int)
    subs_sorted['dense_rnk'] = subs_sorted.groupby('city')['monthly_charges_inr'].rank(method='dense', ascending=False).astype(int)
    subs_sorted['city_avg_charges_inr'] = subs_sorted.groupby('city')['monthly_charges_inr'].transform('mean')

    df_q07_pd = subs_sorted[subs_sorted['row_num'] <= 3][[
        'city', 'subscriber_id', 'monthly_charges_inr', 'row_num', 'rnk', 'dense_rnk', 'city_avg_charges_inr'
    ]].sort_values(by=['city', 'row_num']).reset_index(drop=True)
    t_q07_pd = time.time() - t0

    q07_match_pd = len(df_q07_sql) == len(df_q07_pd) and \
                   np.all(df_q07_sql['subscriber_id'].values == df_q07_pd['subscriber_id'].values) and \
                   np.all(is_close_with_tol(df_q07_sql['city_avg_charges_inr'].values, df_q07_pd['city_avg_charges_inr'].values))
    recon_rows.append({"query": "q07", "engine": "pandas", "rows_sql": len(df_q07_sql), "rows_other": len(df_q07_pd), "match": q07_match_pd})

    # DuckDB replication on q07
    t0 = time.time()
    df_q07_dd = duckdb.sql("""
        WITH ranked_subs AS (
            SELECT
                city,
                subscriber_id,
                monthly_charges_inr,
                ROW_NUMBER() OVER (PARTITION BY city ORDER BY monthly_charges_inr DESC, subscriber_id ASC) AS row_num,
                RANK() OVER (PARTITION BY city ORDER BY monthly_charges_inr DESC) AS rnk,
                DENSE_RANK() OVER (PARTITION BY city ORDER BY monthly_charges_inr DESC) AS dense_rnk,
                AVG(monthly_charges_inr) OVER (PARTITION BY city) AS city_avg_charges_inr
            FROM subs
        )
        SELECT city, subscriber_id, monthly_charges_inr, row_num, rnk, dense_rnk, city_avg_charges_inr
        FROM ranked_subs
        WHERE row_num <= 3
        ORDER BY city ASC, row_num ASC
    """).df()
    t_q07_dd = time.time() - t0

    q07_match_dd = len(df_q07_sql) == len(df_q07_dd) and \
                   np.all(df_q07_sql['subscriber_id'].values == df_q07_dd['subscriber_id'].values)
    recon_rows.append({"query": "q07", "engine": "duckdb", "rows_sql": len(df_q07_sql), "rows_other": len(df_q07_dd), "match": q07_match_dd})

    # --- Q08 RECONCILIATION ---
    t0 = time.time()
    df_q08_sql = pd.read_sql_query(queries['q08_usage_trend'], con_sql)
    t_q08_sql = time.time() - t0

    # Pandas version for Q08
    t0 = time.time()
    usage_oct = usage[usage['month'] == '2026-10'].set_index('subscriber_id')['data_gb']
    usage_sep = usage[usage['month'] == '2026-09'].set_index('subscriber_id')['data_gb']

    usage_sorted = usage.sort_values(by=['subscriber_id', 'month']).copy()
    usage_sorted['moving_avg'] = usage_sorted.groupby('subscriber_id')['data_gb'].transform(lambda x: x.rolling(3, min_periods=1).mean())

    df_w_oct = usage_sorted[usage_sorted['month'] == '2026-10'].set_index('subscriber_id')

    df_q08_pd = pd.DataFrame(index=subs['subscriber_id'].unique())
    df_q08_pd.index.name = 'subscriber_id'
    df_q08_pd['usage_oct_gb'] = usage_oct
    df_q08_pd['usage_sep_gb'] = usage_sep
    df_q08_pd['usage_change_pct'] = ((df_q08_pd['usage_oct_gb'] - df_q08_pd['usage_sep_gb']) / df_q08_pd['usage_sep_gb']) * 100.0
    df_q08_pd['usage_3m_avg_gb'] = df_w_oct['moving_avg']
    df_q08_pd = df_q08_pd.reset_index().sort_values(by='subscriber_id').reset_index(drop=True)

    t_q08_pd = time.time() - t0

    # Align comparisons by indexing/sorting
    df_q08_sql_aligned = df_q08_sql.sort_values('subscriber_id').reset_index(drop=True)
    df_q08_pd_aligned = df_q08_pd.sort_values('subscriber_id').reset_index(drop=True)

    q08_match = len(df_q08_sql_aligned) == len(df_q08_pd_aligned) and \
                np.all(is_close_with_tol(df_q08_sql_aligned['usage_change_pct'].values, df_q08_pd_aligned['usage_change_pct'].values)) and \
                np.all(is_close_with_tol(df_q08_sql_aligned['usage_3m_avg_gb'].values, df_q08_pd_aligned['usage_3m_avg_gb'].values))
    recon_rows.append({"query": "q08", "engine": "pandas", "rows_sql": len(df_q08_sql), "rows_other": len(df_q08_pd), "match": q08_match})

    # DuckDB metrics collection for q08
    t0 = time.time()
    df_q08_dd = duckdb.sql("""
        WITH usage_pivot AS (
            SELECT
                subscriber_id,
                MAX(CASE WHEN month = '2026-10' THEN data_gb END) AS usage_oct_gb,
                MAX(CASE WHEN month = '2026-09' THEN data_gb END) AS usage_sep_gb
            FROM usage
            GROUP BY subscriber_id
        ),
        usage_window AS (
            SELECT
                subscriber_id,
                month,
                data_gb,
                AVG(data_gb) OVER (PARTITION BY subscriber_id ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) AS moving_avg
            FROM usage
        )
        SELECT
            u.subscriber_id,
            u.usage_oct_gb,
            u.usage_sep_gb,
            ROUND(((u.usage_oct_gb - u.usage_sep_gb) / u.usage_sep_gb) * 100.0, 2) AS usage_change_pct,
            ROUND(w.moving_avg, 2) AS usage_3m_avg_gb
        FROM usage_pivot u
        JOIN usage_window w ON u.subscriber_id = w.subscriber_id
        WHERE w.month = '2026-10'
        ORDER BY u.subscriber_id ASC;
    """).df()
    t_q08_dd = time.time() - t0

    # Export outcomes
    df_recon = pd.DataFrame(recon_rows)
    df_recon.to_csv("outputs/sql_pandas_reconciliation.csv", index=False)

    performance_rows = [
        {"engine": "sqlite", "query": "q07", "seconds": t_q07_sql},
        {"engine": "pandas", "query": "q07", "seconds": t_q07_pd},
        {"engine": "duckdb", "query": "q07", "seconds": t_q07_dd},
        {"engine": "sqlite", "query": "q08", "seconds": t_q08_sql},
        {"engine": "pandas", "query": "q08", "seconds": t_q08_pd},
        {"engine": "duckdb", "query": "q08", "seconds": t_q08_dd}
    ]
    df_perf = pd.DataFrame(performance_rows)
    df_perf.to_csv("outputs/engine_comparison.csv", index=False)

    print("Reconciliation completed successfully.")
    con_sql.close()

if __name__ == "__main__":
    main()
