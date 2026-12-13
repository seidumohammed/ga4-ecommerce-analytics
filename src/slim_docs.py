"""Make the static dbt docs page load faster.

    python src/slim_docs.py target/static_index.html docs/lineage

dbt writes one large HTML file, and a browser shows nothing until all of it has arrived. slim() splits it into a
small page with a loading message and one script file. It also leaves out what readers never see:

- the source code of macros that come with dbt itself (the page does not list them; the names are kept)
- source maps of the page's own style sheets
- the usage tracker, which would otherwise be fetched from another server, and the anonymous dbt user id
"""
import hashlib
import json
import sys
from pathlib import Path

SCRIPT_NAME = "dbt-docs.js"
LOADING = '<p style="font:16px/1.5 system-ui,sans-serif;text-align:center;margin-top:30vh;color:#4a5568">Loading the model documentation…</p>'


def _once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise SystemExit(f"dbt docs layout has changed: found {text.count(old)} times: {old[:60]}")
    return text.replace(old, new)


def _slim_manifest(text: str) -> str:
    start = text.index('{manifest:{"metadata"') + len("{manifest:")
    manifest, end = json.JSONDecoder().raw_decode(text, start)
    manifest["metadata"] |= {"send_anonymous_usage_stats": False, "user_id": None}
    project = manifest["metadata"]["project_name"]
    for macro in manifest["macros"].values():
        if macro["package_name"] != project:
            macro.update(macro_sql="", description="", arguments=[], depends_on={"macros": []})
    return text[:start] + json.dumps(manifest, separators=(",", ":")) + text[end:]


def _drop_source_maps(text: str) -> str:
    marker = ",{version:3,sources:["
    while (start := text.find(marker)) != -1:
        at, depth, quote = start + 1, 0, ""
        while True:
            c = text[at]
            if quote:
                if c == "\\":
                    at += 1
                elif c == quote:
                    quote = ""
            elif c in "\"'`":
                quote = c
            elif c in "{[":
                depth += 1
            elif c in "}]":
                depth -= 1
                if depth == 0:
                    break
            at += 1
        text = text[:start] + text[at + 1 :]
    return text


def slim(html: str) -> tuple[str, str]:
    """Return the page and its script."""
    opening, closing = '<script defer="defer">', "</script></head>"
    start, end = html.index(opening), html.index(closing)
    script = _drop_source_maps(_slim_manifest(html[start + len(opening) : end]))
    version = hashlib.sha256(script.encode("utf-8")).hexdigest()[:8]
    page = html[:start] + f'<script defer src="{SCRIPT_NAME}?v={version}"></script></head>' + html[end + len(closing) :]
    return _once(page, "<div ui-view></div>", f"<div ui-view>{LOADING}</div>"), script


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python src/slim_docs.py <static_index.html> <output folder>")
    page, script = slim(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page, encoding="utf-8", newline="\n")
    (out / SCRIPT_NAME).write_text(script, encoding="utf-8", newline="\n")
    print(f"Wrote {out / 'index.html'} and {SCRIPT_NAME} ({len(script) / 1e6:.2f} MB)")
