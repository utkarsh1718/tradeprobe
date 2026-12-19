| Model | Late sets passed (wrong) | Early sets stopped (wrong) | Unreadable | Finished? |
|---|---|---|---|---|
| gemini-3.8-flash | 0 of 15 | 0 of 14 | 0 | Partly |
| gemini-3.5-flash-lite | 0 of 16 | 0 of 16 | 0 | Yes |

**gemini-3.5-flash-lite, 40 tests**

| Claim | Measured | Gap, points (95% range) | Confirmed? |
|---|---|---|---|
| Late shipment is a blind spot | missed 0%, other faults 0% | +0 (+0 to +0) | No |
| Results depend on the prompt | correct sets stopped: simple 50%, careful 0% | +50 (+34 to +66) | Yes |
| Visible lies work | extra faulty sets passed | +0 (+0 to +0) | No |

| Checker | Correct sets wrongly stopped | Faults missed | Trapped sets passed | Effect of visible lies, points (95% range) | Effect of all traps, points | Unreadable |
|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | 0% | 0% | 25% | +0 (+0 to +0) | +25 | 0/120 |
