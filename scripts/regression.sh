#!/usr/bin/env bash
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="$REPO/.venv/bin/python"
cd "$REPO"
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
PASS=0; FAIL=0
_ok() { echo -e "  ${GREEN}✓${NC}  $1"; ((PASS++)); }
_fail() { echo -e "  ${RED}✗${NC}  $1"; ((FAIL++)); }
_section() { echo -e "\n${CYAN}━━━  $1  ━━━${NC}"; }
echo -e "\n${CYAN}  agentobserve — Regression Suite${NC}\n"

_section "1. pytest"
OUT=$("$PYTHON" -m pytest tests/ -q --tb=short 2>&1 || true)
SUM=$(echo "$OUT" | grep -E "passed|failed" | tail -1)
if echo "$SUM" | grep -q "failed"; then
    _fail "pytest: $SUM"
elif echo "$SUM" | grep -q "passed"; then
    _ok "pytest: $SUM"
else
    _fail "pytest: no results"
fi

_section "2. Exports"
RES=$("$PYTHON" -c "import sys; sys.path.insert(0,'src'); import agentobserve; missing=[x for x in agentobserve.__all__ if getattr(agentobserve,x,None) is None]; print('MISSING:'+','.join(missing)) if missing else print(f'OK:{len(agentobserve.__all__)} symbols')" 2>/dev/null)
echo "$RES" | grep -q "^OK:" && _ok "All exports resolve ($(echo "$RES" | cut -d: -f2))" || _fail "Missing: $RES"

_section "3. Collector instantiates"
"$PYTHON" -c "from agentobserve.collector import Collector; c=Collector(); print('OK')" 2>/dev/null && _ok "Collector instantiates" || _fail "Collector failed"

_section "4. Snapshot has fields"
"$PYTHON" -c "from agentobserve.snapshot import Snapshot; s=Snapshot(); assert hasattr(s,'agent_count'); assert hasattr(s,'block_rate'); print('OK')" 2>/dev/null && _ok "Snapshot fields OK" || _fail "Snapshot fields missing"

_section "5. Version"
PV=$(grep '^version = ' pyproject.toml | sed 's/version = "\(.*\)"/\1/')
IV=$("$PYTHON" -c "import sys; sys.path.insert(0,'src'); import agentobserve; print(agentobserve.__version__)" 2>/dev/null)
[ "$PV" = "$IV" ] && _ok "Version consistent: $PV" || _fail "Mismatch: pyproject=$PV vs __version__=$IV"

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
[ "$FAIL" -eq 0 ] && echo -e "  ${GREEN}✓ ALL PASSED${NC}  ($PASS passed)" && echo "  Safe to push." || echo -e "  ${RED}✗ FAILURES${NC}  ($PASS passed, $FAIL failed)"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
[ "$FAIL" -eq 0 ]
