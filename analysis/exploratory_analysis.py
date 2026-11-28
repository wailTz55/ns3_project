#!/usr/bin/env python3
"""EDA charts (matplotlib) + feature ranking (ANOVA F, mutual information)."""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.feature_selection import f_classif, mutual_info_classif  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import common as C  # noqa: E402

plt.rcParams.update({"figure.dpi": 110, "axes.grid": True, "grid.alpha": 0.25,
                     "axes.spines.top": False, "axes.spines.right": False, "font.size": 10})


def save(fig, name):
    fig.tight_layout()
    fig.savefig(C.CHART_DIR / name)
    plt.close(fig)
    print(f"[eda] saved {name}")


def main():
    pk = pd.read_csv(C.PACKET_CSV)
    fl = pd.read_csv(C.FLOW_CSV)
    wn = pd.read_csv(C.WINDOW_CSV)
    cols = C.LABEL_COLORS
    backend = ", ".join(sorted(pk["backend"].unique()))
    sub = f"(data source: {backend})"

    # 1 packet size distribution
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bins = np.linspace(0, pk["pkt_len"].max() + 50, 60)
    for lab in C.LABELS:
        ax.hist(pk.loc[pk.label == lab, "pkt_len"], bins=bins, alpha=0.55, color=cols[lab], label=lab,
                weights=np.ones((pk.label == lab).sum()) / (pk.label == lab).sum())
    ax.set_xlabel("Packet size on wire [bytes]"); ax.set_ylabel("Fraction of packets")
    ax.set_title(f"Packet size distribution by traffic class {sub}"); ax.legend()
    save(fig, "01_packet_size_distribution.png")

    # 2 IAT distribution (log x)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    iat_df = pk.dropna(subset=["iat"])
    iat_df = iat_df[iat_df["iat"] > 0]
    bins = np.logspace(np.log10(max(iat_df["iat"].min(), 1e-6)), np.log10(iat_df["iat"].max()), 60)
    for lab in C.LABELS:
        d = iat_df.loc[iat_df["label"] == lab, "iat"]
        ax.hist(d, bins=bins, alpha=0.55, color=cols[lab], label=lab, weights=np.ones(len(d)) / len(d))
    ax.set_xscale("log"); ax.set_xlabel("Inter-arrival time within flow [s] (log scale)")
    ax.set_ylabel("Fraction of packets"); ax.set_title(f"Inter-arrival time distribution {sub}")
    ax.legend(); save(fig, "02_iat_distribution.png")

    # 3/4 throughput and packet rate over time (representative run, summed per class)
    run0 = sorted(wn.run_id.unique())[0]
    w0 = wn[wn.run_id == run0]
    agg = w0.groupby(["label", "window_start"]).agg(thr=("throughput_bps", "sum"),
                                                    rate=("packet_rate", "sum")).reset_index()
    # idle windows are not stored in window_metrics.csv -> fill with 0 for time-series plots
    full = np.arange(agg.window_start.min(), agg.window_start.max() + 1e-9, float(w0.window_s.iloc[0]))
    agg = (agg.set_index(["label", "window_start"])
              .reindex(pd.MultiIndex.from_product([C.LABELS, full], names=["label", "window_start"]), fill_value=0.0)
              .reset_index())
    for key, ylab, fname, title in (("thr", "Throughput [Mbit/s]", "03_throughput_over_time.png",
                                     "Throughput over time"),
                                    ("rate", "Packet rate [packets/s]", "04_packet_rate_over_time.png",
                                     "Packet rate over time")):
        fig, ax = plt.subplots(figsize=(9, 4.5))
        for lab in C.LABELS:
            d = agg[agg.label == lab]
            y = d[key] / 1e6 if key == "thr" else d[key]
            ax.plot(d.window_start, y, color=cols[lab], label=lab, lw=1.6)
        ax.set_xlabel("Simulation time [s]"); ax.set_ylabel(ylab)
        ax.set_title(f"{title} - {run0}, summed over clients per class"); ax.legend()
        save(fig, fname)

    # 5 / 6 mean packet size and mean IAT per class
    for col, ylab, fname, title, scale in (
            ("mean_pkt_size", "Mean packet size [bytes]", "05_mean_packet_size_by_class.png",
             "Mean packet size by traffic class", 1.0),
            ("mean_iat", "Mean IAT [ms]", "06_mean_iat_by_class.png", "Mean inter-arrival time by traffic class", 1e3)):
        fig, ax = plt.subplots(figsize=(6.5, 4.3))
        m = wn.groupby("label")[col].mean().reindex(C.LABELS) * scale
        s = wn.groupby("label")[col].std().reindex(C.LABELS) * scale
        ax.bar(C.LABELS, m.values, yerr=s.values, color=[cols[l] for l in C.LABELS], capsize=5, alpha=0.9)
        ax.set_ylabel(ylab); ax.set_title(title + "\n(1 s windows; error bars = std across windows)")
        save(fig, fname)

    # 7 traffic volume
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.3))
    vol = pk.groupby("label")["pkt_len"].agg(["size", "sum"]).reindex(C.LABELS)
    axes[0].bar(C.LABELS, vol["size"], color=[cols[l] for l in C.LABELS]); axes[0].set_yscale("log")
    axes[0].set_ylabel("Packets (log scale)"); axes[0].set_title("Packet count")
    axes[1].bar(C.LABELS, vol["sum"] / 1e6, color=[cols[l] for l in C.LABELS]); axes[1].set_yscale("log")
    axes[1].set_ylabel("Volume [MB] (log scale)"); axes[1].set_title("Traffic volume")
    fig.suptitle("Traffic volume comparison"); save(fig, "07_traffic_volume.png")

    # 8 correlation matrix
    feats = [f for f in C.FEATURES_MAIN if f in wn.columns]
    corr = wn[feats].corr(method="spearman")
    fig, ax = plt.subplots(figsize=(9, 7.5))
    im = ax.imshow(corr.values, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(feats))); ax.set_xticklabels(feats, rotation=75, ha="right")
    ax.set_yticks(range(len(feats))); ax.set_yticklabels(feats); ax.grid(False)
    fig.colorbar(im, ax=ax, label="Spearman correlation"); ax.set_title("Correlation matrix of window metrics")
    save(fig, "08_correlation_matrix.png")

    # feature ranking
    X = wn[feats].to_numpy(float)
    y = wn["label"].to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        F, p = f_classif(X, y)
    mi = mutual_info_classif(X, y, random_state=0)
    # F = inf <=> zero within-class variance (a class is constant in that feature)
    zero_var = np.isinf(F) | np.isnan(F)
    rk = pd.DataFrame({"feature": feats, "anova_f": np.where(zero_var, np.nan, F), "anova_p": p,
                       "zero_within_class_variance": zero_var, "mutual_info": mi})
    rk["rank_f"] = rk["anova_f"].fillna(np.inf).rank(ascending=False, method="min").astype(int)
    rk["rank_mi"] = rk["mutual_info"].rank(ascending=False).astype(int)
    rk = rk.sort_values("mutual_info", ascending=False)
    rk.to_csv(C.REPORT_DIR / "feature_ranking.csv", index=False)
    top = rk.head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    ax.barh(top.feature, top.mutual_info, color="#6c5ce7")
    ax.set_xlabel("Mutual information with traffic class [nats]"); ax.set_title("Most discriminative window features")
    save(fig, "09_feature_ranking.png")

    # per-class descriptive statistics
    desc = wn.groupby("label")[feats].agg(["mean", "std", "median"]).reindex(C.LABELS)
    desc.columns = [f"{a}__{b}" for a, b in desc.columns]
    desc.to_csv(C.REPORT_DIR / "class_statistics.csv")
    print("[eda] done")


if __name__ == "__main__":
    main()
