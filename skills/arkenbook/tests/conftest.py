"""Põe a pasta scripts/ no caminho de importação, para os testes importarem os módulos do motor, e pula
com o motivo, em vez de falhar, os testes marcados `pdf` quando falta Node, Playwright ou o Chromium."""
import functools
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

_CONFERE_CHROMIUM = ("const {chromium} = require('playwright');"
                     "require('fs').accessSync(process.env.PLAYWRIGHT_CHROMIUM || chromium.executablePath());")


@functools.lru_cache(maxsize=1)
def motivo_sem_impressao() -> str | None:
    """None se dá para imprimir aqui; senão, por que não. Procura como o motor procura."""
    import imprimir
    if not shutil.which("node"):
        return "o Node não está instalado"
    try:
        resultado = subprocess.run(["node", "-e", _CONFERE_CHROMIUM], capture_output=True, text=True,
                                   timeout=60, check=False, env=imprimir._ambiente_do_node())
    except (OSError, subprocess.SubprocessError) as erro:
        return f"o Node não rodou ({erro.__class__.__name__})"
    if resultado.returncode != 0:
        return f"o Playwright ou o Chromium dele não estão instalados ({imprimir._explicar_falha(1, resultado.stderr)})"
    return None


def pytest_configure(config):
    config.addinivalue_line("markers", "pdf: imprime um PDF de verdade (precisa de Node, Playwright e Chromium)")


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    if item.get_closest_marker("pdf"):
        motivo = motivo_sem_impressao()
        if motivo:
            pytest.skip(f"sem impressão nesta máquina: {motivo}")
