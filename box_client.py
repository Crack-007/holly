"""
Box memory store for Holly, accessed ONLY through the Box Sprites connector
gateway. The Box credential lives in Fly.io's org database and is attached by the
gateway — it is never returned to, or stored on, the Sprite.

Gateway shape (from Fly docs):
  Sprites 2: http://sprite.internal/v1/gateway/box/<connection_id>/<box-path>
  Sprites 1: https://api.sprites.dev/v1/gateway/box/<connection_id>/<box-path>

BOX_GATEWAY_BASE should be set to everything up to and including <connection_id>,
exactly as shown in the connector's "API Usage" panel. Example:
  https://api.sprites.dev/v1/gateway/box/conn_01abc

Box API paths (through the gateway):
  /2.0/...                  (list, folder create, read, search)
  /upload/files/content     (multipart upload; the gateway maps this to
                             upload.box.com — do NOT use /api/2.0/... here;
                             verified against live Sprites Box connectors)
  /upload/files/<id>/content  (upload a new version of an existing file)

If BOX_GATEWAY_BASE is empty (e.g. running locally with no keys), we transparently
fall back to a local JSON store so the app is fully demoable offline.
"""
import os
import json
import time
import requests

GATEWAY = os.environ.get("BOX_GATEWAY_BASE", "").strip().rstrip("/")
HOLLY_FOLDER = os.environ.get("BOX_FOLDER_NAME", "Holly")
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(DATA_DIR, exist_ok=True)


class LocalMemory:
    """Zero-key fallback store (JSON file on the Sprite's persistent disk)."""
    live = False
    backend = "local"

    def __init__(self):
        self.path = os.path.join(DATA_DIR, "notes.json")
        if not os.path.exists(self.path):
            with open(self.path, "w") as f:
                json.dump([], f)

    def _load(self):
        try:
            with open(self.path) as f:
                return json.load(f)
        except Exception:
            return []

    def _save(self, notes):
        with open(self.path, "w") as f:
            json.dump(notes, f, indent=2)

    def list_notes(self):
        return [{"id": n["id"], "title": n["title"], "created_at": n.get("created_at")}
                for n in self._load()]

    def save_note(self, title, content):
        notes = self._load()
        nid = str(int(time.time() * 1000))
        notes.append({"id": nid, "title": title, "content": content, "created_at": time.time()})
        self._save(notes)
        return {"id": nid, "title": title}

    def update_note(self, title, content, append=False):
        notes = self._load()
        for n in notes:
            if n["title"].lower() == title.lower():
                n["content"] = (n["content"].rstrip() + "\n" + content.strip()) if append else content
                n["updated_at"] = time.time()
                self._save(notes)
                return {"id": n["id"], "title": n["title"], "content": n["content"]}
        return None

    def read_note(self, title):
        for n in self._load():
            if n["title"].lower() == title.lower():
                return n
        return None

    def search(self, q):
        q = q.lower()
        return [{"id": n["id"], "title": n["title"]}
                for n in self._load()
                if q in n["title"].lower() or q in n["content"].lower()]


class BoxMemory:
    """Box-backed memory. Degrades to LocalMemory on any failure."""
    def __init__(self):
        self.gateway = GATEWAY
        self.local = LocalMemory()
        self.live = bool(self.gateway)
        self.backend = "box" if self.gateway else "local"
        self.folder_id = None
        self.folder_cache = os.path.join(DATA_DIR, ".box_folder.json")
        self._last_live_attempt = 0.0
        if self.live:
            # One retry: a gateway/Box first-use token refresh can surface
            # as a transient 5xx on the very first request.
            for attempt in (0, 1):
                try:
                    self.folder_id = self._ensure_folder()
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"[box] folder ensure attempt {attempt + 1} failed: {e}")
                    if attempt == 0:
                        time.sleep(2)
                    else:
                        print("[box] falling back to local (will retry on next note op)")
                        self.live = False
                        self.backend = "local"

    def _try_live(self):
        """Re-try going live if startup failed (throttled to 30s)."""
        if self.live or not self.gateway:
            return self.live
        now = time.time()
        if now - self._last_live_attempt < 30:
            return False
        self._last_live_attempt = now
        try:
            self.folder_id = self._ensure_folder()
            self.live = True
            self.backend = "box"
            print("[box] live again via gateway")
            return True
        except Exception as e:  # noqa: BLE001
            print(f"[box] retry-live failed: {e}")
            return False

    def _api(self, method, path, **kw):
        """Gateway request with a couple of retries on transient 5xx."""
        url = f"{self.gateway}/{path.lstrip('/')}"
        last = None
        for attempt in range(3):
            try:
                last = requests.request(method, url, timeout=20, **kw)
            except requests.RequestException:
                if attempt < 2:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise
            if last.status_code < 500 or attempt == 2:
                return last
            time.sleep(0.5 * (attempt + 1))
        return last

    @staticmethod
    def _check(r, path=""):
        """raise_for_status that keeps the body snippet (gateway 5xx often
        has no body surfaced by requests' default exception)."""
        if r.status_code >= 400:
            snippet = " ".join((r.text or "").split())[:300]
            raise RuntimeError(f"Box HTTP {r.status_code} on {path}: {snippet}")
        return r

    def _folder_items(self, fid, fields="id,name,type,created_at"):
        path = f"2.0/folders/{fid}/items?limit=1000&fields={fields}"
        r = self._api("GET", path)
        self._check(r, f"GET folders/{fid}/items")
        return r.json().get("entries", [])

    def _ensure_folder(self):
        if os.path.exists(self.folder_cache):
            try:
                with open(self.folder_cache) as f:
                    return json.load(f)["id"]
            except Exception:
                pass
        for e in self._folder_items("0", fields="id,name,type"):
            if e.get("type") == "folder" and e.get("name") == HOLLY_FOLDER:
                fid = e["id"]
                with open(self.folder_cache, "w") as f:
                    json.dump({"id": fid}, f)
                return fid
        r = self._api("POST", "2.0/folders", json={"name": HOLLY_FOLDER, "parent": {"id": "0"}})
        try:
            self._check(r, "POST folders")
        except RuntimeError as e:
            if "409" not in str(e):
                raise
            # Lost a create race — the folder exists now, find it.
            for e2 in self._folder_items("0", fields="id,name,type"):
                if e2.get("type") == "folder" and e2.get("name") == HOLLY_FOLDER:
                    with open(self.folder_cache, "w") as f:
                        json.dump({"id": e2["id"]}, f)
                    return e2["id"]
            raise
        fid = r.json()["id"]
        with open(self.folder_cache, "w") as f:
            json.dump({"id": fid}, f)
        return fid

    def list_notes(self):
        if not self.live:
            self._try_live()
        if not self.live:
            return self.local.list_notes()
        try:
            fid = self.folder_id or self._ensure_folder()
            return [{"id": e["id"], "title": e["name"].removesuffix(".txt"),
                     "created_at": e.get("created_at")}
                    for e in self._folder_items(fid) if e.get("type") == "file"]
        except Exception as e:  # noqa: BLE001
            print(f"[box] list failed, local fallback: {e}")
            return self.local.list_notes()

    def save_note(self, title, content):
        if not self.live:
            self._try_live()
        if not self.live:
            return self.local.save_note(title, content)
        try:
            fid = self.folder_id or self._ensure_folder()
            fname = f"{title}.txt"
            # Same-name file already in the folder -> upload a new version
            # (attributes carry only the name, no parent), per Box API.
            existing_id = next(
                (e["id"] for e in self._folder_items(fid) if e.get("type") == "file"
                 and e.get("name") == fname),
                None,
            )
            if existing_id:
                attrs = {"name": fname}
                path = f"upload/files/{existing_id}/content"
            else:
                attrs = {"name": fname, "parent": {"id": fid}}
                path = "upload/files/content"
            files = {
                "attributes": (None, json.dumps(attrs)),
                "file": (fname, content, "text/plain"),
            }
            r = self._api("POST", path, files=files)
            self._check(r, f"POST {path}")
            return {"id": r.json()["entries"][0]["id"], "title": title}
        except Exception as e:  # noqa: BLE001
            print(f"[box] save failed, local fallback: {e}")
            return self.local.save_note(title, content)

    def update_note(self, title, content, append=False):
        """Replace a note's content, or append to it, as a new Box version."""
        if not self.live:
            self._try_live()
        if not self.live:
            return self.local.update_note(title, content, append=append)
        try:
            final = content
            if append:
                existing = self.read_note(title)
                if not existing:
                    return None
                final = existing.get("content", "").rstrip() + "\n" + content.strip()
            res = self.save_note(title, final)
            return {**res, "content": final}
        except Exception as e:  # noqa: BLE001
            print(f"[box] update failed: {e}")
            return None

    def read_note(self, title):
        if not self.live:
            self._try_live()
        if not self.live:
            return self.local.read_note(title)
        try:
            fid = self.folder_id or self._ensure_folder()
            target = None
            for e in self._folder_items(fid, fields="id,name,type"):
                if e.get("type") == "file" and e.get("name") == f"{title}.txt":
                    target = e["id"]
                    break
            if not target:
                return None
            r = self._api("GET", f"2.0/files/{target}/content")
            self._check(r, f"GET files/{target}/content")
            return {"id": target, "title": title, "content": r.text}
        except Exception as e:  # noqa: BLE001
            print(f"[box] read failed, local fallback: {e}")
            return self.local.read_note(title)

    def search(self, q):
        if not self.live:
            self._try_live()
        if not self.live:
            return self.local.search(q)
        try:
            r = self._api("GET", f"2.0/search?query={requests.utils.quote(q)}&limit=20&fields=id,name,type")
            self._check(r, "GET search")
            return [{"id": e["id"], "title": e["name"].removesuffix(".txt")}
                    for e in r.json().get("entries", []) if e.get("type") == "file"]
        except Exception as e:  # noqa: BLE001
            return self.local.search(q)
