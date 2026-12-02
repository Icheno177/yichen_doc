"""Inventory local report inputs or review reader-facing prose. Never edits inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

ROUTES = {
    "industry": "行业研究", "ma_valuation": "并购估值",
    "strategy": "企业战略", "new_business": "新业务可行性",
}
RULES = {
    "内部待办": r"待(?:补充|完善|核实|确认)|请(?:您|委托方|用户)?(?:补充|确认)|建议后续核实",
    "泛化限定": r"在现有资料条件下|就目前而言|或有一定风险|可能存在(?:一定)?偏差|仅供参考",
    "模板化对照": r"(?:并非|不是)[^。！？\n]{1,65}?(?:而是|而在于)|不仅[^。！？\n]{1,65}?更是",
    "制作说明": r"作为(?:一个)?AI|本文由AI生成|旧稿未改|修订另存新版本",
}
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def inventory(root, route):
    if not root.is_dir():
        raise ValueError(f"资料目录不可读：{root}")
    files = []

    def reading_error(error):
        raise error

    for folder, dirs, names in os.walk(root, onerror=reading_error):
        dirs[:] = sorted(d for d in dirs if d != ".git" and not
                         (Path(folder, d).is_symlink() or os.path.realpath(Path(folder, d)) !=
                          os.path.abspath(Path(folder, d))))
        for name in sorted(names):
            path = Path(folder, name)
            if name.startswith("~$") or path.is_symlink() or not path.is_file():
                continue
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            files.append({"path": path.relative_to(root).as_posix(), "bytes": path.stat().st_size,
                          "sha256": digest})
    if not files:
        raise ValueError("资料目录内没有可登记的文件")
    return {"scope": "internal_source_inventory", "route": route, "report": ROUTES[route],
            "files": files}


def paragraphs(path):
    if path.suffix.lower() in {".md", ".txt"}:
        for i, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            yield f"line {i}", line
        return
    if path.suffix.lower() != ".docx":
        raise ValueError("请选择 DOCX 或 UTF-8 编码的 TXT、Markdown 正文")
    with ZipFile(path) as archive:
        archive.getinfo("word/document.xml")
        for name in archive.namelist():
            if not re.fullmatch(r"word/(document|header\d+|footer\d+|footnotes|endnotes)\.xml", name):
                continue
            root = ET.fromstring(archive.read(name))
            for i, paragraph in enumerate(root.iter(WORD + "p"), 1):
                yield f"{name} ¶{i}", "".join(t.text or "" for t in paragraph.iter(WORD + "t"))


def review(path):
    findings = []
    count = 0
    for location, text in paragraphs(path):
        if text.strip():
            count += 1
        for rule, pattern in RULES.items():
            for match in re.finditer(pattern, text):
                findings.append({"location": location, "rule": rule, "match": match.group()})
    if not count:
        raise ValueError("无可检查文字；扫描图和图片文字需要独立阅读")
    return {"scope": "prose_screen_only", "file": path.name, "text_blocks": count,
            "review_matches": findings}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    intake = commands.add_parser("intake")
    intake.add_argument("route", choices=ROUTES)
    intake.add_argument("folder", type=Path)
    prose = commands.add_parser("prose")
    prose.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "intake":
            result = inventory(args.folder.resolve(), args.route)
        else:
            result = review(args.file)
    except (OSError, ValueError, BadZipFile, ET.ParseError, KeyError) as error:
        print(str(error), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result.get("review_matches")))


if __name__ == "__main__":
    raise SystemExit(main())
