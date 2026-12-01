#!/usr/bin/env python3
"""Extrai todos os links de um HTML salvo, sem o limite das capturas do Craft Anything.

As capturas param em 400 links e 900 itens de layout. Em páginas longas (catálogos, listas)
a contagem sai errada. Este script lê o HTML completo.

Uso:
  extract_links.py PAGINA.html URL_BASE PASTA_SAIDA
Gera:
  links.csv          texto e endereço de cada link (sem repetir o mesmo par)
  hosts.csv          quantos links apontam para cada domínio
  github-repos.txt   repositórios do GitHub citados
"""
import collections
import csv
import html
import pathlib
import re
import sys
from urllib.parse import urljoin, urlparse


def clean(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", s)).strip()


def main():
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(2)
    src = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
    base = sys.argv[2]
    out = pathlib.Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)

    seen, links = set(), []
    for m in re.finditer(r"<a\b[^>]*?href=\"([^\"]+)\"[^>]*>(.*?)</a>", src, re.S | re.I):
        href = urljoin(base, html.unescape(m.group(1)))
        text = re.sub(r"\s+", " ", clean(m.group(2)))
        if (text, href) in seen:
            continue
        seen.add((text, href))
        links.append((text, href))

    with (out / "links.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["texto", "href"])
        w.writerows(links)

    hosts = collections.Counter(urlparse(h).netloc or "(sem host)" for _, h in links)
    with (out / "hosts.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["host", "links"])
        w.writerows(hosts.most_common())

    repos = sorted(set(re.findall(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", src)))
    (out / "github-repos.txt").write_text("\n".join(repos) + ("\n" if repos else ""), encoding="utf-8")

    anchors = len(re.findall(r"<a\b", src, re.I))
    print(f"<a> no HTML: {anchors} · links únicos: {len(links)} · "
          f"hosts: {len(hosts)} · repositórios GitHub: {len(repos)}")
    for h, c in hosts.most_common(8):
        print(f"  {c:5}  {h}")


if __name__ == "__main__":
    main()
