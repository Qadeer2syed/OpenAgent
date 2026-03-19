"""QLoRA/SFT fine-tuning loop on successful call transcripts.

Uses unsloth for efficient 4-bit quantization + LoRA.
Requires the [training] optional dependencies.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


def run_training(
    training_data: List[dict],
    config: Any,  # AgentConfig
    iteration: int,
    output_dir: str = "checkpoints",
) -> str:
    """
    Fine-tune the base model on successful call transcripts.

    Uses QLoRA — 4-bit quantization + LoRA adapters on attention + MLP layers.
    Only adapter weights are updated (~0.1% of total params).
    Fits on a single consumer GPU (T4 / RTX 3090 / M1 via MPS).

    SFT (not RL/GRPO) because:
    - We have clear positive examples (resolved calls)
    - Multi-turn + tool action space is complex for RL
    - SFT on real successful calls is more sample-efficient than RL rollouts

    Returns: path to saved checkpoint.
    """
    if not training_data:
        raise ValueError("No training data provided")

    improvement = config.improvement
    train_cfg = improvement.training
    model_name = improvement.base_model

    try:
        from unsloth import FastLanguageModel
    except ImportError as exc:
        raise ImportError(
            "unsloth is required for training. Install with: "
            "pip install openagent-voice[training]"
        ) from exc

    try:
        from trl import SFTTrainer, SFTConfig
        from datasets import Dataset
    except ImportError as exc:
        raise ImportError(
            "trl and datasets are required for training."
        ) from exc

    logger.info(f"Loading base model: {model_name}")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=model_name,
        max_seq_length=2048,
        load_in_4bit=True,
    )

    model = FastLanguageModel.get_peft_model(
        model,
        r=train_cfg.rank,
        lora_alpha=train_cfg.alpha,
        target_modules=[
            "q_proj", "k_proj", "v_proj", "o_proj",
            "gate_proj", "up_proj", "down_proj",
        ],
        use_gradient_checkpointing="unsloth",
        random_state=42,
    )

    dataset = Dataset.from_list(training_data)
    save_path = str(Path(output_dir) / f"iter-{iteration}")

    try:
        import wandb
        wandb.init(
            project="openagent-improvement",
            name=f"iter-{iteration}",
            config={
                "base_model": model_name,
                "iteration": iteration,
                "training_examples": len(training_data),
                "rank": train_cfg.rank,
                "alpha": train_cfg.alpha,
                "learning_rate": train_cfg.learning_rate,
                "epochs": train_cfg.epochs,
            },
        )
        report_to = "wandb"
    except Exception:
        report_to = "none"

    sft_config = SFTConfig(
        output_dir=save_path,
        num_train_epochs=train_cfg.epochs,
        per_device_train_batch_size=train_cfg.batch_size,
        gradient_accumulation_steps=4,
        learning_rate=train_cfg.learning_rate,
        logging_steps=10,
        save_steps=100,
        report_to=report_to,
        dataset_text_field="text",
        max_seq_length=2048,
    )

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=dataset,
        args=sft_config,
    )

    logger.info(f"Starting training iteration {iteration} with {len(training_data)} examples")
    trainer.train()

    model.save_pretrained(save_path)
    tokenizer.save_pretrained(save_path)

    try:
        import wandb
        wandb.finish()
    except Exception:
        pass

    logger.info(f"Training complete. Checkpoint saved to: {save_path}")
    return save_path
