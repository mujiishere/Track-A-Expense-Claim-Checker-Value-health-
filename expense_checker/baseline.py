"""B0 majority-class baseline and deterministic evaluation helpers."""

from collections import Counter
from typing import Iterable


def majority_label(labels: Iterable[str]) -> str:
    counts = Counter(labels)
    if not counts:
        raise ValueError("cannot compute a baseline from an empty set")
    return sorted(counts, key=lambda label: (-counts[label], label))[0]


def accuracy(actual: Iterable[str], predicted: Iterable[str]) -> float:
    actual_list, predicted_list = list(actual), list(predicted)
    if len(actual_list) != len(predicted_list) or not actual_list:
        raise ValueError("actual and predicted must have the same non-zero length")
    return sum(a == p for a, p in zip(actual_list, predicted_list)) / len(actual_list)
