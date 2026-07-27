import csv
from collections import defaultdict
import matplotlib.pyplot as plt
import pandas as pd

def analyze_batch_results(csv_path):
    stats = defaultdict(list)

    with open(csv_path, mode='r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            # group by utilization
            util = float(row['util_target'])
            stats[util].append(row)

    sorted_utils = sorted(stats.keys())
    
    summary_data = []

    for util in sorted_utils:
        rows = stats[util]
        total_sets = len(rows)
        
        # calc success rate 
        dm_success_count_analytic= sum(1 for r in rows if int(r['dm_sched_analytic']) == 1)
        edf_success_count_analytic= sum(1 for r in rows if int(r['edf_sched_analytic']) == 1)
        dm_sccess_count_sim= sum(1 for r in rows if int(r['dm_sched_sim']) == 1)
        edf_success_count_sim= sum(1 for r in rows if int(r['edf_sched_sim']) == 1)

        
        dm_succ_pct_analytic = (dm_success_count_analytic / total_sets) * 100
        edf_succ_pct_analytic = (edf_success_count_analytic / total_sets) * 100
        dm_succ_pct_sim = (dm_sccess_count_sim / total_sets) * 100
        edf_succ_pct_sim = (edf_success_count_sim / total_sets) * 100
        
        
        print(f"{util:<6.2f} | {total_sets:<5} | {dm_succ_pct_analytic:<10.1f} | {dm_sccess_count_sim}| {edf_succ_pct_analytic:<10.1f} | {edf_succ_pct_sim}")
        
        summary_data.append({
            "util": util,
            "dm_pct": dm_succ_pct_analytic,
            "edf_pct": edf_succ_pct_analytic,
            "dm_pct_sim": dm_succ_pct_sim,
            "edf_pct_sim": edf_succ_pct_sim,
        })

    return summary_data


def plot_schedulability_success_rate(csv_path, output_image="report/figures/schedulability_success.png"):
    df = pd.read_csv(csv_path)

    plt.figure(figsize=(10, 6))
    
    plt.plot(df['util'], df['edf_pct'], marker='o', linestyle='-', 
             linewidth=2, label='EDF (Analytic)', color='green')
    
    plt.plot(df['util'], df['dm_pct'], marker='s', linestyle='--', 
             linewidth=2, label='DM (Analytic)', color='blue')
    
    plt.plot(df['util'], df['dm_pct_sim'], marker='x', linestyle='--', 
             linewidth=2, label='DM (Sim)', color='cyan')
    
    plt.plot(df['util'], df['edf_pct_sim'], marker='d', linestyle='-', 
             linewidth=2, label='EDF (Sim)', color='magenta')

    # Add the average Liu & Layland bound for reference 
    batch_results = pd.read_csv("report/output/batch_taskset_results.csv")
    avg_liu_layland_bound = batch_results['liu_layland_bound'].mean()
    plt.axvline(x=avg_liu_layland_bound, color='red', linestyle=':', label=f'L&L Bound ({avg_liu_layland_bound*100:.1f}%)')

    plt.title('Schedulability Success Rate: DM vs. EDF', fontsize=14)
    plt.xlabel('System Utilization (Target)', fontsize=12)
    plt.ylabel('Percentage of Schedulable Task Sets (%)', fontsize=12)
    plt.grid(True, linestyle=':', alpha=0.6)
    plt.xticks([0.1, 0.3, 0.5, 0.7, 0.9, 1.0])
    plt.ylim(-5, 105)
    plt.legend()
    plt.savefig(output_image, dpi=300)
    plt.close()
    print(f"Schedulability success rate plot saved to: {output_image}")


schedulability_results = analyze_batch_results("report/output/batch_taskset_results.csv")
pd.DataFrame(schedulability_results).to_csv("report/output/schedulability_summary.csv", index=False)
plot_schedulability_success_rate("report/output/schedulability_summary.csv")