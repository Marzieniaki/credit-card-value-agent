# Ask about everything that affects the money: design

**Date:** 2026-12-18
**Status:** draft, waiting for Marzieh's approval (builder check done)

## Why

In a real Avion conversation, Piggy Bank never asked about travel spending. It filled in a "typical" $150 a month, and the result showed a travel line the user never gave. Marzieh's rule: **if anything about the card changes the money result, Piggy Bank asks; it does not assume.** A result built on made-up figures isn't about the person using it.

The same chat also assumed:
- DashPass and the Petro-Canada savings were not used (never asked);
- the user could get the $275 welcome bonus (never asked).

## Why it happens today

`ccva.questions.decide` asks at least `MIN_QUESTIONS = 5` and at most `MAX_QUESTIONS = 10`. After 5 answers it stops as soon as the verdict can't change (`value_range.low > 0`, or `high <= 0`). Drivers never asked then fall back to their plausible range's `typical` value in the table (`result.py`: "because it was not asked"). Welcome-offer eligibility isn't a question at all: the calculator assumes it (`ASSUME_ELIGIBLE` in `calculate.py`).

Driver counts per card today (the things that can change the money):

| Card | Drivers |
|---|---|
| Wealthsimple Visa Infinite+ | 5 |
| RBC Avion Visa Infinite | 8 |
| RBC Cash Back Mastercard | 8 |
| CIBC Aventura Visa Infinite | 10 |
| RBC Cash Back Preferred World Elite | 12 |

## Goals

1. **Ask every money question, one at a time** (Marzieh chose this, 2026-12-18).
   - Piggy Bank asks about every driver of the card, biggest money effect first.
   - It stops only when none is left: no minimum or maximum count, and no stopping early because the verdict is already clear.
   - A card asks as many questions as it has drivers (about 5 to 13 with goal 2).
2. **Ask about the welcome bonus** (Marzieh chose this, 2026-12-18).
   - Every card with any new-cardholder offer gets one yes/no question: can you get the offer (for example, as a new cardholder)?
     - "New-cardholder offer" covers sign-up bonuses, intro rates (all five cards have one) and a first-year fee waiver (Aventura). *(My call, after the builder check: these are all conditional on being new, and today's `ASSUME_ELIGIBLE` covers both bonuses and intro rates. So every card gets the question.)*
   - "No" removes all of them from year 1: bonus lines $0, no intro rate, and the full first-year fee.
   - The calculator no longer assumes eligibility.
3. **"Not sure" gets one rough follow-up, then a clearly labelled typical value** (Marzieh chose this, 2026-12-18).
   - For a dollar question, the first "not sure" gets a follow-up with three rough brackets, for example "Roughly: under $150, $150 to $1,000, or over $1,000 a month?". Picking one uses a value for that bracket.
   - A second "not sure" uses the typical value.
   - The result names both cases plainly:
     - "You said roughly $150 to $1,000 a month, so this uses $575."
     - "You weren't sure, so this uses a typical $150 a month."
4. **Nothing about the person is filled in silently.** After this change, every figure about the person in the result is one of three things:
   - an answer they gave;
   - a bracket they picked;
   - a typical value they accepted by saying "not sure" twice.

## Non-goals

- **How points and perks are valued doesn't change.** Point values stay a low / mid / high range set from the issuer's terms. Insurance perks stay counted at $0, because the tool doesn't put a dollar value on insurance. These are the tool's valuation choices, listed under assumptions, not guesses about the person.
- **"Spending is spread evenly through the year" stays an assumption.** It's how the calculator works (monthly averages), not something a question could replace.
- **No change to the card data**, apart from the new welcome-offer question in each value model.
- **No grouped questions** (Marzieh chose one at a time).

## Anti-goals (a failure even if it works)

- **A typical value appears without the person having said "not sure" twice.**
- **A label claims something the person didn't say.** For example, "your answer" next to a typical value.
- **Two questions in one reply.** The existing one-question-per-reply rule and its eval check stay.
- **A conversation runs out of messages before it can finish.** Longer interviews must still fit the per-conversation message limit.
- **The AI decides what to ask.** Code keeps choosing every question and its order; Claude only words them.

## Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| **Code keeps choosing questions, minus the early stop** | Reliable and testable; keeps the project's rule that code, not the AI, decides what to ask | **Chosen** |
| Tell Claude in its instructions to always ask about everything | Cheap, but Claude could still skip one; breaks the code-decides rule | Rejected |
| A form with every question up front | Reliable, but replaces the chat that is the point of Piggy Bank | Rejected |

For the interview's length:

| Option | Trade-off | Decision |
|---|---|---|
| **One question at a time, for every driver** | Easy answers, easy checks; Cash Back Preferred takes about 13 turns | **Chosen by Marzieh** |
| Group the spending questions | Fewer turns, but harder questions and long answers to parse | Rejected |

For "not sure":

| Option | Trade-off | Decision |
|---|---|---|
| **One bracket follow-up, then a labelled typical value** | An extra turn now and then; almost nothing is guessed | **Chosen by Marzieh** |
| Count "not sure" as zero | Never made up, but zero is often wrong too | Rejected |
| Use the typical value at once, labelled | Simplest, but doesn't try for a rough answer first | Rejected |

## How it works

### Choosing questions (`ccva.questions.decide`)

- **Ask every askable driver.**
  - Askable means a driver with no answer and no final "not sure".
  - **A driver whose swing is 0 is asked too, last.** *(My call, after the builder check: two drivers have a 0 swing today, Wealthsimple's foreign spending and Cash Back Preferred's Mastercard Travel Pass. Their typical value would still appear in the summary's "on $X a month" text and in minimum-spend checks, which is a made-up figure about the person.)* So `choose_driver`'s "never a swing of 0" rule goes.
  - **Swing size uses whichever year is bigger:** each driver's size is the larger of its year-1 and year-2+ swings. Today only year 2+ counts, which would give the welcome question a swing of 0. *(My call.)*
  - Order: crossing swings first, then the largest size, then the swing-0 drivers in value-model order.
- **Stop only when no askable driver is left.**
  - The verdict comes from the final range, as today: worth it, not worth it, or depends.
  - The "worth it only if you pay in full" check for an unknown balance keeps working.
- **`MIN_QUESTIONS` and `MAX_QUESTIONS` go.** Any code, prompt text or check that uses them changes with them (the session's `assert self.asked <= MAX_QUESTIONS`, the eval's questions check, the intro text).

### The welcome-offer question (value model and calculator)

- **New driver.** The kind is `welcome_offer`, the id `welcome_offer`, the unit `chance` (yes/no). `build_drivers` adds it for every card whose record has at least one welcome-offer part.
- **Question text is written in each value model JSON file** and checked by the existing question rules. Example: "Can you get this card's welcome offer? For example, you haven't had this card in the last 12 months."
  - **My call:** the files are edited by hand, not re-drafted by Claude. That's one sentence per card, and it's no paid API run.
- **Calculator.** `SpendingProfile` gains `welcome_offer_eligible: bool`. With `False`, the welcome-offer lines are $0 in year 1. The `ASSUME_ELIGIBLE` assumption line is removed, because the answer replaces it.
  - **My call:** for a library caller that doesn't set it, the default stays `True`, so the calculator's existing tests and the hand checks keep their meaning. The interview always sets it.
- **Effect on the swing.** The question's size is its year-1 swing (see "Choosing questions"). Its typical chance in the JSON is 0.5. It's only a placeholder until the person answers, because "not sure" counts as no (see below).

### "Not sure" (`ccva.agent.session`)

- **The first "not sure" on a dollar question** (units `dollars_per_month` and `dollars`) doesn't record anything yet. The session replies with a follow-up for the same driver: three brackets built from the driver's plausible range, each with the value it will use.
  - Example for travel (range 0 / 150 / 1,000), as the person sees it:
    - under $150 (uses $75);
    - $150 to $1,000 (uses $575);
    - over $1,000 (uses $1,000).
  - The person picks one, or says "not sure" again.
  - When `typical` equals `low` (carried balance: 0 / 0 / 5,000), the brackets split the range differently so all three differ: under $500, $500 to $2,000, over $2,000. The exact rule is left to the builder.
  - A bracket counts as one question with its follow-up; the follow-up turn is not a new question.
  - **The bracket's value is then used like an answer**, in the table and the range: this is "uses the middle of that bracket", as Marzieh chose. The label says it was rough.
- **A second "not sure"** records the driver as unknown (`dont_know`), as today. The result uses `typical`, labelled.
- **Yes/no questions** (perks, fee waivers, the welcome offer), **the points question and the extra-cards count** have no useful brackets:
  - "Not sure" there is final at once and uses the typical value, labelled.
  - **My call** for yes/no questions: "not sure" counts as **no**, in the table and in the range's mid (low = no, mid = no, high = yes). A typical *chance* such as 0.5 can't be shown as a dollar line, and the mid must match the table and its label. The range's high still shows what "yes" would add.
  - The label says: "You weren't sure, so this counts DashPass as not used." For the welcome offer: "You weren't sure, so the welcome bonus isn't counted."
- **The tool contract** is set by the builder: how the follow-up reaches Claude, and how a bracket answer is recorded (for example, `"under" | "between" | "over"`). Code computes the bracket values; Claude only words the question.

### Result labels (`ccva.agent.result`, summary)

- **"Because it was not asked" can no longer happen.** Every driver is asked. `fill_ins` keeps only the final "not sure" case.
- **Where the labels go** *(my call, after the builder check)*:
  - The calculator's per-line `basis` stays as it is, so the calculator only gains the eligibility flag.
  - The bracket and "not sure" sentences go in the result's assumptions list, one per driver, as the "not asked" lines do today.
  - In the "why" summary, the line they affect says "rough" or "typical" in its note.
- **A bracket answer:** "You said roughly $150 to $1,000 a month, so this uses $575." It's tagged *your answer (rough)*.
- **A final "not sure":** "You weren't sure, so this uses a typical $150 a month." It's tagged *assumption*.
- The "Main assumptions" list keeps only the tool's valuation choices (point values, perk valuation, even spending) plus each "you weren't sure" line.

### Limits and copy

- **`MESSAGES_PER_CONVERSATION` goes from 20 to 40.**
  - The worst case is about 13 questions, each with a follow-up, plus the opening and a few side questions.
  - The daily spending limit stays as it is. Each conversation costs a little more, because there are more turns.
- **The intro** loses "5 to 10 quick questions". New wording, for example: "I'll ask you a few quick questions, one for each thing about this card that changes the money, then show you the numbers." Final words are left to the builder (UX-copy skill).
- **README and PLAN:** the question count and the "not sure" behaviour, and a PLAN "As built" note.

### Evaluation

- **The questions check changes.** From "5 to 10, too few" it becomes "a finished conversation left no askable driver unanswered". The one-question-per-reply check stays.
- **The simulated users** answer the welcome question with yes, which keeps today's figures. `MAX_USER_MESSAGES` (15 in `eval/user.py`) is raised so a 13-question interview fits. *(My call.)*
- **A fifth persona, "unsure"** (Marzieh chose this, 2026-12-18), for every card:
  - it says "not sure" to one dollar question, then picks a bracket;
  - it says "not sure" twice to another dollar question;
  - it says "not sure" to one yes/no question.

  That gives 25 recorded conversations instead of 20. The checks confirm that the follow-up is asked exactly once per "not sure", that it offers the three brackets, and that the result shows the matching "rough" and "you weren't sure" lines.
- **The recordings must be made again.** The prompt, tools and expected results change, so the recordings' fingerprints no longer match. That needs one **live (paid) eval run**, about $3 (25 longer conversations instead of 20). **Marzieh approves each paid run before it starts.**

## Testing

- **`decide`:**
  - with a verdict already clear, it still asks the next askable driver;
  - it stops only when none is left;
  - a swing-0 driver is never asked;
  - the order is unchanged (crossing first, then largest swing).
- **Value models:** every card with a welcome offer has a `welcome_offer` driver with a valid question; the validator accepts the new kind.
- **Calculator:** `welcome_offer_eligible=False` gives $0 offer lines in year 1, and year 2 is unchanged.
- **Session:**
  - the first "not sure" on a dollar question gives the follow-up with three brackets and their values;
  - a bracket answer records its value;
  - a second "not sure" records unknown;
  - "not sure" on a yes/no question is final at once;
  - no question count limit is hit for the 12-driver card.
- **Result:** the bracket and "you weren't sure" labels; no "not asked" text for any card and persona.
- **Eval:** the new questions check (red for a conversation that skips a driver), and the replays after re-recording.
- **Web:** a 13-question conversation fits the message limit.

## Left to the builder

- The exact bracket rule when `typical` equals `low`, and the rounding of bracket values (whole dollars).
- How the follow-up and the bracket answer travel through the tools.
- The final wording of the intro, the follow-up and the labels (UX-copy skill).
- Whether the welcome question wording differs per issuer (RBC and CIBC say "new cardholder" differently).
