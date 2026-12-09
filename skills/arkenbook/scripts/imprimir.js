// Imprime um arquivo HTML em PDF pelo Chromium do Playwright.
// Uso: node imprimir.js <html> <pdf>
// O HTML é dado, não programa: scripts desligados e nenhuma requisição de rede.
const { chromium } = require('playwright');
const { pathToFileURL } = require('url');
const path = require('path');

async function main() {
  const [html, pdf] = process.argv.slice(2);
  if (!html || !pdf) {
    throw new Error('uso: node imprimir.js <html> <pdf>');
  }
  const opcoes = {};
  if (process.env.PLAYWRIGHT_CHROMIUM) {
    opcoes.executablePath = process.env.PLAYWRIGHT_CHROMIUM;
  }
  const navegador = await chromium.launch(opcoes);
  try {
    const contexto = await navegador.newContext({ javaScriptEnabled: false });
    // Só arquivo local, data: e about: passam; tudo o mais é cancelado antes de sair da máquina.
    await contexto.route('**/*', (rota) => {
      const url = rota.request().url();
      if (/^(file|data|about):/i.test(url)) {
        return rota.continue();
      }
      return rota.abort();
    });
    const pagina = await contexto.newPage();
    await pagina.goto(pathToFileURL(path.resolve(html)).href);
    await pagina.emulateMedia({ media: 'print' });
    await pagina.pdf({ path: pdf, preferCSSPageSize: true, printBackground: true });
  } finally {
    await navegador.close();
  }
}

main().catch((erro) => {
  process.stderr.write(String((erro && erro.stack) || erro) + '\n');
  process.exit(1);
});
