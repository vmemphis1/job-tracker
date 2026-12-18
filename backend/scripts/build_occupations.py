"""Convert ABS OSCA 2024 v1.0 index workbook to a small offline title index."""
import json
import sys
from pathlib import Path

import openpyxl

groups = {}
with open(sys.argv[1], "rb") as stream:
    book = openpyxl.load_workbook(stream, read_only=True)
    for code, title, kind, *_ in book["Table 1"].iter_rows(min_row=6, values_only=True):
        if not isinstance(code, int):
            continue
        group = groups.setdefault(code, {"titles": [], "specialisations": []})
        if kind == "Principal Title":
            group["titles"].insert(0, title)
        elif kind == "Alternative Title":
            group["titles"].append(title)
        else:
            group["specialisations"].append(title)
    book.close()

assert len(groups) == 1156 and all(g["titles"] for g in groups.values())
target = Path(__file__).resolve().parents[1] / "app" / "osca.json"
target.write_text("{\n" + ",\n".join(
    f'  "{code}": {json.dumps(group, ensure_ascii=False)}' for code, group in sorted(groups.items())
) + "\n}\n", encoding="utf-8")
