# Piggy Bank — Design

**Status:** draft for approval · **Date:** 2026-12-18 · **Follows:** Phase 8 (the app is live on Render)

## Intent

Marzieh wants the app to feel personal and clear, not quick and technical.
- **Personal:** two questions "feels too quick and not personal". The agent should ask at least 5 questions and at most 10.
- **Clear:** at the end, a short, simple summary of *why* the card is or isn't worth it, showing how each number was worked out. Marzieh's example: "the card fee is 120, you earn 240 from cash back, you make 50 from using your points for tickets, so in total 240 + 50 − 120, so it is worth it."
- **Focused:** the agent introduces itself as **Piggy Bank**, a tool for one question (is this card's fee worth it for you?), not a general chat.
- **Nicer to look at:** a warmer chat design.

## Goals

1. **Name:** the agent is called **Piggy Bank** in the page title, the header, its message label, its system prompt, the terminal chat and the README.
2. **Fixed intro:** the first Piggy Bank message, written in code (never generated), shown before the first question:
   > Hi, I'm Piggy Bank, a tool that checks whether one credit card is worth its fee for you. I'm not a general chat: I'll ask you 5 to 10 quick questions about your spending, then show you the numbers.

   If the person writes about something else, Piggy Bank says, politely and in one sentence, that it is only here for the numbers, then repeats the current question. This is a system-prompt rule.
3. **Questions: at least 5, at most 10** (today: stop as soon as the verdict is certain, at most 8). Marzieh chose option B: always reach 5, even when the extra question cannot change the value. The extra questions are chosen this way:
   - first, the unanswered question with the largest effect, as today;
   - when no question can change the value any more, the next unanswered one in the value model's order;
   - it stops below 5 only when no unanswered question is left, which happens only after several "don't know" answers (the smallest card has 5 questions).
4. **"Why" summary, built by code:** a short block computed from the calculator's breakdown for a typical year (year 2 onward). It has the sum written out, and year 1's welcome bonus or intro offer as one extra line.
   - **The lines are grouped** (Marzieh chose this, 2026-12-18): about 3 to 5 lines in total.
     - **Card fee.**
     - **Rewards on your spending:** the sum of all earn lines, with a short working such as "on $2,300 a month across 6 categories (each one in the table below)". A points card's line says how points are valued, for example "points valued at about 1¢ each". The app doesn't model how points are spent, so the summary never says "used for flights".
     - **Perks you said you'd use:** the sum of perk lines.
     - **Foreign transaction fees:** only if they aren't $0.
   - **Each table row gets its own working** (for example "$500 a month × 12 × 4% = $240"), so every number can still be traced, one level down.
   - **Money shows cents only when there are any** (Marzieh chose this): "$120", but "$263.47". Every figure equals the table's figure, so the written sum always adds up exactly.

   ```
   Why it's worth it for you
     Card fee                       − $120 / year
     Rewards on your spending       + $263.47 / year
       on $2,300 a month across 6 categories (each one in the table below)
     Perks you said you'd use       + $50 / year
     You come out ahead               $193.47 / year
       263.47 + 50 − 120 = 193.47. In year 1 you also get the $350 welcome bonus.
   ```

   - The title follows the verdict:
     - "Why it's worth it for you";
     - "Why it isn't worth it for you" ("You'd lose $40 a year");
     - "Worth it only if you pay in full each month" (with the balance warning);
     - for "depends", "It's close: it depends on …", naming the unknown with the biggest effect.
   - Lines that are $0 for this person are left out.
   - Every number comes from the calculator. Claude never computes it.
5. **The look:** mockup A's layout with mockup C's colours (approved in the browser on 2026-12-18):
   - **Header:** warm paper header (`#f2e6cc`) with a dashed bottom line, a round pig mark (🐷), "Piggy Bank" and the tagline "Is this card's fee worth it for you?".
   - **Piggy Bank's bubbles:** `#fffdf7` with a `#e3d8c0` border, rounded 16/16/16/4.
   - **Your bubbles:** brown `#6b5427` with white text, rounded 16/16/4/16.
   - **Summary card:** `#fffdf7` with a 2px `#d8cbb0` border, rounded 14. Green `#1f6b3a` for money in, red `#a4161a` for money out, and a brown total line.
   - **Answer box and Send button:** pill-shaped, with a brown Send button.
   - **Page background:** `#fbf8f1`.

   Contrast was measured: all text is at least 5.17 : 1. The answer box outline (`#d8cbb0`, 1.51 : 1) fails the 3 : 1 rule for boxes, so it must use a darker brown that passes (for example `#9c8457`, to be measured). The focus ring, keyboard use and table headers from Phase 6 stay as they are.

## Non-goals

- No change to how values are calculated, to card data, or to value models.
- No new questions or drivers. "At least 5" draws only on each card's existing questions.
- No new framework or build step. The page stays plain HTML, CSS and JS (ADR-2).
- No chat about anything other than the card check.

## Anti-goals

- A summary whose figures differ from the result table, or that Claude computes itself.
- A look that is prettier but harder to read or to use with a keyboard (accessibility must not get worse).
- A summary that makes a card look better than it is every year (the year 1 bonus stays separate).

## Constraints

- **The LLM does no arithmetic** (PLAN.md global rule). The summary and each line's working are computed in Python with `Decimal`.
- **Typical year:**
  - The summary sums the breakdown's `year2_plus` line values, which add up to the table's "Year 2 and later" total. The table's own note already explains why that total can differ from the headline range.
  - When a card has no ongoing value (year 2 = 0) but year 1 is positive, the summary says so plainly, for example "Worth it in year 1 for the bonus, then it breaks even."
- **Evaluation:**
  - The prompt (the name, the intro rule and the summary rule), the questions asked and the result all change. So the fingerprint changes, and all 20 recordings become "out of date".
  - CI fails until a **new paid live run (about $2)**, which needs Marzieh's approval at that time.
  - The questions check changes to: at least 5 (unless questions ran out) and at most 10.
  - The figures check still requires the verdict and the Year 1 and Year 2 onward figures in Claude's result reply.
- **Screenshots:** the README screenshots come from a recording, so they are retaken after the new live run.
- **Deploying:** merging to `main` deploys to the live site (Render deploys `main` once CI passes). Since CI needs the new recordings, the live run happens before the merge.

## Approaches considered

| Part | Options | Chosen |
|---|---|---|
| Who writes the summary | Claude writes it from the numbers / **code builds it, Claude repeats it** | Code, so the numbers are always right and checkable |
| Fewer than 5 useful questions (Wealthsimple) | A: stop at 4 / **B: always reach 5** | **B**, Marzieh's choice |
| Look | A Warm piggy / B Clean money app / C Receipt | **A's layout with C's colours**, Marzieh's choice |
| Intro | Claude writes it / **fixed text in code** | Fixed, so it is always the same and can't drift into chat |

## Design

### Questions (`src/ccva/questions/decide.py`)
- Set `MIN_QUESTIONS = 5` and `MAX_QUESTIONS = 10`.
- In `decide`: when the verdict is certain but `asked < MIN_QUESTIONS`, keep asking, picking by the rule in Goal 3. Return the verdict once `asked >= MIN_QUESTIONS`, or once no unanswered askable question is left. At `MAX_QUESTIONS`, stop with the current verdict, or "depends".
- Tests to update:
  - the decision tests;
  - `session.asked <= MAX_QUESTIONS`;
  - the eval personas, which must answer up to 10 questions. Every driver has an answer, so this already holds.
- Expected results are recomputed by code (eval `expected.py`). The hand cross-check keeps comparing only the lines that don't depend on unasked questions.

### Summary (`src/ccva/agent/summary.py`, new)
- `build_summary(result) -> dict` returns:
  - `title`;
  - `lines`: each a dict of `label`, `amount`, `working`, grouped as in Goal 4;
  - `total`;
  - `sum_text` (for example "240 + 50 − 120 = 170");
  - `year1_note`.

  `build_result` adds it to the result JSON, and the `calculate` tool result carries it.
- **The working for each table row comes from the calculator:**
  - **earn lines:** monthly spend × 12 × rate, or points × the point value;
  - **fee:** the fee itself (and a waiver if applied);
  - **perks:** their stated value;
  - **foreign fees:** % × spending.

  Where the calculator doesn't yet keep what's needed for a line's working (for example the rate used), it adds a `working: str` field to each breakdown line, filled where the line is computed. A line with nothing to show gets an empty working.
- The prompt tells Claude to show the summary's lines **exactly as given** in its result reply, then the rest (break-even, assumptions, verified date, disclaimer).

### Page (`src/ccva/web/static/*`)
- **Name and intro:** title and header become "Piggy Bank". Message label: "Piggy Bank" (was "Agent"). The intro bubble is rendered by `app.js` from a constant, before the opening message is sent.
- **Summary card:** the result section shows the summary card first (from `result.summary`), then the existing table, break-even, assumptions, sources and disclaimer.
- **New styles:** the colours and shapes in Goal 5, with the darker answer-box border. Existing ids, roles, focus handling and table headers stay, so the browser tests keep working.
- The baseline sentence and disclaimer stay.

### Terminal chat (`scripts/chat.py`)
- Prints the same fixed intro first.
- Labels replies "Piggy Bank".

### Evaluation
- Update the questions check (minimum and maximum).
- Add a check that every summary figure (line amounts and total) appears in Claude's result reply with the right sign. This reuses the figures-check helpers.
- After the code is done and CI passes on fakes: new paid live run (20 conversations, about $2, **approval first**), commit the recordings, retake the screenshots.

### Docs
- README: name, screenshots, example conversation (from the new recording) and status.
- PLAN.md: an "As built" note.
- The design and plan files.

## Left to the builder

- The exact wording of the working strings and of the "depends" summary title. Keep them short and use the UX-copy skill.
- Whether the working is a breakdown field or computed in `summary.py`: whichever keeps the calculator the only place numbers are computed.
- The darker border colour (measure it).
- Pig mark: the 🐷 emoji in a circle, or a small inline SVG. It needs an accessible name or `aria-hidden`.

## Out of scope / later

- **Card requests:** a "Don't see your card?" form that opens a GitHub issue per request ("usually within a week", Canadian cards only). Marzieh chose this on 2026-12-18. It gets its own design after Piggy Bank.
Comparing two cards, new questions, a custom domain, sound or animation.
