# Deploy Holly to a Fly.io Sprite

Holly is a personal agent that (1) **runs on a Sprite** and (2) **uses the Box
Sprites connector** for memory — exactly the two Hack-mas requirements. The Box
key lives in Fly's org vault; the Sprite only ever sees a gateway URL, so the
key can never leak from the Sprite.

You need a free [Fly.io account](https://fly.io/app/sign-up?s=hackmas).

## 1. Create + select a Sprite

```bash
# install the Sprites CLI if you don't have it
curl https://sprites.dev/install.sh | bash
sprite login                      # approve in the browser

sprite create --skip-console holly
sprite use holly                 # so you can drop -s holly from every command
```

## 2. Get the code onto the Sprite

The submission needs a public code link anyway, so push this repo to GitHub,
then clone it on the Sprite.

### 2a. Create the repo + add the deploy key

1. On GitHub: **New repository → `holly`** (public — required for submission).
2. Push this folder from your laptop (you're already signed in there):
   ```bash
   cd holly
   git init && git add -A && git commit -m "Holly — tacky personal agent on a Sprite"
   git branch -M main
   git remote add origin git@github.com:<you>/holly.git
   git push -u origin main
   ```
3. In the repo: **Settings → Deploy keys → Add deploy key**. Paste the contents
   of `deploy_key.pub` (the public key). Title it `holly-sprite`. Leave
   **read-only OFF** if you want the Sprite to push updates back; ON is fine for
   pull-only.

### 2b. Clone on the Sprite (using the deploy key)

The private key (`deploy_key`) is **gitignored** — it never goes to GitHub. Copy
it onto the Sprite separately, then clone over SSH:

```bash
# from your laptop — copy the private key up (it is NOT in the repo)
sprite exec -- bash -c 'mkdir -p ~/holly && chmod 700 ~/holly'
sprite exec -- bash -c 'cat > ~/holly/deploy_key' < deploy_key
sprite exec -- bash -c 'chmod 600 ~/holly/deploy_key'

# clone with the deploy key
sprite exec -- bash -c 'cd ~ && GIT_SSH_COMMAND="ssh -i ~/holly/deploy_key -o IdentitiesOnly=yes" \
  git clone git@github.com:<you>/holly.git holly-src'
```

> Public repos can also be cloned over plain HTTPS with no key at all:
> `git clone https://github.com/<you>/holly.git`. The deploy key is only needed
> if you want the Sprite to **push** (e.g. auto-deploy from CI) or the repo is
> private.

## 3. Add the Box connector (REQUIRED)

1. Fly dashboard → your org → **Sprites → Connectors → Add connector → Box**.
2. Authorize Box (it needs read+write; the Fly connector grants `root_readwrite`).
3. **Grant access** to your Sprite: restrict by name prefix matching your Sprite's
   name (e.g. the deployed Holly Sprite is `holly-one`, so the prefix is
   `holly-one`; deny-by-default means a connector with no policy refuses every
   Sprite). Leave **Labels** blank.
4. Open the Box connector's **API Usage** panel. Copy the gateway base URL — it
   already contains your connection id. It looks like:

   ```
   https://api.sprites.dev/v1/gateway/box/<connection_id>      # Sprites 1
   http://sprite.internal/v1/gateway/box/<connection_id>       # Sprites 2
   ```

5. On the Sprite:

   ```bash
   cd ~/holly
   cp .env.sprite.example .env.sprite
   # edit .env.sprite and paste BOX_GATEWAY_BASE=...  (no token needed!)
   ```

## 4. Add an LLM connector — makes Holly chatty (deployed: OpenRouter)

Holly's deployed brain is an **OpenRouter** Sprites connector. In the Fly
dashboard add OpenRouter (use the *Managed by Sprites* one-click enable if your
org offers it; otherwise create a free OpenRouter key at
<https://openrouter.ai/keys> — set its credit limit to 0 — and paste it into
Fly's "Add OpenRouter API key" form only, never into the Sprite). Grant access
by the exact Sprite name prefix, labels blank.

The connector's usage snippet posts to `<gateway>/v1/chat/completions`. Its
example model is paid, so for a $0 deployment use OpenRouter's free router.
Inside the Sprite, `sprite-env connectors find openrouter` prints your exact
gateway base URL; in `.env.sprite` set:

```
LLM_GATEWAY_BASE=http://sprite.internal/v1/gateway/openrouter/<connection_id>
LLM_MODEL=openrouter/free
LLM_PROVIDER=openai
LLM_CHAT_PATH=/v1/chat/completions
```

(Sprites 1 equivalent base: `https://api.sprites.dev/v1/gateway/openrouter/<connection_id>`.)
Note commands (`remember/list/read/search`) stay deterministic — the LLM only
powers free chat and help, and Holly falls back to the built-in **mock elf** if
the model is unreachable. Leave the LLM lines blank to run mock-only.

## 5. Install + run

```bash
cd ~/holly
chmod +x scripts/setup_sprite.sh
./scripts/setup_sprite.sh
sprite url          # open this HTTPS URL — that's your live agent
```

The script installs deps, loads `.env.sprite`, and registers Holly as a persistent
Sprite service on `0.0.0.0:8080`. It probes `/api/health` and prints the URL.

## 6. Verify the connector is live

Open the app → the status bar shows **🟢 Box connector: LIVE** and
**🟢 LLM connector: LIVE** (or check `curl http://127.0.0.1:8080/api/status`
inside the Sprite → both `"live":true`). Say
`remember the eggnog is in the fridge` and `list notes`; the note appears in the
**Holly** folder of your Box account. Then ask a free-form question like
`tell me a short christmas joke` — that reply comes from the OpenRouter
connector model, proving the LLM path too. Neither provider key ever touches
the Sprite's disk.

## 7. Submit

Post a short demo (video earns "bonus points"), tag **@flydotio**, then submit at
https://fly.io/hackmas/#hackmas-submit with your code link + a sentence about Holly.
