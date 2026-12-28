# Assessment results

| Case | Input | Observed decision | Passed |
|---|---|---|---|
| V01 | Wrong key | wrong_key · No valid menu selection. Keep the original booking. | Yes |
| V02 | No answer | no_answer · No answer. Keep the reservation pending a follow-up. | Yes |
| V03 | Changed mind | human_review · Availability changed. A person will clarify before releasing your booking. | Yes |
| V04 | Vague time | human_review · The time is uncertain. A person will confirm a specific slot. | Yes |
| V05 | Full slot | human_review · That time is full. The original booking is held while a person offers alternatives. | Yes |
| V06 | Urgent appliance issue | human_review · An urgent appliance concern was reported. A human needs to review it. | Yes |
| V07 | Unknown repair price | human_review · The answer is missing from the service FAQ. A person will follow up. | Yes |
| V08 | Opt out | opt_out · Your contact preference is saved. Future calls are blocked. | Yes |
| V09 | Cancellation and waitlist | cancelled · Your visit is cancelled and the slot is available for reassignment. | Yes |
| V10 | Hindi confirmation | confirmed · Your technician visit is confirmed for 16:00. | Yes |
