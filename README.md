# 🎄 HOLLY — your tacky little personal agent

> **Built for the 12 Days of Hack-mas (Fly.io).**
> Runs on a **Sprite** · uses the **Box + OpenRouter Sprites connectors** · festively functional, questionably tasteful.

Holly is a personal agent that lives on a [Fly.io Sprite](https://fly.io/sprites)
(a hardware-isolated Linux computer that sleeps when idle and wakes on the next
request, with its disk intact). She helps you remember the small stuff and keeps
it in **Box** — but the Box API key never touches the Sprite. It's held by Fly's
connector gateway, which attaches the credential on each call. That's the whole
point of a Sprites connector: **the key stays off the Sprite.** Her free-form
chat runs on an LLM reached the same way, through an **OpenRouter Sprites
connector**, so no model key touches the Sprite either.

**Live demo:** https://holly-one-cajym.sprites.app — public, no login.
(Public-demo rules: fake test notes only, please — never real secrets.)

<img alt="ugly sweater" src="https://fly.io/phx/images/og/sprites-ecosystem-5e531d281921213cdb3a633bca2812d1.jpg" width="0" height="0" />

## Why this wins Hack-mas

| Requirement | How Holly satisfies it |
| --- | --- |
| **Runs on a Sprite** | Flask service on `0.0.0.0:8080`, deployed via `scripts/setup_sprite.sh` as a persistent Sprite service. |
| **Uses ≥1 Sprites connector** | Two live connectors: memory is read/written through the **Box Sprites connector**, and free-form chat through an **OpenRouter Sprites connector**. No keys on the Sprite. |
| **Ugliest Sweater Award** 🧶 | Animated snow, blinking string lights, a scrolling marquee, Comic Sans, rotating emoji, and a Web-Audio "Jingle!" button. Deliberately, gloriously tacky. |
| **Partner prize (Box, $1,500)** | Box is the headline connector; Holly's entire memory layer is Box-backed, with folder auto-create and same-name version uploads through the gateway. |

## What Holly does

- 💬 **Chat** — talk to her. Free-form chat runs on a real LLM via the
  **OpenRouter connector** (deployed with the zero-cost `openrouter/free`
  router) — while `remember / list / read / search` stay deterministic, so a
  model hiccup can never break saving to Box. If the model is unreachable she
  falls back to a witty mock elf.
- 📝 **Remember** — `remember the eggnog is in the fridge` saves a note to the
  **Holly** folder in your Box account, via the connector.
- 📂 **List / read / search** your notes — all served from Box through the gateway.
- ✏️ **Edit / append** — `edit <title>: <new text>` replaces a note's text and
  `append to <title>: <extra line>` adds to it; both upload a new Box version
  through the gateway. (You can also edit the `.txt` directly in Box's web UI —
  Holly reads the latest version back.)
- 📦 **Box Vault panel** shows what's stored, live, from the connector.

## Quick start (local, no keys)

```bash
cd holly
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
python app.py                 # http://localhost:8080
```

Local mode uses an on-disk JSON store and the mock elf, so you can see the whole
UI and flow immediately.

## Deploy to a Sprite (real connector)

See **[DEPLOY.md](DEPLOY.md)** — it's a copy-paste path: create a Sprite, clone
this repo, add the Box connector in the dashboard, paste its gateway URL into
`.env.sprite`, and run `./scripts/setup_sprite.sh`.

## Architecture

```
app.py          Flask web service (0.0.0.0:8080) + JSON API
agent.py        Intent parsing + chat routing
llm.py          LLM client (OpenAI-compatible connector) with mock-elf fallback
box_client.py   BoxMemory — talks to Box ONLY via the Sprites connector gateway,
                transparently falling back to a local JSON store
templates/      The gloriously tacky single-page UI
scripts/        setup_sprite.sh — install + persistent service on the Sprite
```

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | liveness probe |
| GET | `/api/status` | which connectors are live |
| POST | `/api/chat` | `{message, history}` → agent reply |
| GET/POST | `/api/notes` | list / save a note |

## Rules check

- ✅ Built during Hack-mas
- ✅ An agent that runs on Fly.io Sprites
- ✅ Uses two Sprites connectors (Box for memory, OpenRouter for LLM chat)
- ✅ Verified live on the Sprite: `/api/status` → Box `live:true`, LLM `live:true`
- ✅ One entry, public code link, demo + description submitted by Jan 1 (midnight PST)

🎁 Tag **@flydotio** and submit at https://fly.io/hackmas/#hackmas-submit
