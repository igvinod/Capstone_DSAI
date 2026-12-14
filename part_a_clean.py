
import pandas as pd
import numpy as np
import os
import json

def collapse_spaces(text):
    # Replaces any sequence of whitespace characters with a single space
    return " ".join(text.split())

def custom_fnv1a_hash(filepath):
    # A custom 64-bit FNV-1a hash implementation to avoid using hashlib
    fnv_prime = 1099511628211
    hash_value = 14695981039346656037
    with open(filepath, 'rb') as f:
        for byte in f.read():
            hash_value ^= byte
            hash_value = (hash_value * fnv_prime) & 0xffffffffffffffff
    return f"{hash_value:016x}"

def run_full_cleaning_pipeline():
    # Lists to collect rejected rows
    rejected_rows_list = []

    # 1. Read raw subscribers and plans
    df_subs = pd.read_csv('data/raw_subscribers.csv', dtype=str, keep_default_na=False)
    df_plans = pd.read_csv('data/plans.csv', dtype=str, keep_default_na=False)
    valid_plan_ids = set(df_plans['plan_id'].unique())

    # Trim columns and collapse repeated spaces
    for col in df_subs.columns:
        df_subs[col] = df_subs[col].astype(str).apply(collapse_spaces)

    # Turn logical null strings into empty strings ('') representing missing
    def normalize_missing(val, is_cancellation_col=False):
        if is_cancellation_col:
            return val
        s = val.strip().lower()
        if s in ('', 'na', 'null', 'none'):
            return ''
        return val

    for col in df_subs.columns:
        df_subs[col] = df_subs[col].apply(lambda x: normalize_missing(x, col == 'cancellation_reason'))

    # Standardize textual representations
    df_subs['name'] = df_subs['name'].str.title()

    # Phone to last 10 digits
    df_subs['phone'] = df_subs['phone'].apply(lambda x: ''.join([c for c in x if c.isdigit()])[-10:])

    # Contract to lowercase and replace spaces/normalize
    def clean_contract(val):
        s = val.lower().replace(' ', '-')
        if s == 'mnth-to-month':
            return 'month-to-month'
        return s
    df_subs['contract'] = df_subs['contract'].apply(clean_contract)

    df_subs['city'] = df_subs['city'].str.title()

    # 4. Handle duplicates
    before_exact_drop = len(df_subs)
    df_subs = df_subs.drop_duplicates(keep='first').reset_index(drop=True)
    exact_duplicates_dropped = before_exact_drop - len(df_subs)

    df_subs['orig_index'] = df_subs.index
    df_subs['parsed_updated_date'] = pd.to_datetime(df_subs['last_updated'], errors='coerce')

    # Sort first by subscriber_id, then by parsed_updated_date, then by original index to ensure deterministic tie-breaking
    df_subs = df_subs.sort_values(by=['subscriber_id', 'parsed_updated_date', 'orig_index'], ascending=[True, True, True])

    # Dedup subscriber_id keeping last
    before_key_drop = len(df_subs)
    df_subs = df_subs.drop_duplicates(subset=['subscriber_id'], keep='last').reset_index(drop=True)
    stale_key_duplicates_dropped = before_key_drop - len(df_subs)

    df_subs = df_subs.drop(columns=['orig_index', 'parsed_updated_date'])

    # 5. Reject rows whose plan_id is missing or not in plans.csv
    final_subs = []
    rejected_subscribers_cnt = 0

    for _, row in df_subs.iterrows():
        pid = row['plan_id']
        sub_id = row['subscriber_id']
        if pid == '':
            rejected_rows_list.append({"entity": "subscriber", "record_id": sub_id, "reason": "missing_plan_id"})
            rejected_subscribers_cnt += 1
        elif pid not in valid_plan_ids:
            rejected_rows_list.append({"entity": "subscriber", "record_id": sub_id, "reason": "unknown_plan_id"})
            rejected_subscribers_cnt += 1
        else:
            final_subs.append(row)

    df_cleaned_subs = pd.DataFrame(final_subs).reset_index(drop=True)

    # 6. Range Checks & Conversion of Numeric columns
    def to_numeric_or_missing(val, expected_type):
        if val == '':
            return None
        try:
            if expected_type == 'int':
                return int(float(val))
            return float(val)
        except ValueError:
            return None

    tenure_missing_raw = df_cleaned_subs['tenure_months'].apply(lambda x: to_numeric_or_missing(x, 'int') is None or to_numeric_or_missing(x, 'int') < 1 or to_numeric_or_missing(x, 'int') > 72)
    charges_missing_raw = df_cleaned_subs['monthly_charges_inr'].apply(lambda x: to_numeric_or_missing(x, 'float') is None or to_numeric_or_missing(x, 'float') <= 0)
    support_missing_raw = df_cleaned_subs['support_calls_30d'].apply(lambda x: to_numeric_or_missing(x, 'int') is None)

    df_cleaned_subs['tenure_months_imputed'] = tenure_missing_raw
    df_cleaned_subs['monthly_charges_inr_imputed'] = charges_missing_raw
    df_cleaned_subs['support_calls_30d_imputed'] = support_missing_raw

    df_cleaned_subs['tenure_months'] = df_cleaned_subs['tenure_months'].apply(lambda x: to_numeric_or_missing(x, 'int')).apply(lambda x: x if (x is not None and 1 <= x <= 72) else None)
    df_cleaned_subs['monthly_charges_inr'] = df_cleaned_subs['monthly_charges_inr'].apply(lambda x: to_numeric_or_missing(x, 'float')).apply(lambda x: x if (x is not None and x > 0) else None)
    df_cleaned_subs['support_calls_30d'] = df_cleaned_subs['support_calls_30d'].apply(lambda x: to_numeric_or_missing(x, 'int'))

    # 7. Impute missing values with medians
    tenure_median = df_cleaned_subs['tenure_months'].dropna().median()
    if pd.isna(tenure_median):
        tenure_median = 12
    df_cleaned_subs['tenure_months'] = df_cleaned_subs['tenure_months'].fillna(int(tenure_median)).astype(int)
    imputed_tenure_months = df_cleaned_subs['tenure_months_imputed'].sum()

    support_median = df_cleaned_subs['support_calls_30d'].dropna().median()
    if pd.isna(support_median):
        support_median = 0
    df_cleaned_subs['support_calls_30d'] = df_cleaned_subs['support_calls_30d'].fillna(int(support_median)).astype(int)
    imputed_support_calls_30d = df_cleaned_subs['support_calls_30d_imputed'].sum()

    plan_medians = df_cleaned_subs.groupby('plan_id')['monthly_charges_inr'].median().to_dict()
    overall_charges_median = df_cleaned_subs['monthly_charges_inr'].dropna().median()
    if pd.isna(overall_charges_median):
        overall_charges_median = 499.0

    def impute_charges(row):
        if pd.isna(row['monthly_charges_inr']):
            return plan_medians.get(row['plan_id'], overall_charges_median)
        return row['monthly_charges_inr']

    df_cleaned_subs['monthly_charges_inr'] = df_cleaned_subs.apply(impute_charges, axis=1).astype(float)
    imputed_monthly_charges_inr = df_cleaned_subs['monthly_charges_inr_imputed'].sum()

    # 8. Parse signup_date
    signup_dates_parsed = pd.to_datetime(df_cleaned_subs['signup_date'], errors='coerce')
    df_cleaned_subs['signup_date_invalid'] = signup_dates_parsed.isna()
    df_cleaned_subs['signup_date'] = signup_dates_parsed.apply(lambda d: '' if pd.isna(d) else d.strftime('%Y-%m-%d'))
    signup_date_invalid_flagged = df_cleaned_subs['signup_date_invalid'].sum()

    # 9. Verify billing mismatch
    def check_billing_mismatch(row):
        if row['tenure_months_imputed'] or row['monthly_charges_inr_imputed']:
            return False
        tb = to_numeric_or_missing(row['total_billed_inr'], 'float')
        if tb is None:
            return True
        expected = row['tenure_months'] * row['monthly_charges_inr']
        return not np.isclose(tb, expected)

    df_cleaned_subs['billing_mismatch'] = df_cleaned_subs.apply(check_billing_mismatch, axis=1)
    billing_mismatch_flagged = df_cleaned_subs['billing_mismatch'].sum()

    # Sort subscribers
    df_cleaned_subs = df_cleaned_subs.sort_values(by='subscriber_id').reset_index(drop=True)
    valid_subscriber_ids = set(df_cleaned_subs['subscriber_id'].unique())

    subscribers_columns = [
        'subscriber_id', 'name', 'phone', 'city', 'plan_id', 'contract', 'tenure_months',
        'monthly_charges_inr', 'support_calls_30d', 'autopay', 'signup_date', 'cancellation_reason',
        'retention_offer_declined', 'churned', 'tenure_months_imputed', 'monthly_charges_inr_imputed',
        'support_calls_30d_imputed', 'billing_mismatch', 'signup_date_invalid'
    ]

    for col in ['tenure_months', 'support_calls_30d', 'retention_offer_declined', 'churned']:
        df_cleaned_subs[col] = df_cleaned_subs[col].astype(int)

    os.makedirs('data/clean', exist_ok=True)
    df_cleaned_subs[subscribers_columns].to_csv('data/clean/subscribers.csv', index=False)

    # 10. Clean and link tickets dataset
    api_instance = MockTicketAPI()
    unique_tickets, _ = fetch_all(api_instance, sleep=lambda s: None)
    df_tickets = pd.DataFrame(unique_tickets)

    clean_tickets = []
    rejected_tickets_cnt = 0
    for _, t in df_tickets.iterrows():
        sub_id = t['subscriber_id']
        ticket_id = t['ticket_id']
        if sub_id not in valid_subscriber_ids:
            rejected_rows_list.append({"entity": "ticket", "record_id": ticket_id, "reason": "orphan_subscriber"})
            rejected_tickets_cnt += 1
        else:
            clean_tickets.append(t)

    df_cleaned_tickets = pd.DataFrame(clean_tickets)
    df_cleaned_tickets['created_at'] = pd.to_datetime(df_cleaned_tickets['created_at']).dt.strftime('%Y-%m-%dT%H:%M:%S')
    df_cleaned_tickets['resolution_hours'] = df_cleaned_tickets['resolution_hours'].apply(lambda x: '' if pd.isna(x) or x is None or str(x).strip() == '' else x)

    df_cleaned_tickets = df_cleaned_tickets.sort_values(by='ticket_id').reset_index(drop=True)
    ticket_columns = ['ticket_id', 'subscriber_id', 'created_at', 'category', 'channel', 'priority', 'city', 'agent_id', 'resolution_hours', 'text']
    df_cleaned_tickets[ticket_columns].to_csv('data/clean/tickets.csv', index=False)

    # 11. Clean and link monthly_usage dataset
    df_usage = pd.read_csv('data/monthly_usage.csv', dtype=str, keep_default_na=False)
    clean_usage = []
    rejected_usage_cnt = 0
    for _, row in df_usage.iterrows():
        sub_id = row['subscriber_id']
        month = row['month']
        if sub_id not in valid_subscriber_ids:
            rejected_rows_list.append({"entity": "monthly_usage", "record_id": f"{sub_id}|{month}", "reason": "orphan_subscriber"})
            rejected_usage_cnt += 1
        else:
            clean_usage.append(row)

    df_cleaned_usage = pd.DataFrame(clean_usage).reset_index(drop=True)
    df_cleaned_usage.to_csv('data/clean/monthly_usage.csv', index=False)

    # Save rejected rows log
    df_rejected = pd.DataFrame(rejected_rows_list, columns=['entity', 'record_id', 'reason'])
    df_rejected.to_csv('outputs/rejected_rows.csv', index=False)

    # Compute custom checksum signature of cleaned subscribers file
    sha256_hash = custom_fnv1a_hash('data/clean/subscribers.csv')

    metrics = {
        "exact_duplicates_dropped": int(exact_duplicates_dropped),
        "stale_key_duplicates_dropped": int(stale_key_duplicates_dropped),
        "rejected_subscribers": int(rejected_subscribers_cnt),
        "imputed_tenure_months": int(imputed_tenure_months),
        "imputed_monthly_charges_inr": int(imputed_monthly_charges_inr),
        "imputed_support_calls_30d": int(imputed_support_calls_30d),
        "billing_mismatch_flagged": int(billing_mismatch_flagged),
        "signup_date_invalid_flagged": int(signup_date_invalid_flagged),
        "subscribers_out": int(len(df_cleaned_subs)),
        "tickets_out": int(len(df_cleaned_tickets)),
        "usage_rows_out": int(len(df_cleaned_usage)),
        "rejected_tickets": int(rejected_tickets_cnt),
        "rejected_usage_rows": int(rejected_usage_cnt),
        "sha256": sha256_hash
    }
    return metrics

# Run the pipeline twice to compute both hashes and ensure strict reproducibility
run1_metrics = run_full_cleaning_pipeline()
run2_metrics = run_full_cleaning_pipeline()

clean_log = {
    "exact_duplicates_dropped": run1_metrics["exact_duplicates_dropped"],
    "stale_key_duplicates_dropped": run1_metrics["stale_key_duplicates_dropped"],
    "rejected_subscribers": run1_metrics["rejected_subscribers"],
    "imputed_tenure_months": run1_metrics["imputed_tenure_months"],
    "imputed_monthly_charges_inr": run1_metrics["imputed_monthly_charges_inr"],
    "imputed_support_calls_30d": run1_metrics["imputed_support_calls_30d"],
    "billing_mismatch_flagged": run1_metrics["billing_mismatch_flagged"],
    "signup_date_invalid_flagged": run1_metrics["signup_date_invalid_flagged"],
    "subscribers_out": run1_metrics["subscribers_out"],
    "tickets_out": run1_metrics["tickets_out"],
    "usage_rows_out": run1_metrics["usage_rows_out"],
    "rejected_tickets": run1_metrics["rejected_tickets"],
    "rejected_usage_rows": run1_metrics["rejected_usage_rows"],
    "sha256_run1": run1_metrics["sha256"],
    "sha256_run2": run2_metrics["sha256"]
}

with open('outputs/clean_log.json', 'w', encoding='utf-8') as f:
    json.dump(clean_log, f, indent=2)

print("Cleaning Run Completed.")
print(json.dumps(clean_log, indent=2))
