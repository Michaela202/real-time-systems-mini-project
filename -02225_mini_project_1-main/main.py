"""
Main entry point for real-time task set schedulability analysis.

Supports both DM (Deadline Monotonic) and EDF (Earliest Deadline First) scheduling.
"""

import argparse
from task_set_parser import parse_task_set_csv, calculate_hyperperiod
from scheduler_comparison import run_full_analysis, analyze_single_scheduler
from simulator import simulate, print_simulation_results, verify_simulation_results, SimulationResult
from dm_scheduler import analyze_dm_schedulability
from visualizer import plot_gantt_chart


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analyze real-time task set schedulability with DM and EDF algorithms."
    )
    parser.add_argument(
        "csv_path",
        nargs="?",
        default="task-sets/automotive-utilDist/automotive-perDist/1-core/25-task/0-jitter/0.90-util/tasksets/automotive_2.csv",
        help="Path to a real dataset CSV task set file.",
    )
    parser.add_argument(
        "--scheduler",
        "-s",
        choices=["both", "dm", "edf"],
        default="both",
        help="Which scheduler to analyze: 'both' (default), 'dm', or 'edf'.",
    )
    parser.add_argument(
        "--simulate",
        "-sim",
        action="store_true",
        help="Run simulation in addition to analytical tests.",
    )
    parser.add_argument(
        "--duration",
        "-d",
        type=float,
        default=None,
        help="Simulation duration. Defaults to 1 hyperperiod (capped).",
    )
    parser.add_argument(
        "--stop-on-stable-wcrt",
        action="store_true",
        help="Stop simulation early if no new WCRT is found for a threshold duration."
    )
    parser.add_argument(
        "--stability-threshold",
        type=float,
        default=None,
        help="Duration to wait for a new WCRT before stopping (default: 2 * max_period)."
    )
    parser.add_argument(
        "--iterations",
        "-i",
        type=int,
        default=1,
        help="Number of simulation iterations (Monte Carlo). Defaults to 1.",
    )
    parser.add_argument(
        "--overhead",
        "-o",
        type=float,
        default=0.0,
        help="Context switch overhead (time cost per switch). Defaults to 0.0.",
    )
    parser.add_argument(
        "--stress",
        "-x",
        action="store_true",
        help="Stress test mode: force WCET and MAX jitter for all jobs.",
    )
    parser.add_argument(
        "--brief",
        "-b",
        action="store_true",
        help="Show only summary comparison (skip detailed per-scheduler output).",
    )
    parser.add_argument(
        "--plot",
        "-p",
        action="store_true",
        help="Plot a text-based Gantt chart of the simulation trace (last iteration).",
    )
    parser.add_argument(
        "--use-jitter",
        "-j",
        action="store_true",
        help="Include release jitter in DM response time analysis (Buttazzo Sec. 4.5.2).",
    )
    return parser


def run_monte_carlo_simulation(tasks, duration, algorithm, iterations, use_jitter=True, overhead=0.0, stress_test=False, stop_on_stable_wcrt=False, stability_threshold=None):
    """Runs multiple simulation iterations and aggregates the results."""
    task_ids = [t.task_id for t in tasks]
    aggregated_res = SimulationResult(task_ids)
    aggregated_res.simulation_time = duration

    # Store the last result for plotting
    last_res = None

    for _ in range(iterations):
        # In stress test, force WCET and MAX jitter.
        # In normal runs, use_wcet=False allows [BCET, WCET] variability.
        res = simulate(
            tasks,
            duration,
            algorithm=algorithm,
            use_wcet=stress_test,
            use_jitter=use_jitter,
            overhead=overhead,
            stress_test=stress_test,
            stop_on_stable_wcrt=stop_on_stable_wcrt,
            stability_threshold=stability_threshold
        )
        last_res = res
        # Aggregate results
        for tid in task_ids:
            # Keep global max response time
            if res.max_response_times[tid] > aggregated_res.max_response_times[tid]:
                aggregated_res.max_response_times[tid] = res.max_response_times[tid]
            
            # Sum job counts and misses
            aggregated_res.total_jobs[tid] += res.total_jobs[tid]
            aggregated_res.deadline_misses[tid] += res.deadline_misses[tid]
            
        aggregated_res.cpu_busy_time += res.cpu_busy_time
    
    # Normalize CPU busy time for utilization calculation
    aggregated_res.cpu_busy_time /= iterations
    
    return aggregated_res, last_res


def main() -> None:
    args = build_arg_parser().parse_args()

    try:
        tasks = parse_task_set_csv(args.csv_path)
    except FileNotFoundError as error:
        print(f"Error: {error}")
        print("\nMake sure the CSV file exists and the path is correct.")
        return
    except ValueError as error:
        print(f"Invalid task set format: {error}")
        return

    print(f"\nLoading task set from: {args.csv_path}")
    print(f"Number of tasks: {len(tasks)}\n")

    # Run analysis based on selected scheduler
    if args.scheduler == "both":
        run_full_analysis(tasks, show_details=not args.brief, use_jitter=args.use_jitter)
    elif args.scheduler == "dm":
        analyze_single_scheduler(tasks, scheduler="DM", use_jitter=args.use_jitter)
    elif args.scheduler == "edf":
        analyze_single_scheduler(tasks, scheduler="EDF", use_jitter=args.use_jitter)

    # Run simulation if requested
    if args.simulate:
        hyperperiod = calculate_hyperperiod(tasks)
        duration = args.duration
        
        if duration is None:
            # Default to 1 hyperperiod, capped at 100,000 units
            duration = min(hyperperiod, 100000)
        
        print(f"\nSimulation Settings:")
        print(f"  Duration:    {duration:.2f} time units")
        print(f"  Hyperperiod: {hyperperiod:.2f} time units")
        print(f"  Jitter Mode: {'Enabled' if args.use_jitter else 'Disabled'}")
        
        if duration < hyperperiod:
            print("\n" + "!" * 90)
            print("WARNING: Simulation duration is shorter than the hyperperiod.")
            print("Maximum observed response times (R_obs) may not reach the true worst-case values.")
            print("!" * 90)
        
        mode_str = " (STRESS TEST)" if args.stress else f" ({args.iterations} iterations)"
        print(f"\nRunning simulation{mode_str}...")
        if args.overhead > 0:
            print(f"Context switch overhead: {args.overhead}")
        
        if args.scheduler in ["both", "dm"]:
            # For verification, we need analytical results with the SAME jitter setting as simulation
            _, dm_results, _ = analyze_dm_schedulability(tasks, use_jitter=args.use_jitter)
            dm_sim, last_dm = run_monte_carlo_simulation(
                tasks, duration, "DM", args.iterations, 
                use_jitter=args.use_jitter, overhead=args.overhead, stress_test=args.stress,
                stop_on_stable_wcrt=args.stop_on_stable_wcrt,
                stability_threshold=args.stability_threshold
            )

            suffix = f" (Aggregated over {args.iterations} runs)" if args.iterations > 1 and not args.stress else ""
            if args.stress: suffix = " (STRESS TEST)"
            print_simulation_results(dm_sim, f"DM{suffix}")
            verify_simulation_results(dm_sim, dm_results)
            if args.plot and last_dm:
                plot_gantt_chart(last_dm)

        if args.scheduler in ["both", "edf"]:
            edf_sim, last_edf = run_monte_carlo_simulation(
                tasks, duration, "EDF", args.iterations, 
                use_jitter=args.use_jitter, overhead=args.overhead, stress_test=args.stress,
                stop_on_stable_wcrt=args.stop_on_stable_wcrt,
                stability_threshold=args.stability_threshold
            )
            suffix = f" (Aggregated over {args.iterations} runs)" if args.iterations > 1 and not args.stress else ""
            if args.stress: suffix = " (STRESS TEST)"
            print_simulation_results(edf_sim, f"EDF{suffix}")
            if args.plot and last_edf:
                plot_gantt_chart(last_edf)


if __name__ == "__main__":
    main()
