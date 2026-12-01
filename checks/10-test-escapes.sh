#!/bin/bash
# The example tests compile with warnings as errors: no invalid escape sequence
. "$CHECKS/lib.sh"
# Python 3.12+ warns with SyntaxWarning, 3.10/3.11 with DeprecationWarning.
# -W error turns both into a SyntaxError of compile().
files=(examples/test/*.py)
echo "$(python3 -V), ${#files[@]} files"
out=$(python3 -W error -c '
import sys
bad = 0
for f in sys.argv[ 1: ]:
    try:
        with open( f, encoding="utf-8" ) as src:
            compile( src.read(), f, "exec" )
    except SyntaxError as e:
        bad += 1
        print( "%s:%s: %s" % ( f, e.lineno, e.msg ) )
print( "files with a compile warning: %d" % bad )
sys.exit( 1 if bad else 0 )
' "${files[@]}" 2>&1) || { echo "$out"; fail "a test file has an invalid escape sequence (lines above)"; }
echo "$out"
# -W error does not stop for a warning of the script itself, for example an unclosed file
[[ $out != *Warning* ]] || fail "the compile step printed a warning (lines above)"
pass "all ${#files[@]} files compile with -W error"
