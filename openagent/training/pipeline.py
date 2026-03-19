"""End-to-end self-improvement pipeline — `openagent improve`.

Fine-tunes on all qualifying call logs uniformly (no clustering or routing).
The model to use is set explicitly in agent.yaml → llm.provider / llm.model.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from .dataset import build_training_dataset
from .trainer import run_training

logger = logging.getLogger(__name__)


async def run_improvement_cycle(
    config,
    agent_loop_factory,
    eval_scenarios: List[Dict[str, Any]],
    iterations: int = 3,
    min_calls: int = 200,
    calls_dir: str = "data/calls",
    cloud_calls_dir: Optional[str] = None,
    output_dir: str = "checkpoints",
    config_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    The full self-improvement pipeline. Run by `openagent improve`.

    Steps:
    1. Check if we have enough scored calls
    2. Build training dataset from all qualifying calls
    3. Eval baseline
    4. Fine-tune → eval → compare → repeat for N iterations
    5. Report + auto-promote if improved
    """
    from ..config.prompt_compiler import compile_system_prompt
    from ..config.loader import update_agent_config

    imp = config.improvement
    system_prompt = compile_system_prompt(config)

    # Step 1: Check data availability
    training_data = build_training_dataset(
        calls_dir=calls_dir,
        cloud_calls_dir=cloud_calls_dir,
        min_score=imp.score_threshold,
        system_prompt=system_prompt,
    )

    logger.info("Found %d qualifying call transcripts", len(training_data))
    print(f"Found {len(training_data)} qualifying call transcripts")

    if len(training_data) < min_calls:
        msg = (
            f"Need at least {min_calls} calls before training. "
            f"Currently have {len(training_data)}. Keep running the agent."
        )
        print(msg)
        return {"status": "insufficient_data", "available": len(training_data), "required": min_calls}

    print(f"Training dataset: {len(training_data)} examples")

    # Step 2: Baseline eval
    print("Evaluating baseline...")
    from .evaluator import ModelEvaluator
    evaluator = ModelEvaluator(agent_loop_factory, eval_scenarios)
    baseline_result = await evaluator.evaluate_model(model_path=None, label="baseline")
    baseline_rate = baseline_result["resolution_rate"]
    print(f"Baseline resolution rate: {baseline_rate:.1%}")

    best_rate = baseline_rate
    best_checkpoint = None
    results_history = [{"iteration": 0, "resolution_rate": baseline_rate}]

    # Step 3: Training iterations
    for i in range(1, iterations + 1):
        print(f"\n=== Improvement iteration {i}/{iterations} ===")

        try:
            checkpoint_path = run_training(
                training_data=training_data,
                config=config,
                iteration=i,
                output_dir=output_dir,
            )
        except Exception as exc:
            logger.error("Training iteration %d failed: %s", i, exc)
            print(f"Training failed: {exc}")
            continue

        improved_result = await evaluator.evaluate_model(
            model_path=checkpoint_path, label=f"iter-{i}"
        )
        new_rate = improved_result["resolution_rate"]
        delta = new_rate - baseline_rate
        sign = "+" if delta >= 0 else ""
        print(f"Iteration {i}: {new_rate:.1%} ({sign}{delta:.1%} vs baseline)")

        results_history.append({
            "iteration": i,
            "resolution_rate": new_rate,
            "checkpoint": checkpoint_path,
        })

        if new_rate > best_rate:
            best_rate = new_rate
            best_checkpoint = checkpoint_path

    # Step 4: Report + auto-promote
    print(f"\n{'='*50}")
    print("Improvement complete.")
    print(f"  Baseline:    {baseline_rate:.1%}")
    sign = "+" if best_rate >= baseline_rate else ""
    print(f"  Best:        {best_rate:.1%} ({sign}{best_rate - baseline_rate:.1%})")
    if best_checkpoint:
        print(f"  Checkpoint:  {best_checkpoint}")

    if best_checkpoint and best_rate > baseline_rate:
        if config.improvement.auto_promote and config_dir:
            update_agent_config(config_dir, {"llm": {"model": best_checkpoint}})
            print(f"  Auto-promoted: agent.yaml updated to use {best_checkpoint}")
        else:
            print(f"  To deploy: update agent.yaml → llm.model: {best_checkpoint}")
    else:
        print("  No improvement. Consider collecting more call data or adjusting training params.")

    return {
        "status": "complete",
        "baseline_rate": baseline_rate,
        "best_rate": best_rate,
        "best_checkpoint": best_checkpoint,
        "iterations": results_history,
    }
