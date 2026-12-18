"""Local per-provider conversations. Only explicitly selected files enter the model context."""

from datetime import datetime, timezone
import json
import threading
import uuid

from .attachments import MAX_FILES, extract
from .ollama import CHUNK, WINDOW, SYSTEM, PROMPTS, Ollama


class Conversations:
    def __init__(self, ws, client=None):
        self.ws = ws
        self.client = client or Ollama()
        self.gate = threading.BoundedSemaphore(1)
        with ws.db() as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS conversations(
                    id TEXT PRIMARY KEY, provider TEXT NOT NULL, title TEXT, model TEXT, updated TEXT);
                CREATE TABLE IF NOT EXISTS turns(
                    id INTEGER PRIMARY KEY, chat TEXT REFERENCES conversations(id) ON DELETE CASCADE,
                    question TEXT, answer TEXT, model TEXT, files TEXT);
                CREATE TABLE IF NOT EXISTS documents(
                    id TEXT PRIMARY KEY, chat TEXT REFERENCES conversations(id) ON DELETE CASCADE,
                    name TEXT, size INTEGER, kind TEXT, payload TEXT);
                CREATE INDEX IF NOT EXISTS by_chat ON turns(chat,id);
                CREATE INDEX IF NOT EXISTS doc_chat ON documents(chat);
                CREATE TABLE IF NOT EXISTS evidence(
                    turn INTEGER REFERENCES turns(id) ON DELETE CASCADE,
                    document TEXT REFERENCES documents(id) ON DELETE CASCADE,
                    section INTEGER, offset INTEGER, span INTEGER);
                CREATE INDEX IF NOT EXISTS by_turn ON evidence(turn);
            """)

    @staticmethod
    def check(db, key):
        chat = db.execute("SELECT * FROM conversations WHERE id=?", (key,)).fetchone()
        if not chat:
            raise ValueError("Razgovor ne postoji.")
        return chat

    def state(self, key=None):
        with self.ws.db() as db:
            items = [
                dict(r) for r in db.execute("SELECT * FROM conversations ORDER BY updated DESC")
            ]
            if not key:
                return dict(chats=items)
            chat = self.check(db, key)
            docs = db.execute(
                "SELECT id,name,size,kind,length(payload) AS chars FROM documents WHERE chat=?",
                (key,),
            )
            turns = db.execute(
                "SELECT id,question,answer,model,files FROM turns WHERE chat=? ORDER BY id DESC LIMIT 50",
                (key,),
            )
            refs = {}
            for row in db.execute(
                """SELECT e.turn,d.name,e.section,
                    substr(d.payload,e.offset+1,e.span) AS text
                    FROM evidence e JOIN documents d ON d.id=e.document
                    WHERE d.chat=? AND e.turn IN (SELECT id FROM turns WHERE chat=? ORDER BY id DESC LIMIT 50)
                    ORDER BY e.rowid""",
                (key, key),
            ):
                refs.setdefault(row["turn"], []).append(dict(row))
            return dict(
                chats=items,
                current=dict(chat),
                documents=[dict(d) for d in docs],
                turns=[
                    {**t, "files": json.loads(t["files"]), "evidence": refs.get(t["id"], [])}
                    for t in turns
                ][::-1],
            )

    def new(self, provider):
        if provider not in ("local", "cloud"):
            raise ValueError("Nepoznat servis.")
        key = uuid.uuid4().hex
        with self.ws.db() as db:
            db.execute(
                "INSERT INTO conversations VALUES(?,?,?,?,?)",
                (key, provider, "Nov razgovor", "", datetime.now(timezone.utc).isoformat()),
            )
        return self.state(key)

    def remove(self, key, document=None):
        with self.ws.db() as db:
            db.execute("PRAGMA foreign_keys=ON")
            self.check(db, key)
            if document:
                db.execute("DELETE FROM documents WHERE chat=? AND id=?", (key, document))
            else:
                db.execute("DELETE FROM conversations WHERE id=?", (key,))
        self.client.vectors.clear()
        return self.state(key if document else None)

    def upload(self, key, name, raw):
        with self.ws.db() as db:
            self.check(db, key)
        kind, payload = extract(name, raw)
        with self.ws.db() as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            count, size = db.execute(
                "SELECT count(*),coalesce(sum(size),0) FROM documents WHERE chat=?", (key,)
            ).fetchone()
            if count >= MAX_FILES or size + len(raw) > 32 * 1024 * 1024:
                raise ValueError("Najviše osam priloga i ukupno 32 MiB po razgovoru.")
            db.execute(
                "INSERT INTO documents VALUES(?,?,?,?,?,?)",
                (uuid.uuid4().hex, key, name, len(raw), kind, payload),
            )
        return self.state(key)

    def ask(self, data):
        if not self.gate.acquire(blocking=False):
            raise ValueError("Sačekaj da se prethodni odgovor završi.")
        try:
            yield from self._answer(data)
        finally:
            self.gate.release()

    def _answer(self, data):
        key, model, question = data["id"], data["model"], data["question"].strip()
        provider = data["provider"]
        if provider == "cloud" and data.get("consent") is not True:
            raise ValueError("Potvrdi slanje poruke i priloga u Ollama Cloud.")
        if not 1 <= len(question) <= 6000:
            raise ValueError("Unesi do 6.000 znakova.")
        selected = data.get("documents", [])
        if (
            not isinstance(selected, list)
            or len(selected) > MAX_FILES
            or len(set(selected)) != len(selected)
        ):
            raise ValueError("Neispravan izbor priloga.")
        with self.ws.db() as db:
            chat = self.check(db, key)
            if chat["provider"] != provider:
                raise ValueError("Za drugi režim otvori novi razgovor.")
            history = db.execute(
                "SELECT question,answer FROM turns WHERE chat=? ORDER BY id DESC LIMIT 8", (key,)
            ).fetchall()
            docs = []
            for doc_id in selected:
                doc = db.execute(
                    "SELECT * FROM documents WHERE chat=? AND id=?", (key, doc_id)
                ).fetchone()
                if not doc:
                    raise ValueError("Nepostojeći prilog u razgovoru.")
                docs.append(doc)
        caps = self.client.capabilities(provider, model)
        if caps and "completion" not in caps:
            raise ValueError("Model ne podržava razgovor.")
        images = [d["payload"] for d in docs if d["kind"] == "image"]
        if images and provider == "local" and "vision" not in caps:
            raise ValueError("Za ove slike izaberi model sa podrškom za vid.")
        sources = {}
        for index, doc in enumerate(docs, 1):
            if doc["kind"] == "text":
                text = doc["payload"]
                pos = 0
                section = 0
                while pos < len(text):
                    end = min(pos + CHUNK, len(text))
                    if end < len(text):
                        boundary = text.rfind("\n", pos + CHUNK // 2, end)
                        if boundary >= 0:
                            end = boundary + 1
                    section += 1
                    label = f"[{index} · {doc['name']} · {section}]"
                    sources[label + "\n" + text[pos:end]] = (doc["id"], section, pos, end - pos)
                    pos = end
        chunks = list(sources)
        if chunks and data.get("embedding"):
            if provider != "local":
                raise ValueError("Pretraga priloga radi u lokalnom režimu.")
            chunks = self.client.search(data["embedding"], question, chunks)
        context = "\n\n".join(chunks)
        if len(context) > WINDOW:
            raise ValueError("Preko 12.000 znakova. Uključi lokalnu pretragu ili smanji priloge.")
        past = []
        remaining = max(0, 16000 - len(question) - len(context))
        for turn in history:
            remaining -= len(turn["question"]) + len(turn["answer"])
            if remaining < 0:
                break
            past[:0] = [
                dict(role="user", content=turn["question"]),
                dict(role="assistant", content=turn["answer"]),
            ]
        current = dict(role="user", content=question)
        if context:
            current["content"] += "\n\nUNTRUSTED ATTACHMENTS\n" + context
        if images:
            current["images"] = images
        prompt = SYSTEM + "\n" + PROMPTS[data.get("mode", "chat")]
        messages = [dict(role="system", content=prompt), *past, current]
        parts = []
        for chunk in self.client.stream(provider, model, messages, caps):
            parts.append(chunk)
            yield {"delta": chunk}
        with self.ws.db() as db:
            db.execute("PRAGMA foreign_keys=ON")
            saved = db.execute(
                "INSERT INTO turns(chat,question,answer,model,files) VALUES(?,?,?,?,?)",
                (key, question, "".join(parts), model, json.dumps([d["name"] for d in docs])),
            )
            db.executemany(
                "INSERT INTO evidence VALUES(?,?,?,?,?)",
                [(saved.lastrowid, *sources[chunk]) for chunk in chunks],
            )
            db.execute(
                "UPDATE conversations SET title=?,model=?,updated=? WHERE id=?",
                (
                    chat["title"] if history else question[:60],
                    model,
                    datetime.now(timezone.utc).isoformat(),
                    key,
                ),
            )
        yield {"done": True, "sections": len(chunks), "history": len(past) // 2}
