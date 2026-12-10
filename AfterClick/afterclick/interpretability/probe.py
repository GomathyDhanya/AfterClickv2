"""Task-grouped linear probes with a shuffled-label control."""
import argparse
import json
from pathlib import Path


def evaluate(x, y, groups, seed=42, controls=None):
    import numpy as np
    from sklearn.model_selection import GroupKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import balanced_accuracy_score, roc_auc_score
    n = min(5, len(set(groups)))
    if n < 2 or len(set(y)) != 2:
        raise ValueError("Need two outcome classes and at least two task groups")
    splits = list(GroupKFold(n_splits=n).split(x, y, groups))
    rng = np.random.default_rng(seed)
    shuffled_labels = [rng.permutation(y[train]) for train, _ in splits]
    output = []
    for layer in range(x.shape[1]):
        folds = []
        for (train, test), shuffled in zip(splits, shuffled_labels):
            if len(set(y[train])) != 2 or len(set(y[test])) != 2:
                continue
            row = {"held_out_tasks": sorted(set(groups[test])), "n_test": len(test)}
            for kind, target in (("real",y[train]),("shuffled",shuffled)):
                if len(set(target)) != 2:
                    continue
                clf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000,class_weight="balanced"))
                clf.fit(x[train,layer],target)
                row[kind+"_balanced_accuracy"] = balanced_accuracy_score(y[test],clf.predict(x[test,layer]))
                row[kind+"_auroc"] = roc_auc_score(y[test],clf.predict_proba(x[test,layer])[:,1])
            if controls is not None:
                covariates = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000,class_weight="balanced"))
                covariates.fit(controls[train], y[train])
                row["nonneural_balanced_accuracy"] = balanced_accuracy_score(y[test],covariates.predict(controls[test]))
                row["nonneural_auroc"] = roc_auc_score(y[test],covariates.predict_proba(controls[test])[:,1])
            folds.append(row)
        output.append({"layer":layer,"folds":folds})
    return output


def main():
    import numpy as np
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--activations",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    archive=np.load(a.activations,allow_pickle=False)
    results=evaluate(archive["activations"],archive["labels"],archive["tasks"],
                     controls=archive["controls"] if "controls" in archive.files else None)
    if not any(r["folds"] for r in results):
        p.error("No held-out fold contains both classes; increase sample size")
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(results,indent=2))
    print(f"Wrote {len(results)} layer-wise grouped probe results.")

if __name__=="__main__":
    main()

