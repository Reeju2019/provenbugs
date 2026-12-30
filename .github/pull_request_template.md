## What changes, and why?

Link the issue or describe one problem. Explain the behavior before and after.

## What did you remove or change outside that problem?

List removed files, behavior, checks or tests and explain why. Write "none" if applicable.
Put unrelated cleanup in a separate PR.
For processing changes, give the expected and actual item counts and name any dropped,
skipped, replaced or duplicated entries. Explain how you checked their identities.

## How did you verify this?

Name the test that catches the original bug. Give the commands and results, including
anything skipped or unavailable. For docs alone, describe what you checked.

- [ ] I read every changed file, including any code an AI wrote, and can explain the change.
- [ ] I checked for unfinished code, real credentials, unrelated edits and weaker tests.
- [ ] `ruff check .`, `ruff format --check .` and `pytest` pass
- [ ] New or changed pairs: `provenbugs check` proves all of them
- [ ] If saved answers become old, this says so

For changes to isolation, model endpoints, prompts, scoring, dependencies or CI, explain
what can now run, what data can leave the machine and which existing guarantees still hold.
Mark checklist items that do not apply with a short reason.
