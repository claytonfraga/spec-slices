import { mkdirSync, copyFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const dest = join(process.cwd(), 'acceptance')
mkdirSync(dest)
mkdirSync(join(dest, 'steps'))
for (const file of ['package.json', 'lock.json', 'playwright.config.ts', 'steps/web.ts', 'README.md']) {
  copyFileSync(new URL(file, import.meta.url), join(dest, file === 'lock.json' ? 'package-lock.json' : file))
}
writeFileSync(join(dest, '.gitignore'), 'node_modules/\n.features-gen/\nplaywright-report/\ntest-results/\nresults.json\n')
console.log('Read acceptance/README.md. Run npm ci in acceptance/.')
