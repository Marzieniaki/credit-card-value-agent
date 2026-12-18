# Deploying the public demo

This checklist puts the web app online at a public URL on [Render](https://render.com)'s free plan, keeps the API key safe, and covers what to do if something goes wrong. Tick each box as you go.

**Before you start:** you need the GitHub repo, an [Anthropic Console](https://console.anthropic.com/) account, and about 30 minutes. It costs $0 for hosting and about $0.10 for the one test conversation in step 3.

**How it works:** `render.yaml` in this repo tells Render how to build and start the app: install with `uv sync`, start one copy of the server with its request log off, and deploy from `main` only after CI passes. The API key is not in that file. You paste it into Render's dashboard, which stores it as a secret.

---

## 1. Before release: the API key

- [ ] **Delete the old key** that was exposed earlier. In the Console, under API keys, delete it. (The git history was checked on every branch: no key and no `.env` file were ever committed, so nothing in git needs rewriting.)
- [ ] **Create a workspace just for the demo**, for example `ccva-demo`. Its spending stays separate from anything else you use the Console for.
- [ ] **Set a monthly spending limit on that workspace**: $10–20 is plenty (a conversation costs about $0.10). This limit is the real cap. The app's own daily limit ($3) resets every time the free server goes to sleep and wakes up, so it can't be relied on alone.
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
- [ ] **A real conversation reaches a result.** Pick a card and answer the questions (about $0.10).
- [ ] **The log holds no personal data.** In Render, open the service's **Logs**. You should see one line per finished conversation, like `conversation ended: card=… messages=… tokens in=…`. It should contain no message text and no IP address, and there should be no `GET /api/…` request lines.
- [ ] **The visitor limit can't be dodged.** Starting a check makes no API call, so this costs $0. Run this 5 times:

  ```bash
  curl -s -X POST URL/api/sessions -H 'content-type: application/json' \
    -d '{"card_id":"rbc_avion_visa_infinite"}'
  ```

  The 6th time should say you've reached the limit. Then run it once more with a fake address added, `-H 'X-Forwarded-For: 1.2.3.4'`. It should **still** say you've reached the limit. If it starts a new check instead, the app is trusting an address the visitor can fake: stop and look at `TRUSTED_PROXY_HOPS` before sharing the link.
- [ ] **Different networks are separate visitors.** For example, a phone on mobile data can still start a check after the laptop has reached the limit.

## 4. Release day

- [ ] Every card shows "current" (step 3). A card is current for 90 days after it was last verified. All 5 were verified on 2026-12-11, so they are current until 2027-03-11. If any card isn't current, re-verify it first (see [DATA.md](DATA.md)).
- [ ] Add the URL to the README's Demo section and share it.

## If something goes wrong: roll back

- **A bad deploy:** in Render, open the service's **Events**, find the last good deploy and choose **Rollback**. Or revert the commit on `main` (`git revert <commit>` and push); Render deploys the revert once CI passes.
- **Spending looks wrong, or the key may be exposed:** do **both** of these:
  1. In the Console, disable or delete the demo key.
  2. In Render, open **Environment** and clear `ANTHROPIC_API_KEY`, then save (Render restarts the app).

  With the setting cleared, the page says the demo is not available. If you only delete the key, visitors see "Something went wrong on our side" instead. Then make a new key (step 1) when you're ready.
- **Take the demo offline:** in Render, **Suspend** the service. **Resume** brings it back.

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
| `DAILY_SPEND_LIMIT_USD` | `3` | Each wake-up resets this counter, so it is kept low. The Console limit is the real cap. |
| `TRUSTED_PROXY_HOPS` | `1` | Render's proxy adds the visitor's address to the end of `X-Forwarded-For`. The app trusts only that last entry, because anything before it may be faked. |
| auto-deploy | `checksPass` | A push to `main` goes live only after CI passes. |
| Python | `3.11` (`.python-version`) | The same version CI tests and the local `.venv` uses. |
