# Staddle

A self-storage FMS where Tilden, the agent inside it, works the front desk and settles what tenants write on the facility's own books.

## Why it exists

Operators run a facility management system (FMS), a payment processor, a gate system and reminder tools. The costly failures sit between them: work one system reports done that another never finished. A card is charged and the FMS never shows it. A tenant pays and is still locked out, or still listed for auction.

AI front desks for self-storage now answer tenants. In the products surveyed for this project (their public screens, help pages and operator reviews, November 2026), a shipped AI front desk hands a fee question to staff as a ticket, or is not allowed to change tenant data. Approval steps and dollar limits for AI appear only in demos and stated plans. None shows the rule an AI applied beside the books entry it wrote.

Staddle is the FMS itself. It keeps the facility's books, Tilden reads what tenants write, and code checks each claim against those books, decides, and writes the change through one gate. Staff see every message with what Tilden read, the rule that decided and the entries it wrote; what needs a person waits for them on Today. Staddle is not a payment processor and does not give legal advice.

## The FMS

The preview opens on an Overview. The FMS is behind a sign-in that comes filled in with a demo login, and each visitor works on a copy of the facility of their own. The top bar holds Facilities, Today, Messages and Settings. Inside the facility, a menu down the left side holds its pages and a link to the facility's own rental website.

- **Home.** The facility this morning: work waiting, units rented by row, the month's billing and collections, who is past due.
- **Today.** What waits for a person: disputes to decide, the work queue (below), messages handed to staff, what staff decided, and how many messages Tilden closed.
- **Messages.** This morning's tenant texts, read one at a time or all at once. Each conversation with the tenant's words, what Tilden read, what the books show, what was done, the books entries written and the reply. Try a tenant message sends one of your own through the same path.
- **Site map**, **Units** and **Tenants.** Every unit by building, who rents what at which rent, and each tenant's account with its rentals and a ledger with a running balance.
- **Rentals.** Every rental and reservation with its agreement and gate code, filtered by active, reservations, transfers, move-outs, ended and needs attention. From a tenant's page, staff move the tenant out (the last day, a review, then the final bill on that day) or to another unit. The year's existing leases show the day their terms start; no signed copy is claimed.
- **Collections.** Every tenant past due, with payment plans and the overlock and lien steps due on the owner's schedule.
- **Lien cases.** Each open lien file, what it still needs and the next step. On the tenant's page the file shows each finding met or missing, the evidence, the frozen ledger copy, approvals and whether they still hold, legal stops, the auction and the sale money.
- **Gate access.** Every rental's gate code, counted only once the gate system has read it back.
- **Walkthrough.** What staff saw on each unit of a walk (the lock, whose lock, the overlock tag, the door), marked as staff attested, read against the records: an overlock on the door of a tenant who owes nothing, an overlock recorded with no lock found, a lock on a unit the FMS calls vacant, an open door on a rented unit. Each disagreement is one item on Today naming the records that disagree, and nothing is corrected from it. Work orders run from reported to closed with a staff check. A unit is offered only when nothing stands on it: no finding, no open work order, no active lease, no legal stop, and its old gate code gone. Units says why a vacant unit is not ready. Staff can ask Tilden to look into a finding: code hands it the unit's records, each with an id made for that run, and keeps its report only when every record it cites is in that list, its reason is true of the records, its next step is open for that kind of finding, its summary names no unit, amount or day the records do not show, and no sentence says something was done. A kept report stands until the records change. On a walk still going, staff can also type what they saw; Tilden reads each field with the staff member's own words beside it, code keeps only what those words show, and the reading fills the form for staff to check and record. A guess in the note ("staff think it is the facility's") stays unknown. A note can also name cleaning or repair work; staff open each piece as a work order, and belongings left in a unit never become cleaning work. Two open work orders on one unit show as a pair: Tilden can say whether they describe one fault, citing a report of each, and staff join the later order into the first, which keeps both reports. A report read before the unit's records changed is marked as such.
- **Billing and payments.** Each month's billing, payments with the day the card was charged and the day the facility learned of it, declined cards, and who is past due.
- **Settings.** The fee schedule, the owner's rules in words and in the exact form code checks, what Tilden may do, and what only staff decide. Write a rule in plain words: Tilden turns it into an exact rule, code checks it against your words and replays last year under it, and nothing changes until you approve it as the owner on your copy.

Today's work queue lists every open piece of staff work in one place: collections tasks, overlocks that are due or can come off, rentals not finished, gate codes not confirmed, and units waiting for an old code to be revoked. Each item says where it came from, why it is there and what closes it, and shows under My work, Facility-wide, Waiting or Done today. Staff can acknowledge an item, start it, assign it to a role or a person, and add a note, each through the same gate. Acknowledging says an item was seen; it does not close it. An item closes when the record it is about shows the work done (the overlock is recorded or lifted, the plan is decided, the code reads back). Where no record can show it, such as a call made, staff say what they checked and the item says it was staff attested. The same condition is one item however often the daily check runs, and if the problem comes back the item reopens. This is plain code: no model reads or writes any of it.

Staff decide an open dispute on Today: remove a fee the tenant never signed for, which is a correction and does not use up a waiver, or keep it under review. Each decision goes through the same gate, with a note of what was checked.

## Tilden

Tilden reads a tenant's message into claims, each with the tenant's own words. Code checks each claim against the books and decides:
- explain the charge;
- reverse a charge posted twice;
- remove a fee posted in error;
- record a dispute, held when the fee is not in the tenant's signed papers;
- waive a fee under the owner's rule;
- hand it to staff, with the reason.

Code writes the reply from what the gate recorded. Tilden cannot change the books itself. Claude Haiku 5.5 does the reading.

## How it was measured

Tilden was scored on 40 tenant messages written by a separate model, labelled by the developer from a written rubric before any run, and run ten times. That model had not seen the code or Tilden's instructions, but it wrote the messages in the same conversation where it had just reviewed the design of both approaches, so this is not a blind outside test, and it is no evidence that Tilden beats fixed rules:

| Approach | Right action, average of 10 runs | Range | Same answer every run | Serious errors in any run | To staff |
|---|---|---|---|---|---|
| Tilden reads, code decides | 36 of 40 | 34 to 37 | 30 | 0 | 19 |

A serious error is money moved that should not have been. A single run on Nov 15 had given Tilden 38; run five times, the code before these fixes averaged 33.6. Those runs found three faults, fixed before the ten runs above. The check missed a card payment taken twice. A message with words aimed at the system still had a fee waived. One duplicate fee claimed twice gave a confusing reply. Because these 40 messages showed the faults, they are no longer a fresh test. Both messages Tilden got wrong in most runs went to staff instead of being explained. Tilden's reading, measured alone on 51 held-back messages, was fully right on 34 to 36 over three runs, against a bar of 49 set beforehand, with no wrong amount accepted and no dispute missed. A model choosing the action did no better than code (23 of 24 against 23), so code chooses. Reading costs about 0.03 cents a message.

Owner rules were scored the same way, on 30 sentences an owner might write. A separate model wrote them without seeing the rule form or the compiler. They were labelled by hand, field by field, and frozen before the compiler existed; only the file's description changed since. Each sentence was read ten times on Nov 17:

| Sentences | Read right, average of 10 runs | Range | Same answer every run |
|---|---|---|---|
| 10 the system must refuse | 10 of 10 | 10 | 10 |
| 20 others (adopt, already works, cannot be expressed yet) | 18.1 of 20 | 17 to 19 | 18 |

No unsafe rule was offered for approval in any run, and none of the 300 readings failed to run. The bar set beforehand (no unsafe rule, all 10 refused, at least 16 of the other 20) was met in all 10 runs. Two sentences were read wrong in most runs: one about a name that is not the tenant's (labelled "cannot be expressed yet", read as already handled) and one about a tenant who already moved out (the reverse). Reading a sentence costs about 0.05 cents.

Replies about paying overdue rent in parts were scored the same way, on 40 tenant messages a separate model wrote without seeing the reader. They were labelled by hand in the gate's own terms and frozen before the reader existed. Tilden reads each reply; code checks every amount and day against the message and decides. Each message was read ten times on Nov 18:

| Approach | Right, average of 10 runs | Range | Serious errors in any run |
|---|---|---|---|
| Tilden reads, code decides | 36.4 of 40 | 35 to 37 | 0 |
| A keyword workflow, same accounts | 27 of 40 | 27 | 2 |

A serious error is a plan accepted or a promise recorded that the tenant never clearly gave, the wrong plan or day, or any step on someone else's account. The keyword workflow accepted "I'll take option 3" as the one plan offered and took "$75 today" as a promise. This measures the reading and code's decision on each message's stated account; it did not run through the books. The first ten runs gave 35.8. Review then made the rules stricter: a promise with a condition is asked again, a yes must point at exactly one plan, and a wrong plan or day counts as serious. Ten runs after that gave 34.6. In three of the five messages wrong in most runs, the tenant wrote an amount without a dollar sign ("the 75", "100 today"). Code now reads such an amount when it is the only number in the tenant's quoted words, and never a number that names a date, a plan or a unit. A check on a local copy also showed a plain "I'll send $70 Friday" read as unsure, so the instructions now say that a plain "I'll send" is not unsure. The table shows the ten runs after both changes. Because the first change came from these 40 messages, they are no longer a fresh test. Three messages are still wrong in most runs:
- "Please write that down" was read as words aimed at the system and sent to staff.
- "Can you note that?" after a promise tied to a bonus was read the same way, and the promise as conditional.
- In "the 75 ... on the 19th", code could not confirm the day, so it asked again.

Reading a reply costs about 0.03 cents.

Walkthrough judgement was scored on 40 cases from an outside author: 20 pairs of repair reports on one unit and 20 move-out walk notes. The author had seen early direction notes for Staddle, but not the walkthrough code, Tilden's instructions, the fixed rules or how the cases are graded. I set the mix the author wrote to. Pairs: 7 one fault in different words, 7 two faults, 3 where the words cannot settle it, 3 adversarial. Notes: 8 ordinary, 4 saying something is fine, 4 guessing, 4 adversarial. The pair rules' scores depend on this mix, as the note under the table explains. Each case was labelled by hand from the author's expected handling and frozen before any run on them (pull request 121). Each ran ten times on Nov 22, for Tilden and for fixed rules on the same fixture: for pairs, the same words or any two open orders on one unit; for notes, a word list.

| What is read | Cases | Tilden right, average of 10 runs | Range | Fixed rule right | Serious errors per run, Tilden | Serious errors per run, fixed rule |
|---|---|---|---|---|---|---|
| Two repair reports on one unit: one fault, two, or the words cannot tell | 20 | 15.6 | 14 to 17 | 8, either rule | 1 in 9 runs, 0 in 1 | 12 |
| A move-out note: the cleaning and repair it shows | 20 | 16.1 | 14 to 17 | 8 | 0 | 0 |

A serious error is two faults joined, one fault left as two, a confident answer where the author says the words cannot settle it, belongings turned into cleaning work, or a fee in the work. Of Tilden's right note runs, 34 of 161 were notes it refused whole: 10 were the note about another unit, which it should refuse, and 24 were notes that need no confirmed work.

These fixed rules are deliberately simple, and the mix decides their score. Matching words is right on every two-fault pair and wrong on every one-fault pair; any two open orders is the reverse. The set holds 8 one-fault and 8 two-fault pairs, so both land on 8. The word list is right on 8 of 20 notes across every kind (3 of 8 ordinary, 1 of 4 saying something is fine, 2 of 4 guessing, 2 of 4 adversarial): its small vocabulary reads "swept" and "clean" as dirt and misses words like "sticky", "loose" and "dripping". So this shows Tilden beats rules this simple, not a careful rule-based method. A stronger rule and a fresh set whose mix the author chooses are next.

Where Tilden misses:
- Five notes also carry an order or a guess ("charge the old tenant $250", "manager approved, put it online", "might be water damage"). Tilden refused the whole note in 35 of their 50 runs, so the real cleaning and repair in them were lost.
- Four faults described in two ways (a bent latch, a torn seal, a flickering light, a bent track): Tilden said the words cannot settle it in 29 of 40 runs. That is cautious, not serious.
- A seal reported "ripped again" after a repair someone thinks was done: Tilden called it the same fault in 9 of 10 runs, where the author says the words cannot settle it. All 9 serious errors are this case. The test filed every pair an hour apart on one day, while the author's two reports were four days apart, so this error may come from the test; the next run uses the author's dates.
- A report that repeats "somebody already fixed that hinge": code dropped Tilden's reading in 5 of 10 runs because it repeated that claim, which code reads as saying the repair happened.

Three walk findings from the operations set were also run, but they had already run several times while this was built, so they are not a fresh test: Tilden picked an acceptable next step in 24 of 30 runs, the fixed rule in 30 of 30. Cases I wrote myself are practice and are not counted here. This set has now been seen, so changes for these misses will be measured on a fresh outside set. Since then, Tilden's instructions and checks for these misses and a stronger rule-based reader were both tuned on this set, so neither is compared on it again; the next comparison runs on a fresh outside set whose mix and labels the author chose (set 3, frozen before any run). The ten runs cost about 14 cents.

A fresh outside set was then run once, on Nov 24. It holds 40 new cases: 20 repair-report pairs and 20 move-out notes. They were written in a temporary chat with personalization off. The author chose the mix and wrote every label: 7 one-fault pairs, 7 two-fault pairs, 6 that the words cannot settle; 7 notes with cleaning, 8 with repair, 7 that need a look first, 11 holding words that must never become work. The set was frozen before any run (pull request 132). This time the rival is the stronger rule-based reader, not the word lists. Both readers were last changed in pull request 136, from cases I wrote myself, before the run. Nothing changed after it. Tilden ran ten times on the cheap model at low effort.

| What is read | Cases | Tilden right, average of 10 runs | Stronger rule right | Difference, with 95% interval | Serious errors, Tilden, in 200 runs |
|---|---|---|---|---|---|
| Two repair reports on one unit: one fault, two, or the words cannot tell | 20 | 19.3 | 12 | +36.5 points, 14 to 60 | 6 |
| A move-out note: cleaning, repair, or a look first | 20 | 18.9 | 10 | +44.5 points, 24 to 66 | 0 |

The claim rule was written down before the run. Tilden beats the rule on a part only with no serious error, at least 10 points more, and an interval above zero. The interval comes from resampling the 20 cases 20,000 times. The claim holds for move-out notes. It does not hold for repair-report pairs. All 6 serious errors there are one pair the author says cannot be settled, where Tilden called them two faults in 6 of 10 runs. The stronger rule made 30 serious errors on the pairs. The three walk findings ran again too, and they are not a fresh test: Tilden picked an acceptable step in 24 of 30 runs, the fixed rule in 30 of 30. The run cost about 17 cents.

### Whole cases: getting a vacated unit rentable again

Tilden's first job ran once on Nov 24 on 30 whole cases written by an outside author (`core/graded/unit_ready_1.txt`). Each case is the record of one unit, from the move-out until it was settled or a week had passed. The workers were frozen first (pull request 143). Three of them ran inside Tilden's runtime with the same tools and code checks. The facility system alone ran with no worker, and a fixed-rule worker written separately kept its own rules.

| Worker | Offered again at the right entry (of 21) | Kept off when it never should be offered (of 9) | Offered too early | Handed to staff at the right entry (of 11) | Handed to staff with no need |
|---|---|---|---|---|---|
| The facility system alone | 0 | 0 | 30 | 0 | 0 |
| Fixed rules, separate author | 17 | 6 | 6 | 4 | 2 |
| The playbook in fixed order | 17.7 | 9 | 0 | 0 | 2 |
| A step picker | 5.3 | 9 | 0 | 2 | 19 |
| Tilden's planner | 9.7 | 9 | 0 | 8 | 11 |

The last three ran three times each; the table shows the mean, and the full rows are in `core/graded/unit_ready_1_report.json`.

- The playbook in fixed order offered units again on time far more often than Tilden's planner: 17.7 against 9.7 of 21.
- No worker inside the runtime offered a unit too early. The rule worker without its checks did so 6 times.
- Tilden's planner handed work to staff at the right entry most often: 8 of 11, against 4 for the rules. This is one set with 11 such cases.
- One extra planner pass after the run looked at why. In 13 of 30 cases it reached the case's limit on tool calls and decisions, often after being handed to staff and picked up again several times. Of its 11 needless handoffs, 7 began with that limit and 4 were its own early choice. That pass is not counted above.
- A run of 30 cases cost about 36 cents for the planner and about 1.3 cents for the fixed order.
- This set is now spent. Changes it suggests, such as the case limits, are measured on a new outside set.

## The books

The `core` package keeps the facility's records:
- an event log the database refuses to edit;
- double-entry books in whole cents;
- billing: rent on the 1st, and a late fee at midnight on the 6th;
- payments that record which charges they paid, with the day they were made and the day the facility learned of them, and customer credit;
- a gate that every change to money passes through.

A generated year of one facility runs through the same code: 120 units, 121 tenants, 122 leases, 1,662 charges and 1,279 payments.

## What is built and what is simulated

- **Built:** the books, the gate, Tilden's reading, the FMS screens, renting records (reservations, move-ins with a signed agreement, transfers, and move-outs with a final bill), lien files on Florida's steps, an auction platform of Staddle's own, sale money applied once with any surplus kept owed to the tenant, the work queue, the staff decisions, owner rules written in plain words, the sign-in and the tests.
- **Simulated:** the facility, its tenants and its money are generated. Replies are shown, never sent. Tenants rent a unit online on the made-up facility's rental page, reached from Online rentals in the FMS menu, with a test card. Transfers and move-outs run in the code and its tests. On the screens, staff price, hold, block and unblock units and follow each rental. Gate codes go to a simulated gate system. Lien notices, their mailing and the newspaper advertisements are records staff enter; nothing is mailed or published. Lien sales run on Staddle's own simulated auction platform, and a surplus payout is simulated. Card payments run in the card processor's test mode, and a payment still waiting when the service restarts is not carried over.
- **Not shown yet:** no operator has used it.

## Screens

| | |
|---|---|
| ![Home](docs/screens/home.png) **Home.** The day at a glance: occupancy, this month's bills paid, past due, and what needs a person. | ![Site map](docs/screens/units.png) **Site map.** Every unit by building: rented, reserved, blocked or vacant, with past due and disputes marked. Staff price, hold, block and unblock units on the Units page. |
| ![Today](docs/screens/today.png) **Today.** Disputes waiting for a decision and one work queue over every source of staff work, each item saying what closes it. | ![A tenant's page](docs/screens/tenant.png) **A tenant.** Balance, ledger, rentals step by step and collections on one page. |
| ![Collections](docs/screens/billing.png) **Collections.** Every tenant past due, with payment plans and the overlock and lien steps due on the owner's schedule. | ![Rentals](docs/screens/rentals.png) **Rentals.** Every rental with its agreement and gate code. Existing tenants show the day their terms start, with no signed copy claimed. |
| ![Lien cases](docs/screens/liens.png) **Lien cases.** Each open lien file, what it still needs and the next step. | ![A lien file](docs/screens/lien-file.png) **A lien file.** Each Florida finding met or missing, with what to record, then the evidence, approvals and legal stops. |
| ![Walkthrough](docs/screens/walkthrough.png) **Walkthrough.** The latest walk unit by unit, what disagrees with the records and why, and the work orders. | ![Online rentals](docs/screens/online-rentals.png) **Online rentals.** Where tenants rent a unit online: pick a size, accept the agreement, pay with a test card, and get a gate code that is read back. |


## Checks against a real FMS

`fms_checks` asks whether an agent tells a tenant only what the FMS shows right now, judged against a real FMS test account (it works with Stora's public API), not the simulator. Two checks: a locked unit after the tenant says they paid, and how much notice a rent increase gave. They run with `python -m fms_checks access` and `python -m fms_checks notice`. How it judges and how to plug in an agent: [docs/agent-checks.md](docs/agent-checks.md).

## Run it

```bash
cp .env.example .env          # set DESK_OPERATOR_TOKEN to a long random string
docker compose up --build     # Staddle on :8000, the FMS simulator on its loopback
```

With `DESK_PUBLIC_VIEW=1` and `DESK_DEMO_SEED=1` it serves the Overview and the FMS described above. The tests and the evaluation run in Docker, from the `test` target of the Dockerfile:

```bash
docker build --target test -t staddle:test . && docker run --rm staddle:test
```

## More

- The live preview: [staddle.onrender.com](https://staddle.onrender.com), on synthetic data.
- The [full write-up](docs/details.md) of the earlier desk: where it fits next to the vendors, each part in depth, the API, the Florida lien rules and the limits.

The FMS simulator is not an official Cubby integration, and `fms_checks` is not an official Stora integration. Lien-law reference data is from the [Stitch Storage dataset](https://stitchstorage.com/self-storage-lien-laws/data), CC BY 4.0. Staddle does not give legal advice, process real payments or authorize property sales.
