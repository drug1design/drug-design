"""Fetch the Davis DTI benchmark through PyTDC and persist the raw table."""

from pathlib import Path

from tdc.multi_pred import DTI


ROOT = Path(__file__).resolve().parents[2]
RAW_PATH = ROOT / "data" / "raw" / "davis_raw.csv"


def main() -> None:
    RAW_PATH.parent.mkdir(parents=True, exist_ok=True)

    data = DTI(name="DAVIS")
    df = data.get_data()
    df.to_csv(RAW_PATH, index=False)

    print(f"Saved raw Davis data: {RAW_PATH}")
    print(f"Shape: {df.shape}")
    print(f"Columns: {list(df.columns)}")
    print("Dtypes:")
    print(df.dtypes.to_string())


if __name__ == "__main__":
    main()
