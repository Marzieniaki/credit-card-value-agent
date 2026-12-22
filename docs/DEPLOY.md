# Deploying the public demo

This checklist puts the web app online at a public URL on [Render](https://render.com)'s free plan, keeps the API key safe, and covers what to do if something goes wrong. Tick each box as you go.

**Before you start:** you need the GitHub repo, an [Anthropic Console](https://console.anthropic.com/) account, and about 30 minutes. It costs $0 for hosting and about $0.10–$0.16 for the one test conversation in step 3.

**How it works:** `render.yaml` in this repo tells Render how to build and start the app: install with `uv sync`, start one copy of the server with its request log off, and deploy from `main` only after CI passes. The API key is not in that file. You paste it into Render's dashboard, which stores it as a secret.

---

## 1. Before release: the API key

- [ ] **Delete the old key** that was exposed earlier. In the Console, under API keys, delete it. (The git history was checked on every branch: no key and no `.env` file were ever committed, so nothing in git needs rewriting.)
- [ ] **Create a workspace just for the demo**, for example `ccva-demo`. Its spending stays separate from anything else you use the Console for.
- [ ] **Set a monthly spending limit on that workspace**: $10–20 is plenty (a conversation costs $0.10–$0.16). This limit is the real cap. The app's own daily limit ($3) resets every time the free server goes to sleep and wakes up, so it can't be relied on alone.
- [ ] **Create a new API key in that workspace.** Copy it somewhere safe for a minute. You paste it in step 2 and nowhere else: not in a file, a chat or a commit.

## 2. Create the service on Render

- [ ] Sign up at Render (the free Hobby plan) and connect your GitHub account.
- [ ] Choose **New → Blueprint**, pick the `credit-card-value-agent` repo and the `main` branch. Render reads `render.yaml` and shows one free web service.
- [ ] When it asks for `ANTHROPIC_API_KEY`, paste the new key. The other settings (`DAILY_SPEND_LIMIT_USD=3`, `TRUSTED_PROXY_HOPS=1`) come from the file.
- [ ] Create it and wait for the first deploy to say **Live** (a few minutes). Note the URL, for example `https://credit-card-value-agent.onrender.com`.

## 3. Check it works

Replace `URL` with your service's address.

- [ ] **The page loads.** Open the URL. The first visit after the app has slept can take about a minute.
- [ ] **The cards are current.** `curl -s URL/api/cards`: 5 cards, each with `"freshness":"current"`.
- [ ] **A real conversation reaches a result.** Pick a card and answer the questions (about $0.10–$0.16).
- [ ] **The log holds no personal data.** After the result appears, press **Start over** and confirm. The app writes its log line when a conversation ends this way (or after 30 idle minutes, which the free server usually sleeps through). In Render, open the service's **Logs**. You should see a line like `conversation ended: card=rbc_avion_visa_infinite messages=… result=True tokens in=…`. It should contain no message text and no IP address, and there should be no `GET /api/…` request lines.
- [ ] **The visitor limit can't be dodged.** Starting a check makes no API call, so this costs $0. Each visitor gets 5 checks a day, and your test conversation used one. Run this until it's refused (at most 5 times):

  ```bash
  curl -s -X POST URL/api/sessions -H 'content-type: application/json' \
    -d '{"card_id":"rbc_avion_visa_infinite"}'
  ```

  It should end with `You've reached today's limit of 5 checks`. Then run it once more with a fake address added, `-H 'X-Forwarded-For: 1.2.3.4'`. It should **still** say you've reached the limit. If it starts a new check instead, the app is trusting an address the visitor can fake: don't share the link yet, and see "If the visitor checks fail" below.

  This uses up your own checks for today. They come back tomorrow, or sooner if the app sleeps and wakes up.
- [ ] **Different networks are separate visitors.** A phone on mobile data (Wi-Fi off) can still start a check after the laptop has reached the limit. If the phone is refused too, the app is reading Render's address instead of the visitor's, and every visitor would share one limit: see "If the visitor checks fail" below.

### If the visitor checks fail

The app finds the visitor's address in the `X-Forwarded-For` header, which lists the addresses a request passed through. It trusts only the last entry, because Render adds that one itself; anything earlier may be faked. This is how Render's proxy behaves today, but Render doesn't promise it in its docs, which is why these checks exist.

- **A faked address started a new check:** set `TRUSTED_PROXY_HOPS` to `0` in Render's **Environment** (one shared limit for everyone, but it can't be dodged), and tell me what you saw.
- **The phone was refused too:** try `TRUSTED_PROXY_HOPS` = `2`, save, and repeat both checks. Keep it only if both pass.

## 4. Release day

- [ ] Every card shows "current" (step 3). A card is current for 90 days after it was last verified. All 5 were verified on 2026-12-11, so they are current until 2027-03-11. On 2026-12-22 all 22 source pages were checked again and every field still matched; `last_verified` was left unchanged so the eval recordings stay valid. The welcome offers end on 2027-02-02 (RBC Cash Back), 2027-02-24 (RBC Avion) and 2027-03-01 (RBC Cash Back Preferred World Elite); re-verify those cards after these dates. If any card isn't current, re-verify it first (see [DATA.md](DATA.md)).
- [x] Add the URL to the README's Demo section and share it.

## If something goes wrong: roll back

- **A bad deploy:** in Render, open the service's **Events**, find the last good deploy and choose **Rollback**. Or revert the commit on `main` (`git revert <commit>` and push); Render deploys the revert once CI passes.
- **Spending looks wrong, or the key may be exposed:** do **both** of these:
  1. In the Console, disable or delete the demo key.
  2. In Render, open **Environment**, delete the `ANTHROPIC_API_KEY` variable (or empty its value), then save. Render restarts the app.

  With no key set, the page says the demo is not available. If you only delete the key, visitors see "Something went wrong on our side" instead. Then make a new key (step 1) when you're ready.
- **Take the demo offline:** in Render, **Suspend** the service. **Resume** brings it back.

## Card requests (optional)

The "Don't see your card?" form turns each request into an issue in a **private** GitHub repository that only Marzieh can see. A repeat request for a card that already has an open issue adds a "+1" comment instead. Without the two settings below, the form says requests aren't available, and everything else works as usual.

- [ ] **1. Create the private repository.** On GitHub, create a new **private** repository (for example `piggy-bank-requests`). In its **Issues → Labels**, add a label named exactly `card-request`.
- [ ] **2. Create the key.** In GitHub, open **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**:
  - **Repository access:** *Only select repositories*, and pick the requests repository only.
  - **Permissions:** *Issues: Read and write*. Nothing else.
  - **Expiration:** pick a date, and add a calendar reminder a week before it to make a new token.

  Copy the token once; GitHub doesn't show it again. Don't paste it anywhere except Render.
- [ ] **3. Add both settings in Render.** Open the service's **Environment** page and add `CARD_REQUESTS_TOKEN` (the token) and `CARD_REQUESTS_REPO` (for example `Marzieniaki/piggy-bank-requests`), then save. Render restarts the app.
- [ ] **4. Check it.** On the live site, open **Don't see your card?**, send one request, and see the thanks message. The issue should appear in the private repository's **Issues** tab. Then close that test issue.
- [ ] **5. Add a weekly reminder** to read the Issues tab. Requests are posted with Marzieh's own key, and GitHub doesn't email people about their own activity, so no emails come.

To switch requests off at once (for example if spam shows up), delete `CARD_REQUESTS_TOKEN` in Render. To get emails later, turn on **Include your own updates** in GitHub's notification settings; no code change is needed.

## Ongoing

- [ ] **Weekly:** look at the demo workspace's usage in the Console.
- [ ] **Before 2027-03-11:** re-verify the cards, or they stop showing as current.
- **Keep the workspace on Render's free (Hobby) plan,** or check the logs again after upgrading: on Pro workspaces and above, Render keeps its own request logs, and those include visitors' IP addresses.

## Why these settings

| Setting | Value | Why |
|---|---|---|
| plan | `free` | $0. The app sleeps after 15 idle minutes, and the first visit then takes about a minute. |
| one worker | `--workers 1` | Conversations and limits live in the server's memory, so there must be one copy. |
| access log | off | The server's per-request log includes the visitor's IP address. |
| `DAILY_SPEND_LIMIT_USD` | `3` | Each wake-up resets this counter, so it is kept low. The Console limit is the real cap. At $0.10–$0.16 a conversation, $3 allows about 18–30 conversations a day, well below the 100-conversation limit; that is on purpose. |
| `TRUSTED_PROXY_HOPS` | `1` | Render's proxy adds the visitor's address to the end of `X-Forwarded-For`, and the app trusts only that last entry, because anything before it may be faked. Render's docs don't describe this, so step 3 checks it. |
| auto-deploy | `checksPass` | A push to `main` goes live only after CI passes. |
| Python | `3.11` (`.python-version`) | The same version CI tests and the local `.venv` uses. |
