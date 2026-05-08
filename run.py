import argparse
import json
import logging
import os
import sys
import time

import numpy as np
import pandas as pd
import yaml


def setup_logger(log_file):
    logging.basicConfig(
        filename=log_file,
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )


def write_metrics(output_path, metrics):
    with open(output_path, "w") as f:
        json.dump(metrics, f, indent=2)


def load_config(config_path):
    if not os.path.exists(config_path):
        raise FileNotFoundError("Config file not found")

    try:
        with open(config_path, "r") as f:
            config = yaml.safe_load(f)

    except Exception:
        raise ValueError("Invalid config format")

    required_fields = ["seed", "window", "version"]

    for field in required_fields:
        if field not in config:
            raise ValueError(f"Missing config field: {field}")

    return config


def load_dataset(input_path):
    if not os.path.exists(input_path):
        raise FileNotFoundError("Input CSV file not found")

    try:
        # Read CSV correctly
        df = pd.read_csv(
            input_path,
            sep=",",
            engine="python",
            quotechar='"'
        )

        # If entire row becomes one column, split manually
        if len(df.columns) == 1:
            single_col = df.columns[0]

            cleaned_columns = [
                col.strip().replace('"', '').lower()
                for col in single_col.split(",")
            ]

            df = pd.read_csv(
                input_path,
                names=cleaned_columns,
                skiprows=1
            )

        # Clean column names
        df.columns = (
            df.columns
            .str.replace('"', '', regex=False)
            .str.strip()
            .str.lower()
        )

    except Exception:
        raise ValueError("Invalid CSV format")

    if df.empty:
        raise ValueError("CSV file is empty")

    if "close" not in df.columns:
        raise ValueError("Missing required column: close")

    return df


def process_data(df, window):
    logging.info("Computing rolling mean")

    df["rolling_mean"] = df["close"].rolling(window=window).mean()

    logging.info("Generating signals")

    df["signal"] = np.where(
        df["close"] > df["rolling_mean"],
        1,
        0
    )

    return df


def calculate_metrics(df, version, seed, start_time):
    valid_rows = df[df["rolling_mean"].notna()]

    signal_rate = float(valid_rows["signal"].mean())

    latency_ms = int((time.time() - start_time) * 1000)

    metrics = {
        "version": version,
        "rows_processed": int(len(df)),
        "metric": "signal_rate",
        "value": round(signal_rate, 4),
        "latency_ms": latency_ms,
        "seed": seed,
        "status": "success"
    }

    return metrics


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--input", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--log-file", required=True)

    args = parser.parse_args()

    setup_logger(args.log_file)

    start_time = time.time()

    logging.info("Job started")

    try:
        # Load config
        config = load_config(args.config)

        seed = config["seed"]
        window = config["window"]
        version = config["version"]

        np.random.seed(seed)

        logging.info(
            f"Config loaded and validated | seed={seed}, window={window}, version={version}"
        )

        # Load dataset
        df = load_dataset(args.input)

        logging.info(f"Rows loaded: {len(df)}")

        # Process data
        df = process_data(df, window)

        # Calculate metrics
        metrics = calculate_metrics(df, version, seed, start_time)

        logging.info(f"Metrics summary: {metrics}")

        # Write metrics
        write_metrics(args.output, metrics)

        logging.info("Job completed successfully")

        # Print metrics to stdout
        print(json.dumps(metrics, indent=2))

        sys.exit(0)

    except Exception as e:
        logging.exception("Job failed")

        error_metrics = {
            "version": "v1",
            "status": "error",
            "error_message": str(e)
        }

        write_metrics(args.output, error_metrics)

        print(json.dumps(error_metrics, indent=2))

        sys.exit(1)


if __name__ == "__main__":
    main()