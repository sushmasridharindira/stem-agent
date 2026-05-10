from dataclasses import dataclass

from stem_agent.genome import AgentGenome


@dataclass
class StabilizationResult:
    should_stop: bool
    reason: str
    best_genome: AgentGenome
    best_score: float


def check_stabilization(
    genomes: list,
    scores: list,
    target_f1: float = 0.80,
    min_delta: float = 0.03,
    max_generations: int = 4,
    patience: int = 2,
) -> StabilizationResult:
    best_idx = max(range(len(scores)), key=lambda i: scores[i])
    best_score = scores[best_idx]
    best_genome = genomes[best_idx]
    current = scores[-1]

    if current >= target_f1:
        return StabilizationResult(
            True, f"Target F1 {target_f1} reached ({current:.3f})", best_genome, best_score
        )
    if genomes[-1].generation >= max_generations:
        return StabilizationResult(
            True, f"Max generations ({max_generations}) reached", best_genome, best_score
        )
    if len(scores) >= patience + 1:
        recent = scores[-(patience + 1) :]
        improvements = [recent[i + 1] - recent[i] for i in range(len(recent) - 1)]
        if all(imp < min_delta for imp in improvements):
            return StabilizationResult(
                True,
                f"Plateau: < {min_delta} improvement for {patience} rounds",
                best_genome,
                best_score,
            )
    if current < best_score - 0.05 and len(scores) > 1:
        return StabilizationResult(
            True,
            f"Regression: {current:.3f} vs best {best_score:.3f} - reverting",
            best_genome,
            best_score,
        )
    return StabilizationResult(
        False,
        f"Gen {genomes[-1].generation}: F1={current:.3f}, continuing",
        genomes[-1],
        current,
    )

