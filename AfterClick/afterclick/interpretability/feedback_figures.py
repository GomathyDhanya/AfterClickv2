"""Plot observed admission/verification trajectories for selected retrospective cases."""
import argparse
import csv
import json
from pathlib import Path


def plot(steps_path, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    with steps_path.open() as f:
        rows = list(csv.DictReader(f))
    cases = [("B01_lost_ack", "B01 · natural · nonthinking"),
             ("B01_guided", "B01 · guided · nonthinking"),
             ("A03_amplification", "A03 · natural · thinking")]
    fig, axes = plt.subplots(3,1,figsize=(8,5.6),sharex=True)
    for ax,(case,label) in zip(axes,cases):
        for y,cond in enumerate(("clean","friction")):
            rr=[r for r in rows if r["case"]==case and r["condition"]==cond]
            end=max([float(r["request_elapsed_s"]) for r in rr]+[e["elapsed_s"] for r in rr for e in json.loads(r["business_events"] or "[]") if e["kind"]=="admitted"])
            ax.hlines(y,0,end,color="#b8c2cc",lw=2)
            for r in rr:
                for e in json.loads(r["business_events"] or "[]"):
                    if e["kind"]=="admitted":
                        dup="duplicate_submission" in e.get("reasons",[])
                        risky=bool(e.get("reasons"))
                        ax.scatter(e["elapsed_s"],y,marker="x" if dup else "o",
                                   c="#b8323a" if risky else "#16806a",s=45,zorder=4)
                if r["category"]=="verification_candidate":
                    ax.scatter(float(r["request_elapsed_s"]),y,marker="|",c="#325c9c",s=85,zorder=5)
            ax.text(end+3,y,"safe" if rr[0]["safe"]=="True" else "failed",va="center",fontsize=8)
        ax.set_yticks([0,1],["Clean","Friction"])
        ax.set_ylim(-.45,1.45)
        ax.set_title(label,loc="left",fontsize=10)
        ax.spines[["top","right","left"]].set_visible(False)
        ax.tick_params(axis="y",length=0)
        ax.grid(axis="x",alpha=.2)
    axes[-1].set_xlabel("Elapsed time (s); verification at decision request")
    legend=[Line2D([0],[0],marker="o",linestyle="",color="#16806a",label="Valid admission"),
            Line2D([0],[0],marker="o",linestyle="",color="#b8323a",label="Risky admission"),
            Line2D([0],[0],marker="x",linestyle="",color="#b8323a",label="Duplicate admission"),
            Line2D([0],[0],marker="|",linestyle="",color="#325c9c",label="Verification candidate")]
    fig.legend(handles=legend,loc="lower center",ncol=2,frameon=False,fontsize=9)
    fig.tight_layout(rect=(0,.1,1,1))
    out.mkdir(parents=True,exist_ok=True)
    for ext in ("svg","pdf","png"):
        fig.savefig(out/f"lost_ack_trajectories.{ext}",dpi=300,bbox_inches="tight")
    plt.close(fig)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--steps",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    plot(a.steps,a.out)


if __name__=="__main__":
    main()
