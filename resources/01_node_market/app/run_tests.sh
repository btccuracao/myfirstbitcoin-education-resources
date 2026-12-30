#!/bin/zsh
# Runs every Node Market test. Uses temporary databases only: the real data and the running app are not touched.
#   ./run_tests.sh
cd "$(dirname "$0")"
fail=0
echo "== syntax";            python3 -m py_compile server.py make_codes.py && node --check static/app.js && echo "ok" || fail=1
echo "== server (python)";   python3 tests/test_server.py || fail=1
echo "== front end (node)";  node --test tests/test_frontend.mjs || fail=1
if [[ $fail == 0 ]]; then echo "\nALL TESTS PASSED"; else echo "\nSOME TESTS FAILED"; fi
exit $fail
