# SPDX-License-Identifier: AGPL-3.0-or-later
"""One explicit source per session. Never resolve an installed skill binding."""

import os
from types import SimpleNamespace

import engine
import folder
import intake
import kb
from ledger import DATE, DEFAULT_TYPES, Shelf, need, plain, read, string

SPEAKERS = ("user", "agent", "source", "other", "unknown")
FIELDS = "id speaker type event_at recorded_at version active adoption timeline_warning".split()


class Scope:
    def __init__(self, path, *, library=False, excerpts=False, screen=False):
        self.library = library
        self.excerpts = excerpts
        self.screen = screen
        self.root = folder.selected(str(path), library=library)
        self.identity = self.root.stat()
        if library:
            uid = read(plain(self.root / "vault.json"))["library_id"]
            need(string(uid), "Invalid library ID.")
            self.shelf = Shelf(self.root, uid)

    def check(self):
        current = folder.selected(str(self.root), library=self.library)
        need(os.path.samestat(self.identity, current.stat()), "Source replaced. Reopen it.")

    def search(self, args):
        fields = {"query", "limit"}
        if self.library:
            fields.update(("speaker", "as_of"))
        need(isinstance(args, dict) and not args.keys() - fields, "Unexpected argument.")
        term, limit = args.get("query"), args.get("limit", 5)
        need(string(term) and len(term) <= 180 and not folder.UNSAFE.search(term), "Invalid query.")
        need(type(limit) is int and 1 <= limit <= 10, "Invalid limit.")
        self.check()
        if self.library:
            result = self.records(term, limit, args)
        else:
            o = SimpleNamespace(folder=str(self.root), terms=[term], exact=False, limit=limit)
            result = folder.search(o, brief=not self.excerpts, hide_credentials=not self.excerpts)
        self.check()
        return result

    def records(self, term, limit, args):
        import asyncio

        # Parse fixed defaults only. A query such as "--history" must stay literal.
        o = kb.parser().parse_args(["recall", "--all", "--mode", "literal"])
        o.words, o.limit = [term], limit
        if "speaker" in args:
            need(args["speaker"] in SPEAKERS, "Invalid speaker.")
            o.speaker = args["speaker"]
        if "as_of" in args:
            need(string(args["as_of"]) and DATE.fullmatch(args["as_of"]), "Invalid date.")
            o.as_of = args["as_of"]
        kb.commands(o)
        # Retain the existing in-memory shelf only for this explicitly opened
        # library. Refresh inventory first. engine.query rechecks hit evidence.
        lock = self.root / ".v4-write.lock"
        need(not os.path.lexists(lock), "Library busy.")
        shelf = self.shelf
        manifest, rows = shelf.refresh()
        if shelf.search is None:
            shelf.search = engine.Lexicon(rows)
        hits = asyncio.run(engine.query(None, self.root, manifest, shelf.search, o, shelf.excerpts))
        need(engine.fingerprint(self.root) == shelf.digest and not os.path.lexists(lock),
             "Library changed during search.")
        results = []
        for hit in hits:
            row = {key: hit[key] for key in FIELDS if key in hit}
            # A retrieval summary may repeat a quote. Do not expose transcript-backed
            # previews over MCP, even when the operator has allowed note excerpts.
            note = hit["type"] in DEFAULT_TYPES and all("source_id" not in s for s in hit["source"])
            if self.excerpts and (self.screen or note):
                summary = hit["agent_summary"]
                try:
                    intake.inspect(summary, dialogue=True)
                except ValueError:
                    pass
                else:
                    row["agent_summary"] = folder.excerpt(summary, 0)
            results.append(row)
        return dict(engine="library/literal", results=results)
