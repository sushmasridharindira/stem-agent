"""
Stem agent experiment runner.

- Train split: fitness + failure mining during maturation.
- Val split: accept/reject evolutionary candidates (no test leakage).
- Test split: evaluated once per seed at the end for reporting only.

Use ``--seeds N`` to repeat the full pipeline with different API seeds and report mean ± stddev.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI
from rich.console import Console
from rich.table import Table

from stem_agent.evaluation.benchmark import split_counts
from stem_agent.evaluation.evaluator import evaluate_genome
from stem_agent.genome import AgentGenome
from stem_agent.phases.differentiation import differentiate
from stem_agent.phases.evolution import evolve
from stem_agent.phases.germination import germinate
from stem_agent.phases.stabilization import check_stabilization

console = Console()

TASK_CLASS = "code_quality_assurance"
TARGET_F1 = 0.80
MAX_GENERATIONS = 4
MIN_VAL_IMPROVEMENT = 0.01
MAX_TRAIN_REGRESSION = 0.02


def _mean_std(values: list[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    m = statistics.mean(values)
    if len(values) < 2:
        return m, 0.0
    return m, statistics.stdev(values)


def run_single_seed(seed: int, client: OpenAI) -> dict[str, Any]:
    baseline = AgentGenome(
        system_prompt="You are a code reviewer. Analyze Python code and identify defects.",
        tools_enabled=[],
        generation=-1,
    )

    console.print(f"\n[yellow]Seed {seed}: evaluating baseline...[/yellow]")
    baseline_train = evaluate_genome(baseline, "train", client, verbose=True, seed=seed)
    baseline_val = evaluate_genome(baseline, "val", client, verbose=False, seed=seed)
    baseline_test = evaluate_genome(baseline, "test", client, verbose=True, seed=seed)
    console.print(
        f"  Baseline F1  train={baseline_train['f1']:.3f} "
        f"val={baseline_val['f1']:.3f} test={baseline_test['f1']:.3f}"
    )

    console.print("\n[green]Phase 1: Germination...[/green]")
    knowledge = germinate(TASK_CLASS, client, seed=seed)
    console.print(f"  Subproblems: {knowledge.get('key_subproblems', [])[:3]}")

    console.print("\n[green]Phase 2: Differentiation...[/green]")
    genome = differentiate(TASK_CLASS, knowledge, client, seed=seed)
    console.print(f"  Tools: {genome.tools_enabled}")
    console.print(f"  Focus: {genome.analysis_focus}")

    genomes: list[AgentGenome] = []
    scores: list[float] = []
    stab = None

    console.print("\n[green]Phase 3: Maturation loop...[/green]")
    console.print(
        "  (accept/reject uses [cyan]val[/cyan] only; [cyan]test[/cyan] is held out)"
    )

    for gen in range(MAX_GENERATIONS + 1):
        result = evaluate_genome(genome, "train", client, verbose=True, seed=seed)
        val_result = evaluate_genome(genome, "val", client, verbose=False, seed=seed)
        genome.record_fitness(result["f1"])
        genomes.append(genome)
        scores.append(result["f1"])
        console.print(
            f"  Gen {gen}: F1 train={result['f1']:.3f} "
            f"P={result['precision']:.3f} R={result['recall']:.3f} "
            f"| val={val_result['f1']:.3f}"
        )

        stab = check_stabilization(
            genomes,
            scores,
            target_f1=TARGET_F1,
            max_generations=MAX_GENERATIONS,
        )
        if stab.should_stop:
            console.print(f"\n[yellow]Stabilized: {stab.reason}[/yellow]")
            break

        candidate = evolve(TASK_CLASS, genome, result, client, seed=seed)
        candidate_train = evaluate_genome(candidate, "train", client, verbose=False, seed=seed)
        candidate_val = evaluate_genome(candidate, "val", client, verbose=False, seed=seed)
        val_gain = candidate_val["f1"] - val_result["f1"]
        train_drop = result["f1"] - candidate_train["f1"]
        if val_gain >= MIN_VAL_IMPROVEMENT and train_drop <= MAX_TRAIN_REGRESSION:
            genome = candidate
            console.print(
                f"    [cyan]Accepted mutation[/cyan]: "
                f"val +{val_gain:.3f}, train drop {train_drop:.3f}"
            )
        else:
            console.print(
                f"    [magenta]Rejected mutation[/magenta]: "
                f"val gain {val_gain:.3f}, train drop {train_drop:.3f}"
            )

    best_genome = stab.best_genome if stab else genome

    console.print("\n[green]Final evaluation on held-out test (this seed)...[/green]")
    final_test = evaluate_genome(best_genome, "test", client, verbose=True, seed=seed)

    delta = final_test["f1"] - baseline_test["f1"]
    console.print(f"\nDelta F1 (test): {'+' if delta >= 0 else ''}{delta:.3f}")
    console.print(f"Best genome tools: {best_genome.tools_enabled}")
    console.print(f"Generations recorded: {len(genomes)}")

    return {
        "seed": seed,
        "baseline_train_f1": baseline_train["f1"],
        "baseline_val_f1": baseline_val["f1"],
        "baseline_test_f1": baseline_test["f1"],
        "baseline_test_precision": baseline_test["precision"],
        "baseline_test_recall": baseline_test["recall"],
        "final_test_f1": final_test["f1"],
        "final_test_precision": final_test["precision"],
        "final_test_recall": final_test["recall"],
        "delta_test_f1": delta,
        "generations": len(genomes),
        "train_scores": scores,
        "best_genome": best_genome.to_dict(),
        "stabilization_reason": stab.reason if stab else "not_evaluated",
        "evaluation_metric": final_test.get("metric", "structured_json_taxonomy"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run stem agent maturation experiment.")
    parser.add_argument(
        "--seeds",
        type=int,
        default=1,
        help="Number of full pipeline runs (each with API seed = seed_base + i).",
    )
    parser.add_argument(
        "--seed-base",
        type=int,
        default=42,
        help="First OpenAI API seed (default 42).",
    )
    args = parser.parse_args()

    load_dotenv(Path(__file__).resolve().parent / ".env")

    base_url = os.environ.get("OPENAI_BASE_URL")
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        if base_url:
            api_key = "ollama"
        else:
            raise SystemExit(
                "Set OPENAI_API_KEY (e.g. in a .env file next to run_experiment.py), "
                "or set OPENAI_BASE_URL for an OpenAI-compatible server "
                "(e.g. local Ollama) with a dummy OPENAI_API_KEY."
            )
    # OpenAI: api_key only. Azure / Ollama / proxies: set OPENAI_BASE_URL as well.
    client = OpenAI(api_key=api_key, base_url=base_url) if base_url else OpenAI(api_key=api_key)

    counts = split_counts()
    console.print(
        f"\nBenchmark splits: train={counts['train']} val={counts['val']} test={counts['test']}"
    )

    per_seed: list[dict[str, Any]] = []
    for i in range(args.seeds):
        seed = args.seed_base + i
        per_seed.append(run_single_seed(seed, client))

    baseline_tests = [r["baseline_test_f1"] for r in per_seed]
    final_tests = [r["final_test_f1"] for r in per_seed]
    deltas = [r["delta_test_f1"] for r in per_seed]

    b_mean, b_std = _mean_std(baseline_tests)
    f_mean, f_std = _mean_std(final_tests)
    d_mean, d_std = _mean_std(deltas)

    table = Table(title="Test F1: baseline vs evolved (per seed)", show_lines=True)
    table.add_column("Seed", justify="right")
    table.add_column("Baseline test F1", justify="right")
    table.add_column("Final test F1", justify="right")
    table.add_column("Δ F1", justify="right")
    for r in per_seed:
        table.add_row(
            str(r["seed"]),
            f"{r['baseline_test_f1']:.3f}",
            f"{r['final_test_f1']:.3f}",
            f"{r['delta_test_f1']:+.3f}",
        )
    if args.seeds > 1:
        table.add_row(
            "mean±std",
            f"{b_mean:.3f}±{b_std:.3f}",
            f"{f_mean:.3f}±{f_std:.3f}",
            f"{d_mean:+.3f}±{d_std:.3f}",
        )
    console.print(table)

    out = {
        "seeds_requested": args.seeds,
        "seed_base": args.seed_base,
        "benchmark_splits": counts,
        "aggregate": {
            "baseline_test_f1_mean": round(b_mean, 4),
            "baseline_test_f1_std": round(b_std, 4),
            "final_test_f1_mean": round(f_mean, 4),
            "final_test_f1_std": round(f_std, 4),
            "delta_test_f1_mean": round(d_mean, 4),
            "delta_test_f1_std": round(d_std, 4),
        },
        "per_seed": per_seed,
        "protocol": {
            "train_use": "fitness + failure mining",
            "val_use": "mutation accept/reject only",
            "test_use": "final reporting only per seed",
            "metric": "structured_json_taxonomy",
        },
    }

    with open("results.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    console.print("\nSaved to results.json")


if __name__ == "__main__":
    main()
