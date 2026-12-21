set -eu
export SPEC_SLICES_URL=${SPEC_SLICES_URL:-http://127.0.0.1:8080}
package=$(realpath "$1")
lab=$(mktemp -d)
cd "$lab"
unzip -q "$package" -d extension
(cd extension
python3 -m unittest discover -s tests
python3 tests/corpus.py
python3 tests/portability.py
sh tests/matrix.sh > "$lab/matrix.log"
grep 'registered eight' "$lab/matrix.log")
specify init demo --integration codex --ignore-agent-tools --non-interactive > init.log
cd demo
specify extension add --dev "$lab/extension" > ../install.log
specify extension info spec-slices | head -10
mkdir -p specs/001-demo
printf '# Loan policy\n\nFR-001 Keep records for ten days.\n' > specs/001-demo/spec.md
SLICES=.specify/extensions/spec-slices/scripts/slices.py
python3 "$SLICES" --review > ../menu.json
cat ../menu.json
id=$(python3 -c 'import json;print(json.load(open("../menu.json"))["review_id"])')
page=$(python3 "$SLICES" --map FR-001 --review-id "$id" | python3 -c 'import json,sys;print(json.load(sys.stdin)["pages"][0])')
python3 "$SLICES" --page "$page" --review-id "$id" | grep 'FR-001 Keep records for ten days.'
python3 "$SLICES" --status --review-id "$id"
specify extension remove spec-slices --force > ../remove.log
test ! -e "$SLICES"
echo "Package verified"
