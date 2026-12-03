# Evaluate and iterate

Read this for an agreed evaluation or output-comparison task. Commands that use
`python3 -m scripts.<module>` run from this Skill's Supporting Files directory;
viewer paths resolve from the same directory, not the target user Skill.
Existing review files are the primary input when the user resumes an iteration.

### Test Cases

After writing the skill draft, come up with 2–3 realistic test prompts — the kind of thing a real user would actually say. Share them with the user for review, then run them.

Save test cases to `evals/evals.json`:

```json
{
  "skill_name": "example-skill",
  "evals": [
    {
      "id": 1,
      "prompt": "User's task prompt",
      "expected_output": "Description of expected result",
      "files": []
    }
  ]
}
```

Don't write assertions yet — just the prompts. Add assertions in the next step.

See `references/schemas.md` for the full schema.

---

## Running and Evaluating Test Cases

This is one continuous sequence — don't stop partway through.

Since Clacky has no subagents, run test cases **serially** in the current session. For each test case, simulate two runs:

- **with_skill**: Read the SKILL.md, then follow its instructions to complete the task
- **without_skill**: Complete the same task using only general knowledge (no skill instructions)

Put results in `<skill-name>-workspace/` as a sibling to the skill directory. Organize by iteration (`iteration-1/`, `iteration-2/`, etc.), and within that by test case (use descriptive names like `eval-create-report`, not `eval-0`).

### Step 1: For each test case, create the eval directory and run both variants

```
<skill-name>-workspace/
└── iteration-1/
    ├── eval-<descriptive-name>/
    │   ├── eval_metadata.json
    │   ├── with_skill/
    │   │   ├── outputs/        ← files produced
    │   │   └── grading.json    ← filled in later
    │   └── without_skill/
    │       ├── outputs/
    │       └── grading.json
    └── benchmark.json          ← filled in after all evals
```

Write `eval_metadata.json` for each test case:
```json
{
  "eval_id": 1,
  "eval_name": "descriptive-name",
  "prompt": "The task prompt",
  "assertions": []
}
```

**Running a with_skill eval**: Read the skill's SKILL.md fully, then execute the task as instructed by the skill — create files, run scripts, write outputs to `with_skill/outputs/`.

**Running a without_skill eval**: Execute the same task using only general knowledge. Write outputs to `without_skill/outputs/`. This is the baseline.

### Step 2: Draft assertions while running

Don't wait until all runs finish — draft quantitative assertions as you go and explain them to the user.

Good assertions are **objectively verifiable** and **descriptively named** — someone glancing at the benchmark should immediately understand what each one checks. Subjective skills are better evaluated qualitatively; don't force assertions onto things that need human judgment.

Update `eval_metadata.json` with assertions once drafted. Also update `evals/evals.json`.

### Step 3: Grade each run

For each run, evaluate assertions against the outputs. Save results to `grading.json` in each run directory.

The `grading.json` format (exact field names matter for the viewer):
```json
{
  "eval_id": 1,
  "configuration": "with_skill",
  "expectations": [
    {
      "text": "The script uses absolute paths",
      "passed": true,
      "evidence": "Script uses $HOME/... throughout"
    }
  ],
  "pass_count": 1,
  "total_count": 1,
  "pass_rate": 1.0
}
```

For assertions that can be checked programmatically, write and run a Ruby script — it's faster and more reliable than eyeballing:

```ruby
#!/usr/bin/env ruby
# Check assertion: output file contains expected content
output = File.read("with_skill/outputs/result.md")
puts output.include?("expected phrase") ? "PASS" : "FAIL"
```

### Step 4: Aggregate into benchmark

Create `benchmark.json` in the iteration directory. List `with_skill` before `without_skill` for each eval:

```json
{
  "skill_name": "my-skill",
  "iteration": 1,
  "configurations": [
    {
      "name": "with_skill",
      "label": "With skill",
      "evals": [
        {"eval_id": 1, "eval_name": "eval-name", "pass_rate": 1.0, "pass_count": 3, "total_count": 3}
      ],
      "overall_pass_rate": 1.0,
      "total_pass": 3,
      "total_assertions": 3
    },
    {
      "name": "without_skill",
      "label": "Without skill (baseline)",
      "evals": [
        {"eval_id": 1, "eval_name": "eval-name", "pass_rate": 0.33, "pass_count": 1, "total_count": 3}
      ],
      "overall_pass_rate": 0.33,
      "total_pass": 1,
      "total_assertions": 3
    }
  ],
  "delta": {
    "pass_rate_improvement": 0.67,
    "summary": "With skill: 100% | Without skill: 33% | Delta: +67pp"
  },
  "analyst_observations": [
    "..."
  ]
}
```

Or run the aggregation script (from this Skill's Supporting Files directory):
```bash
python3 -m scripts.aggregate_benchmark <workspace>/iteration-N --skill-name <name>
```

### Step 5: Do an analyst pass

Read the benchmark data and surface patterns the aggregate stats might hide. See `agents/analyzer.md` for what to look for — things like assertions that always pass regardless of skill (non-discriminating), high-variance evals, and time/effort tradeoffs.

### Step 6: Generate the eval viewer — ALWAYS DO THIS BEFORE REVISING THE SKILL

**Generate the viewer first. Get the outputs in front of the user before making any changes.**

```bash
python3 <create-builddev-bot-skill-path>/eval-viewer/generate_review.py \
  <workspace>/iteration-N \
  --skill-name "my-skill" \
  --benchmark <workspace>/iteration-N/benchmark.json \
  --static /tmp/<skill-name>-review.html

open /tmp/<skill-name>-review.html
```

For iteration 2+, also pass `--previous-workspace <workspace>/iteration-<N-1>`.

Tell the user: "I've opened the results in your browser. 'Outputs' tab lets you click through each test case and leave feedback; 'Benchmark' shows the quantitative comparison. When you're done, come back and let me know."

### What the user sees in the viewer

**Outputs tab**: One test case at a time.
- Prompt, output files (rendered inline where possible)
- Previous output (iteration 2+, collapsed)
- Formal grades (collapsed)
- Feedback textbox (auto-saves)
- Previous feedback (iteration 2+)

**Benchmark tab**: Pass rates, per-eval breakdowns, analyst observations.

Navigation: prev/next buttons or arrow keys. "Submit All Reviews" saves to `feedback.json`.

### Step 7: Read the feedback

When the user says they're done, read `feedback.json`:

```json
{
  "reviews": [
    {"run_id": "eval-0-with_skill", "feedback": "missing axis labels on chart", "timestamp": "..."},
    {"run_id": "eval-1-with_skill", "feedback": "", "timestamp": "..."}
  ],
  "status": "complete"
}
```

Empty feedback = user was happy with that test case. Focus on cases with specific complaints.

---

## Improving the Skill

This is the heart of the loop. You've run tests, the user reviewed results — now make the skill better.

### How to think about improvements

**Generalize from feedback.** You're iterating on a few examples, but the skill will be used across thousands of different prompts. Avoid overfitting to specific examples. If there's a stubborn issue, try different metaphors or different approaches rather than adding more rigid rules.

**Keep it lean.** Remove things that aren't pulling their weight. Read the execution trace, not just the final output — if the skill is making the agent waste time on unproductive steps, cut those parts.

**Explain the why.** Try hard to explain *why* each instruction matters. Agents are smart — they perform better when they understand the reasoning rather than following rules blindly. If you find yourself writing ALWAYS or NEVER in all caps, reframe it as an explanation.

**Look for repeated work.** If every test case resulted in writing similar helper logic (e.g., an API call setup, a file parser), that's a signal to bundle a reusable Ruby script into `scripts/` and tell the skill to use it.

### The iteration loop

1. Apply improvements to the skill
2. Re-run all test cases into a new `iteration-<N+1>/` directory (with_skill and without_skill)
3. Generate the viewer with `--previous-workspace` pointing at the previous iteration
4. Wait for the user to review and tell you they're done
5. Read the new feedback, improve again, repeat

Keep going until:
- The user says they're happy
- Feedback is all empty
- You're not making meaningful progress

---

## Advanced: Blind Comparison

For more rigorous comparison, read `agents/comparator.md` and `agents/analyzer.md`. Optional — the human review loop is usually sufficient.

---
