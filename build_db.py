import sqlite3
import pandas as pd
import os

def build_database():
    db_path = "data/care.db"

    # Remove existing database to prevent UNIQUE/duplicate inserts on subsequent runs
    if os.path.exists(db_path):
        os.remove(db_path)

    # Connect and enable Foreign Key constraints
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON;")

    # Read and execute schema
    with open("schema.sql", "r", encoding="utf-8") as f:
        con.executescript(f.read())

    # 1. Load Plans
    df_plans = pd.read_csv("data/plans.csv")
    df_plans.to_sql("plans", con, if_exists="append", index=False)

    # 2. Load Agents
    df_agents = pd.read_csv("data/agents.csv")
    df_agents.to_sql("agents", con, if_exists="append", index=False)

    # 3. Load Cleaned Subscribers
    df_subs = pd.read_csv("data/clean/subscribers.csv")
    # Drop bookkeeping columns
    bookkeeping_cols = [
        "tenure_months_imputed", "monthly_charges_inr_imputed",
        "support_calls_30d_imputed", "billing_mismatch", "signup_date_invalid"
    ]
    df_subs = df_subs.drop(columns=bookkeeping_cols, errors="ignore")
    # Convert autopay ("Yes"/"No") to 1/0 integer representation
    df_subs["autopay"] = df_subs["autopay"].map({"Yes": 1, "No": 0})
    df_subs.to_sql("subscribers", con, if_exists="append", index=False)

    # 4. Load Cleaned Tickets
    df_tickets = pd.read_csv("data/clean/tickets.csv")
    # Ensure empty/null resolution_hours are loaded as None
    df_tickets["resolution_hours"] = pd.to_numeric(df_tickets["resolution_hours"], errors="coerce")
    df_tickets.to_sql("tickets", con, if_exists="append", index=False)

    # 5. Load Cleaned Monthly Usage
    df_usage = pd.read_csv("data/clean/monthly_usage.csv")
    df_usage.to_sql("monthly_usage", con, if_exists="append", index=False)

    # Run constraint validation tests
    test_results = []

    def run_constraint_test(test_name, sql, params=(), is_default_test=False):
        con.execute("SAVEPOINT test_savepoint;")
        try:
            if is_default_test:
                con.execute(sql, params)
                cur = con.execute("SELECT country, support_calls_30d FROM subscribers WHERE subscriber_id = ?;", (params[0],))
                country, support_calls_30d = cur.fetchone()
                test_results.append({
                    "test": test_name,
                    "raised": "false",
                    "message": f"country={country};support_calls_30d={support_calls_30d}"
                })
            else:
                con.execute(sql, params)
                test_results.append({
                    "test": test_name,
                    "raised": "false",
                    "message": "No exception raised"
                })
        except sqlite3.IntegrityError as e:
            test_results.append({
                "test": test_name,
                "raised": "true",
                "message": str(e)
            })
        finally:
            con.execute("ROLLBACK TO test_savepoint;")
            con.execute("RELEASE test_savepoint;")

    # Grab some real sample ids for valid constraints testing
    first_sub = con.execute("SELECT subscriber_id, phone, plan_id FROM subscribers LIMIT 1;").fetchone()
    sub_id_real, phone_real, plan_id_real = first_sub
    agent_id_real = con.execute("SELECT agent_id FROM agents LIMIT 1;").fetchone()[0]

    # Test 1: fk_unknown_plan
    run_constraint_test(
        "fk_unknown_plan",
        "INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months, monthly_charges_inr, autopay, retention_offer_declined, churned) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
        ("TEST_SUB_1", "Test Name", "0000000001", "Mumbai", "P99", "month-to-month", 12, 499.0, 0, 0, 0)
    )

    # Test 2: pk_duplicate
    run_constraint_test(
        "pk_duplicate",
        "INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months, monthly_charges_inr, autopay, retention_offer_declined, churned) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
        (sub_id_real, "Test Name", "0000000001", "Mumbai", plan_id_real, "month-to-month", 12, 499.0, 0, 0, 0)
    )

    # Test 3: unique_phone
    run_constraint_test(
        "unique_phone",
        "INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months, monthly_charges_inr, autopay, retention_offer_declined, churned) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
        ("TEST_SUB_2", "Test Name", phone_real, "Mumbai", plan_id_real, "month-to-month", 12, 499.0, 0, 0, 0)
    )

    # Test 4: not_null_name
    run_constraint_test(
        "not_null_name",
        "INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months, monthly_charges_inr, autopay, retention_offer_declined, churned) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
        ("TEST_SUB_3", None, "0000000002", "Mumbai", plan_id_real, "month-to-month", 12, 499.0, 0, 0, 0)
    )

    # Test 5: fk_unknown_subscriber
    run_constraint_test(
        "fk_unknown_subscriber",
        "INSERT INTO tickets (ticket_id, subscriber_id, created_at, category, channel, priority, city, agent_id, text) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);",
        ("TEST_TICK_1", "S9999", "2026-08-02T10:00:00", "billing", "app", "Low", "Mumbai", agent_id_real, "Test problem")
    )

    # Test 6: defaults
    run_constraint_test(
        "defaults",
        "INSERT INTO subscribers (subscriber_id, name, phone, city, plan_id, contract, tenure_months, monthly_charges_inr, autopay, retention_offer_declined, churned) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
        ("TEST_SUB_4", "Default Test", "0000000003", "Mumbai", plan_id_real, "month-to-month", 12, 499.0, 0, 0, 0),
        is_default_test=True
    )

    # Count records to create db_counts.csv
    tables = ["plans", "subscribers", "agents", "tickets", "monthly_usage"]
    counts = []
    for t in tables:
        cur = con.execute(f"SELECT COUNT(*) FROM {t};")
        row_count = cur.fetchone()[0]
        counts.append({"table": t, "rows": row_count})

    con.close()

    os.makedirs("outputs", exist_ok=True)
    pd.DataFrame(counts).to_csv("outputs/db_counts.csv", index=False)
    pd.DataFrame(test_results, columns=["test", "raised", "message"]).to_csv("outputs/constraint_tests.csv", index=False)

    print("Database built and populated successfully.")

if __name__ == "__main__":
    build_database()
