# Executable acceptance

Use Node 24 and run npm ci here. Install browsers with npx playwright install chromium firefox.
Write Portuguese Gherkin under specs/ in the parent project. Read steps/web.ts and
project domain definitions before authoring. Use # language: pt, unique @US1-C01 style
scenario tags, quoted parameters, one action or assertion per step and Examples
for equivalent inputs. Never put CSS, secrets or implementation code in features.
Keep the approved business intent. If a capability is missing add one reusable
domain definition under steps/ and document its fixture requirements.
Never generate scenario-specific scripts or edit generated .spec files.

Run npm run check before execution. Set BDD_BASE_URL to an isolated test app,
provide disposable data per scenario, then run npm test. Check results.json and
playwright-report/index.html for every example and browser. Step PNGs are attached
to Playwright steps. A filtered run or missing evidence cannot grant acceptance.
Keep project-specific reporting, privacy and quality gates.
