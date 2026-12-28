"""
Holly — the agent.

Parses light "command" intents (remember / list / read / search) so the agent is
useful even in demo (mock) mode, and routes free chat through the LLM connector
when one is wired. All persistence goes through BoxMemory, which talks to Box
only via the Sprites connector gateway.
"""
import re
import time

from box_client import BoxMemory
from llm import LLM, SYSTEM


class Holly:
    def __init__(self):
        self.memory = BoxMemory()
        self.llm = LLM()

    def _intent(self, text):
        t = text.strip()
        low = t.lower()
        m = re.match(r"(?i)(remember|save(?:\s+a\s+note)?|note(?:\s+this)?|store|jot\s+down|memorize)\s*[:\-]?\s*(.+)", t)
        if m:
            content = m.group(2).strip()
            title = content.split("\n")[0][:48].strip().rstrip(".") or f"note-{int(time.time())}"
            return ("save", title, content)
        if re.search(r"(?i)\b(list|show|what)\b.*\b(notes|remember|saved|memory)\b", low) or low.strip() in ("notes", "list notes", "show notes"):
            return ("list", None, None)
        m = re.match(r"(?i)append(?:\s+to)?(?:\s+note)?\s+(.+?)\s*:\s*(.+)", t, flags=re.S)
        if m:
            return ("append", m.group(1).strip().rstrip("."), m.group(2).strip())
        m = re.match(r"(?i)(?:edit|update|change)(?:\s+note)?\s+(.+?)\s*:\s*(.+)", t, flags=re.S)
        if m:
            return ("edit", m.group(1).strip().rstrip("."), m.group(2).strip())
        if re.search(r"(?i)\b(read|open|get|load)\b.*\bnote\b", low) or re.match(r"(?i)(read|open|get|load)\s+(?:note\s+)?(.+)", t):
            mm = re.match(r"(?i)(read|open|get|load)\s+(?:note\s+)?(.+)", t)
            if mm:
                return ("read", mm.group(2).strip().rstrip("."), None)
        if re.match(r"(?i)(search)\s+(?:for\s+)?(.+)", t):
            mm = re.match(r"(?i)(search)\s+(?:for\s+)?(.+)", t)
            return ("search", mm.group(2).strip(), None)
        if re.search(r"(?i)\b(help|commands|what can you do)\b", low):
            return ("help", None, None)
        return ("chat", None, text)

    def _resolve_title(self, title):
        """Best partial-match note title for a fragment (read/edit/append).

        Trust the Holly folder listing first (exact, then prefix, then
        substring); Box full-text search is relevance-ordered and can rank a
        loose word match above the intended note, so it is only a fallback.
        """
        frag = title.strip().lower()
        notes = self.memory.list_notes()
        for n in notes:
            if n["title"].lower() == frag:
                return n["title"]
        for n in notes:
            if n["title"].lower().startswith(frag):
                return n["title"]
        for n in notes:
            t = n["title"].lower()
            if frag in t or t in frag:
                return n["title"]
        found = self.memory.search(title)
        return found[0]["title"] if found else None

    def respond(self, user_text, history=None):
        intent, title, content = self._intent(user_text)

        if intent == "save":
            res = self.memory.save_note(title, content)
            backend = self.memory.backend
            return {
                "reply": f"🎁 Tucked into Box via the Sprites connector! ({backend}) Title: \"{title}\". "
                         f"Your note now lives in the Holly folder and the key never touched the Sprite.",
                "tool": "save_note",
                "notes": self.memory.list_notes(),
            }

        if intent == "list":
            notes = self.memory.list_notes()
            if not notes:
                return {"reply": "🧦 Your Holly vault is empty! Say `remember <anything>` to knit your first memory into Box.",
                        "tool": "list_notes", "notes": notes}
            lines = "\n".join(f"• {n['title']}" for n in notes)
            return {"reply": f"📂 What's in your Holly vault ({self.memory.backend}):\n{lines}",
                    "tool": "list_notes", "notes": notes}

        if intent in ("edit", "append"):
            actual = self._resolve_title(title)
            if not actual:
                return {"reply": f"🔍 No note matching \"{title}\" in the vault. Try `list notes`.",
                        "tool": f"{intent}_note", "notes": self.memory.list_notes()}
            res = self.memory.update_note(actual, content, append=(intent == "append"))
            if not res:
                return {"reply": f"🧦 Couldn't update \"{actual}\" just now. Try `list notes`.",
                        "tool": f"{intent}_note", "notes": self.memory.list_notes()}
            verb = "Appended to" if intent == "append" else "Updated"
            return {
                "reply": f"✏️ {verb} in Box via the Sprites connector! ({self.memory.backend}) "
                         f"Title: \"{actual}\". A new version now lives in the Holly folder.",
                "tool": f"{intent}_note",
                "notes": self.memory.list_notes(),
            }

        if intent == "read":
            # Resolve the best partial match rather than requiring an exact title.
            best = self._resolve_title(title)
            if not best:
                return {"reply": f"🔍 No note matching \"{title}\" in the vault. Try `list notes`.",
                        "tool": "read_note", "notes": self.memory.list_notes()}
            n = self.memory.read_note(best)
            if not n:
                return {"reply": f"🔍 Found \"{best}\" but couldn't open it. Try `list notes`.",
                        "tool": "read_note", "notes": self.memory.list_notes()}
            return {"reply": f"📖 **{best}**:\n{n.get('content', '')}",
                    "tool": "read_note", "notes": self.memory.list_notes()}

        if intent == "search":
            results = self.memory.search(title)
            if not results:
                return {"reply": f"🔍 No matches for \"{title}\".",
                        "tool": "search", "notes": self.memory.list_notes()}
            lines = "\n".join(f"• {r['title']}" for r in results)
            return {"reply": f"🔎 Found in your vault:\n{lines}",
                    "tool": "search", "notes": self.memory.list_notes()}

        if intent == "help":
            return {"reply": self.llm.complete([{"role": "user", "content": "help"}]),
                    "tool": "help", "notes": self.memory.list_notes()}

        # Free chat through the LLM (or mock elf).
        messages = [{"role": "system", "content": SYSTEM}]
        if history:
            for h in history[-10:]:
                messages.append({"role": h.get("role"), "content": h.get("content")})
        messages.append({"role": "user", "content": user_text})
        reply = self.llm.complete(messages)
        return {"reply": reply, "tool": "chat", "notes": self.memory.list_notes()}
