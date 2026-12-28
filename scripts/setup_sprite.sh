#!/usr/bin/env bash
# ============================================================================
#  setup_sprite.sh  —  run THIS inside your Holly Sprite
#  Installs deps, loads .env.sprite, and starts Holly as a persistent service
#  on 0.0.0.0:8080 (the Sprite internal_port).
#
#  Usage:
#    cd ~/holly
#    ./scripts/setup_sprite.sh
# ============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

echo "🎄 Holly setup starting on $(hostname)"

# --- Deploy key (optional): lets the Sprite git pull/push the repo -----------
# The PUBLIC key (deploy_key.pub) is pasted into GitHub as a repo deploy key.
# The PRIVATE key (deploy_key) is copied onto the Sprite only — never committed
# (it's in .gitignore). If present, wire it into ssh for git operations.
if [ -f deploy_key ]; then
  echo "🔑 deploy key found — configuring ssh for git"
  chmod 600 deploy_key
  mkdir -p ~/.ssh
  cat >> ~/.ssh/config <<'SSH'
Host github.com
  HostName github.com
  User git
  IdentityFile ~/holly/deploy_key
  IdentitiesOnly yes
SSH
  chmod 600 ~/.ssh/config
fi

# --- Load environment (the user fills .env.sprite from the Fly dashboard) -----
if [ -f .env.sprite ]; then
  echo "⤵  loading .env.sprite"
  set -a; . ./.env.sprite; set +a
else
  echo "⚠  no .env.sprite found — running in demo mode (local memory + mock elf)."
  echo "   Copy .env.sprite.example to .env.sprite and add your Box connector URL."
fi

# Defaults for optional vars (script runs with `set -u`)
: "${BOX_GATEWAY_BASE:=}"
: "${BOX_FOLDER_NAME:=Holly}"
: "${LLM_GATEWAY_BASE:=}"
: "${LLM_MODEL:=gpt-4o-mini}"
: "${LLM_PROVIDER:=}"
: "${LLM_CHAT_PATH:=}"
: "${SPRITE_PUBLIC_URL:=}"

# --- Python venv + deps ------------------------------------------------------
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
. .venv/bin/activate
pip install --quiet -r requirements.txt

# --- Start (or restart) the service ------------------------------------------
APP_CMD="$(pwd)/.venv/bin/python $(pwd)/app.py"
PORT="${PORT:-8080}"

if command -v sprite-env >/dev/null 2>&1; then
  echo "🟣 sprite-env detected — registering Holly as a Sprite service"
  APP_BIN="$(pwd)/.venv/bin/python"
  APP_ARGS="$(pwd)/app.py"
  if sprite-env services list >/dev/null 2>&1; then
    # Sprites 2 API: --cmd takes the binary only, args/env are comma-separated.
    sprite-env services delete holly >/dev/null 2>&1 || true
    sprite-env service remove holly >/dev/null 2>&1 || true
    sprite-env services create holly \
      --cmd "$APP_BIN" \
      --args "$APP_ARGS" \
      --env "PORT=$PORT,BOX_GATEWAY_BASE=$BOX_GATEWAY_BASE,BOX_FOLDER_NAME=$BOX_FOLDER_NAME,LLM_GATEWAY_BASE=$LLM_GATEWAY_BASE,LLM_MODEL=$LLM_MODEL,LLM_PROVIDER=$LLM_PROVIDER,LLM_CHAT_PATH=$LLM_CHAT_PATH,SPRITE_PUBLIC_URL=$SPRITE_PUBLIC_URL" \
      --dir "$(pwd)" \
      --http-port "$PORT"
  else
    # Sprites 1 legacy shim: binary and its args must be separate argv entries.
    sprite-env service remove holly >/dev/null 2>&1 || true
    sprite-env service add holly -- env PORT="$PORT" BOX_GATEWAY_BASE="$BOX_GATEWAY_BASE" \
      BOX_FOLDER_NAME="$BOX_FOLDER_NAME" LLM_GATEWAY_BASE="$LLM_GATEWAY_BASE" \
      LLM_MODEL="$LLM_MODEL" LLM_PROVIDER="$LLM_PROVIDER" LLM_CHAT_PATH="$LLM_CHAT_PATH" \
      SPRITE_PUBLIC_URL="$SPRITE_PUBLIC_URL" "$APP_BIN" "$APP_ARGS"
  fi
elif command -v systemctl >/dev/null 2>&1 && [ -d /etc/systemd/system ]; then
  echo "🟣 systemd detected — writing a unit"
  cat >/etc/systemd/system/holly.service <<EOF
[Unit]
Description=Holly personal agent
After=network.target
[Service]
WorkingDirectory=$(pwd)
Environment=PORT=$PORT
Environment=BOX_GATEWAY_BASE=$BOX_GATEWAY_BASE
Environment=BOX_FOLDER_NAME=$BOX_FOLDER_NAME
Environment=LLM_GATEWAY_BASE=$LLM_GATEWAY_BASE
Environment=LLM_MODEL=$LLM_MODEL
Environment=LLM_PROVIDER=$LLM_PROVIDER
Environment=LLM_CHAT_PATH=$LLM_CHAT_PATH
Environment=SPRITE_PUBLIC_URL=$SPRITE_PUBLIC_URL
ExecStart=$APP_CMD
Restart=always
[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable --now holly
else
  echo "🟡 no service manager — launching with nohup (survives this shell only)"
  nohup env PORT="$PORT" "$APP_CMD" >holly.log 2>&1 &
fi

# --- Health probe ------------------------------------------------------------
echo "🔎 waiting for /api/health ..."
for i in $(seq 1 20); do
  if curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then
    echo "✅ Holly is up on port $PORT"
    echo "🌐 Open: $(sprite url 2>/dev/null || echo 'your Sprite URL')"
    exit 0
  fi
  sleep 1
done
echo "❌ health check failed — see /.sprite/logs/services/holly.log (sprite-env) or holly.log (nohup)"
exit 1
