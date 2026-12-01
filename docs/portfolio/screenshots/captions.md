# Screenshots: captions and attributions

All screenshots show the demo workspace only, whose documents are The Twelve-Factor App by Adam
Wiggins and contributors, MIT licence, https://github.com/heroku/12factor (commit 5d2c4da). No
other documents, users or data appear. Captured from the local stack by
frontend/screenshots/capture.spec.ts (Playwright, 1280 x 860). The generator is llama3.2:3b:
Built with Llama; Llama 3.2 is licensed under the Llama 3.2 Community License, Copyright © Meta
Platforms, Inc. All Rights Reserved.

1. **01-cited-answer.png**: a question the pages cover ("What is a backing service?"), answered
   with a citation; the cited passage is open, and the claim carries a "found in source" label
   with the note that source support is not correctness. The banner states the measured numbers
   of the active operating point: the demo workspace uses the frozen 50% point (54.0% answered,
   42.9% of those wrong on SQuAD 2.0 test); the product default is the 20% point.
2. **02-abstention.png**: a question the pages do not cover ("What is the capital of
   Australia?"): no answer, the question is handed to a person, with the reason and the best
   passage score against the workspace's threshold.
3. **03-operating-points.png**: the admin setting with the three frozen operating points (the
   demo workspace's 50% point selected) and, for each, the coverage and error measured on SQuAD
   2.0 test and on calibration; no error rate is promised.
4. **04-evaluation.png**: the admin evaluation page, generated from the final test result files.

Results figure (first media item): evals/results/final/figures/test_frontier.png, the
coverage-error frontier on SQuAD 2.0 test (SQuAD 2.0, CC BY-SA 4.0).
