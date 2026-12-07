"""Train PyTorch DTI regressors and compare with RF on identical TDC splits.

No model is deployed unless it has >=5% lower RMSE and Pearson/Spearman no
worse by >0.02 than RF on random, cold-target, and cold-compound evaluations.
"""
from __future__ import annotations
import copy, json, math, random, sys
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.ensemble import RandomForestRegressor
from train_tdc_baseline import DATA, DATASETS, MODELS, SEED, FRAC, load_split, matrix, metrics

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = MODELS / "deep_evaluation.json"
ARTIFACTS = ROOT / "models" / "research"
DEVICE = torch.device("cpu")
torch.set_num_threads(min(8, torch.get_num_threads()))


def cold_split(df, column, seed=SEED, frac=FRAC):
    test_entities = df[column].drop_duplicates().sample(frac=frac[2], replace=False, random_state=seed).values
    test = df[df[column].isin(test_entities)]
    train_val = df[~df[column].isin(test_entities)]
    valid_entities = train_val[column].drop_duplicates().sample(frac=frac[1] / (1-frac[2]), replace=False, random_state=seed).values
    valid = train_val[train_val[column].isin(valid_entities)]
    train = train_val[~train_val[column].isin(valid_entities)]
    return {"train": train.reset_index(drop=True), "valid": valid.reset_index(drop=True), "test": test.reset_index(drop=True)}


class AffinityMLP(nn.Module):
    def __init__(self, n_features):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Linear(n_features, 128), nn.ReLU(), nn.Dropout(.15),
            nn.Linear(128, 64), nn.ReLU(), nn.Linear(64, 1),
        )
    def forward(self, x): return self.layers(x).squeeze(-1)


def train_deep(X_train, y_train, X_valid, y_valid, dataset, split_name):
    y_mean, y_std = float(y_train.mean()), float(y_train.std() or 1.0)
    train_ds = TensorDataset(torch.from_numpy(X_train), torch.from_numpy((y_train-y_mean)/y_std))
    loader = DataLoader(train_ds, batch_size=2048, shuffle=True, generator=torch.Generator().manual_seed(SEED))
    model = AffinityMLP(X_train.shape[1]).to(DEVICE)
    optimizer = torch.optim.AdamW(model.parameters(), lr=8e-4, weight_decay=1e-4)
    loss_fn = nn.MSELoss()
    xv = torch.from_numpy(X_valid).to(DEVICE)
    yv = torch.from_numpy(y_valid).to(DEVICE)
    best_loss, best_state, best_epoch, stale = float("inf"), None, 0, 0
    for epoch in range(1, 41):
        model.train()
        for xb, yb in loader:
            xb, yb = xb.to(DEVICE), yb.to(DEVICE)
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(xb), yb)
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            pred = model(xv) * y_std + y_mean
            valid_rmse = math.sqrt(float(torch.mean((pred-yv)**2)))
        if valid_rmse < best_loss - 1e-5:
            best_loss, best_epoch, stale = valid_rmse, epoch, 0
            best_state = {k:v.detach().cpu().clone() for k,v in model.state_dict().items()}
        else:
            stale += 1
            if stale >= 5: break
    model.load_state_dict(best_state)
    return model, {"best_epoch": best_epoch, "validation_rmse": best_loss, "target_mean": y_mean, "target_std": y_std}


def predict_deep(model, info, X):
    model.eval()
    with torch.no_grad(): return (model(torch.from_numpy(X).to(DEVICE)).cpu().numpy()*info["target_std"]+info["target_mean"])


def baseline_fit_predict(X_train,y_train,X_test,dataset,split_name):
    if split_name == "random":
        bundle=joblib.load(MODELS/f"{dataset}_random_forest.joblib")
        return bundle["model"].predict(X_test)
    model=RandomForestRegressor(n_estimators=100,max_depth=26,min_samples_leaf=2,max_features=.35,n_jobs=-1,random_state=SEED,bootstrap=True)
    model.fit(X_train,y_train)
    return model.predict(X_test)


def main():
    torch.manual_seed(SEED); random.seed(SEED); np.random.seed(SEED)
    report={"model":"PyTorch MLP (research evaluation only)","feature_spec":"same RDKit Morgan 512-bit + protein amino-acid-composition/length features as random-forest baseline","split_source":"TDC DTI default random split and documented cold entity split recipe","seed":SEED,"fractions":list(FRAC),"deep_ship_gate":{"minimum_rmse_improvement_fraction":0.05,"maximum_allowed_pearson_or_spearman_drop":0.02,"must_pass_splits":["random","cold_target","cold_compound"]},"datasets":{}}
    ARTIFACTS.mkdir(parents=True,exist_ok=True)
    for dataset,meta in DATASETS.items():
        df=pd.read_csv(DATA/meta["file"],sep="\t").drop_duplicates().reset_index(drop=True)
        split_frames={"random":load_split(DATA/meta["file"]),"cold_target":cold_split(df,"X2"),"cold_compound":cold_split(df,"X1")}
        cache={}
        bundle_result={}
        for split_name,frames in split_frames.items():
            arrays={k:matrix(f,cache,meta["scale"]) for k,f in frames.items()}
            Xtr,ytr,_=arrays["train"]; Xv,yv,_=arrays["valid"]; Xte,yte,_=arrays["test"]
            if min(len(ytr),len(yv),len(yte))==0: raise RuntimeError(f"Empty {dataset}/{split_name} split")
            print(f"[{dataset}/{split_name}] train={len(ytr)} valid={len(yv)} test={len(yte)}",flush=True)
            # Reset RNG per run for comparable, reproducible initialization.
            torch.manual_seed(SEED); np.random.seed(SEED)
            deep,info=train_deep(Xtr,ytr,Xv,yv,dataset,split_name)
            deep_pred=predict_deep(deep,info,Xte)
            rf_pred=baseline_fit_predict(Xtr,ytr,Xte,dataset,split_name)
            deep_metrics=metrics(yte,deep_pred); rf_metrics=metrics(yte,rf_pred)
            improvement=(rf_metrics["rmse"]-deep_metrics["rmse"])/rf_metrics["rmse"]
            corr_ok=all(deep_metrics[k] is not None and rf_metrics[k] is not None and deep_metrics[k]>=rf_metrics[k]-.02 for k in ("pearson","spearman"))
            bundle_result[split_name]={"usable_rows":{"train":len(ytr),"valid":len(yv),"test":len(yte)},"random_forest":rf_metrics,"pytorch_mlp":deep_metrics,"rmse_improvement_fraction_vs_rf":improvement,"correlations_within_0_02_of_rf":corr_ok,"best_epoch":info["best_epoch"],"validation_rmse":info["validation_rmse"]}
            if split_name=="random":
                torch.save({"state_dict":deep.state_dict(),"input_features":Xtr.shape[1],"target_mean":info["target_mean"],"target_std":info["target_std"],"dataset":dataset},ARTIFACTS/f"{dataset}_pytorch_random.pt")
            del arrays,Xtr,ytr,Xv,yv,Xte,yte,deep,deep_pred,rf_pred
        passes=all(bundle_result[s]["rmse_improvement_fraction_vs_rf"]>=.05 and bundle_result[s]["correlations_within_0_02_of_rf"] for s in bundle_result)
        random_rmse=bundle_result["random"]["pytorch_mlp"]["rmse"]
        for split_name in ("cold_target","cold_compound"):
            bundle_result[split_name]["rmse_drop_from_random_fraction"]=bundle_result[split_name]["pytorch_mlp"]["rmse"]/random_rmse-1
        report["datasets"][dataset]={"splits":bundle_result,"deployment_eligible":passes,"deployment_decision":"eligible for review" if passes else "do not ship: failed clear-margin gate"}
        OUTPUT.write_text(json.dumps(report,indent=2),encoding="utf-8")
        print(f"[{dataset}] deployment_eligible={passes}",flush=True)
    print(json.dumps(report,indent=2),flush=True)

if __name__=="__main__": main()
