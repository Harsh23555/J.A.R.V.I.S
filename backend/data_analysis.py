"""
data_analysis.py — pandas + matplotlib data analysis engine.
Accepts CSV/Excel files, returns summary stats, insights, and chart PNGs.
"""
import io
import base64
import json
from pathlib import Path
from typing import Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import numpy as np
import pandas as pd

CHART_BG    = "#0a0a1a"
ACCENT      = "#7c3aed"
ACCENT2     = "#06b6d4"
TEXT_COLOR  = "#e2e8f0"


def _fig_to_b64(fig) -> str:
    buf = io.BytesIO()
    plt.savefig(buf, format="png", dpi=110, bbox_inches="tight", facecolor=fig.get_facecolor())
    buf.seek(0)
    b64 = base64.b64encode(buf.read()).decode()
    plt.close(fig)
    return b64


def _load_dataframe(filepath: str) -> pd.DataFrame:
    p = Path(filepath)
    suf = p.suffix.lower()
    if suf in (".xlsx", ".xls"):
        return pd.read_excel(filepath)
    if suf == ".json":
        try:
            return pd.read_json(filepath)
        except ValueError:
            raw = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(raw, list):
                return pd.DataFrame(raw)
            if isinstance(raw, dict):
                return pd.DataFrame([raw])
            raise
    if suf in (".txt", ".log", ".md"):
        lines = [ln for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
        return pd.DataFrame({"line_number": range(1, len(lines) + 1), "text": lines, "char_count": [len(ln) for ln in lines]})
    if suf == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(filepath)
        rows = []
        for idx, page in enumerate(reader.pages, 1):
            txt = (page.extract_text() or "").strip()
            rows.append({"page": idx, "chars": len(txt), "text": txt[:2000]})
        return pd.DataFrame(rows)
    return pd.read_csv(filepath)


# ── Charts ───────────────────────────────────────────────────────────────────

def _bar_chart(df: pd.DataFrame) -> str:
    num_cols = df.select_dtypes(include="number").columns[:6]
    if len(num_cols) == 0:
        return ""
    fig, ax = plt.subplots(figsize=(10, 4), facecolor=CHART_BG)
    ax.set_facecolor(CHART_BG)
    means = df[num_cols].mean()
    colors = plt.cm.plasma(np.linspace(0.2, 0.9, len(means)))
    bars = ax.bar(means.index, means.values, color=colors, edgecolor="none")
    ax.set_title("Column Means", color=TEXT_COLOR, fontsize=11)
    ax.tick_params(colors="#888", labelsize=8)
    for spine in ax.spines.values():
        spine.set_color("#1a1a2e")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_facecolor(CHART_BG)
    ax.yaxis.label.set_color(TEXT_COLOR)
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    return _fig_to_b64(fig)


def _correlation_heatmap(df: pd.DataFrame) -> str:
    num_df = df.select_dtypes(include="number")
    if num_df.shape[1] < 2:
        return ""
    corr = num_df.corr()
    fig, ax = plt.subplots(figsize=(8, 6), facecolor=CHART_BG)
    ax.set_facecolor(CHART_BG)
    cmap = plt.cm.RdYlGn
    im = ax.imshow(corr, cmap=cmap, vmin=-1, vmax=1)
    ax.set_xticks(range(len(corr.columns)))
    ax.set_yticks(range(len(corr.columns)))
    ax.set_xticklabels(corr.columns, rotation=45, ha="right", color=TEXT_COLOR, fontsize=8)
    ax.set_yticklabels(corr.columns, color=TEXT_COLOR, fontsize=8)
    plt.colorbar(im, ax=ax, shrink=0.8)
    ax.set_title("Correlation Heatmap", color=TEXT_COLOR, fontsize=11)
    for i in range(len(corr)):
        for j in range(len(corr.columns)):
            ax.text(j, i, f"{corr.iloc[i, j]:.2f}", ha="center", va="center",
                    color="white", fontsize=7)
    plt.tight_layout()
    return _fig_to_b64(fig)


def _trend_chart(df: pd.DataFrame) -> str:
    # Try to find a numeric column to plot trend
    num_cols = df.select_dtypes(include="number").columns
    if len(num_cols) == 0:
        return ""
    col = num_cols[0]
    fig, ax = plt.subplots(figsize=(10, 3.5), facecolor=CHART_BG)
    ax.set_facecolor(CHART_BG)
    ax.plot(range(len(df)), df[col], color=ACCENT2, linewidth=1.8)
    ax.fill_between(range(len(df)), df[col], alpha=0.1, color=ACCENT2)
    ax.set_title(f"Trend — {col}", color=TEXT_COLOR, fontsize=11)
    ax.tick_params(colors="#888", labelsize=8)
    for spine in ax.spines.values():
        spine.set_color("#1a1a2e")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    return _fig_to_b64(fig)


def _pie_chart(df: pd.DataFrame) -> str:
    cat_cols = df.select_dtypes(include=["object", "category", "string"]).columns
    if len(cat_cols) == 0:
        return ""
    col = cat_cols[0]
    vc = df[col].dropna().astype(str).value_counts().head(6)
    if len(vc) < 2:
        return ""
    fig, ax = plt.subplots(figsize=(6, 4.2), facecolor=CHART_BG)
    ax.set_facecolor(CHART_BG)
    colors = plt.cm.cool(np.linspace(0.2, 0.85, len(vc)))
    ax.pie(vc.values, labels=vc.index, autopct="%1.1f%%", colors=colors, textprops={"color": TEXT_COLOR, "fontsize": 8})
    ax.set_title(f"Distribution — {col}", color=TEXT_COLOR, fontsize=11)
    plt.tight_layout()
    return _fig_to_b64(fig)


def _scatter_chart(df: pd.DataFrame) -> str:
    num_cols = df.select_dtypes(include="number").columns
    if len(num_cols) < 2:
        return ""
    x_col, y_col = num_cols[0], num_cols[1]
    fig, ax = plt.subplots(figsize=(7, 4), facecolor=CHART_BG)
    ax.set_facecolor(CHART_BG)
    ax.scatter(df[x_col], df[y_col], color=ACCENT2, alpha=0.75, s=22)
    ax.set_title(f"Scatter — {x_col} vs {y_col}", color=TEXT_COLOR, fontsize=11)
    ax.set_xlabel(x_col, color=TEXT_COLOR, fontsize=8)
    ax.set_ylabel(y_col, color=TEXT_COLOR, fontsize=8)
    ax.tick_params(colors="#888", labelsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    return _fig_to_b64(fig)


def _histogram_chart(df: pd.DataFrame) -> str:
    num_cols = df.select_dtypes(include="number").columns
    if len(num_cols) == 0:
        return ""
    col = num_cols[0]
    vals = df[col].dropna()
    if len(vals) < 3:
        return ""
    fig, ax = plt.subplots(figsize=(7, 3.8), facecolor=CHART_BG)
    ax.set_facecolor(CHART_BG)
    ax.hist(vals, bins=min(20, max(5, int(np.sqrt(len(vals))))), color=ACCENT, alpha=0.85, edgecolor="#1e1b4b")
    ax.set_title(f"Histogram — {col}", color=TEXT_COLOR, fontsize=11)
    ax.tick_params(colors="#888", labelsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    return _fig_to_b64(fig)


# ── Core analysis functions ───────────────────────────────────────────────────

def analyze_csv(filepath: str) -> Dict:
    """Full analysis: summary stats, duplicates, insights, 6 chart types, preview rows."""
    df = _load_dataframe(filepath)
    num_df = df.select_dtypes(include="number")
    dup_count = int(df.duplicated().sum())

    summary_stats = {}
    for col in num_df.columns:
        summary_stats[col] = {
            "mean":   round(float(num_df[col].mean()), 4) if not num_df[col].dropna().empty else 0.0,
            "median": round(float(num_df[col].median()), 4) if not num_df[col].dropna().empty else 0.0,
            "std":    round(float(num_df[col].std()), 4) if len(num_df[col].dropna()) > 1 else 0.0,
            "min":    round(float(num_df[col].min()), 4) if not num_df[col].dropna().empty else 0.0,
            "max":    round(float(num_df[col].max()), 4) if not num_df[col].dropna().empty else 0.0,
            "nulls":  int(df[col].isnull().sum()),
        }

    insights = []
    insights.append(f"Dataset has {len(df):,} rows and {len(df.columns)} columns ({dup_count} duplicate rows).")
    null_cols = df.columns[df.isnull().any()].tolist()
    if null_cols:
        insights.append(f"Missing values found in: {', '.join(str(c) for c in null_cols)}.")
    if len(num_df.columns) >= 2:
        corr = num_df.corr()
        high = []
        cols = corr.columns.tolist()
        for i in range(len(cols)):
            for j in range(i + 1, len(cols)):
                v = corr.iloc[i, j]
                if pd.notna(v) and abs(v) > 0.7:
                    high.append(f"{cols[i]} ↔ {cols[j]} ({v:.2f})")
        if high:
            insights.append(f"High correlations: {'; '.join(high[:3])}.")

    anomalies = detect_anomalies(df)

    charts = []
    for c, fn in [
        ("bar", _bar_chart),
        ("trend", _trend_chart),
        ("pie", _pie_chart),
        ("scatter", _scatter_chart),
        ("histogram", _histogram_chart),
        ("heatmap", _correlation_heatmap),
    ]:
        b64 = fn(df)
        if b64:
            charts.append({"type": c, "data": b64})

    report = generate_report(df)
    preview = json.loads(df.head(15).fillna("").to_json(orient="records", default_handler=str))

    return {
        "rows":          len(df),
        "columns":       len(df.columns),
        "duplicates":    dup_count,
        "column_names":  [str(c) for c in df.columns.tolist()],
        "summary_stats": summary_stats,
        "insights":      insights,
        "anomalies":     anomalies,
        "charts":        charts,
        "preview":       preview,
        "report":        report,
    }


def detect_anomalies(df: pd.DataFrame) -> List[str]:
    """Z-score based anomaly detection on numeric columns."""
    anomalies = []
    num_df = df.select_dtypes(include="number")
    for col in num_df.columns:
        series = num_df[col].dropna()
        if len(series) < 10:
            continue
        z = (series - series.mean()) / series.std()
        outliers = series[abs(z) > 3]
        if not outliers.empty:
            anomalies.append(
                f"{col}: {len(outliers)} outlier(s) detected "
                f"(e.g. {outliers.iloc[0]:.2f} at row {outliers.index[0]})"
            )
    return anomalies


def generate_report(df: pd.DataFrame) -> str:
    """Return a markdown summary report."""
    num_df = df.select_dtypes(include="number")
    lines  = [
        "## JARVIS Data Analysis Report",
        f"- **Rows:** {len(df):,}  |  **Columns:** {len(df.columns)}",
        f"- **Numeric columns:** {', '.join(num_df.columns.tolist()) or 'None'}",
        f"- **Missing values:** {df.isnull().sum().sum()}",
        "",
        "### Column Summary",
    ]
    for col in num_df.columns[:10]:
        lines.append(
            f"- **{col}**: mean={num_df[col].mean():.2f}, "
            f"std={num_df[col].std():.2f}, "
            f"range=[{num_df[col].min():.2f}, {num_df[col].max():.2f}]"
        )
    return "\n".join(lines)
