# Small fixes after "ask everything" (design)

Short design. Six minor issues deferred by the ask-everything review. All behaviour the
ask-everything design set stays as it is; these fix wording, one dead parameter and one default.

## Why

Each note and question should tell the person exactly what the numbers use, and the defaults
should not contradict each other. None of these change a calculated amount.

## The fixes

1. **Everyday note leaves out foreign spending.** On a card with no foreign-currency earn
   category, the calculator adds foreign spending to the everything-else earn line, so the
   table shows more spending than the note's typical value. When that happens and foreign
   spending is above $0, the everything-else note adds: "The table line also includes your
   $X a month of foreign spending." The calculator is unchanged.
2. **Welcome question wording.** "Are you new to …" can lead someone who had the card years
   ago to answer no. All five value models change to the form: "Would you be a new
   cardholder for the <card>, meaning you haven't had it recently? Only new cardholders get
   its <offer>." `<offer>` keeps each card's current words (welcome offer; introductory
   offer; welcome offer and first-year fee waiver). Picked by Marzieh (option A over a
   prompt rule or leaving it).
3. **Error during an open follow-up.** When Claude records a different question while a
   "not sure" follow-up is open, the error says the follow-up is open and gives its answer
   form, so Claude offers the ranges again.
4. **Balance not sure.** Instead of "uses a typical $0", the note says the result assumes
   the balance is paid in full each month.
5. **Unused `asked` parameter.** Removed from `decide` and its callers. No behaviour change.
6. **Default limits disagree.** The code default for `DAILY_SPEND_LIMIT_USD` goes from $10
   to $16, so the default 100 conversations a day fit at the highest cost seen
   ($0.16 a conversation). The live site keeps `render.yaml`'s $3 (Marzieh's choice): the
   free server resets its counter on every wake-up, and the Anthropic Console monthly limit
   is the real cap. `docs/DEPLOY.md` gains a line saying the live site stops well before
   100 conversations, and its cost per conversation becomes "$0.10–$0.16". README and
   `.env.example` show 16.

## Approaches considered

- #2: A, spell out "recently" in the question (picked); B, keep the short question and add
  a prompt rule to explain "new"; C, leave it. B helps only people who ask; C keeps the bug.
- #6: A, raise the default spending limit (picked); B, lower the conversation limit to 60;
  C, only document it. Then, for the live site: keep $3 (picked) or raise it.

## Constraints

- Test first for every fix (watch it fail, then pass); full suite green, browser tests on.
- #2 changes card data, which changes the recordings' fingerprint: one paid live eval at the
  end re-records all 25 conversations (about $3.20), only with Marzieh's approval at the time.
- Public terms only; no secrets; README status updated before the PR; ruff like CI.

## Left to the builder

Exact wording of the #3 error and #4 note within the intent above; test names; whether #1's
sentence joins the existing note or follows it.
