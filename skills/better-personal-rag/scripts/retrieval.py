# SPDX-License-Identifier: AGPL-3.0-or-later
"""Small, in-memory lexical index for ambiguous questions. No new model or database."""

import math
import re
import time
from array import array
from bisect import bisect_right
from collections import defaultdict

from ledger import norm, stamp, view

# A conservative floor for the first pass. Explicit thresholds always win.
STRONG = 0.65
POOL = 0.52
CANDIDATES = 12
LATIN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
CHINESE = re.compile(r"[\u3400-\u9fff]+")
CODE = re.compile(r"(?=.*[0-9_./-])[\w./-]+|[A-Za-z]+\w*[A-Z]\w*")
STOP = frozenset(
    (
        """
a about after again all already also am an and any are as at avoid be been before being
between both but by can cannot cause causes could did do does doing during each even
first for from get got had has have having help here how i if in into is it its just
keep like make may me might more most much must my need no not of off on once one or
other our out same see should so some something still such than that the their them
there these they this those through to too use used using very want was way we were
what when where which while who why will with without would you your what how check
problem issue find work working happens happen fix possible steps explain ensure
"""
    ).split()
)
STOP_ZH = frozenset(
    "什么 怎么 为什 么会 如果 如何 可以 应该 一个 一下 这个 有没有 时候 是否 为什么 哪里 需要 结果 正常 还是 进行 我的 使用 解决 方法 出现 不同 如何 注意".split()
)


def code_like(value):
    return (len(value) >= 3 and bool(CODE.fullmatch(value))) or bool(
        re.fullmatch(r"[A-Za-z]\d", value)
    )


def stem(t):
    """Light inflection folding, with numbers, identifiers and acronyms intact."""
    if "_" in t or not t.isalpha():
        return t
    if len(t) > 5 and t.endswith(("ies", "ied")):
        return t[:-3] + "y"
    if len(t) > 5 and t.endswith(("sses", "ches", "shes", "xes", "zes")):
        return t[:-2]
    if len(t) > 3 and t.endswith("s") and not t.endswith(("ss", "us", "is")):
        t = t[:-1]
    if len(t) > 5 and t.endswith(("ing", "ed")):
        t = t[:-3] if t.endswith("ing") else t[:-2]
        if len(t) > 2 and t[-1] == t[-2] and t[-1] not in "slz":
            t = t[:-1]
    if len(t) > 4 and t.endswith("e") and not t.endswith("ee"):
        t = t[:-1]
    return t


def tokens(text):
    english = {stem(t) for t in LATIN.findall(text) if len(t) > 1 and t not in STOP}
    zh = set()
    for part in CHINESE.findall(text):
        zh.update(part[n : n + 2] for n in range(len(part) - 1) if part[n : n + 2] not in STOP_ZH)
    return english, zh


def code_pattern(term):
    return re.compile(
        r"(?<![A-Za-z0-9_])(?<![A-Za-z0-9]-)(?<![0-9]\.)"
        + re.escape(term)
        + r"(?![A-Za-z0-9_]|-[A-Za-z0-9]|\.\d)"
    )


QUANTITY = re.compile(
    r"(?<![a-z0-9.])(\d+(?:\.\d+)?)\s*"
    r"([kmg]?hz|ns|μs|us|ms|mah|mm|cm|[kmgt]i?b|milliseconds?|bytes?|volts?|伏特|毫秒|千字节|字节)(?![a-z0-9])"
)


def standalone(term):
    return (code_like(term) and term.isascii()) or bool(QUANTITY.fullmatch(norm(term)))


def quantities(text):
    aliases = {
        "milliseconds": "ms",
        "millisecond": "ms",
        "毫秒": "ms",
        "bytes": "byte",
        "字节": "byte",
        "千字节": "kb",
        "伏特": "volt",
        "volts": "volt",
        "μs": "us",
    }
    return {(n, aliases.get(u, u)) for n, u in QUANTITY.findall(text)}


def identifiers(text):
    codes = set(
        re.findall(
            r"(?<![a-z0-9_])(?=[a-z0-9_.-]*\d)[a-z][a-z0-9_.-]{2,}(?<![.-])(?![a-z0-9_])", text
        )
    )
    codes.update(re.findall(r"(?<![\w.])-\d{3,}(?!\d)", text))
    return codes


def value_question(text):
    return bool(
        re.search(
            r"\b(?:how much (?:would|does|will|is)|how many|what (?:is the )?(?:price|cost|version))\b|具体(?:价格|数值|报价|版本)|价格是多少",
            text,
        )
    )


def reference_terms(s):
    parts = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", s)
    return {
        stem(t)
        for t in re.findall(r"[a-z]+|[0-9]+", parts.casefold())
        if (len(t) > 1 or t.isdigit()) and t not in STOP
    }


def named_passage(title, passage):
    """Expand a compact code identifier so that a short docstring has context."""
    symbol = title.split(" / ", 1)[0]
    if not re.fullmatch(r"[a-zA-Z][\w.-]{2,99}", symbol, re.ASCII) or not code_like(symbol):
        return None
    words = re.sub(r"(?<=[a-z])(?=[A-Z])|[._-]", " ", symbol)
    return " ".join(words.split()) + ". " + passage[:145]


class Lexicon:
    """Store each short term once per page; no embeddings are duplicated."""

    def __init__(self, rows):
        self.rows = rows
        self.passages = {}
        self.provider = None
        self.docs = {}
        self.posts = defaultdict(list)
        self.titles = {}
        self.aliases = {}
        self.switches = []
        self.default = None
        self.selection_cache = None
        self.tick = None
        self.ids = tuple(rows)
        self.stats = {}
        for pos, (i, r) in enumerate(rows.items()):
            title = norm(r["title"])
            aliases = tuple(norm(x) for x in r.get("aliases", ()))
            summary = norm(r["summary"])
            body = norm(r["body"])
            self.docs[i] = (title, summary, body, *aliases)
            self.aliases[i] = aliases
            head = tokens(" ".join((title, summary, *aliases)))
            self.titles[i] = head[0] | head[1]
            # Limit secondary term statistics for unusually long technical examples.
            text = tokens(body.split("## evidence", 1)[0][:2400])
            for token in self.titles[i] | text[0] | text[1]:
                self.posts[token].append(pos)
            for at in [r.get("valid_from"), r.get("event_at"), r.get("valid_until")]:
                if at:
                    self.switches.append(stamp(at))
        self.switches = sorted(set(self.switches))
        for token, posting in self.posts.items():
            self.stats[token] = min(5.0, 1 + math.log((len(rows) + 1) / (len(posting) + 1)))

    def scope(self, opt):
        # Time switches are part of the cache key, even when no file changed.
        if (
            opt.tz != "+08:00"
            or opt.time != "event"
            or any(
                getattr(opt, key)
                for key in (
                    "all",
                    "kind",
                    "speaker",
                    "project",
                    "history",
                    "unknown",
                    "unconfirmed",
                    "on",
                    "to",
                    "start",
                    "as_of",
                )
            )
        ):
            return view(self.rows, opt)
        tick = bisect_right(self.switches, time.time())
        if self.default is None or tick != self.tick:
            self.default = view(self.rows, opt)
            self.selection_cache = None
            self.tick = tick
        return self.default

    def selection(self, opt):
        rows = self.scope(opt)
        if rows is self.default and self.selection_cache is not None:
            return self.selection_cache
        selection = (rows, {r["id"]: r for r in rows}, {r["file"][6:]: r["id"] for r in rows})
        if rows is self.default:
            self.selection_cache = selection
        return selection

    def literals(self, scope, terms, strict=False):
        hits = {}
        compiled = []
        for term in terms:
            t = term if strict else norm(term)
            pat = code_pattern(t) if standalone(term) else None
            compiled.append((term, t, pat))
        for r in scope:
            i = r["id"]
            texts = self.docs[i]
            if strict:
                texts = (r["body"],)
            for term, t, pat in compiled:
                if (
                    any(t in v for v in texts)
                    if not pat
                    else any(t in v and pat.search(v) for v in texts)
                ):
                    hits[i] = {"via": "original" if strict else "literal", "term": term}
                    break
        return hits

    def lexical(self, text, allowed):
        """Cross-check the two languages independently. Never use the answer label."""
        en, zh = tokens(norm(text))
        matches = defaultdict(set)
        for token in sorted(en | zh):
            for pos in self.posts.get(token, ()):
                i = self.ids[pos]
                if i in allowed:
                    matches[i].add(token)
        weights = {t: self.stats.get(t, 4.0) for t in en | zh}
        total_en = math.fsum(weights[t] for t in en)
        total_zh = math.fsum(weights[t] for t in zh)
        result = {}
        for i, overlap in matches.items():
            eng = overlap & en
            ch = overlap & zh
            q1 = math.fsum(weights[t] for t in eng) / max(total_en, 1.0)
            q2 = math.fsum(weights[t] for t in ch) / max(total_zh, 1.0)
            mixed = bool(eng and ch)
            head = bool(overlap & self.titles[i])
            coverage = max(q1, q2)
            bonus = min(
                0.137,
                0.074 * coverage + 0.011 * min(len(overlap), 4) + 0.017 * mixed + 0.006 * head,
            )
            result[i] = (bonus, len(eng), len(ch), coverage)
        return result

    def corroborates(self, i, query, extras, score, background, n, m, context):
        """A topic match alone is weak evidence for a detailed, multi-clause question."""
        en, zh = tokens(norm(" ".join([query, *extras])))
        title, summary, body, *_ = self.docs[i]
        # With a short query or a terse card there is less literal text to compare.
        detail = min(1.0, max(0.0, (len(en) + len(zh) - 12) / 18))
        richness = min(1.0, max(0.0, (len(summary.split()) - 12) / 20))
        demand = detail * richness
        if demand < 0.18:
            return True
        head = set.union(*tokens(title))
        full = set.union(*tokens(summary + " " + body[:2400]))
        outside = len((en | zh) & (full - head))

        def tail(s):
            parts = [p.strip() for p in re.split(r"[,;.!?，。！？；]", s) if p.strip()]
            return parts[-1] if parts else ""

        end_en, end_zh = tokens(norm(tail(query) + " " + tail(" ".join(extras))))
        missed_en = len(end_en) >= 3 and not end_en & (full | head)
        missed_zh = len(end_zh) >= 4 and not end_zh & (full | head)
        if outside == 0 and (missed_en or missed_zh) and len(end_en) >= 3 and demand > 0.75:
            return False
        penalty = 0.03 * bool(missed_en or missed_zh) + 0.02 * bool(missed_en and missed_zh)
        if any("_" in token for token in en & full):
            penalty -= 0.035
        literal = 0.012 * min(max(n, m), 6) + 0.004 * min(min(n, m), 3) + 0.005 * min(outside, 4)
        margin = max(-0.01, min(0.024, 0.18 * (score - background) - 0.01))
        strength = score + literal + margin + (0.035 - 0.007 * demand) * context
        return strength >= 0.64 + (0.10 + penalty) * demand

    def contrast(self, query, text, ranked, lexical, limit):
        """Recover symptom descriptions only for manual inspection.

        Some questions describe a mismatch without naming its cause. Require
        a concrete observation plus independent overlap. Exclude lookups for
        codes or quantities before entering this branch.
        """
        numbers = len(re.findall(r"\d+(?:\.\d+)?", query)) >= 2
        example = numbers or bool(
            re.search(r"\b\w+[+#](?=\s|[,.;])|[\w-]+\.[a-z]{2,4}\b|“[^”]+”.*“[^”]+”", text)
        )
        observed = bool(
            re.search(
                r"\b(?:expected|wrong|fails?|instead|missing|disappears?|loses?|unexpected|incorrect|reopen\w*|yet|suddenly|unstable|until|removed|though|despite|vanished|looks?|turned|becomes?|slower|faster|moved|moves)\b"
                r"|明明|反而|原来|突然|却|只剩|每次|删掉|不[见了对稳]|一直|以后|消失|一模一样|反复|异常|失[败效]|跑[到偏]|变[成得]|本[来应]",
                text,
            )
        )
        if not (observed or example or re.search(r"\bwithout\b", text)):
            return {}
        background = ranked[9][1] if len(ranked) >= 10 else POOL
        picks = []
        for i, similarity in ranked:
            bonus, n, m, _ = lexical.get(i, (0.0, 0, 0, 0.0))
            if n + m and similarity >= 0.55:
                picks.append((i, similarity + 1.2 * bonus, similarity, n, m))
        picks.sort(key=lambda x: (-x[1], x[0]))
        # The word index can find a card outside the vector shortlist. Never
        # give a lexical-only result a fabricated cosine similarity.
        if observed or example:
            pool = {i for i, _ in ranked}
            terms = sorted(
                (
                    (b, i)
                    for i, (b, n, m, _) in lexical.items()
                    if b >= 0.08 and n >= 2 and m >= 2 and i not in pool
                ),
                reverse=True,
            )
            if terms and (not picks or terms[0][0] > lexical[picks[0][0]][0] + 0.01):
                b, i = terms[0]
                if len(terms) == 1 or b > terms[1][0] + 0.005:
                    return {
                        i: dict(
                            via="term-review",
                            term=query,
                            review_required=True,
                            lexical_support=round(b, 4),
                        )
                    }
        if not picks:
            return {}
        _, joint, s, n, m = picks[0]
        distinct = numbers and n + m and s >= 0.68 and s - background >= 0.06
        if s < 0.61 or joint < 0.68 or (n + m < 2 and not distinct):
            return {}
        if s - background < 0.03 and (n + m < 3 or not n * m):
            return {}
        if not observed and not example and min(n, m) < 3:
            return {}
        if not (observed or distinct) and (min(n, m) < 1 or n + m < 3):
            return {}
        suggestions = {}
        for i, weight, score, _, _ in picks[: min(3, limit)]:
            if joint - weight > 0.12:
                continue
            suggestions[i] = dict(
                via="second-pass",
                term=query,
                score=round(score, 6),
                review_required=True,
                lexical_support=round(lexical[i][0], 4),
            )
        return suggestions

    async def refine(self, query, extras, raw, allowed, limit):
        """Compare short English passages directly when nearby pages look alike.

        Basic Memory has already embedded the full indexed chunks. A second
        view without the heading, links and structural text helps when several
        related English notes have almost identical headings. Reuse the same
        in-process provider. No copy of the entire vector index is retained.
        """
        ordered = sorted(raw, key=lambda i: (-raw[i], i))

        def usual():
            return self.rank(query, extras, raw, allowed, limit)

        if (
            len(ordered) < 4
            or len(ordered) > CANDIDATES
            or not 0.61 <= raw[ordered[0]] < 0.84
            or raw[ordered[0]] - raw[ordered[1]] > 0.09
        ):
            return usual()
        terms = norm(" ".join([query, *extras]))
        if identifiers(terms) or quantities(terms) or value_question(terms):
            return usual()
        chosen = ordered

        def snippet(i):
            return self.rows[i]["body"].split("## Evidence", 1)[0].strip()[:250]

        def english(i):
            value = snippet(i)
            return not CHINESE.search(value) and len(LATIN.findall(norm(value))) >= 4

        # Avoid changing the order of unrelated or multilingual alternatives.
        if not all(english(i) and not self.rows[i].get("verbatim") for i in chosen[:3]):
            return usual()
        cleaned = re.sub(
            r"^(?:how (?:do|can|could|should|would) (?:I|we|you)|how to|I (?:want|need) to) ",
            "",
            query,
            flags=re.I,
        ).strip("? ")
        if not cleaned:
            return usual()
        prompt = "Represent this sentence for searching relevant passages: " + cleaned
        phrases = {i: snippet(i) if english(i) else self.rows[i]["summary"][:250] for i in chosen}
        # One provider call. Only the closest technical names get a second
        # representation. Both forms share the same small vector cache.
        inputs = dict(phrases)
        for i in chosen[:4]:
            labeled = named_passage(self.rows[i]["title"], phrases[i])
            if labeled:
                inputs[(i, "named")] = labeled
        missing = [i for i in inputs if i not in self.passages]
        vectors = await self.embed([prompt, *(inputs[i] for i in missing)])
        for i, v in zip(missing, vectors[1:], strict=True):
            self.passages[i] = array("f", v)
        target = vectors[0]
        words = reference_terms(query)
        results = []

        def similarity(key):
            return sum(x * y for x, y in zip(target, self.passages[key], strict=True))

        for i, passage in phrases.items():
            cosine = similarity(i)
            title = reference_terms(self.rows[i]["title"])
            head = reference_terms(passage.split(".", 1)[0][:220]) | title
            body = reference_terms(passage) | title
            weight = math.fsum(
                self.stats.get(t, 3.0) * (1 + 0.5 * (t in head)) for t in words & body
            )
            support = min(0.065, 0.0016 * weight)
            named = similarity((i, "named")) if (i, "named") in inputs else cosine
            total = 0.5 * raw[i] + 0.3 * cosine + 0.2 * named + support
            results.append((total, i, cosine, support))
        while len(self.passages) > 512:
            del self.passages[next(iter(self.passages))]
        results.sort(reverse=True)
        best = results[0][0]
        # Related notes can ignore the question's distinguishing technical
        # constraint. Raise the floor when its vocabulary is unsupported.
        absent = sum(t not in self.stats for t in words)
        names = re.findall(
            r"\b(?=[a-zA-Z0-9]*(?:[A-Z][A-Z]|[a-z][A-Z]))[A-Za-z][A-Za-z0-9]{2,}\b", query
        )
        absent_name = any(
            not any(name.casefold() in text for _, i, _, _ in results[:4] for text in self.docs[i])
            for name in names
        )
        floor = 0.675 + min(0.08, 0.01 * absent) + 0.04 * absent_name
        if best < floor:
            return {}
        return {
            i: dict(
                via="passage-review",
                term=query,
                score=round(raw[i], 6),
                passage_similarity=round(cos, 6),
                lexical_support=round(bonus, 4),
                review_required=True,
            )
            for score, i, cos, bonus in results[:limit]
            if best - score <= 0.12
        }

    async def embed(self, texts):
        if self.provider is None:
            from basic_memory.config import ConfigManager
            from basic_memory.repository.embedding_provider_factory import (
                create_embedding_provider,
            )

            self.provider = create_embedding_provider(ConfigManager().config)
        return await self.provider.embed_documents(texts)

    def rank(self, query, extras, raw, allowed, limit):
        """Decide whether a vector neighborhood merits a second, lexical lookup.

        These are retrieval thresholds, not probabilities. Compare the leading
        score with the rest of this request so that a generally high baseline
        does not admit a flat group of fuzzy matches.
        """
        ranked = sorted(raw.items(), key=lambda x: (-x[1], x[0]))
        if not ranked:
            return {}
        best = ranked[0][1]
        runner = ranked[1][1] if len(ranked) > 1 else POOL
        spread = best - (ranked[9][1] if len(ranked) >= 10 else POOL)
        text = norm(" ".join([query, *extras]))
        inspect = best < 0.80 or best - runner < 0.055
        lexical = self.lexical(text, allowed) if inspect else {}
        # Failure reports often paraphrase the symptom rather than naming its cause.
        symptom = bool(
            re.search(
                r"\b(?:why|cannot|can.t|fails?|failure|crash(?:es|ed)?|corrupt(?:ed)?|when|whenever|although|instead|wrong|broken|unexpected|during|prevent|missing|unable|despite|troubleshoot)\b|崩溃|故障|错误|突然|出现|失败|为什么|无法|不[了对通到进开]|反而|明明|防止|怎么回事|怎么排查|怎么办|一直|却|异常",
                text,
            )
        )
        contextual = bool(
            re.search(
                r"\b(?:if|would|does|prior|before|after|while|since)\b|(?:能否|能不|能.*吗|算不算|以前|之后)",
                text,
            )
        )
        threshold = 0.676 - (0.044 if symptom else 0.025 if contextual else 0.0)
        if spread >= 0.12:
            threshold -= 0.012
        elif spread < 0.04 and len(ranked) >= 10:
            threshold += 0.015
        # Keep identifiers intact. Prefixes or nearby model numbers are not evidence.
        codes = identifiers(text)
        units = quantities(text)
        asks_value = value_question(text)
        acronyms = set(re.findall(r"\b[A-Z]{3,8}\b", query))

        def alternatives():
            if codes or units or asks_value or not lexical:
                return {}
            return self.contrast(query, text, ranked, lexical, limit)

        proposals = []
        admitted = False
        for i, s in ranked:
            if codes and not any(
                any(c in v and code_pattern(c).search(v) for v in self.docs[i]) for c in codes
            ):
                continue
            bonus, n, m, coverage = lexical.get(i, (0.0, 0, 0, 0.0))
            if units and not any(units & quantities(v) for v in self.docs[i]):
                continue
            if asks_value:
                # Step numbers and generated proof paths cannot answer a value lookup.
                row = self.rows[i]
                body = row["body"].split("## Evidence", 1)[0]
                body = re.sub(r"(?m)^\s*\d+[.)]\s+", "", body)
                prose = norm(" ".join((row["title"], row["summary"], body)))
                if not re.search(
                    r"\d|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten)\b|[零一二三四五六七八九十百千]",
                    prose,
                ):
                    continue
                if re.search(r"\b(price|cost)\b|价格|报价", text) and not re.search(
                    r"\b(price|cost|usd|eur|cny|rmb|dollars?)\b|价格|报价|[¥$€£元]", prose
                ):
                    continue
            if s < 0.72 and acronyms and n + m == 0:
                continue
            support = s + 0.38 * bonus + 0.01 * bool(n and m)
            if not symptom and not contextual and (s < 0.64 or n + m <= 1):
                support -= 0.025
            if n + m == 0 and spread < 0.065:
                support -= 0.025
            confident = s >= 0.72 or (support >= threshold and (n + m or spread >= 0.09))
            unique = symptom and s == best and s >= 0.62 and best - runner >= 0.042
            grounded = s >= 0.60 and n and m and coverage >= 0.50 and n + m >= 4
            passed = bool(confident or unique or grounded)
            admitted |= passed
            if passed or (s >= 0.55 and best - s <= 0.105 and len(proposals) < 3):
                proposals.append((i, s + 1.85 * bonus, s, passed))
        if not admitted:
            return alternatives()
        if len(ranked) >= 10 and spread < 0.026 and best - runner < 0.01 and best < 0.75:
            if not any(max(lexical.get(i, (0, 0, 0))[1:3]) >= 3 for i, *_ in proposals):
                return {}
        proposals.sort(key=lambda x: (-x[1], x[0]))
        if inspect:
            i, _, score, _ = proposals[0]
            _, n, m, _ = lexical.get(i, (0.0, 0, 0, 0.0))
            background = ranked[9][1] if len(ranked) >= 10 else POOL
            if not self.corroborates(
                i, query, extras, score, background, n, m, symptom or contextual
            ):
                return alternatives()
        output = {}
        for i, ranking, score, passed in proposals[:limit]:
            if (
                output
                and proposals[0][2] >= 0.68
                and ranking < proposals[0][1] - 0.14
                and (not passed or lexical.get(i, (0.0,))[0] < 0.04)
            ):
                continue
            how = {"via": "bm-vector", "term": query, "score": round(score, 6)}
            if not passed or score < STRONG:
                how.update(via="second-pass", review_required=True)
            elif inspect and (score < 0.80 or best - runner < 0.055):
                how["review_required"] = True
            if inspect and i in lexical:
                how["lexical_support"] = round(lexical[i][0], 4)
            output[i] = how
        return output

    def chinese(self, text, allowed, limit):
        """Use short overlapping character pairs without a Chinese model."""
        candidates = self.lexical(text, allowed)
        result = {}
        for i, (bonus, a, b, coverage) in sorted(
            candidates.items(), key=lambda x: (-x[1][0], x[0])
        ):
            if b >= 2 and (coverage >= 0.22 or b >= 4) or b >= 1 and a >= 1 and coverage >= 0.45:
                result[i] = {
                    "via": "zh-terms",
                    "term": text,
                    "review_required": True,
                    "lexical_support": round(bonus, 4),
                }
                if len(result) >= limit:
                    break
        return result
