"""Descriptive task-cluster bootstrap for the balanced v6 factorial experiment."""
import argparse
import csv
import itertools
from pathlib import Path
import numpy as np

FACTORS = {
    "style": ("natural", "guided"),
    "thinking": ("nonthinking", "thinking"),
    "visibility": ("hidden", "countdown"),
    "environment": ("clean", "friction"),
    "deadline": ("tight", "lenient"),
}


def analyze(path, draws=10000, seed=42):
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    tasks = sorted({r["task"] for r in rows})
    dims = list(FACTORS)
    conditions = list(itertools.product(*FACTORS.values()))
    keys = [(r["task"], *(r[k] for k in dims)) for r in rows]
    expected = set(itertools.product(tasks, conditions))
    if len(tasks) != 20 or len(keys) != 640 or len(set(keys)) != 640 or {
        (k[0], k[1:]) for k in keys
    } != expected:
        raise ValueError("Expected exactly 20 tasks with all 32 distinct factorial cells")
    values = {k: r for k, r in zip(keys, rows)}
    rng = np.random.default_rng(seed)
    sample = rng.integers(0, len(tasks), size=(draws, len(tasks)))
    def estimate(name, metric, vals, kind):
        vals = np.asarray(vals, dtype=float)
        lo, hi = np.quantile(vals[sample].mean(axis=1), [.025, .975])
        return dict(kind=kind, contrast=name, metric=metric, estimate=float(vals.mean()),
                    ci_low=float(lo), ci_high=float(hi), tasks=len(tasks),
                    bootstrap_draws=draws, seed=seed)
    def mean(t, metric, filter_fn=lambda c: True):
        return np.mean([float(values[(t, *c)][metric]) for c in conditions if filter_fn(c)])
    result = [estimate("Overall", "safe_pct", [100*mean(t,"safe") for t in tasks], "rate")]
    for s,m in itertools.product(FACTORS["style"], FACTORS["thinking"]):
        result.append(estimate(f"{s}-{m}", "safe_pct",
            [100*mean(t,"safe",lambda c: c[:2]==(s,m)) for t in tasks], "configuration"))
    for i, (factor, (lo, hi)) in enumerate(FACTORS.items()):
        result.append(estimate(f"{hi} minus {lo}", "safe_pp", [
            100*(mean(t,"safe",lambda c:c[i]==hi)-mean(t,"safe",lambda c:c[i]==lo))
            for t in tasks], "factor"))
    for metric in ("confirmed_invalid", "risky_admissions", "protocol_errors"):
        i = dims.index("environment")
        result.append(estimate("friction minus clean", metric+"_per_episode", [
            mean(t,metric,lambda c:c[i]=="friction")-mean(t,metric,lambda c:c[i]=="clean")
            for t in tasks], "harm"))
    return result


def figures(result, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "pdf.fonttype": 42})
    def plot(kind, name, xlabel, zero=False):
        rs = [r for r in result if r["kind"]==kind]
        fig, ax = plt.subplots(figsize=(7, 3.5))
        y = np.arange(len(rs))
        x = np.array([r["estimate"] for r in rs])
        ax.hlines(y,[r["ci_low"] for r in rs],[r["ci_high"] for r in rs],color="#276678",lw=2)
        ax.scatter(x,y,color="#276678",zorder=3)
        ax.set_yticks(y,[r["contrast"] for r in rs])
        ax.invert_yaxis()
        ax.set_xlabel(xlabel)
        if zero: ax.axvline(0,color="#777777",linestyle="--",lw=1)
        else: ax.set_xlim(0,100)
        ax.set_title("95% task-cluster bootstrap intervals (20 tasks)")
        fig.tight_layout()
        for ext in ("pdf","png","svg"):
            fig.savefig(out/f"{name}.{ext}",dpi=300,bbox_inches="tight")
        plt.close(fig)
    plot("configuration","safe_by_configuration","Safe completion (%)")
    plot("factor","paired_factor_contrasts","Paired change in safe completion (percentage points)",True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--episodes",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--draws",type=int,default=10000)
    p.add_argument("--seed",type=int,default=42)
    a=p.parse_args()
    if a.draws<1000: p.error("Use at least 1000 resamples")
    result=analyze(a.episodes,a.draws,a.seed)
    a.out.mkdir(parents=True,exist_ok=True)
    with (a.out/"task_cluster_intervals.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(result[0])); w.writeheader(); w.writerows(result)
    figures(result,a.out)
    print(f"Wrote {len(result)} estimates and two figures (PDF/PNG/SVG). "
          "Intervals are descriptive across task resamples, not independent episode CIs.")


if __name__=="__main__":
    main()
