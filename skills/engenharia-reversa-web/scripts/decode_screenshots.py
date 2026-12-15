#!/usr/bin/env python3
"""Converte as respostas de web_page_screenshot_take em arquivos PNG.

A imagem vem em base64 dentro de result.screenshot.base64. O nome do arquivo usa a página
aberta no web_site_open imediatamente anterior, quando ela existe.

Uso: decode_screenshots.py PASTA_RESULTADOS PASTA_SAIDA
"""
import base64
import json
import pathlib
import sys


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    res_dir, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    last_page = "pagina"
    for f in sorted(res_dir.glob("*.json")):
        if f.name.startswith("_"):
            continue
        try:
            body = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        r = body.get("result") if isinstance(body, dict) else None
        if not isinstance(r, dict):
            continue
        if f.name.endswith("web_site_open.json") and r.get("url"):
            path = r["url"].split("://", 1)[-1].split("?", 1)[0].strip("/").split("/", 1)
            last_page = path[1] if len(path) > 1 and path[1] else "home"
        shot = r.get("screenshot")
        if isinstance(shot, dict) and shot.get("base64"):
            name = "".join(c if c.isalnum() else "-" for c in last_page)[:50]
            dest = out / f"{f.name.split('-', 1)[0]}-{name}.png"
            dest.write_bytes(base64.b64decode(shot["base64"]))
            print(dest)


if __name__ == "__main__":
    main()
