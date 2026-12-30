# SPDX-License-Identifier: AGPL-3.0-or-later
"""One-way capture. Only the separate manual path can create a transcript."""

import json
import os
import re
import unicodedata
from datetime import datetime, timezone

from engine import atomic, exclusive, fingerprint
from ledger import (
    component,
    data,
    encode,
    identifier,
    inventory,
    load,
    local,
    mdlink,
    need,
    norm,
    note,
    now,
    plain,
    read,
    sha,
    stamp,
    string,
)

UTC = timezone.utc

FORMATS = set(
    "txt md csv log py mjs js cjs ts json yaml yml h c cpp hpp rs go sql css scss java kt swift ino v sv vhd m sh ps1 toml tex r rb vue jsx tsx svelte".split()
)
LEVELS = {"软件测试", "实物实测", "文档核对", "计算复核", "失败复现", "演示验证"}
EXCLUDED_SOURCE = re.compile(
    r"(?:^|[./_-])(?:env|secrets?|credentials?|tokens?|auth|cookie|passwords?|private|session|chat|rollout|transcript)(?:[./_-]|$)|聊天|对话|凭证|会议原文|个人信息",
    re.I,
)
COMMON = "project title title_en summary_en revision aliases event_at time_basis valid_from valid_until expected_version supersedes proof example"
RESTRICTED = re.compile(
    r"(?:不得|禁止|请勿|勿|不可|严禁)(?:外传|转发|公开|外发|分享|传播|披露)|未公开资料|内部资料|内部专用|仅[供限](?:(?:本|该|我们)组|(?:本|该|我们)?(?:组内|内部|实验室|课题组|项目组|团队|个人))|内部使用|机密|confidential\b|internal\s+(?:use\s+)?only\b|do not (?:share|distribute)\b",
    re.I,
)
CREDENTIAL = re.compile(
    r'://[^:/\s]*:[^/\s]+@|'
    r'(?:\btoken|session[_-]?id|cookie|private[_-]?key)["\x27]?\s*[:=]\s*\S+|'
    r'(?:sk-(?:proj-|ant-)?|gh[pousr]_|github_pat_|xox[bpar]-|AKIA)[\w-]{12,}|'
    r'(?:authorization\s*:\s*|bearer\s+|(?:password|passwd|secret|api[_-]?key|access[_-]?token|client[_-]?secret|密码|密钥|令牌)["\x27]?\s*[:=]\s*)\S+',
    re.I,
)
SENSITIVE = re.compile(
    CREDENTIAL.pattern
    + r'|-----BEGIN [^\n]*PRIVATE KEY|[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}|\b1[3-9][0-9]{9}\b|(?<![a-z0-9])[a-z]:[\\/]|file://|\\\\[^\\\s]+\\|/(?:Users|home|root|mnt|Volumes)/',
    re.I,
)
VOICE = re.compile(
    r"(?:用户|客户|老师|本人|我)(?:已|已经|明确|最终|亲自|再次|正式|刚刚|曾经|此前){0,4}(?:决定|要求|确认|确定|同意|采纳|指示|批准|坚持|表示|说过|说要|说采用|让我|选择)|\b(?:user|client|customer)\s+(?:(?:has|had|have|explicitly|already|finally|formally|personally)\s+)*(?:approved|agreed|decided|accepted|requested|confirmed|wants|chose|chosen|said|instructed|selected|authorized)\b",
    re.I,
)


def keys(o, fields):
    need(isinstance(o, dict), "Expected a JSON object.")
    extra = set(o) - set(fields.split())
    need(not extra, "Unexpected fields: " + ",".join(sorted(extra)))


def inspect(s, dialogue=False):
    need(
        isinstance(s, str)
        and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u202a-\u202e\u2066-\u2069\ufffd]", s),
        "Unsupported text or control characters.",
    )
    s = unicodedata.normalize("NFKC", s)
    need(
        not SENSITIVE.search(s) and not RESTRICTED.search(s),
        "Remove sensitive content, credentials, private markings and absolute paths before capture.",
    )
    if not dialogue:
        # Scan quoted and emphasized speaker labels without changing the excerpt.
        scan = re.sub(r"(?m)^[ \t>*#_\x60~-]+", "", s)
        need(
            not re.search(
                r'^\s*(?:doc_type:\s*"原话"|(?:用户|助手|system|assistant|user|agent|tool|developer)(?:说|表示|回复|\s+said)?[ \t*_\x60]*[:：])'
                r"|^\s*[\[【]\s*(?:用户|助手|system|assistant|user|agent|developer|tool)\s*[\]】]"
                r'|["\x27]role["\x27]\s*:\s*["\x27](?:assistant|user|system|developer|tool|用户|助手|agent)["\x27]',
                scan,
                re.M | re.I,
            ),
            "Automatic capture must exclude conversations.",
        )


def line(s, k, limit=450, manual=False):
    need(
        string(s) and s == s.strip() and len(s) <= limit,
        k + " must be a short, nonempty single line.",
    )
    inspect(s, manual)
    need(
        not re.search(r"!\[|\]\(|<[/!a-zA-Z]|\[\[", s) and (manual or not VOICE.search(norm(s))),
        "Remove embedded links, HTML or claims to speak for the user in " + k,
    )
    return s


def extract(base, item, example, root):
    keys(item, "file first last" + (" usage" if example else ""))
    f = line(item["file"], "file", 180)
    ext = f.split(".")[-1].lower()
    need(
        ext in FORMATS
        and "." in f
        and not EXCLUDED_SOURCE.search(f),
        "File type or name excluded from capture.",
    )
    a, b = item["first"], item["last"]
    need(
        type(a) is type(b) is int and 1 <= a <= b and b - a < (160 if example else 60),
        "Invalid excerpt line range.",
    )
    p = local(base, f)
    part = p
    while part != base:
        need(
            not (getattr(part.lstat(), "st_file_attributes", 0) & 2),
            "Cannot extract from hidden files or folders. 禁止从隐藏目录摘录。",
        )
        part = part.parent
    need(
        not p.resolve().is_relative_to(root) and p.stat().st_size <= 2097152,
        "Source too large or inside the library.",
    )
    raw = p.read_bytes().decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    need(
        not RESTRICTED.search(unicodedata.normalize("NFKC", raw))
        and not re.search(r"\0|-----BEGIN [^\n]*PRIVATE KEY", raw, re.I),
        "Restricted material or binary content.",
    )
    lines = raw.removesuffix("\n").split("\n")
    need(b <= len(lines), "Excerpt extends beyond the input file.")
    text = "\n".join(lines[a - 1 : b]) + "\n"
    inspect(text)
    need(
        len(text.strip()) >= 4 and len(text.encode()) <= (16384 if example else 6144),
        "Excerpt too short or too long.",
    )
    if example:
        line(item["usage"], "usage", 360)
    return text, ext


def check_decision(x, ids, previous, quote):
    """Check a new manual association without rewriting older format-4 records."""
    kind = x["type"]
    if kind not in {"用户要求", "用户决定", "用户更正"}:
        return
    instruction = kind == "用户要求" and re.match(
        r"^请(?:你|帮我)?(?:检查|验证|核对|确认|测试|判断|评估|查看)", quote
    )
    need(
        instruction
        or not re.search(
            r"能否|能不能|要不要|行不行|是否|可不可以|有没有必要|需不需要|该不该|好不好|"
            r"^(?:can|could|would|should|may|shall|do|did|will)\s+(?:i|we|you|they)\b",
            norm(quote),
        ),
        "Record a question as 用户提问. It cannot establish intent.",
    )
    if previous and previous in ids:
        original = ids[previous]
        need(
            kind == original["type"],
            "Use the original record type "
            + original["type"]
            + " and series. For a withdrawal, quote the new statement and omit adopts and acceptance.",
        )
    adopted = x.get("adopts", [])
    if adopted:
        need(
            isinstance(adopted, list) and len(adopted) == 1,
            "Link one proposal per explicit statement of adoption.",
        )
        # A manual link asserts intent. A positive substring inside a refusal
        # or a hypothetical sentence is insufficient even when quoted exactly.
        affirmation = re.match(
            r"^(?:(?:我|我们|本人)?(?:现在|明确|正式|已经)?(?:同意|采纳|批准|接受|决定采用|确认采用|确定采用|就按|就做|按此|确认执行)"
            r"|(?:i |we )?(?:agree[d]?|approve|accept|adopt|proceed)\b)",
            quote,
            re.I,
        )
        need(
            affirmation
            and not re.search(
                r"停止|排除|以外|除外|另议|再议|需经|审批|有待|不含|仅当|等到|退回|禁止|放弃|暂停|"
                r"\b(?:except|excluding|stop|oppose|subject to|only after)\b|"
                r"反对|否决|拒绝|反悔|作废|撤[回销]|取消|收回|废止|终止|拒用|不|未|没|若|只要|除非|前提|假如|倘|万一|要是|到时|再决定|看情况|待.{0,12}再|等.{0,12}再|后再|通过后|试行|试用|试点|试运行|试试看|试验性|暂|先试|酌情|并非|可能|但|仅限|"
                r"\b(?:if|unless|provided|pending|conditional|until|assuming|pilot|trial|tentative|might|could|would|should|try|temporarily|oppose|disagree|rescind|withdraw|cancel|revoke|provisional|but|not|never)\b",
                norm(quote),
            ),
            "Ambiguous or conditional acceptance. Preserve the words without an adoption link.",
        )
        suggestion = ids.get(identifier(adopted[0]))
        scope = x.get("acceptance")
        need(
            suggestion and suggestion["type"] == "Agent建议",
            "An adoption needs the original Agent proposal on record.",
        )
        event = x["message"]["event_at"]
        start = x.get("valid_from") or event
        need(
            event
            and suggestion["event_at"]
            and stamp(event) >= stamp(suggestion["event_at"], end=True)
            and stamp(start)
            >= max(stamp(event), stamp(suggestion["valid_from"] or suggestion["event_at"])),
            "Verify both dates. Adoption must follow both statements. Omit the link if timing is uncertain.",
        )
        if suggestion["valid_until"]:
            need(
                stamp(start, end=True) < stamp(suggestion["valid_until"]),
                "Proposal expired or timing too imprecise. Verify the active revision.",
            )
        if suggestion["superseded_by"]:
            following = ids[suggestion["superseded_by"]]
            since = following["valid_from"] or following["event_at"]
            need(
                since and stamp(start, end=True) < stamp(since),
                "Check the proposal revision in effect with chain.",
            )
        need(
            string(scope)
            and len(scope.strip()) >= 2
            and scope in suggestion["body"]
            and not re.fullmatch(
                r"(?:我|就)?(?:同意|采纳|采用|批准|接受|决定|确认|可以|执行|这样|这个|方案|建议|好[的吧]?|yes|ok|accept|agree[d]?)\W*",
                scope.strip(),
                re.I,
            ),
            "Use a specific acceptance phrase shared by both quotes or omit the link.",
        )
        # Require a single, directly comparable action rather than just the
        # same object in two different sentences. Never slice off qualifiers.
        # Do not case-fold code, units (MW vs mW) or literal arguments.
        action = quote[affirmation.end() :].strip().rstrip(".。!！ ")
        proposal = (
            re.sub(
                r"^(?:我建议|建议|我提议|提议|(?:i |we )?(?:propose|recommend|suggest) (?:we )?)",
                "",
                suggestion["body"],
                flags=re.I,
            )
            .strip()
            .rstrip(".。!！ ")
        )

        def action_text(text):
            return re.sub(r"^(?:采用|使用|执行|to |with )", "", text, flags=re.I).strip()

        need(
            action_text(action)
            and action_text(action) == action_text(proposal)
            and scope.rstrip(".。!！ ") in action
            and not re.search(r"[,;。；，]|\.\s", action),
            "The complete actions must match. Keep only the quotes if unsure.",
        )
    if not previous and re.search(
        r"撤回|撤销|取消|收回|作废|不再[采使执]|不(?:再)?(?:同意|批准|接受|支持|允许|授权)|废止|\b(?:revoke|withdraw|rescind|cancel|no longer (?:approve|accept|agree))\b",
        quote,
        re.I,
    ):
        for other in ids.values():
            if (
                other["project"] == x["project"]
                and other["speaker_name"] == x["message"]["speaker_name"]
                and other["adopts"]
                and not other["superseded_by"]
                and (
                    norm(other["acceptance"]) in norm(quote)
                    or re.search(
                        r"决定|选择|采纳|同意|建议|意见|授权|(?:原|前|上)(?:先|次|一|面)|\b(?:approval|choice|permission|decision|previous)\b",
                        quote,
                        re.I,
                    )
                )
            ):
                raise ValueError(
                    "Check the previous adoption with chain "
                    + other["id"]
                    + ". To withdraw, keep its series and type, supersede that decision and omit adopts and acceptance.",
                )


def prepare(root, base, draft, manual, expect):
    m, ids = load(root, expect=expect)
    vault = fingerprint(root)
    x = read(plain(draft))
    keys(
        x,
        COMMON
        + (
            " id series speaker speaker_name type status message intent_quote adopts acceptance recorder body"
            if manual
            else " topic applies steps level observed limits"
        ),
    )
    for k, limit in [
        ("project", 42),
        ("title", 128),
        ("title_en", 145),
        ("summary_en", 800),
        ("revision", 100),
    ]:
        line(x[k], k, limit, manual)
    need(re.search("[a-zA-Z]{2,}", x["title_en"]), "Provide an English title.")
    project = component(x["project"])
    need(
        project not in ("资料", "原件", "示例") and "替换为" not in project,
        "Choose a non-reserved project name.",
    )
    # Windows can silently merge differently cased directories, including a
    # leftover empty folder. The spelling in the portable manifest must agree.
    names = {r["project"] for r in ids.values()} | {p.name for p in (root / "资料").iterdir()}
    for name in names:
        need(
            project == name or norm(project) != norm(name),
            "Project directory spelling differs. 项目目录请沿用 " + name,
        )
    n = x["expected_version"]
    need(
        type(n) is int and n >= 0,
        "Set expected_version from the current record or 0 for the first revision.",
    )
    prev = x.get("supersedes")
    if n:
        identifier(prev)
    else:
        need(prev is None, "A first version cannot supersede a record.")
    aliases = x.get("aliases", [])
    need(isinstance(aliases, list) and len(aliases) <= 12, "Up to twelve aliases are allowed.")
    for a in aliases:
        line(a, "alias", 84, manual)
    raw = x.get("message")
    if raw is not None:
        keys(raw, "quote origin locator source_id speaker speaker_name event_at time_basis")
        need(
            manual
            and not set(x)
            & set("proof example body speaker speaker_name time_basis event_at".split()),
            "A verbatim quotation cannot have a second source or a separate body.",
        )
        for k in ("origin", "locator", "source_id", "speaker", "speaker_name"):
            line(raw[k], k, 240, True)
        inspect(raw["quote"], True)
        need(
            raw["quote"].strip() == raw["quote"]
            and "\r" not in raw["quote"]
            and 0 < len(raw["quote"]) <= 6000,
            "Supply one continuous quotation using LF line endings.",
        )
        proofs = []
        sample = None
    else:
        refs = x["proof"]
        need(
            isinstance(refs, list) and 1 <= len(refs) <= 3, "Supply one to three evidence excerpts."
        )
        proofs = [extract(base, p, False, root)[0] for p in refs]
        sample = extract(base, x["example"], True, root) if x.get("example") is not None else None
        need(
            len(set(proofs)) == len(proofs) and (not sample or sample[0] not in proofs),
            "Keep proof and example excerpts distinct.",
        )
    at = (raw or x)["event_at"]
    basis = line((raw or x)["time_basis"], "time_basis", 260, manual)
    if at is not None:
        start = stamp(at)
        if not manual:
            need(
                start <= datetime.now(UTC).timestamp() + 60,
                "An automatic summary cannot describe a future event.",
            )
    if manual:
        i = identifier(x["id"])
        series = identifier(x.get("series", ids[prev]["series"] if prev in ids else i))
        need(not i.startswith("replace-"), "Replace placeholder values.")
        kind = x["type"]
        who = (raw or x)["speaker"]
        name = (raw or x)["speaker_name"]
        need(
            raw or kind in {"资料摘记", "Agent归纳", "Agent说明", "来源待核"},
            "This record type requires an authorized verbatim quote.",
        )
        status = x.get(
            "status",
            kind[2:]
            if who == "用户"
            else "建议"
            if kind == "Agent建议"
            else "待核实"
            if who == "未知"
            else "发言摘录"
            if raw
            else None,
        )
        body = raw["quote"] if raw else x["body"]
        inspect(body, True)
        if raw:
            check_decision(x, ids, prev, body)
        if not raw:
            need(
                not re.search(r"\]\(|<[/a-zA-Z]|\[\[", body),
                "Use proof and example for references.",
            )
        recorder = line(x["recorder"], "recorder", 80, True)
        for field, value in [
            ("type", kind),
            ("speaker", who),
            ("speaker_name", name),
            ("status", status),
        ]:
            line(value, field, 100, True)
    else:
        topic = line(x["topic"], "topic", 70)
        for k in ["applies", "limits", "observed"]:
            line(x[k], k, 640)
        steps = x["steps"]
        need(isinstance(steps, list) and 1 <= len(steps) <= 6, "Supply one to six steps.")
        for step in steps:
            line(step, "step", 360)
        kind, who, name, recorder, status = "Agent归纳", "Agent", "Agent", "Agent", x["level"]
        need(status in LEVELS, "Unknown verification level. See references/capture.md.")
        series = "reuse-" + sha(data([norm(project), norm(topic)]).encode())[:16]
        identity = {k: x[k] for k in sorted(x) if k not in ("expected_version", "supersedes")}
        i = (
            series
            + "-"
            + sha(
                json.dumps(
                    [identity, proofs, sample],
                    sort_keys=True,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ).encode()
            )[:16]
        )
        aliases = list(dict.fromkeys([topic] + aliases))
        body = "\n\n".join(
            [
                x["applies"],
                "## Method",
                "\n".join(f"{j}. {s}" for j, s in enumerate(steps, 1)),
                "## Verification",
                status + " · " + x["observed"],
                "## Limits",
                x["limits"],
            ]
        )
    group = sorted(
        [r for r in ids.values() if norm(r["series"]) == norm(series)], key=lambda r: r["version"]
    )
    if group and not manual:
        need(
            group[-1].get("topic") == topic and group[-1]["project"] == project,
            "Updates must keep the same project and topic.",
        )
        if group[-1]["id"] == i:
            return {"state": "unchanged", "id": i}, {}
    need(i not in ids, "ID already used. Revisions need a new ID.")
    need(
        len(group) == n and (not n or group[-1]["id"] == prev),
        "Version conflict. Read the current head before trying again.",
    )
    when = now()
    folder = "资料/" + project + "/"
    files = {}
    refs = []
    examples = []
    if raw:
        f = folder + "原件/" + i + ".md"
        files[f] = encode(
            dict(
                doc_type="原话",
                **{k: v for k, v in raw.items() if k != "quote"},
                recorder=recorder,
                recorded_at=when,
            ),
            body,
        )
        refs = [
            {
                "file": f,
                "locator": raw["locator"],
                "origin": raw["origin"],
                "source_id": raw["source_id"],
            }
        ]
    else:
        body += "\n\n## Evidence\n"
        for j, (p, t) in enumerate(zip(x["proof"], proofs, strict=True), 1):
            f = folder + "原件/" + i + f"-p{j}.txt"
            files[f] = t.encode()
            locator = f"第 {p['first']}–{p['last']} 行，UTF-8 / LF"
            refs.append(dict(file=f, origin=project + "/" + p["file"], locator=locator))
            body += "\n- " + mdlink(p["file"], "../" + f) + " · " + locator
        if sample:
            ex = x["example"]
            f = folder + "示例/" + i + "-demo." + sample[1]
            files[f] = sample[0].encode()
            examples.append(f)
            body += (
                "\n\n## Example\n\n"
                + mdlink(ex["file"], "../" + f)
                + f" · L{ex['first']}–{ex['last']}\n\n"
                + ex["usage"]
            )
    h = dict(
        id=i,
        project=project,
        series=series,
        version=n + 1,
        supersedes=prev,
        title=x["title"] if x["title"] == x["title_en"] else x["title"] + " / " + x["title_en"],
        title_zh=x["title"],
        revision=x["revision"],
        speaker=who,
        speaker_name=name,
        type=kind,
        status=status,
        recorder=recorder,
        event_at=at,
        time_basis=basis,
        recorded_at=when,
        valid_from=x.get("valid_from"),
        valid_until=x.get("valid_until"),
        verbatim=bool(raw),
        source=refs,
        examples=examples,
        aliases=aliases,
        intent_quote=x.get("intent_quote"),
        acceptance=x.get("acceptance"),
        adopts=x.get("adopts", []),
    )
    if not manual:
        h["topic"] = topic
    file = "notes/" + i + ".md"
    files[file] = note(h, x["summary_en"], body)
    load(root, extra=files, expect=expect)
    token = sha(
        data([str(root), m["library_id"], vault, str(base), manual, x, proofs, sample]).encode()
    )
    return {
        "state": "preview",
        "id": i,
        "token": token,
        "version": n + 1,
        "vault": vault,
        "library_id": m["library_id"],
        "files": {k: v.decode() for k, v in files.items()},
    }, files


def persist(root, base, draft, manual, expect, token):
    need(re.fullmatch("[a-f0-9]{64}", token), "Use the token from the current preview.")
    with exclusive(root / ".v4-write.lock"):
        info, files = prepare(root, base, draft, manual, expect)
        if info["state"] == "unchanged":
            return info
        need(info["token"] == token, "Target, version, content or evidence changed. Preview again.")
        manifest, ids = load(root, extra=files, expect=expect)
        created = []
        try:
            for rel, b in files.items():
                p = root
                for part in rel.split("/")[:-1]:
                    p = p / component(part)
                    p.mkdir(exist_ok=True)
                    plain(p, True)
                p = p / rel.split("/")[-1]
                with p.open("xb") as w:
                    created.append((p, os.fstat(w.fileno()), b))
                    need(w.write(b) == len(b), "Incomplete file write")
                    w.flush()
                    os.fsync(w.fileno())
                need(sha(p.read_bytes()) == sha(b), "Write verification failed.")
            need(
                info["vault"] == fingerprint(root),
                "Concurrent manifest change. Stopping the write.",
            )
            need(
                inventory(root).keys() == manifest["files"].keys(),
                "On-disk names differ from the manifest. 实际文件名与清单不符。",
            )
            atomic(
                root / "vault.json",
                (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode(),
            )
        except BaseException:
            if fingerprint(root) == info["vault"]:
                # A short write can leave a prefix or an empty file. Remove only
                # files this transaction created, never replacements or other edits.
                for p, identity, content in reversed(created):
                    if (
                        p.exists()
                        and os.path.samestat(identity, p.lstat())
                        and content.startswith(plain(p).read_bytes())
                    ):
                        p.unlink()
            raise
        return {
            "state": "committed",
            "id": info["id"],
            "version": info["version"],
            "files": list(files),
        }
