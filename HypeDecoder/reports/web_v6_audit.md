# v6 web snapshot audit

Run `python -m scripts.audit_web_v6` from HypeDecoder with the local snapshots and API dependencies.
This describes fitted model behavior on historical data. The snapshot overlaps training.
It cannot measure generalization or calibration. The UI calls the combined Mixed or Overhyped class Overhyped.

1,491 of 2,121 products qualified. Each product has equal weight in the means.

| UI verdict | Products | Mean positive text share | Median usable reviews | Median price USD |
| --- | ---: | ---: | ---: | ---: |
| Worth it | 562 | 81.1% | 123 | 48 |
| Overhyped | 929 | 73.7% | 427 | 42 |

| Class 1 score, left inclusive | Products |
| --- | ---: |
| 0–10% | 178 |
| 10–20% | 112 |
| 20–30% | 105 |
| 30–40% | 94 |
| 40–50% | 73 |
| 50–60% | 87 |
| 60–70% | 105 |
| 70–80% | 127 |
| 80–90% | 171 |
| 90–100% | 439 |

88 products scored between 45% inclusive and 55% exclusive.
Among 192 products with at least 90% positive texts, 41 received Overhyped.
Sentiment favored Worth it for all 41. For 39 the verdict persisted even with all four
review features set to their training means.

## Sensitivity

Changing every price by −20% or +20%, while recomputing derived price features, flipped
12 or 10 verdicts respectively. Mean absolute score shifts were 0.58 and 0.48 percentage points.
Setting log review count to its training mean changed 132 Overhyped verdicts to Worth it
and 143 in the opposite direction. These are diagnostic changes with other features fixed.

## Historical v3 labels before UI renaming

| Historical | Predicted Worth it | Predicted Overhyped |
| --- | ---: | ---: |
| Worth it | 440 | 58 |
| Mixed | 113 | 362 |
| Overhyped | 4 | 495 |
| Unavailable | 5 | 14 |

## Algenist GENIUS Ultimate Anti-Aging Cream (P384537)

The historical label was Overhyped. The fitted score was 83.47%. Among 490 usable texts,
353 scored at least 0.5. Mean text score was 0.665 versus 0.724 in training.
Text score standard deviation was 0.335 versus 0.303. The additive log-odds contributions
were +0.305 for mean score, −0.133 for negative share, +0.474 for spread and +0.779 for volume.
Setting all review features to their training means yields 54.84%. Setting only log volume
to its training mean yields 69.86%. The four price-related terms contributed +0.382.
