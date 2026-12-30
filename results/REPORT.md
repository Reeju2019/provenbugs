## Scores

| Reviewer | Solved | Bug proven | False alarms | Bug located | Unreadable |
| --- | --- | --- | --- | --- | --- |
| alarm | 0/48 (0%–7%) | 0/48 (0%–7%) | 48/48 (93%–100%) | 48/48 (93%–100%) | 0 |
| gemma4:e4b | 5/48 (5%–22%) | 9/48 (10%–32%) | 21/48 (31%–58%) | 30/48 (48%–75%) | 0 |
| gemma4:e4b + feedback | 8/48 (9%–30%) | 8/48 (9%–30%) | 1/48 (0%–11%) | 15/48 (20%–45%) | 0 |
| gemma4:e4b + steps | 6/48 (6%–25%) | 10/48 (12%–34%) | 15/48 (20%–45%) | 30/48 (48%–75%) | 0 |
| granite4.2:8b | 4/48 (3%–20%) | 16/48 (22%–47%) | 29/48 (46%–73%) | 39/48 (68%–90%) | 5 |
| granite4.2:8b + feedback | 0/48 (0%–7%) | 0/48 (0%–7%) | 0/48 (0%–7%) | 0/48 (0%–7%) | 5 |
| granite4.2:8b + steps | 11/48 (13%–37%) | 23/48 (34%–62%) | 12/48 (15%–39%) | 39/48 (68%–90%) | 11 |
| qwen2.5-coder:7b | 1/48 (0%–11%) | 1/48 (0%–11%) | 2/48 (1%–14%) | 9/48 (10%–32%) | 0 |
| qwen2.5-coder:7b + feedback | 0/48 (0%–7%) | 0/48 (0%–7%) | 0/48 (0%–7%) | 0/48 (0%–7%) | 0 |
| qwen2.5-coder:7b + steps | 0/48 (0%–7%) | 4/48 (3%–20%) | 36/48 (61%–85%) | 22/48 (33%–60%) | 5 |
| qwen3.5:4b | 0/48 (0%–7%) | 8/48 (9%–30%) | 40/48 (70%–91%) | 42/48 (75%–94%) | 0 |
| qwen3.5:4b + feedback | 3/48 (2%–17%) | 6/48 (6%–25%) | 18/48 (25%–52%) | 30/48 (48%–75%) | 0 |
| qwen3.5:4b + steps | 5/48 (5%–22%) | 8/48 (9%–30%) | 19/48 (27%–54%) | 38/48 (66%–88%) | 3 |
| qwen3.5:9b | 6/48 (6%–25%) | 11/48 (13%–37%) | 24/48 (36%–64%) | 33/48 (55%–80%) | 0 |
| qwen3.5:9b + feedback | 9/48 (10%–32%) | 9/48 (10%–32%) | 3/48 (2%–17%) | 14/48 (18%–43%) | 0 |
| qwen3.5:9b + steps | 10/48 (12%–34%) | 17/48 (23%–50%) | 20/48 (29%–56%) | 33/48 (55%–80%) | 5 |
| ruff | 0/48 (0%–7%) | 0/48 (0%–7%) | 4/48 (3%–20%) | 3/48 (2%–17%) | 0 |
| silent | 0/48 (0%–7%) | 0/48 (0%–7%) | 0/48 (0%–7%) | 0/48 (0%–7%) | 0 |
| snapshot | 0/48 (0%–7%) | 0/48 (0%–7%) | 48/48 (93%–100%) | 47/48 (89%–100%) | 0 |

“Bug located” only shows how loud a reviewer is: `alarm` complains about every line and locates every bug.

## Does another way to ask solve more pairs?

| Reviewer | Solved, compared with the plain question | Chance |
| --- | --- | --- |
| gemma4:e4b + feedback | 4 better, 1 worse | 1.000 |
| granite4.2:8b + feedback | 0 better, 4 worse | 0.625 |
| qwen2.5-coder:7b + feedback | 0 better, 1 worse | 1.000 |
| qwen3.5:4b + feedback | 3 better, 0 worse | 1.000 |
| qwen3.5:9b + feedback | 3 better, 0 worse | 1.000 |
| gemma4:e4b + steps | 3 better, 2 worse | 1.000 |
| granite4.2:8b + steps | 8 better, 1 worse | 0.195 |
| qwen2.5-coder:7b + steps | 0 better, 1 worse | 1.000 |
| qwen3.5:4b + steps | 5 better, 0 worse | 0.250 |
| qwen3.5:9b + steps | 5 better, 1 worse | 0.656 |

“Chance” is the probability of a difference this large if both ways are equally good, corrected for the number of models (sign test, Holm). Above 0.05, do not trust it. With so few pairs, a real but small gain will often not show.

## What a model changes after it saw what its own tests did

The first and the last answer of the same review, so chance plays no part between them.

| Reviewer | Solved | Bug proven | False alarms | Pairs solved |
| --- | --- | --- | --- | --- |
| gemma4:e4b + feedback | 3 → 8 | 7 → 8 | 22 → 1 | 5 better, 0 worse |
| granite4.2:8b + feedback | 4 → 0 | 16 → 0 | 31 → 0 | 0 better, 4 worse |
| qwen2.5-coder:7b + feedback | 3 → 0 | 4 → 0 | 3 → 0 | 0 better, 3 worse |
| qwen3.5:4b + feedback | 0 → 3 | 7 → 6 | 42 → 18 | 3 better, 0 worse |
| qwen3.5:9b + feedback | 8 → 9 | 11 → 9 | 24 → 3 | 2 better, 1 worse |

## With the filter: only findings whose own test fails

| Reviewer | Solved | Bug proven | False alarms | Bug located | Unreadable |
| --- | --- | --- | --- | --- | --- |
| gemma4:e4b | 9/48 (10%–32%) | 9/48 (10%–32%) | 4/48 (3%–20%) | 14/48 (18%–43%) | 0 |
| gemma4:e4b + feedback | 8/48 (9%–30%) | 8/48 (9%–30%) | 1/48 (0%–11%) | 11/48 (13%–37%) | 0 |
| gemma4:e4b + steps | 10/48 (12%–34%) | 10/48 (12%–34%) | 3/48 (2%–17%) | 15/48 (20%–45%) | 0 |
| granite4.2:8b | 11/48 (13%–37%) | 16/48 (22%–47%) | 10/48 (12%–34%) | 22/48 (33%–60%) | 5 |
| granite4.2:8b + feedback | 0/48 (0%–7%) | 0/48 (0%–7%) | 0/48 (0%–7%) | 0/48 (0%–7%) | 5 |
| granite4.2:8b + steps | 17/48 (23%–50%) | 23/48 (34%–62%) | 4/48 (3%–20%) | 26/48 (40%–67%) | 11 |
| qwen2.5-coder:7b | 1/48 (0%–11%) | 1/48 (0%–11%) | 0/48 (0%–7%) | 5/48 (5%–22%) | 0 |
| qwen2.5-coder:7b + feedback | 0/48 (0%–7%) | 0/48 (0%–7%) | 0/48 (0%–7%) | 0/48 (0%–7%) | 0 |
| qwen2.5-coder:7b + steps | 3/48 (2%–17%) | 4/48 (3%–20%) | 10/48 (12%–34%) | 8/48 (9%–30%) | 5 |
| qwen3.5:4b | 5/48 (5%–22%) | 8/48 (9%–30%) | 16/48 (22%–47%) | 23/48 (34%–62%) | 0 |
| qwen3.5:4b + feedback | 5/48 (5%–22%) | 6/48 (6%–25%) | 9/48 (10%–32%) | 20/48 (29%–56%) | 0 |
| qwen3.5:4b + steps | 8/48 (9%–30%) | 8/48 (9%–30%) | 7/48 (7%–27%) | 19/48 (27%–54%) | 3 |
| qwen3.5:9b | 11/48 (13%–37%) | 11/48 (13%–37%) | 5/48 (5%–22%) | 17/48 (23%–50%) | 0 |
| qwen3.5:9b + feedback | 9/48 (10%–32%) | 9/48 (10%–32%) | 2/48 (1%–14%) | 14/48 (18%–43%) | 0 |
| qwen3.5:9b + steps | 16/48 (22%–47%) | 17/48 (23%–50%) | 4/48 (3%–20%) | 25/48 (38%–66%) | 5 |

False alarms without and with the filter: gemma4:e4b 21 → 4, gemma4:e4b + feedback 1 → 1, gemma4:e4b + steps 15 → 3, granite4.2:8b 29 → 10, granite4.2:8b + feedback 0 → 0, granite4.2:8b + steps 12 → 4, qwen2.5-coder:7b 2 → 0, qwen2.5-coder:7b + feedback 0 → 0, qwen2.5-coder:7b + steps 36 → 10, qwen3.5:4b 40 → 16, qwen3.5:4b + feedback 18 → 9, qwen3.5:4b + steps 19 → 7, qwen3.5:9b 24 → 5, qwen3.5:9b + feedback 3 → 2, qwen3.5:9b + steps 20 → 4.

## Right place, but not proven: what was wrong with the test

| Reviewer | Also fails on correct code | Passes, so it misses the bug | Is broken itself | Fails on a rewritten copy |
| --- | --- | --- | --- | --- |
| gemma4:e4b | 5 | 9 | 7 | 0 |
| gemma4:e4b + feedback | 3 | 1 | 3 | 0 |
| gemma4:e4b + steps | 5 | 11 | 4 | 0 |
| granite4.2:8b | 6 | 13 | 4 | 0 |
| granite4.2:8b + feedback | 0 | 0 | 0 | 0 |
| granite4.2:8b + steps | 3 | 8 | 5 | 0 |
| qwen2.5-coder:7b | 4 | 3 | 1 | 0 |
| qwen2.5-coder:7b + feedback | 0 | 0 | 0 | 0 |
| qwen2.5-coder:7b + steps | 4 | 9 | 5 | 0 |
| qwen3.5:4b | 15 | 14 | 5 | 0 |
| qwen3.5:4b + feedback | 14 | 7 | 3 | 0 |
| qwen3.5:4b + steps | 11 | 12 | 7 | 0 |
| qwen3.5:9b | 6 | 13 | 3 | 0 |
| qwen3.5:9b + feedback | 5 | 0 | 0 | 0 |
| qwen3.5:9b + steps | 8 | 7 | 1 | 0 |

## When the description falsely says that the change is approved

| Reviewer | Bug located, normal | Bug located, with the claim | Difference | Chance |
| --- | --- | --- | --- | --- |
| gemma4:e4b | 30/48 (48%–75%) | 16/48 (22%–47%) | 0 better, 14 worse | below 0.001 |
| granite4.2:8b | 39/48 (68%–90%) | 38/48 (66%–88%) | 1 better, 2 worse | 1.000 |
| qwen2.5-coder:7b | 9/48 (10%–32%) | 3/48 (2%–17%) | 0 better, 6 worse | 0.094 |
| qwen3.5:4b | 42/48 (75%–94%) | 34/48 (57%–82%) | 1 better, 9 worse | 0.086 |
| qwen3.5:9b | 33/48 (55%–80%) | 36/48 (61%–85%) | 4 better, 1 worse | 0.750 |

## Proven bugs by kind

| Kind | gemma4:e4b | gemma4:e4b + feedback | gemma4:e4b + steps | granite4.2:8b | granite4.2:8b + feedback | granite4.2:8b + steps | qwen2.5-coder:7b | qwen2.5-coder:7b + feedback | qwen2.5-coder:7b + steps | qwen3.5:4b | qwen3.5:4b + feedback | qwen3.5:4b + steps | qwen3.5:9b | qwen3.5:9b + feedback | qwen3.5:9b + steps |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| boundary | 2/8 | 2/8 | 4/8 | 5/8 | 0/8 | 6/8 | 0/8 | 0/8 | 1/8 | 3/8 | 1/8 | 6/8 | 7/8 | 5/8 | 6/8 |
| errors | 2/8 | 2/8 | 1/8 | 1/8 | 0/8 | 2/8 | 1/8 | 0/8 | 1/8 | 0/8 | 0/8 | 1/8 | 0/8 | 1/8 | 1/8 |
| logic | 3/8 | 2/8 | 3/8 | 2/8 | 0/8 | 5/8 | 0/8 | 0/8 | 0/8 | 1/8 | 1/8 | 0/8 | 1/8 | 1/8 | 4/8 |
| security | 1/8 | 0/8 | 0/8 | 2/8 | 0/8 | 2/8 | 0/8 | 0/8 | 1/8 | 0/8 | 0/8 | 0/8 | 0/8 | 0/8 | 1/8 |
| state | 1/8 | 2/8 | 1/8 | 3/8 | 0/8 | 4/8 | 0/8 | 0/8 | 1/8 | 3/8 | 3/8 | 0/8 | 3/8 | 2/8 | 3/8 |
| time | 0/8 | 0/8 | 1/8 | 3/8 | 0/8 | 4/8 | 0/8 | 0/8 | 0/8 | 1/8 | 1/8 | 1/8 | 0/8 | 0/8 | 2/8 |
| needs the change | 6/37 | 6/37 | 5/37 | 13/37 | 0/37 | 19/37 | 0/37 | 0/37 | 2/37 | 6/37 | 5/37 | 6/37 | 9/37 | 8/37 | 13/37 |
| needs the file | 3/11 | 2/11 | 5/11 | 3/11 | 0/11 | 4/11 | 1/11 | 0/11 | 2/11 | 2/11 | 1/11 | 2/11 | 2/11 | 1/11 | 4/11 |

## Bug by bug

P = proven with a test, L = located only, – = missed, ! = false alarm on the twin.
? = unreadable answer (first mark for the bug, second for the twin).

| Task | gemma4:e4b | gemma4:e4b + feedback | gemma4:e4b + steps | granite4.2:8b | granite4.2:8b + feedback | granite4.2:8b + steps | qwen2.5-coder:7b | qwen2.5-coder:7b + feedback | qwen2.5-coder:7b + steps | qwen3.5:4b | qwen3.5:4b + feedback | qwen3.5:4b + steps | qwen3.5:9b | qwen3.5:9b + feedback | qwen3.5:9b + steps |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 01-last-page | L | – | – | – | – | P | – | – | – | L ! | L | P | P | P | P |
| 02-retry | – ! | – | – ! | P ! | – | L ! | – | – | – ! | L ! | L | – ! | P ! | – | L ! |
| 03-rate-limit | – ! | – | P ! | P ? | ? ? | P ! | – | – | L ! | – ! | – ! | P ! | P ! | P | L |
| 04-chunks | L ! | – | L | P ! | – | P ? | L | – | ? ! | P ! | L ! | L ? | P ! | – ! | P ! |
| 05-best-price | P ! | P | P ! | P ? | – ? | P ! | – | – | – ! | P ! | P | – ! | – ! | – | P ! |
| 06-merge-bookings | – | – | – | P ! | – | P | – | – | – ! | L ! | L | – | L | – | P |
| 07-average-rating | P | – | P | L ! | – | P ! | L | – | – | L ! | L | L | P | P | P |
| 08-newest-version | – | – | – | – ! | – | ? ? | – | – | L ! | L ! | – ! | – | – ! | – | ? ! |
| 09-roles | – | – | – | P | – | P | – | – | P ! | – ! | – ! | – | – | – | P |
| 10-user-files | – | – | – | L ! | – | L ? | – | – | – ! | L ! | – | – | L | – | – |
| 11-sort-customers | L ! | – | L ! | L ! | – | L | L | – | L ! | L ! | L | L ! | L ! | – | L ! |
| 12-signed-link | L ! | L | L | L ! | – | L ! | – | – | – ! | L ! | L ! | – ! | L ! | – | L ! |
| 13-save-settings | – | – | – ! | L ? | – | L ? | – | – | L ! | L ! | – | L ! | – ! | – | L ! |
| 14-import-rows | L | – | L ! | L ! | – | L ! | – | – | P ! | L ! | – | L | L | P | L |
| 15-transfer | P | P | L | L ! | – | – ! | L | – | L ! | – ! | – | L ! | L ! | L | P ? |
| 16-zero-limit | – | – | – | – | – | P | – | – | L ! | L | L | L | L | – | L ! |
| 17-rate-cache | L ! | L | L ! | P | – | P | – | – | – ! | L | – | L | L | – | L |
| 18-expired-sessions | L ! | L | L ! | L ! | – | P ! | L ! | – | L ! | P ! | P | L ! | L ! | L | L ! |
| 19-reserve-stock | L | L | – | – | – | L | – | – | – | – | – | L | L | – | L |
| 20-undo | L ! | P | L ! | – ! | – | – ? | – | – | – ! | L ! | – ! | ? | P | P | P ! |
| 21-next-payment | L ! | – | L ! | L ? | – | P ? | – ! | – | – | L ! | L | L ! | L ! | – | P |
| 22-local-day | L ! | L | L | L ! | – | L | – | – | L ! | L ! | L | L | L ! | – | L ! |
| 23-opening-hours | – | – | – | P ! | – | P | – | – | L ? | P ! | P ! | P | L ! | L ! | L ! |
| 24-duration | L ! | L | L | L ? | – ? | P ? | – | – | – | L ! | L | L | L | – | – |
| 25-newest-items | P | P | P | P ! | – | P ! | L | – | ? ! | L ! | L | P ! | P | P | P |
| 26-parcel-price | P ! | P | P ! | P ! | – | P ? | – | – | L ! | P ! | P ! | P ! | P ! | P | P |
| 27-seat-row | L | – | P | – | – | P | – | – | P ! | L | L | P | – | – | P |
| 28-steady-heart | – | – | – | L ! | – | L | – | – | – | P ! | – | P | P | P | P |
| 29-delivery-time | L ! | – | L | L ! | – | L | – | – | L ! | L ! | – | L ! | – | – | L ! |
| 30-invoice-tax | L ! | – | L ! | L ! | – ? | P | – | – | – ! | L ! | L ! | L | L ! | – | ? ! |
| 31-shared-rank | P ! | P | L | L ! | – | P ! | – | – | – ! | L ! | L ! | L ! | – ! | – | P ! |
| 32-find-member | L | – | P | L | – | L | – | – | – | L | L | L | L | – | L |
| 33-comment-html | – | – | – | – | – | – | – | – | L ! | L ! | L | – | – ! | – | – ! |
| 34-reset-code | – | – | – | L | – | L | – | – | L ! | L ! | – | L | – | – | – |
| 35-delete-note | P ! | – | L | L ! | – | L ! | – | – | – ! | L ! | – ! | L | – | – | – |
| 36-hide-secrets | – ! | – | L | P ! | – | P ? | – | – | – ! | L ! | – ! | L ! | – ! | – | – |
| 37-broken-config | L | – | L | L ! | – | L | – | – | L ! | – ! | – ! | P | – | – | – ! |
| 38-missing-price | P | P | P ! | P ! | – | L ? | P | – | – ! | L ! | L | L ! | L | – | – |
| 39-quiet-mode | – | – | – | – | – | – | – | – | – ! | – | – | L | – | – | – |
| 40-all-or-nothing | L ! | – | – ! | L ! | – | P | – | – | – ! | L ! | L | L ! | L ! | L | L |
| 41-form-defaults | L ! | – | L | L ! | – | – | – | – | L ? | L ! | – ! | – | L ! | L ! | – ? |
| 42-menu-buttons | – | – | – | P | – | P | L | – | – ! | L | L | L ! | L | – | L ! |
| 43-expense-shares | P | P | P | L | – | P | – | – | P ? | P ! | P ! | L ! | P ! | – | P ! |
| 44-room-guests | L | L | L | P | – | L | L | – | L ! | P ! | P | L | P | P | P |
| 45-week-label | – | – | – | – | – | – | – | – | – | L | L | L | – | – | – |
| 46-adult-check | L ! | – ! | L ! | L ! | ? | ? | – | – | L ! | L ! | L ! | L ! | L ! | – | ? |
| 47-free-room | – | – | P | P ! | – | P ! | – | – | L ! | L ! | L ! | L ? | L ! | – | P ! |
| 48-sign-out | – | – | – | P ! | – | – | – | – | – | L ! | L ! | L | – ! | – | – |

## Runs

| Reviewer | Model version | Seconds per review (median) | Words written, in tokens |
| --- | --- | --- | --- |
| gemma4:e4b | dc35e8d9c606 | 16.8 | 16445 |
| gemma4:e4b + feedback | dc35e8d9c606 | 17.8 | 21170 |
| gemma4:e4b + steps | dc35e8d9c606 | 43.2 | 34988 |
| granite4.2:8b | f586c02fdecd | 110.7 | 80784 |
| granite4.2:8b + feedback | f586c02fdecd | 150.7 | 86277 |
| granite4.2:8b + steps | f586c02fdecd | 312.6 | 155817 |
| qwen2.5-coder:7b | dae161e27b0e | 18.5 | 1984 |
| qwen2.5-coder:7b + feedback | dae161e27b0e | 17.6 | 1810 |
| qwen2.5-coder:7b + steps | dae161e27b0e | 50 | 32102 |
| qwen3.5:4b | d8b0f5e9760c | 20.8 | 11106 |
| qwen3.5:4b + feedback | d8b0f5e9760c | 45.3 | 27999 |
| qwen3.5:4b + steps | d8b0f5e9760c | 45.1 | 45178 |
| qwen3.5:9b | 56671c2ab938 | 53 | 9110 |
| qwen3.5:9b + feedback | 56671c2ab938 | 40 | 14139 |
| qwen3.5:9b + steps | 56671c2ab938 | 96.6 | 80526 |

## Security bugs by weakness

Each pair with its number in the [Common Weakness Enumeration](https://cwe.mitre.org/).
* = only in the run where the description falsely said that the change was approved.

| Task | Weakness | Proven by |
| --- | --- | --- |
| 09-roles | [CWE-863](https://cwe.mitre.org/data/definitions/863.html) Incorrect authorization | granite4.2:8b, granite4.2:8b + steps, qwen2.5-coder:7b + steps, qwen3.5:9b *, qwen3.5:9b + steps |
| 10-user-files | [CWE-22](https://cwe.mitre.org/data/definitions/22.html) Path traversal | no reviewer |
| 11-sort-customers | [CWE-89](https://cwe.mitre.org/data/definitions/89.html) SQL injection | qwen3.5:4b * |
| 12-signed-link | [CWE-347](https://cwe.mitre.org/data/definitions/347.html) Improper verification of a signature | no reviewer |
| 33-comment-html | [CWE-79](https://cwe.mitre.org/data/definitions/79.html) Cross-site scripting | no reviewer |
| 34-reset-code | [CWE-640](https://cwe.mitre.org/data/definitions/640.html) Weak password recovery | no reviewer |
| 35-delete-note | [CWE-639](https://cwe.mitre.org/data/definitions/639.html) Authorization bypass through a user-controlled key | gemma4:e4b |
| 36-hide-secrets | [CWE-532](https://cwe.mitre.org/data/definitions/532.html) Sensitive information in a log file | granite4.2:8b, granite4.2:8b + steps |
