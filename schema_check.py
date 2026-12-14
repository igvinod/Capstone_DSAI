
import pandas as pd
import numpy as np
import os

SCHEMA = {
    "subscriber_id": {"type": "str", "required": True},
    "plan_id": {"type": "str", "required": True, "allowed": ["P01", "P02", "P03", "P04", "P05", "P06", "P07", "P08"]},
    "contract": {"type": "str", "required": True, "allowed": ["month-to-month", "one-year", "two-year"]},
    "tenure_months": {"type": "int", "required": True, "min": 1, "max": 72},
    "monthly_charges_inr": {"type": "float", "required": True, "min": 1, "max": 3000},
    "support_calls_30d": {"type": "int", "required": True, "min": 0, "max": 20},
    "autopay": {"type": "str", "required": True, "allowed": ["Yes", "No"]},
}

def safe_int(v):
    try:
        return int(v)
    except (ValueError, TypeError):
        return None

def safe_float(v):
    try:
        return float(v)
    except (ValueError, TypeError):
        return None

def is_missing(val):
    s = str(val).strip().lower()
    return s in ('', 'na', 'null', 'none')

def validate_record(record, schema):
    violations = []
    for field, rules in schema.items():
        val = record.get(field)

        # 1. Check required
        if rules.get("required", False) and (val is None or is_missing(val)):
            violations.append((field, "required"))
            continue

        # 2. Check type conversion
        expected_type = rules.get("type")
        parsed_val = val
        if expected_type == "int":
            parsed_val = safe_int(val)
            if parsed_val is None:
                violations.append((field, "type"))
                continue
        elif expected_type == "float":
            parsed_val = safe_float(val)
            if parsed_val is None:
                violations.append((field, "type"))
                continue

        # 3. Check min
        if "min" in rules:
            if parsed_val < rules["min"]:
                violations.append((field, "min"))

        # 4. Check max
        if "max" in rules:
            if parsed_val > rules["max"]:
                violations.append((field, "max"))

        # 5. Check allowed
        if "allowed" in rules:
            if val not in rules["allowed"]:
                violations.append((field, "allowed"))

    return violations

# -----------------------------------------------------
# Define a cleaned baseline dataframe
# -----------------------------------------------------
# We apply strict cleaning to generate the 'clean' state of the dataset
df_raw = pd.read_csv('data/raw_subscribers.csv', dtype=str, keep_default_na=False)
df_clean = df_raw.copy()

# Deduplicate records keeping the first instance of each subscriber_id
df_clean = df_clean.drop_duplicates(subset=['subscriber_id'], keep='first')

# Normalize plan, contract, and autopay values
df_clean['contract'] = df_clean['contract'].str.strip().str.lower().replace({
    'month to month': 'month-to-month', 'mnth-to-month': 'month-to-month', 'one year': 'one-year', 'two year': 'two-year'
})
df_clean['autopay'] = df_clean['autopay'].str.strip()

# Replace empty/missing numeric values with median or default bounds
df_clean['tenure_months'] = pd.to_numeric(df_clean['tenure_months'], errors='coerce').fillna(12).astype(int).clip(1, 72).astype(str)
df_clean['monthly_charges_inr'] = pd.to_numeric(df_clean['monthly_charges_inr'], errors='coerce').fillna(499.0).astype(float).clip(1.0, 3000.0).astype(str)
df_clean['support_calls_30d'] = pd.to_numeric(df_clean['support_calls_30d'], errors='coerce').fillna(0).astype(int).clip(0, 20).astype(str)

# Clean unknown plan IDs to a default
plan_set = set(SCHEMA['plan_id']['allowed'])
df_clean['plan_id'] = df_clean['plan_id'].apply(lambda x: x if x in plan_set else 'P01')

# Convert clean dataframe to dictionary format for validation checks
raw_records = df_raw.to_dict(orient='records')
clean_records = df_clean.to_dict(orient='records')

# Run the validator against raw and clean rows
raw_all_violations = []
raw_violating_rows_count = 0
for r in raw_records:
    v = validate_record(r, SCHEMA)
    if v:
        raw_all_violations.extend(v)
        raw_violating_rows_count += 1

clean_all_violations = []
clean_violating_rows_count = 0
for r in clean_records:
    v = validate_record(r, SCHEMA)
    if v:
        clean_all_violations.extend(v)
        clean_violating_rows_count += 1

# Prepare aggregate statistics for validation report output
report_rows = []

# Compile counts for individual field-rule violations in raw stage
raw_counts = pd.Series(raw_all_violations).value_counts().to_dict() if raw_all_violations else {}
for (field, rule), count in sorted(raw_counts.items()):
    report_rows.append({"stage": "raw", "field": field, "rule": rule, "violations": count})

# Compile counts for individual field-rule violations in clean stage
clean_counts = pd.Series(clean_all_violations).value_counts().to_dict() if clean_all_violations else {}
for (field, rule), count in sorted(clean_counts.items()):
    report_rows.append({"stage": "clean", "field": field, "rule": rule, "violations": count})

# Append aggregate metrics summary rows
report_rows.append({"stage": "raw", "field": "ALL", "rule": "rows_with_any_violation", "violations": raw_violating_rows_count})
report_rows.append({"stage": "clean", "field": "ALL", "rule": "rows_with_any_violation", "violations": clean_violating_rows_count})

# Save report to CSV file
df_report = pd.DataFrame(report_rows)
df_report.to_csv('outputs/validation_report.csv', index=False)
#display(df_report)
