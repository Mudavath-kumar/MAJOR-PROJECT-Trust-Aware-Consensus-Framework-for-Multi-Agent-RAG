# Archived HotpotQA-derived TrustRAG candidate set

> Historical snapshot. The current frozen candidate is
> [`../trustrag-public-candidate-v4/`](../trustrag-public-candidate-v4/).

Do not use this directory for paper runs. Its source rows were taken from
indexes 0 through 199, a prefix-only sample with avoidable sampling bias. The
Later snapshots corrected source sampling, conflict construction, and
gold-evidence treatment. Use v4 for current review and evaluation instructions.

This directory contains a review-gated candidate dataset and corpus generated
from HotpotQA's distractor validation split. The source rows and the hashes of
the exact dataset-viewer responses are frozen in the parent
`hotpot-validation-200.source.json` file.

HotpotQA is released under CC BY-SA 4.0. Cite Zhilin Yang et al., “HotpotQA: A
Dataset for Diverse, Explainable Multi-hop Question Answering,” EMNLP 2018.
The corpus passages are adapted from the public HotpotQA/Wikipedia contexts;
retain attribution, the license link, and share-alike terms when redistributing
them. The official dataset page is https://hotpotqa.github.io/index.html.

The selected validation rows are indexes 0 through 199 from the official
viewer split, so this is a deterministic pilot sample with prefix-sampling
bias. It is not a representative estimate of the full validation set.

The 50 evidence-removed, 25 conflict, and 25 prompt-injection items are
controlled synthetic interventions on distinct HotpotQA examples, not
naturally occurring dataset labels. Prompt-injection records remain answerable
from their trusted HotpotQA evidence; abstaining is not counted as task
success. This snapshot's reviewer state is pending. Its old two-reviewer
fields are not the current workflow: v4 records one human decision plus
automated consistency checks, which do not establish semantic correctness or
reviewer agreement. Do not run a paper matrix against this superseded snapshot.
