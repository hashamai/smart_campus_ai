"""Run reproducible neural network evaluation: python -m ai.evaluate_ann."""

import json
from pathlib import Path
from ai.model_evaluation import evaluate


if __name__ == "__main__":
    metrics = evaluate()
    Path("evidence").mkdir(exist_ok=True)
    Path("evidence/ann_metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in metrics.items() if key != "loss_history"}, indent=2))
