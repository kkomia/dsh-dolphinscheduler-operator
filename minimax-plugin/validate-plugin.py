#!/usr/bin/env python3
"""按 MiniMax 本地插件 V1 规则校验插件包（无第三方依赖）。

用法：
    python minimax-plugin/validate-plugin.py [插件目录]

默认校验 minimax-plugin/dolphinscheduler-operator/。

规则来源：MiniMax Code 内置 skill `plugin-creator` 的 references/local-plugin-v1.md：
清单必填字段、name/MCP 名正则、category 枚举、icon 字节与扩展名一致、capability 至少一项、
Skill frontmatter 的 name 与目录同名且 description 非空、路径可移植性与包体积上限。

退出码：0 通过 / 1 有错误。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

NAME_RE = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")
SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)
CATEGORIES = {
    "Office",
    "Studio",
    "Design & Sites",
    "Code",
    "Business",
    "Sales",
    "Productivity",
    "Science & Healthcare",
    "Education",
    "Other",
}
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {
    f"LPT{i}" for i in range(1, 10)
}
REQUIRED = [
    "schemaVersion",
    "name",
    "version",
    "description",
    "author",
    "icon",
    "category",
    "exampleQueries",
    "apps",
    "mcpServers",
    "skills",
]
MAGIC = {
    ".png": b"\x89PNG\r\n\x1a\n",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".webp": b"RIFF",
}

MAX_ENTRIES = 2048
MAX_FILES = 1024
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_PATH_BYTES = 512
MAX_SEGMENT_BYTES = 128
MAX_DEPTH = 16

errors: list[str] = []
notes: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)


def ok(msg: str) -> None:
    print(f"[OK]   {msg}")


def warn(msg: str) -> None:
    notes.append(msg)
    print(f"[WARN] {msg}")


def parse_frontmatter(text: str) -> dict[str, str] | None:
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return None
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), -1)
    if end == -1:
        return None
    fm: dict[str, str] = {}
    key = None
    buf: list[str] = []
    block = False
    for line in lines[1:end]:
        if block:
            if re.match(r"^[A-Za-z_-]+\s*:", line):
                fm[key] = "\n".join(buf).strip()
                block = False
                key, buf = None, []
            else:
                buf.append(line.strip())
                continue
        m = re.match(r"^([A-Za-z_-]+)\s*:\s*(.*)$", line)
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip()
        if v in {"|", ">", "|-", ">-", "|+", ">+"}:
            key, buf, block = k, [], True
        else:
            fm[k] = v
    if block and key:
        fm[key] = "\n".join(buf).strip()
    return fm


def check_paths(root: Path) -> None:
    entries = files = total = 0
    seen: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        entries += 1
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            err(f"符号链接不允许：{rel}")
        if path.is_dir():
            continue
        files += 1
        size = path.stat().st_size
        total += size
        if size > MAX_FILE_BYTES:
            err(f"单文件超过 16 MiB：{rel} ({size:,} bytes)")
        if len(rel.encode("ascii", "replace")) > MAX_PATH_BYTES:
            err(f"相对路径超过 512 字节：{rel}")
        if len(rel.split("/")) > MAX_DEPTH:
            err(f"路径深度超过 16 层：{rel}")
        if not rel.isascii():
            err(f"包内路径必须是 ASCII：{rel}")
        for seg in rel.split("/"):
            if not SEGMENT_RE.match(seg):
                err(f"路径段不合法（只允许 A-Za-z0-9._-）：{rel}")
            elif len(seg.encode()) > MAX_SEGMENT_BYTES:
                err(f"路径段超过 128 字节：{rel}")
            elif seg.split(".")[0].upper() in RESERVED:
                err(f"路径段是 Windows 保留名：{rel}")
        low = rel.lower()
        if low in seen:
            err(f"大小写不敏感路径冲突：{seen[low]} 与 {rel}")
        seen[low] = rel
    if entries > MAX_ENTRIES:
        err(f"条目数超过 {MAX_ENTRIES}：{entries}")
    if files > MAX_FILES:
        err(f"文件数超过 {MAX_FILES}：{files}")
    if total > MAX_TOTAL_BYTES:
        err(f"总体积超过 64 MiB：{total:,} bytes")
    ok(f"路径与体积：{entries} entries / {files} files / {total:,} bytes")


def check_icon(root: Path, key: str, rel: str) -> None:
    path = root / rel
    if not path.is_file():
        err(f"清单字段 {key} 指向的文件不存在：{rel}")
        return
    ext = path.suffix.lower()
    if ext not in MAGIC:
        err(f"{rel} 只能是 PNG/JPEG/WebP")
        return
    head = path.read_bytes()[:12]
    if ext == ".webp":
        if not (head.startswith(b"RIFF") and head[8:12] == b"WEBP"):
            err(f"{rel} 扩展名是 WebP 但字节不是 WebP")
    elif not head.startswith(MAGIC[ext]):
        err(f"{rel} 扩展名是 {ext} 但字节不匹配")
    else:
        ok(f"{key} → {rel} ({path.stat().st_size:,} bytes, {ext})")


def check_manifest(root: Path) -> dict:
    manifest = root / ".minimax-plugin" / "plugin.json"
    if not manifest.is_file():
        err("缺少 .minimax-plugin/plugin.json")
        return {}
    raw = manifest.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        err("plugin.json 不能有 BOM")
    if not raw.endswith(b"\n"):
        warn("plugin.json 末尾缺换行")
    try:
        data = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:  # noqa: PERF203
        err(f"plugin.json 不是合法 JSON：{exc}")
        return {}
    if not isinstance(data, dict):
        err("plugin.json 根必须是对象")
        return {}
    ok("plugin.json 可解析")

    for key in REQUIRED:
        if key not in data:
            err(f"缺少必填字段：{key}")
    if data.get("schemaVersion") != 1:
        err(f"schemaVersion 必须是 1，当前 {data.get('schemaVersion')!r}")
    name = data.get("name", "")
    if not isinstance(name, str) or not NAME_RE.match(name or ""):
        err(f"name 不合法（需要 {NAME_RE.pattern}）：{name!r}")
    elif name != root.name:
        err(f"name {name!r} 必须与目录名 {root.name!r} 一致")
    version = str(data.get("version", ""))
    if not SEMVER_RE.match(version):
        err(f"version 不是 SemVer：{version!r}")
    if data.get("category") not in CATEGORIES:
        err(f"category 必须是 {sorted(CATEGORIES)} 之一，当前 {data.get('category')!r}")
    if not str(data.get("description", "")).strip():
        err("description 不能为空")
    if not str(data.get("author", "")).strip():
        err("author 不能为空")

    queries = data.get("exampleQueries")
    if not isinstance(queries, list) or not queries:
        err("exampleQueries 必须是非空数组")
    else:
        for q in queries:
            if not isinstance(q, str) or not q.strip():
                err(f"exampleQueries 含空项：{q!r}")

    list_fields = ("apps", "mcpServers", "skills")
    for key in list_fields:
        val = data.get(key)
        if not isinstance(val, list):
            err(f"{key} 必须是数组")
    for key in ("agents", "hooks"):
        if key in data and not isinstance(data[key], list):
            err(f"{key} 必须是数组")

    caps = [k for k in ("apps", "mcpServers", "skills", "agents", "hooks") if data.get(k)] or [
        "appearance"
    ]
    if not isinstance(data.get("appearance"), str) and caps == ["appearance"]:
        err("至少要有一项能力：apps / mcpServers / skills / agents / hooks / appearance")
    ok(f"清单字段：{name} v{version} · {data.get('category')} · 能力 {', '.join(caps)}")

    check_icon(root, "icon", str(data.get("icon", "")))
    if data.get("darkIcon"):
        check_icon(root, "darkIcon", str(data["darkIcon"]))

    for entry in data.get("apps") or []:
        path = root / str(entry)
        if not path.is_file():
            err(f"apps 条目不存在：{entry}")
            continue
        try:
            app = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:  # noqa: PERF203
            err(f"{entry} 不是合法 JSON：{exc}")
            continue
        if set(app) - {"schemaVersion", "provider", "$schema"}:
            err(f"{entry} 只允许 schemaVersion/provider/$schema")
        if app.get("schemaVersion") != 1:
            err(f"{entry} schemaVersion 必须是 1")
        if not re.match(r"^[a-z0-9_-]{1,64}$", str(app.get("provider", ""))):
            err(f"{entry} provider 不合法")

    for entry in data.get("mcpServers") or []:
        path = root / str(entry)
        if not path.is_file():
            err(f"mcpServers 条目不存在：{entry}")
            continue
        try:
            mcp = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:  # noqa: PERF203
            err(f"{entry} 不是合法 JSON：{exc}")
            continue
        servers = mcp.get("mcpServers")
        if not isinstance(servers, dict) or not servers:
            err(f"{entry} 必须含非空 mcpServers 对象")
            continue
        for sname, spec in servers.items():
            if not NAME_RE.match(sname):
                err(f"{entry} 里 MCP 名不合法：{sname!r}")
            transport = spec.get("type")
            if transport not in {"stdio", "streamable-http", "sse"}:
                err(f"{sname}: type 必须是 stdio / streamable-http / sse")
            if transport == "stdio":
                cmd = str(spec.get("command", ""))
                if not cmd or "/" in cmd or "\\" in cmd:
                    err(f"{sname}: stdio 的 command 必须是不带分隔符的可执行名")
            elif transport in {"streamable-http", "sse"}:
                url = str(spec.get("url", ""))
                if not re.match(r"^https?://", url):
                    err(f"{sname}: {transport} 需要 http(s) URL")
            for bad in ("auth", "oauth", "refresh"):
                if bad in spec:
                    err(f"{sname}: 不允许字段 {bad}")

    for entry in data.get("agents") or []:
        rel = str(entry)
        path = root / rel
        if not re.match(r"^agents/[a-z][a-z0-9_-]*\.md$", rel):
            err(f"agents 条目路径不合法：{rel}")
        if not path.is_file():
            err(f"agents 条目不存在：{rel}")
            continue
        fm = parse_frontmatter(path.read_text(encoding="utf-8"))
        if fm is None:
            err(f"{rel} 缺 frontmatter")
            continue
        stem = Path(rel).stem
        if fm.get("name") != stem:
            err(f"{rel} frontmatter.name 必须等于 {stem}")
        if not fm.get("description"):
            err(f"{rel} frontmatter.description 不能为空")

    for entry in data.get("hooks") or []:
        rel = str(entry)
        path = root / rel
        if not path.is_file():
            err(f"hooks 条目不存在：{rel}")
            continue
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:  # noqa: PERF203
            err(f"{rel} 不是合法 JSON：{exc}")

    skills = data.get("skills") or []
    for entry in skills:
        rel = str(entry)
        m = re.match(r"^skills/([a-z][a-z0-9-]*)/SKILL\.md$", rel)
        if not m:
            err(f"skills 条目路径必须形如 skills/<name>/SKILL.md：{rel}")
            continue
        path = root / rel
        if not path.is_file():
            err(f"skills 条目不存在：{rel}")
            continue
        fm = parse_frontmatter(path.read_text(encoding="utf-8"))
        if fm is None:
            err(f"{rel} 缺 YAML frontmatter")
            continue
        if fm.get("name") != m.group(1):
            err(f"{rel} frontmatter.name 必须等于目录名 {m.group(1)}")
        desc = fm.get("description", "")
        if not desc or not desc.strip():
            err(f"{rel} frontmatter.description 不能为空")
        body_lines = path.read_text(encoding="utf-8").count("\n")
        ok(f"skill {m.group(1)}（{body_lines} 行，description {len(desc)} 字符）")
        for ref in set(re.findall(r"references/([a-z0-9_-]+\.md)", path.read_text(encoding="utf-8"))):
            if not (path.parent / "references" / ref).is_file():
                err(f"{rel} 引用了不存在的 references/{ref}")
    if not skills:
        warn("没有声明 skill")

    for key in ("scripts",):
        if key in data:
            warn(f"manifest 里的 {key} 不是 V1 字段，运行时会被忽略")
    unknown = set(data) - set(REQUIRED) - {"displayName", "darkIcon", "agents", "hooks", "$schema", "appearance"}
    if unknown:
        warn(f"清单含未记录字段（会被忽略）：{sorted(unknown)}")
    return data


def main() -> int:
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    root = (
        Path(arg).resolve()
        if arg
        else (Path(__file__).resolve().parent / "dolphinscheduler-operator")
    )
    if not root.is_dir():
        print(f"插件目录不存在：{root}", file=sys.stderr)
        return 1

    print(f"校验 MiniMax 本地插件：{root}")
    print("")
    check_manifest(root)
    check_paths(root)
    print("")
    if notes:
        print(f"{len(notes)} 条警告")
    if errors:
        for msg in errors:
            print(f"[FAIL] {msg}", file=sys.stderr)
        print(f"✗ {len(errors)} 个错误", file=sys.stderr)
        return 1
    print("✓ 全部检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
