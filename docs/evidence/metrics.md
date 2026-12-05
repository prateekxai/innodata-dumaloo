# Execution metrics

Collected by [`scripts/collect_evidence.sh`](../../scripts/collect_evidence.sh) inside the project's
Docker image (see [environment.log](environment.log)). Every number below comes from the runs it made;
nothing is typed in by hand.

## Tests

| Suite | Result | Wall clock | Log |
|---|---|---|---|
| All tests | 66 passed in 873.42s (0:14:33) | 884 s | [tests.log](tests.log) |
| Mutation tests | 13 passed, 53 deselected in 300.18s (0:05:00) | 311 s | [mutation-tests.log](mutation-tests.log) |

### Mutation and reproducibility tests

Each test plants a fault (a needle drawn in the wrong place, a gear out of mesh, labels
missing, overlapped, clipped or hidden, values that can't be read precisely, an edit that
doesn't flip the answer, a run that changed) and passes only if the factory catches it.

| Test | What it checks | File | Result |
|---|---|---|---|
| `test_pairs_change_one_value_and_flip_the_answer` | Pairs change one value and flip the answer | `tests/test_contrast.py` | PASSED |
| `test_pairs_are_reproducible` | Pairs are reproducible | `tests/test_contrast.py` | PASSED |
| `test_the_pixel_check_catches_a_gear_drawn_out_of_mesh` | The pixel check catches a gear drawn out of mesh | `tests/test_new_families.py` | PASSED |
| `test_the_pixel_check_catches_a_needle_in_the_wrong_place` | The pixel check catches a needle in the wrong place | `tests/test_new_families.py` | PASSED |
| `test_contrast_edits_flip_the_answer` | Contrast edits flip the answer | `tests/test_new_families.py` | PASSED |
| `test_photo_twins_keep_the_answer_and_are_reproducible` | Photo twins keep the answer and are reproducible | `tests/test_new_families.py` | PASSED |
| `test_fixed_run_matches_the_recorded_tasks` | Fixed run matches the recorded tasks | `tests/test_reproducible.py` | PASSED |
| `test_compare_ignores_pixel_hashes_only` | Compare ignores pixel hashes only | `tests/test_reproducible.py` | PASSED |
| `test_grounding_rejects_missing_overlapping_and_clipped_labels` | Grounding rejects missing overlapping and clipped labels | `tests/test_validators.py` | PASSED |
| `test_grounding_rejects_label_answers_missing_from_the_image` | Grounding rejects label answers missing from the image | `tests/test_validators.py` | PASSED |
| `test_grounding_rejects_marks_hidden_by_the_legend` | Grounding rejects marks hidden by the legend | `tests/test_validators.py` | PASSED |
| `test_grounding_rejects_cluttered_images_even_when_the_question_avoids_the_clutter` | Grounding rejects cluttered images even when the question avoids the clutter | `tests/test_validators.py` | PASSED |
| `test_ambiguity_rejects_numbers_that_cannot_be_read_precisely` | Ambiguity rejects numbers that cannot be read precisely | `tests/test_validators.py` | PASSED |

## The pipeline, run on every committed sample

Each committed sample was regenerated from its seed with the CI commands, its OCR read-back run
again, and compared with the committed run by `vtf compare` ([samples-match.log](samples-match.log)).

| Run | Tasks | Candidates | Accepted | Generation time | Contrast pairs | Photo twins | OCR read-back, clean | OCR read-back, photos | Same as committed sample |
|---|---|---|---|---|---|---|---|---|---|
| `charts-seed42` | 300 | 443 | 67.7% | 86.96 s | 271 | 300 | 1,261 / 1,264 (99.8%) | 1,204 / 1,264 (95.3%) | **identical** |
| `instruments-seed42` | 300 | 349 | 86.0% | 348.02 s | 300 | 300 | 1,211 / 1,282 (94.5%) | 1,133 / 1,282 (88.4%) | **identical** |
| `connections-seed42` | 300 | 300 | 100.0% | 191.68 s | 193 | 300 | 2,821 / 2,848 (99.1%) | 2,661 / 2,848 (93.4%) | **identical** |
| `counting-seed42` | 150 | 150 | 100.0% | 78.46 s | 150 | 150 | – | – | **identical** |
| `charts-hard-seed7` | 150 | 347 | 43.2% | 57.73 s | 129 | – | – | – | **identical** |

Generation time is the generator's own clock (drawing, checking and writing every candidate).
OCR uses Tesseract in the image; the committed samples were read with the version in their
`ocr_summary.json`, so a different Tesseract build can read a few labels differently.

## Wall-clock time per step

Seconds per command, including starting the container (about a second each). From
[timings.tsv](timings.tsv).

| Run | generate | pairs | photos | ocr | ocr --photos | report |
|---|---|---|---|---|---|---|
| `charts-seed42` | 93.5 | 420.7 | 178.4 | 593.0 | 804.0 | 37.3 |
| `instruments-seed42` | 376.3 | 369.0 | 382.3 | 520.1 | 702.6 | 8.6 |
| `connections-seed42` | 202.7 | 313.1 | 404.3 | 1032.9 | 1632.2 | 10.4 |
| `counting-seed42` | 88.7 | 201.3 | 262.7 | – | – | 10.8 |
| `charts-hard-seed7` | 66.9 | 227.4 | – | – | – | 6.7 |

| Step | Seconds | Exit code |
|---|---|---|
| pytest (all tests) | 884 | 0 |
| pytest (mutation tests) | 311 | 0 |
| docker build | 113 | 0 |

**Every step exited 0.**
