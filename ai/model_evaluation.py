"""Honest evaluation on disjoint synthetic splits and per-class metrics."""

from ai.ann_module import CLASSES, get_model, load_dataset, predict_priority


def score_split(model, split):
    # Count actual versus predicted labels on one previously separated split.
    # Macro F1 gives each priority class equal influence on the summary score.
    vectors, labels = load_dataset(split=split)
    confusion = [[0] * 4 for _ in range(4)]
    binary_correct = 0
    for vector, actual in zip(vectors, labels):
        result = predict_priority(vector, model)
        confusion[actual][CLASSES.index(result["priority"])] += 1
        binary_correct += (result["binary"] == "Urgent") == (actual < 2)
    per_class = {}
    for index, label in enumerate(CLASSES):
        tp = confusion[index][index]
        predicted = sum(row[index] for row in confusion)
        support = sum(confusion[index])
        precision = tp / predicted if predicted else 0
        recall = tp / support if support else 0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
        per_class[label] = dict(precision=precision, recall=recall, f1=f1, support=support)
    return {"rows": len(labels), "mlp_accuracy": sum(confusion[i][i] for i in range(4)) / len(labels),
            "perceptron_accuracy": binary_correct / len(labels), "confusion_matrix": confusion,
            "macro_f1": sum(row["f1"] for row in per_class.values()) / 4, "per_class": per_class}


def evaluate(model=None):
    # Evaluate fixed weights without fitting on validation or test examples.
    # Synthetic evaluation demonstrates learning of an authored teaching policy.
    model = model if model is not None else get_model()
    return {"classes": CLASSES, "splits": {split: score_split(model, split) for split in ["train", "validation", "test"]},
            "epochs": model["epochs"], "loss_history": model["history"],
            "limitation": "Synthetic educational data, not evidence of real campus or medical performance. Softmax values are not calibrated confidence."}
