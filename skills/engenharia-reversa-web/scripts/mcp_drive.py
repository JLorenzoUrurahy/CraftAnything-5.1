#!/usr/bin/env python3
"""Roda uma lista de ferramentas do Craft Anything numa única sessão do servidor MCP.

Cada chamada da CLI é um processo novo e perde o site aberto. O servidor MCP mantém uma
sessão só, então um web_site_open continua valendo para as ferramentas seguintes.

Uso:
  mcp_drive.py PASSOS.json PASTA_RESULTADOS -- [argumentos do servidor]
Exemplo:
  mcp_drive.py passos.json resultados -- --all-tools --allow-run --deep --project proj.cany

PASSOS.json é uma lista de {"name": "<ferramenta>", "arguments": {...}}.
Cada resposta é salva em PASTA_RESULTADOS/NN-<ferramenta>.json, e um resumo em _summary.json.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time


def find_cli():
    env = os.environ.get("CRAFT_ANYTHING_CLI")
    if env:
        return env
    found = shutil.which("craft-anything-cli")
    if found:
        return found
    return os.path.expanduser("~/.cargo/bin/craft-anything-cli")


def evidence_id(body):
    """O id da evidência, no formato normal ou no de resposta grande demais (over_limit)."""
    if not isinstance(body, dict):
        return None
    if isinstance(body.get("id"), str):
        return body["id"]
    rec = body.get("record")
    if isinstance(rec, dict) and isinstance(rec.get("evidence_id"), str):
        return rec["evidence_id"]
    return None


def brief(body):
    if not isinstance(body, dict):
        return str(body)[:200]
    if body.get("summary"):
        return str(body["summary"])[:300]
    err = body.get("error")
    if isinstance(err, dict) and err.get("message"):
        return "ERRO: " + str(err["message"])[:250]
    if body.get("message"):
        return str(body["message"])[:250]
    return json.dumps(body, ensure_ascii=False)[:200]


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    steps = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    server_args = [a for a in sys.argv[3:] if a != "--"]

    proc = subprocess.Popen([find_cli(), "mcp"] + server_args, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
    errs = []
    threading.Thread(target=lambda: errs.extend(l.rstrip() for l in proc.stderr), daemon=True).start()

    counter = [0]

    def send(method, params):
        counter[0] += 1
        msg = {"jsonrpc": "2.0", "id": counter[0], "method": method, "params": params}
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()
        while True:
            line = proc.stdout.readline()
            if not line:
                return {"error": {"message": "o servidor fechou a saída", "stderr": errs[-20:]}}
            try:
                m = json.loads(line)
            except json.JSONDecodeError:
                continue
            if m.get("id") == counter[0]:
                return m

    init = send("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                               "clientInfo": {"name": "craft-drive", "version": "1"}})
    if "error" in init:
        print("Falha ao iniciar o servidor MCP:", init["error"])
        sys.exit(1)
    proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
    proc.stdin.flush()

    summary = []
    for i, step in enumerate(steps, 1):
        name, args = step["name"], step.get("arguments", {})
        t0 = time.time()
        r = send("tools/call", {"name": name, "arguments": args})
        dt = round(time.time() - t0, 1)
        res = r.get("result", {}) if isinstance(r, dict) else {}
        is_err = bool(res.get("isError")) or "error" in r
        body = res.get("structuredContent")
        if body is None:
            raw = "\n".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")
            try:
                body = json.loads(raw)
            except Exception:
                body = raw or r.get("error")
        f = out / f"{i:02d}-{name}.json"
        f.write_text(json.dumps(body, indent=2, ensure_ascii=False), encoding="utf-8")
        ev = evidence_id(body)
        print(f"[{i:02d}] {'ERRO' if is_err else 'ok  '} {name} ({dt}s) -> {brief(body)}", flush=True)
        summary.append({"step": i, "tool": name, "error": is_err, "seconds": dt,
                        "evidence_id": ev, "file": str(f)})

    (out / "_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    try:
        proc.stdin.close()
        proc.wait(timeout=30)
    except Exception:
        proc.kill()
    noise = [e for e in errs if "--allow-run is set" not in e]
    if noise:
        print("== stderr do servidor (últimas linhas):")
        for e in noise[-10:]:
            print("   ", e)


if __name__ == "__main__":
    main()
