"""
LLM brain for Holly.

When LLM_GATEWAY_BASE is set (an OpenAI-compatible Sprites connector gateway,
e.g. OpenAI / Ollama / OpenRouter / Cerebras), Holly thinks for real. Otherwise
she falls back to a witty mock elf so the app runs anywhere with zero keys.

The gateway injects the provider credential, so we send NO auth header from the
Sprite. That is the whole point of a Sprites connector: the key never lands on
the Sprite.
"""
import os
import requests

GATEWAY = os.environ.get("LLM_GATEWAY_BASE", "").strip().rstrip("/")
MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")
PROVIDER = os.environ.get("LLM_PROVIDER", "openai").lower()
CHAT_PATH = os.environ.get("LLM_CHAT_PATH", "/chat/completions")

SYSTEM = (
    "You are Holly, a cheerfully tacky personal agent that lives on a Fly.io Sprite "
    "(a hardware-isolated Linux computer). You help the user organize their life and "
    "you sync their notes to Box through a Sprites connector, so the Box key never "
    "touches the Sprite. You are festive, concise, and a little silly. Keep replies "
    "short, warm, and useful. You can save notes, list notes, read notes, search them, "
    "edit a note's text, and append lines to a note."
)


class MockElf:
    """Used when no LLM connector is wired. Keeps the app demoable with zero keys."""
    live = False
    name = "mock-elf"

    def complete(self, messages):
        last = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last = m.get("content", "")
                break
        return self._banter(last)

    @staticmethod
    def _banter(text):
        t = (text or "").lower()
        if any(w in t for w in ["who are you", "what are you", "your name", "introduce"]):
            return ("I'm HOLLY 🎄 — your tacky little personal agent, knitted fresh on a "
                    "Fly.io Sprite and synced to Box through a connector, so your secrets "
                    "never touch the Sweater. Try: \"remember my passport is in the green "
                    "folder\" or \"list my notes\".")
        if any(w in t for w in ["help", "commands", "what can you", "how do i"]):
            return ("Ho ho hold on! I can: 📝 remember things (\"remember <anything>\"), "
                    "📂 list your notes (\"list notes\"), 🔎 read a note (\"read <title>\"), "
                    "🔍 search (\"search <word>\"), ✏️ edit a note (\"edit <title>: <new text>\"), "
                    "and ➕ append to a note (\"append to <title>: <extra line>\"). Everything I save rides to Box via the "
                    "Sprites connector — the credential stays off the Sprite.")
        return ("*adjusts tiny Santa hat* 🎅 I'm in demo mode (no LLM connector wired yet), "
                "so I'm a simple elf. Wire an LLM connector — OpenAI, Ollama, OpenRouter, "
                "Cerebras — and I'll get chatty! For now try: \"remember the wifi password is "
                "JingleBells123\" or \"list notes\".")


class LLM:
    def __init__(self):
        self.gateway = GATEWAY
        self.model = MODEL
        self.provider = PROVIDER
        self.live = bool(GATEWAY)
        self.name = "llm"

    def complete(self, messages):
        if not self.live:
            return MockElf().complete(messages)
        url = f"{self.gateway}/{CHAT_PATH.lstrip('/')}"
        try:
            if self.provider == "anthropic":
                sys_msgs = [m["content"] for m in messages if m.get("role") == "system"]
                conv = [m for m in messages if m.get("role") != "system"]
                payload = {
                    "model": self.model,
                    "max_tokens": 800,
                    "system": sys_msgs[0] if sys_msgs else SYSTEM,
                    "messages": conv,
                }
            else:
                payload = {
                    "model": self.model,
                    "messages": messages,
                    "temperature": 0.7,
                    "max_tokens": 800,
                }
            # No auth header: the Sprites gateway attaches the stored credential.
            r = requests.post(url, json=payload, timeout=60)
            r.raise_for_status()
            j = r.json()
            if self.provider == "anthropic":
                return "".join(b.get("text", "") for b in j.get("content", []))
            return j["choices"][0]["message"]["content"]
        except Exception as e:  # noqa: BLE001
            print(f"[llm] call failed, using mock elf: {e}")
            return MockElf().complete(messages)
