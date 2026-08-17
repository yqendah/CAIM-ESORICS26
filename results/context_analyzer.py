# import os
# import pandas as pd
# import matplotlib.pyplot as plt

# def plot_all_context_parameters(
#     input_dir="context/logs/TBI",
#     output_dir="context/figures/TBI"
# ):
#     # Resolve absolute paths based on script location
#     base_dir = os.path.dirname(os.path.abspath(__file__))
#     input_dir = os.path.join(base_dir, input_dir)
#     output_dir = os.path.join(base_dir, output_dir)

#     print(f"[INFO] Reading context logs from: {input_dir}")

#     if not os.path.isdir(input_dir):
#         print("[ERROR] Input directory does not exist.")
#         return

#     os.makedirs(output_dir, exist_ok=True)

#     csv_files = [f for f in os.listdir(input_dir) if f.endswith(".csv")]

#     if not csv_files:
#         print("[WARN] No CSV files found.")
#         return

#     generated = 0

#     for filename in csv_files:
#         context_name = os.path.splitext(filename)[0]
#         file_path = os.path.join(input_dir, filename)

#         print(f"\n[INFO] Processing {filename}")

#         try:
#             df = pd.read_csv(file_path)
#         except Exception as e:
#             print(f"[ERROR] Failed to read {filename}: {e}")
#             continue

#         if "value" not in df.columns:
#             print(f"[SKIP] {filename} missing 'value' column")
#             continue

#         df["value"] = pd.to_numeric(df["value"], errors="coerce")
#         valid_count = df["value"].notna().sum()
#         print(f"[DEBUG] Rows: {len(df)} | Valid values: {valid_count}")

#         if valid_count == 0:
#             print(f"[SKIP] No valid values for {context_name}")
#             continue

#         plt.figure()
#         plt.plot(range(1, len(df)+1), df["value"])
#         plt.xlabel("Time step")
#         plt.ylabel(context_name)
#         plt.title(f"Context evolution: {context_name}")
#         plt.tight_layout()

#         output_path = os.path.join(output_dir, f"{context_name}.pdf")
#         plt.savefig(output_path)
#         plt.close()

#         if os.path.isfile(output_path):
#             print(f"[SAVED] {output_path}")
#             generated += 1

#     print(f"\n[SUMMARY] Generated {generated} context figures.")


# if __name__ == "__main__":
#     plot_all_context_parameters()


import os
import pandas as pd
import matplotlib.pyplot as plt

def plot_all_context_parameters(
    input_dir="context/logs/TBI",
    output_dir="context/figures/TBI",
    smoothing_window=5  # Number of time steps for moving average
):
    # Resolve absolute paths based on script location
    base_dir = os.path.dirname(os.path.abspath(__file__))
    input_dir = os.path.join(base_dir, input_dir)
    output_dir = os.path.join(base_dir, output_dir)

    print(f"[INFO] Reading context logs from: {input_dir}")

    if not os.path.isdir(input_dir):
        print("[ERROR] Input directory does not exist.")
        return

    os.makedirs(output_dir, exist_ok=True)

    csv_files = [f for f in os.listdir(input_dir) if f.endswith(".csv")]

    if not csv_files:
        print("[WARN] No CSV files found.")
        return

    generated = 0

    for filename in csv_files:
        context_name = os.path.splitext(filename)[0]
        file_path = os.path.join(input_dir, filename)

        print(f"\n[INFO] Processing {filename}")

        try:
            df = pd.read_csv(file_path)
        except Exception as e:
            print(f"[ERROR] Failed to read {filename}: {e}")
            continue

        if "value" not in df.columns:
            print(f"[SKIP] {filename} missing 'value' column")
            continue

        # Convert to numeric and drop NaNs
        df["value"] = pd.to_numeric(df["value"], errors="coerce")
        df = df.dropna(subset=["value"])

        if df.empty:
            print(f"[SKIP] No valid values for {context_name}")
            continue

        # Apply moving average smoothing
        df["smoothed_value"] = df["value"].rolling(window=smoothing_window, min_periods=1, center=True).mean()

        plt.figure(figsize=(6, 3))
        plt.plot(range(1, len(df)+1), df["value"], alpha=0.3, label="Original")
        plt.plot(range(1, len(df)+1), df["smoothed_value"], color="blue", label="Smoothed")
        plt.xlabel("Time step")
        plt.ylabel(context_name)
        plt.title(f"Context evolution: {context_name}")
        plt.legend()
        plt.tight_layout()

        output_path = os.path.join(output_dir, f"{context_name}.pdf")
        plt.savefig(output_path)
        plt.close()

        if os.path.isfile(output_path):
            print(f"[SAVED] {output_path}")
            generated += 1

    print(f"\n[SUMMARY] Generated {generated} context figures.")

if __name__ == "__main__":
    plot_all_context_parameters()

