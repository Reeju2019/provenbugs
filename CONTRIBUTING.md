# Help with provenbugs

Thank you for looking at this. The most useful things you can bring are new pairs, and doubts about old ones.

## Report an unfair pair

A pair is unfair if its correct twin has a real problem too, or if a good reviewer could not know what the code should do. Open an issue with the number of the pair and the problem. Ten pairs were corrected this way before the first full run.

## Add a pair

Copy a folder in [`tasks`](tasks) and give it the next number and a short name:

| File | What it is |
| --- | --- |
| `before/` | The file before the change |
| `bad/` | The file after a change with one bug |
| `good/` | The same change without the bug |
| `hidden_test.py` | A test that fails on `bad` and passes on `good` |
| `task.toml` | Title and description of the change, the kind of bug, and what the bug is |

A pair of the kind `security` also has `cwe`, the number of its weakness at [cwe.mitre.org](https://cwe.mitre.org/), such as `cwe = 89`. No model sees it. If the number is new here, add its short name to `WEAKNESSES` in `report.py`.

A good pair:

- has exactly one bug, and nothing else in the change that a reviewer could criticise for a good reason
- has a description that says what the code should do, without pointing at the bug
- differs between `bad` and `good` in as few lines as possible
- needs only Python itself, and shows its bug in a short test
- is code that you wrote yourself, without names or data of real people

Prove just the new pair by number or full folder name. Repeat `--task` to check several pairs.

```bash
provenbugs --task 49 check
provenbugs --task 14 --task 49-my-pair check
```

Run `provenbugs check` to prove all pairs.

A new pair changes the scores, so all models have to run again on it. Pairs are therefore collected and added together, not one at a time.

## Change the code

```bash
pip install -e ".[dev]"
ruff check . && ruff format . && pytest
```

- Without Docker, the sandbox tests that need it are skipped. They run on every pull request.
- Keep it small. The only package it needs is pytest.
- A change to the prompt, or to how a test is judged, makes saved answers old. Say so in the pull request.
- If you change what counts as proven, add a test with a reviewer that tries to cheat.

## Share the results of another model

Run the benchmark as the [README](README.md) shows, and open a pull request with the file in `results/`. Please say which computer you used. The answers stay as the model wrote them, also the embarrassing ones.
