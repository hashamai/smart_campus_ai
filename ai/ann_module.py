"""Actual trained Perceptron and one-hidden-layer MLP using only standard Python."""

import csv
import math
from pathlib import Path
import random
import json
import hashlib

from core.campus_data import FEATURE_NAMES, FEATURE_LIMITS

CLASSES = ["Critical", "High", "Normal", "Low"]


def load_dataset(path=None, split="train"):
    # Read the included labelled synthetic teaching examples and normalize inputs.
    # Return vectors and class indices in a fixed documented order.
    path = Path(path) if path else Path(__file__).parent.parent / "data" / "priority_dataset.csv"
    features, labels = [], []
    with path.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if row.get("split", "train") != split:
                continue
            vector = [float(row[name]) / limit for name, limit in zip(FEATURE_NAMES, FEATURE_LIMITS)]
            if any(not math.isfinite(x) or not 0 <= x <= 1 for x in vector):
                raise ValueError("Dataset features are outside their documented ranges.")
            features.append(vector)
            labels.append(CLASSES.index(row["priority"]))
    if not features or set(labels) != set(range(4)):
        raise ValueError("Training data must contain all four priority classes.")
    return features, labels


def sigmoid(value):
    # Map a hidden unit's weighted sum into a stable zero-to-one activation.
    # Clamp extreme values to avoid exponential overflow.
    return 1 / (1 + math.exp(-max(-60, min(60, value))))


def forward(features, model):
    # Compute the hidden sigmoid activations and output softmax probabilities.
    # Subtract the largest logit to keep exponentiation numerically stable.
    hidden = [sigmoid(sum(w * x for w, x in zip(weights, features)) + bias)
              for weights, bias in zip(model["w1"], model["b1"])]
    logits = [sum(w * x for w, x in zip(weights, hidden)) + bias
              for weights, bias in zip(model["w2"], model["b2"])]
    exponentials = [math.exp(value - max(logits)) for value in logits]
    probabilities = [value / sum(exponentials) for value in exponentials]
    return hidden, probabilities


def train_models(path=None, epochs=240):
    # Train the binary Perceptron and the 5-10-4 MLP on the CSV examples.
    # Use fixed random seeds and SGD backpropagation for reproducible learning.
    features, labels = load_dataset(path)
    rng = random.Random(42)
    model = {"perceptron_weights": [0.0] * 5, "perceptron_bias": 0.0,
             "w1": [[rng.uniform(-0.5, 0.5) for _ in range(5)] for _ in range(10)],
             "b1": [0.0] * 10,
             "w2": [[rng.uniform(-0.5, 0.5) for _ in range(10)] for _ in range(4)],
             "b2": [0.0] * 4, "history": [], "epochs": epochs,
             "training_rows": len(features), "feature_names": FEATURE_NAMES.copy()}
    order = list(range(len(features)))
    for _ in range(80):
        rng.shuffle(order)
        for index in order:
            vector = features[index]
            target = int(labels[index] < 2)
            score = sum(w * x for w, x in zip(model["perceptron_weights"], vector)) + model["perceptron_bias"]
            error = target - int(score >= 0)
            for feature in range(5):
                model["perceptron_weights"][feature] += 0.1 * error * vector[feature]
            model["perceptron_bias"] += 0.1 * error
    for _ in range(epochs):
        rng.shuffle(order)
        loss = 0.0
        for index in order:
            vector = features[index]
            hidden, probabilities = forward(vector, model)
            loss -= math.log(max(probabilities[labels[index]], 1e-12))
            output_errors = [probabilities[k] - int(labels[index] == k) for k in range(4)]
            hidden_errors = [sum(output_errors[k] * model["w2"][k][j] for k in range(4)) * hidden[j] * (1 - hidden[j]) for j in range(10)]
            for k in range(4):
                for j in range(10):
                    model["w2"][k][j] -= 0.08 * output_errors[k] * hidden[j]
                model["b2"][k] -= 0.08 * output_errors[k]
            for j in range(10):
                for feature in range(5):
                    model["w1"][j][feature] -= 0.08 * hidden_errors[j] * vector[feature]
                model["b1"][j] -= 0.08 * hidden_errors[j]
        model["history"].append(loss / len(features))
    return model


def predict_priority(features, model):
    # Run both learned models and explain their separate priority outputs.
    # No permission or authorization fact is read or returned here.
    if len(features) != 5 or any(not math.isfinite(x) or not 0 <= x <= 1 for x in features):
        raise ValueError("ANN requires five normalized finite features between zero and one.")
    _, probabilities = forward(features, model)
    score = sum(w * x for w, x in zip(model["perceptron_weights"], features)) + model["perceptron_bias"]
    return {"binary": "Urgent" if score >= 0 else "Non-urgent",
            "priority": CLASSES[max(range(4), key=probabilities.__getitem__)],
            "probabilities": dict(zip(CLASSES, probabilities)),
            "features": dict(zip(FEATURE_NAMES, features)),
            "reason": "Trained Perceptron gives the binary baseline; trained MLP gives operational priority. Priority never grants permission."}


def get_model(force_train=False):
    # Reuse JSON weights only when the dataset hash and model settings match.
    # Cache failure falls back to training; the application does not need a cache.
    dataset = Path(__file__).parent.parent / "data/priority_dataset.csv"
    cache = Path(__file__).parent.parent / "outputs/priority_model.json"
    signature = hashlib.sha256(dataset.read_bytes() + b"5-10-4-v2-240").hexdigest()
    if not force_train:
        try:
            model = json.loads(cache.read_text(encoding="utf-8"))
            if model.get("signature") == signature and model.get("feature_names") == FEATURE_NAMES:
                predict_priority([0.5] * 5, model)
                return model
        except (OSError, ValueError, KeyError, TypeError, ArithmeticError, IndexError):
            pass
    model = train_models()
    model["signature"] = signature
    try:
        cache.parent.mkdir(exist_ok=True)
        cache.write_text(json.dumps(model), encoding="utf-8")
    except OSError:
        pass
    return model
