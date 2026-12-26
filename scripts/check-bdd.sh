#!/bin/sh
set -eu
archive=$(realpath "$1")
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
cd "$build"
tar -xzf "$archive"
node package/extension/bdd/init.mjs
if node package/extension/bdd/init.mjs 2>/dev/null; then exit 1; fi
mkdir specs
cat > specs/demo.feature <<'FEATURE'
# language: pt
Funcionalidade: Consulta
  @US1-C01
  Esquema do Cenário: Livro <livro>
    Dado que estou na página "/"
    Quando preencho o campo "Livro" com "<livro>"
    E aciono o botão "Consultar"
    Então devo ver o texto "<livro>"
    Exemplos:
      | livro |
      | A     |
      | B     |
FEATURE
cd acceptance
npm ci --ignore-scripts --no-fund --no-audit
npm run check
cat > server.cjs <<'JS'
const server = require('node:http').createServer((req,res)=>{
  res.setHeader('Content-Type','text/html')
  res.end('<label>Livro<input id="book"></label><button onclick="document.querySelector(\'p\').textContent=document.querySelector(\'input\').value">Consultar</button><p></p>')
})
server.listen(0,'127.0.0.1',()=>require('node:fs').writeFileSync('port',String(server.address().port)))
JS
node server.cjs &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; rm -rf "$build"' EXIT
for i in 1 2 3 4 5; do [ ! -f port ] || break; sleep 1; done
BDD_BASE_URL=http://127.0.0.1:$(cat port) npm test
node -e 'const r=require("./results.json");if(r.stats.expected!==4 || r.stats.skipped || r.stats.unexpected)process.exit(1)'
node -e 'const r=require("./results.json");const a=JSON.stringify(r).match(/"contentType":"image\/png"/g);if(a?.length!==20)throw Error("Expected 20 PNGs, got "+a?.length)'
sed -i 's/devo ver o texto/passo desconhecido/' ../specs/demo.feature
if npm run check >missing.log 2>&1; then exit 1; fi
grep -q 'Missing step definitions' missing.log
