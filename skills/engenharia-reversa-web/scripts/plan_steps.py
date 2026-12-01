#!/usr/bin/env python3
"""Gera as listas de passos para mcp_drive.py.

Subcomandos:
  clean  URL PASTA_ANALISE           -> passos clean room (abrir, capturar, estados)
  deep   URL PASTA_ANALISE           -> passos Deep (abrir, JS, módulos, WebMCP, inspeção com scripts)
  routes URL PASTA_ANALISE CAMINHO…  -> visita outras páginas (/pricing, /live…) com inspeção e screenshot
  save   PASTA_RESULTADOS SAIDA      -> salva os scripts de cada inspeção (web_page_show) encontrada

Imprime o JSON na saída padrão. Cria as pastas-pai que as ferramentas exigem
(web_site_capture e afins só aceitam uma pasta nova dentro de uma pasta que já existe).
"""
import json
import pathlib
import sys
from urllib.parse import urljoin


def open_step(url, settle=4000):
    return {"name": "web_site_open",
            "arguments": {"url": url, "width": 1440, "height": 900, "settle_ms": settle}}


def page_show(watch=6000, scripts=True):
    return {"name": "web_page_show",
            "arguments": {"watch_ms": watch, "with_script_text": scripts, "with_console_text": True,
                          "with_body_outlines": True, "with_storage_names": True,
                          "with_websocket_outlines": True}}


def clean(url, base):
    base = pathlib.Path(base).resolve()
    (base / "cleanroom").mkdir(parents=True, exist_ok=True)
    return [
        open_step(url),
        {"name": "web_site_capture", "arguments": {
            "output_directory": str(base / "cleanroom" / "capture"),
            "widths": [1440, 390], "include_html": True, "max_height": 20000}},
        {"name": "web_page_states_capture", "arguments": {
            "output_directory": str(base / "cleanroom" / "states"), "max_states": 8, "width": 1440}},
    ]


def deep(url, base):
    pathlib.Path(base).mkdir(parents=True, exist_ok=True)
    return [
        open_step(url),
        {"name": "web_page_js_analyze", "arguments": {"load_source_maps": True, "watch_ms": 4000, "limit": 300}},
        {"name": "web_modules_trace", "arguments": {"watch_ms": 3000, "limit": 300}},
        {"name": "web_mcp_tools_list", "arguments": {"watch_ms": 3000}},
        page_show(),
    ]


def routes(url, base, paths):
    pathlib.Path(base).mkdir(parents=True, exist_ok=True)
    steps = []
    for p in paths:
        steps.append(open_step(urljoin(url, p), settle=5000))
        steps.append(page_show(watch=4000))
        steps.append({"name": "web_page_screenshot_take", "arguments": {}})
    return steps


def evidence_id(body):
    if not isinstance(body, dict):
        return None
    if isinstance(body.get("id"), str):
        return body["id"]
    rec = body.get("record")
    if isinstance(rec, dict):
        return rec.get("evidence_id")
    return None


def page_label(body, n):
    res = body.get("result") if isinstance(body, dict) else None
    origin = (res or {}).get("origin") or ""
    tail = origin.split("://", 1)[-1].split("?", 1)[0].strip("/").split("/", 1)
    name = tail[1] if len(tail) > 1 and tail[1] else "home"
    return f"{n:02d}-" + "".join(c if c.isalnum() else "-" for c in name)[:40]


def save(results_dir, out_dir):
    out = pathlib.Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    steps = []
    for f in sorted(pathlib.Path(results_dir).glob("*-web_page_show.json")):
        body = json.loads(f.read_text(encoding="utf-8"))
        ev = evidence_id(body)
        if not ev:
            continue
        n = int(f.name.split("-", 1)[0])
        steps.append({"name": "web_scripts_save", "arguments": {
            "capture": {"kind": "saved", "evidence_id": ev},
            "output_directory": str(out / page_label(body, n)),
            "max_scripts": 300, "max_bytes": 80000000}})
    return steps


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(2)
    cmd = sys.argv[1]
    if cmd == "clean":
        steps = clean(sys.argv[2], sys.argv[3])
    elif cmd == "deep":
        steps = deep(sys.argv[2], sys.argv[3])
    elif cmd == "routes":
        steps = routes(sys.argv[2], sys.argv[3], sys.argv[4:])
    elif cmd == "save":
        steps = save(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
        sys.exit(2)
    print(json.dumps(steps, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
