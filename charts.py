import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd
import numpy as np

def chart_city_bar(tickets):
    closed_tickets = tickets[tickets["resolution_hours"].notna() & (tickets["resolution_hours"] != "")].copy()
    closed_tickets["resolution_hours"] = closed_tickets["resolution_hours"].astype(float)
    metro_cities = ["Bengaluru", "Delhi", "Hyderabad", "Mumbai"]
    metro = closed_tickets[closed_tickets["city"].isin(metro_cities)]

    means = metro.groupby("city")["resolution_hours"].mean().reindex(metro_cities).reset_index()

    fig, ax = plt.subplots(figsize=(6, 4))
    sns.barplot(data=means, x="city", y="resolution_hours", ax=ax, hue="city", legend=False)
    ax.set_title("Metro Cities Mean Resolution: 1st Analysis")
    ax.set_ylim(bottom=0)
    return fig

def chart_resolution_hist(tickets):
    closed_tickets = tickets[tickets["resolution_hours"].notna() & (tickets["resolution_hours"] != "")].copy()
    closed_tickets["resolution_hours"] = closed_tickets["resolution_hours"].astype(float)

    fig, ax = plt.subplots(figsize=(6, 4))
    ax.hist(closed_tickets["resolution_hours"], bins=15, edgecolor="k")
    ax.set_title("Resolution Hours Spread (15 bins)")
    return fig

def chart_corr_heatmap(features):
    # Keep numeric only for correlation
    numeric_cols = features.select_dtypes(include=[np.number])
    corr = numeric_cols.corr()

    fig, ax = plt.subplots(figsize=(8, 6))
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="coolwarm", ax=ax)
    ax.set_title("Subscriber Metrics Correlations: Matrix 1")
    return fig
