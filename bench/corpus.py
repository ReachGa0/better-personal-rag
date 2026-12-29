# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build a disposable, deterministic test corpus. No access to an installed vault."""

import argparse
import importlib
import inspect
import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/better-personal-rag/scripts"))
import ledger as L

AREAS = [
    ("馆藏", "gallery inventory"),
    ("快递", "parcel staging"),
    ("展厅", "visitor exhibit"),
    ("剧场", "theater equipment"),
    ("印刷", "print archive"),
    ("录音棚", "recording studio"),
    ("借阅", "library circulation"),
    ("训练场", "training site"),
    ("咖啡馆", "coffee shop"),
    ("门店", "shop counter"),
    ("仓库", "warehouse"),
    ("车间", "workshop"),
    ("零件", "component inventory"),
    ("测试台", "test bench"),
    ("控制板", "control board"),
    ("电子装配", "electronics assembly"),
    ("网络机房", "network room"),
    ("数字影像", "digital imaging"),
    ("工程图", "drawing archive"),
    ("嵌入式样机", "embedded prototype"),
    ("显示器", "display fixture"),
    ("传感器", "sensor kit"),
    ("电缆", "cable storage"),
    ("三维打印", "3D printing"),
    ("工具箱", "tool cabinet"),
    ("校准仪", "calibration equipment"),
    ("机械加工", "machining cell"),
    ("望远镜", "telescope"),
    ("测绘", "field survey"),
    ("铁路模型", "model railroad"),
    ("海报", "poster design"),
    ("温室", "greenhouse"),
]
JOBS = [
    ("标签", "label inspection", "Compare the label on the bin with the printed reference number."),
    ("登记", "item registration", "Record the drawer and the day of delivery in the register."),
    ("装箱", "packing order", "Pack the small enclosure in a marked carton and record its shelf."),
    ("轮班", "shift handoff", "List unfinished paperwork in the shift log before handover."),
    (
        "核对",
        "serial number check",
        "Check the number on the return slip against the batch reference.",
    ),
    (
        "归档",
        "catalogue entry",
        "Sort the paper forms into a folder by year and inventory category.",
    ),
    ("借用", "equipment loan", "Enter the name of the borrowing department on the loan form."),
    (
        "验收",
        "shipment receipt",
        "Compare the packing slip against the number of packages received.",
    ),
    ("拍照", "photo record", "Take one picture of the carton before unpacking the delivery."),
    (
        "维修单",
        "maintenance record",
        "Enter the equipment service ticket number in the archive log.",
    ),
    ("清点", "monthly recount", "Count all the items on this shelf and attach a count sheet."),
    ("预约", "reservation slip", "Verify the booking against the roster before assigning a room."),
]


def fillers(n):
    for k in range(n):
        z, a = AREAS[k % len(AREAS)]
        y, b, c = JOBS[k // len(AREAS) % len(JOBS)]
        code = f"INV-{k + 1:05d}"
        room = f"{chr(65 + k // (len(AREAS) * len(JOBS)) % 26)}{k % 19 + 1:02d}"
        yield dict(
            id=f"stock{k + 1:05d}",
            title=f"{z}{y} {code}",
            title_en=f"{a.title()} {b}",
            body=f"库存模拟单 {code}，{room} 区域，办理{z}{y}时请核实单据，登记后交给值班员。",
            summary=f"{c} Location {room}, reference {code}. Return the completed {a} form to the shift supervisor.",
        )


def write_note(root, manifest, row, category="独立案例"):
    i = L.identifier(row["id"])
    ref = "资料/" + category + "/原件/" + i + ".txt"
    h = dict(
        id=i,
        series=i,
        version=1,
        supersedes=None,
        title=row["title"] + " / " + row["title_en"],
        project=category,
        revision="1",
        status="虚构语料",
        aliases=[],
        speaker="资料",
        speaker_name="测试文档",
        recorder="Agent",
        type="资料摘记",
        event_at="2025-10-01",
        time_basis="模拟日期",
        recorded_at="2025-10-01T12:00:00Z",
        valid_from=None,
        valid_until=None,
        verbatim=False,
        source=[dict(file=ref, origin="synthetic/" + i + ".txt", locator="第 1 行")],
        adopts=[],
        acceptance=None,
        intent_quote=None,
        title_zh=row["title"],
        examples=[],
    )
    if category == "Python 标准库":
        h.update(
            status="本机文档摘录",
            speaker_name="Python Software Foundation",
            revision=sys.version.split()[0],
        )
        h["source"][0].update(
            origin="CPython/" + row["title"], locator="规范化文档字符串前 1100 字符"
        )
    if category == "Python 依赖文档":
        h.update(status="本机文档摘录", speaker_name=row["package"], revision=row["revision"])
        h["source"][0].update(
            origin=row["package"] + "/" + row["title"], locator="规范化文档字符串前 1100 字符"
        )
    for f, b in [
        (ref, (row["body"] + "\n").encode()),
        ("notes/" + i + ".md", L.note(h, row["summary"], row["body"])),
    ]:
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        with (root / f).open("xb") as out:
            out.write(b)
        manifest["files"][f] = L.sha(b)


# Static trusted list, never module names from user data.
MODULES = """
builtins array base64 binascii bisect calendar cmath collections collections.abc
concurrent.futures contextlib copy csv dataclasses datetime decimal difflib enum fractions
functools glob heapq html html.parser http.client io ipaddress itertools json logging
math operator os pathlib pickle platform queue random re shlex shutil sqlite3 statistics
string struct sys tempfile textwrap threading time types unicodedata urllib.parse uuid
weakref xml.etree.ElementTree zipfile zlib
""".split()


def members(module_name):
    module = importlib.import_module(module_name)
    for name, obj in sorted(vars(module).items()):
        if name.startswith("_") or not (inspect.isclass(obj) or inspect.isroutine(obj)):
            continue
        owner = getattr(obj, "__module__", None)
        if not (
            owner == module_name
            or name in getattr(module, "__all__", ())
            or module_name == "os"
            and owner in ("nt", "posix")
            or owner
            and owner.lstrip("_") == module_name
        ):
            continue
        symbol = module_name + "." + name
        yield symbol, obj
        if inspect.isclass(obj):
            for attr, value in sorted(vars(obj).items()):
                if not attr.startswith("_") and (
                    inspect.isroutine(value) or isinstance(value, property)
                ):
                    yield symbol + "." + attr, value


def python_docs():
    seen = set()
    for module in MODULES:
        for symbol, obj in members(module):
            doc = inspect.getdoc(obj)
            if not doc:
                continue
            clean = " ".join(doc.split())
            key = clean.casefold()
            if key in seen or len(clean) < 20 or "](" in clean or "##" in clean:
                continue
            seen.add(key)
            headline = " ".join(doc.split("\n\n")[0].split())
            if len(headline) > 330:
                headline = headline[:327] + "..."
            short = symbol.split(".")[-1].replace("_", " ")
            yield dict(
                id="py-" + L.sha(symbol.encode())[:16],
                title=symbol,
                title_en=short,
                summary=f"Python standard library reference for {symbol}. {headline}",
                body=clean[:1100],
            )


# Only the installed engine's dependency docs. Do not import the packages or
# execute their examples. Nothing from their source tree is bundled here.
PACKAGES = """SQLAlchemy numpy Pillow pydantic redis rich click anyio Jinja2 fastapi
starlette fsspec urllib3 huggingface_hub requests psutil""".split()


def extra_docs(existing, count):
    import ast
    import importlib.metadata as metadata
    import sysconfig
    import warnings

    base = Path(sysconfig.get_path("purelib")).resolve()
    used = {row["body"].casefold() for row in existing}
    options = {}
    versions = {}
    for name in PACKAGES:
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        versions[name] = dist.version
        for f in sorted(dist.files or [], key=str):
            if f.suffix != ".py" or not all(
                part.isidentifier() for part in f.with_suffix("").parts
            ):
                continue
            if any(p.lower() in ("test", "tests", "testing", "examples") for p in f.parts):
                continue
            p = base / f
            if not p.resolve().is_relative_to(base) or not p.is_file() or p.stat().st_size > 2**21:
                continue
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                module = ast.parse(p.read_bytes(), filename=f.as_posix())
            prefix = ".".join(f.with_suffix("").parts).removesuffix(".__init__")
            entries = [(node, prefix) for node in module.body]
            for node, parent in entries:
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                symbol = parent + "." + node.name
                if isinstance(node, ast.ClassDef):
                    entries.extend((child, symbol) for child in node.body)
                doc = ast.get_docstring(node)
                if not doc or node.name.startswith("_"):
                    continue
                body = " ".join(doc.split())[:1100].strip()
                key = body.casefold()
                if (
                    not L.string(symbol)
                    or len(symbol) > 240
                    or len(body) < 48
                    or not L.string(body)
                    or any(0xD800 <= ord(c) <= 0xDFFF for c in body)
                    or "](" in body
                    or "##" in body
                    or key in used
                    or symbol in options
                ):
                    continue
                used.add(key)
                options[symbol] = dict(
                    id="dep-" + L.sha(symbol.encode())[:16],
                    title=symbol,
                    title_en=node.name.replace("_", " "),
                    summary=f"Python package reference for {symbol}. {body[:260]}",
                    body=body,
                    package=name,
                    revision=dist.version,
                )
    L.need(
        len(options) >= count,
        f"只有 {len(options)} 项附加说明。请用 prepare 创建的 Python 环境或调低 --pages",
    )
    picked = sorted(options.values(), key=lambda row: row["id"])[:count]
    return picked, versions


def generate(root, fixture, count, mixed=False):
    spec = {"queries": []} if mixed else L.read(fixture)
    standard = mixed or spec.get("source") == "cpython"
    extension = count if mixed else None
    dependencies, versions, cases = [], {}, []
    if standard:
        L.need(mixed or count is None, "本机 Python 文档取全部符合要求的条目，省略 --pages")
        notes = list(python_docs())
        count = len(notes)
        symbols = {row["title"] for row in notes}
        missing = {
            q["symbol"] for q in spec["queries"] if q["symbol"] and q["symbol"] not in symbols
        }
        L.need(
            not missing, "此解释器缺少被测 API，Use CPython 3.12. Missing:  " + str(sorted(missing))
        )
    else:
        notes = spec["notes"]
        if count is None:
            count = 4096
    if mixed:
        for name in ("cases", "hard", "holdout"):
            cases.extend(L.read(Path(__file__).with_name(name + ".json"))["notes"])
        if extension is not None:
            L.need(
                count + len(cases) <= extension <= 50000,
                "Page count too low for this mixed corpus or above 50,000.",
            )
            dependencies, versions = extra_docs(notes + cases, extension - count - len(cases))
    L.need(len(notes) <= count <= 50000, "页数超出范围")
    root.mkdir(parents=True, exist_ok=False)
    m = {"schema": 4, "library_id": str(uuid.uuid4()), "files": {}}
    for row in notes:
        write_note(root, m, row, "Python 标准库" if standard else "独立案例")
    for row in fillers(count - len(notes)):
        write_note(root, m, row, "模拟库存")
    for row in cases:
        write_note(root, m, row)
    for row in dependencies:
        write_note(root, m, row, "Python 依赖文档")
    count += len(cases) + len(dependencies)
    with (root / "vault.json").open("xb") as out:
        out.write(L.data(m).encode())
    L.need(len(L.load(root)[1]) == count, "语料校验失败")
    result = {"pages": count, "library_id": m["library_id"], "python": sys.version.split()[0]}
    result["files_sha256"] = L.sha(
        json.dumps(m["files"], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    )
    if versions:
        result["dependencies"] = versions
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", type=Path)
    source = ap.add_mutually_exclusive_group()
    source.add_argument("--fixture", type=Path, default=Path(__file__).with_name("cases.json"))
    source.add_argument(
        "--mixed",
        action="store_true",
        help="Generate Python API notes and three fictional project sets. Use --pages to fill with dependency docs.",
    )
    ap.add_argument("--pages", type=int)
    a = ap.parse_args()
    print(json.dumps(generate(a.path.resolve(), a.fixture, a.pages, a.mixed)))
