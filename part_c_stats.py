import os
import json
import numpy as np
import pandas as pd
from scipy import stats

def main():
    os.makedirs("outputs", exist_ok=True)

    # Load datasets
    tickets = pd.read_csv("data/clean/tickets.csv")
    closed_tickets = tickets[tickets["resolution_hours"].notna() & (tickets["resolution_hours"] != "")].copy()
    closed_tickets["resolution_hours"] = closed_tickets["resolution_hours"].astype(float)
    vals = closed_tickets["resolution_hours"].values

    # Task 1: Outliers and Descriptives
    n = len(vals)
    mean_val = np.mean(vals)
    median_val = np.median(vals)
    std_samp = np.std(vals, ddof=1)
    std_pop = np.std(vals, ddof=0)
    skew_val = pd.Series(vals).skew()
    q1 = np.percentile(vals, 25)
    q3 = np.percentile(vals, 75)
    iqr = q3 - q1

    descriptives = [
        ("n", n),
        ("mean", mean_val),
        ("median", median_val),
        ("std_sample", std_samp),
        ("std_population", std_pop),
        ("skew", skew_val),
        ("q1", q1),
        ("q3", q3)
    ]
    pd.DataFrame(descriptives, columns=["metric", "value"]).to_csv("outputs/descriptives.csv", index=False)

    outliers_data = []
    for k in [1.0, 1.5, 3.0]:
        upper_fence = q3 + k * iqr
        cnt = np.sum(vals > upper_fence)
        outliers_data.append(("IQR", k, cnt))

    z_scores = np.abs((vals - mean_val) / std_pop)
    cnt_z = np.sum(z_scores > 3)
    outliers_data.append(("z-score", 3.0, cnt_z))
    pd.DataFrame(outliers_data, columns=["method", "parameter", "count"]).to_csv("outputs/outliers.csv", index=False)

    # Task 2: CLT & Sampling
    # Share / Share population for Total Variation Distance
    pop_shares = closed_tickets["city"].value_counts(normalize=True).to_dict()

    def get_sampling_metrics(sample, method, n_size):
        sample_mean = sample["resolution_hours"].mean()
        err = abs(sample_mean - mean_val)
        samp_shares = sample["city"].value_counts(normalize=True).to_dict()
        tvd = 0.5 * sum(abs(samp_shares.get(c, 0.0) - pop_shares.get(c, 0.0)) for c in set(pop_shares.keys()) | set(samp_shares.keys()))
        return {"method": method, "n": n_size, "mean_error": err, "city_tvd": tvd}

    srs_samp = closed_tickets.sample(400, random_state=7)
    strat_samp = closed_tickets.groupby("city", group_keys=False).sample(frac=400/len(closed_tickets), random_state=7)
    convenience_samp = closed_tickets.sort_values(by=["city", "ticket_id"]).head(400)

    sampling_df = pd.DataFrame([
        get_sampling_metrics(srs_samp, "srs", len(srs_samp)),
        get_sampling_metrics(strat_samp, "stratified", len(strat_samp)),
        get_sampling_metrics(convenience_samp, "convenience", len(convenience_samp))
    ])
    sampling_df.to_csv("outputs/sampling.csv", index=False)

    # CLT Simulation
    rng = np.random.default_rng(42)
    clt_samples = rng.choice(vals, size=(500, 50), replace=True)
    sample_means = clt_samples.mean(axis=1)
    empirical_sd = np.std(sample_means, ddof=1)
    theoretical_se = std_pop / np.sqrt(50)
    clt_json = {
        "empirical_sd_of_means": float(empirical_sd),
        "theoretical_se": float(theoretical_se),
        "ratio": float(empirical_sd / theoretical_se),
        "skew_of_means": float(pd.Series(sample_means).skew()),
        "skew_of_population": float(skew_val)
    }
    with open("outputs/clt.json", "w") as f:
        json.dump(clt_json, f, indent=2)

    # Task 3: Hypothesis Tests
    hypothesis_results = []

    # T1
    t_stat_t1, p_val_t1 = stats.ttest_1samp(vals, 24.0)
    hypo_decision_t1 = "reject_H0" if p_val_t1 < 0.05 else "fail_to_reject_H0"
    hypothesis_results.append(("T1", "One-sample mean equals 24", t_stat_t1, n - 1, p_val_t1, hypo_decision_t1))

    # T2
    closed_tickets["created_at"] = pd.to_datetime(closed_tickets["created_at"])
    is_weekend = closed_tickets["created_at"].dt.dayofweek >= 5
    weekday_vals = vals[~is_weekend]
    weekend_vals = vals[is_weekend]
    n1, n2 = len(weekday_vals), len(weekend_vals)
    s1_sq, s2_sq = np.var(weekday_vals, ddof=1), np.var(weekend_vals, ddof=1)
    t_stat_t2 = (np.mean(weekday_vals) - np.mean(weekend_vals)) / np.sqrt(s1_sq/n1 + s2_sq/n2)
    df_t2 = n1 + n2 - 2
    p_val_t2 = 2 * (1 - stats.t.cdf(abs(t_stat_t2), df_t2))
    hypo_decision_t2 = "reject_H0" if p_val_t2 < 0.05 else "fail_to_reject_H0"
    hypothesis_results.append(("T2", "Two-sample weekday vs weekend", t_stat_t2, df_t2, p_val_t2, hypo_decision_t2))

    # T3
    agents = pd.read_csv("data/agents.csv")
    diffs = agents["hours_before"].values - agents["hours_after"].values
    t_stat_t3, p_val_t3 = stats.ttest_1samp(diffs, 0.0)
    hypo_decision_t3 = "reject_H0" if p_val_t3 < 0.05 else "fail_to_reject_H0"
    hypothesis_results.append(("T3", "Paired agents hours diff equals 0", t_stat_t3, len(diffs) - 1, p_val_t3, hypo_decision_t3))

    # T4
    metro_cities = ["Bengaluru", "Delhi", "Hyderabad", "Mumbai"]
    metro_groups = [vals[closed_tickets["city"] == city] for city in metro_cities]
    f_stat, p_val_t4 = stats.f_oneway(*metro_groups)
    hypo_decision_t4 = "reject_H0" if p_val_t4 < 0.05 else "fail_to_reject_H0"
    hypothesis_results.append(("T4", "One-way ANOVA metro cities", f_stat, len(metro_cities) - 1, p_val_t4, hypo_decision_t4))

    # T5
    metro_tickets = closed_tickets[closed_tickets["city"].isin(metro_cities)]
    contingency_table = pd.crosstab(metro_tickets["city"], metro_tickets["channel"])
    chi2, p_val_t5, dof_t5, _ = stats.chi2_contingency(contingency_table)
    hypo_decision_t5 = "reject_H0" if p_val_t5 < 0.05 else "fail_to_reject_H0"
    hypothesis_results.append(("T5", "Chi-square city vs channel", chi2, dof_t5, p_val_t5, hypo_decision_t5))

    pd.DataFrame(hypothesis_results, columns=["test_id", "description", "statistic", "df", "p_value", "decision"]).to_csv("outputs/hypothesis_tests.csv", index=False)

    # Task 4: Confidence Intervals
    ci_records = []
    for city in metro_cities:
        city_vals = vals[closed_tickets["city"] == city]
        nc = len(city_vals)
        mc = np.mean(city_vals)
        sc = np.std(city_vals, ddof=1)
        ci_offset = stats.t.ppf(0.975, nc - 1) * (sc / np.sqrt(nc))
        ci_records.append((city, nc, mc, mc - ci_offset, mc + ci_offset))
    pd.DataFrame(ci_records, columns=["city", "n", "mean", "ci_low", "ci_high"]).to_csv("outputs/confidence_intervals.csv", index=False)

    # Task 5: Error Rates & Power Simulation
    scenarios = [(24, 40), (28, 40), (24, 160), (28, 160)]
    error_records = []
    for true_mean, sample_size in scenarios:
        shifted_vals = vals - mean_val + true_mean
        rng_sim = np.random.default_rng(11)
        rejections = 0
        for _ in range(2000):
            draw = rng_sim.choice(shifted_vals, size=sample_size, replace=True)
            t_sim, p_sim = stats.ttest_1samp(draw, 24.0)
            if p_sim < 0.05:
                rejections += 1
        error_records.append((true_mean, sample_size, rejections / 2000.0))
    pd.DataFrame(error_records, columns=["true_mean", "sample_size", "rejection_rate"]).to_csv("outputs/error_rates.csv", index=False)

if __name__ == "__main__":
    main()
