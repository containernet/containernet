#!/bin/bash
# examples/test/conftest.py runs mn -c after the teardown of a failed example test and after an error in a class or module fixture
. "$CHECKS/lib.sh"
trap clean_mn EXIT
# Each directory: conftest.py of examples/test, test_a.py adds the OVS bridge
# cnchk11 and then fails or raises; test_b_check.py asserts that the bridge is gone.
check='import subprocess, unittest
class testNoBridge( unittest.TestCase ):
    def testNoBridge( self ):
        brs = subprocess.check_output( [ "ovs-vsctl", "list-br" ] ).decode()
        self.assertEqual( brs, "", "bridges left: %r" % brs )'
add='subprocess.check_call( [ "ovs-vsctl", "add-br", "cnchk11", "--", "br-set-external-id", "cnchk11", "containernet", "1" ] )'
mk() {   # <dir> <body of test_a.py>
    mkdir -p "$CHECK_DIR/$1"
    cp "$D/examples/test/conftest.py" "$CHECK_DIR/$1/"
    printf 'import subprocess, unittest\n%s\n' "$2" > "$CHECK_DIR/$1/test_a.py"
    printf '%s\n' "$check" > "$CHECK_DIR/$1/test_b_check.py"
}
mk method "class testFails( unittest.TestCase ):
    def tearDown( self ):
        rc = subprocess.call( [ 'ovs-vsctl', 'br-exists', 'cnchk11' ] )
        open( '$CHECK_DIR/teardown.txt', 'w' ).write( 'bridge in tearDown: %s' % ( 'yes' if rc == 0 else 'no' ) )
    def testFails( self ):
        $add
        self.fail( 'failure after add-br' )"
mk setupclass "class testA( unittest.TestCase ):
    @classmethod
    def setUpClass( cls ):
        $add
        raise Exception( 'setUpClass error' )
    def testNothing( self ):
        pass"
mk teardownclass "class testA( unittest.TestCase ):
    @classmethod
    def tearDownClass( cls ):
        $add
        raise Exception( 'tearDownClass error' )
    def testNothing( self ):
        pass"
mk setupmodule "def setUpModule():
    $add
    raise Exception( 'setUpModule error' )
class testA( unittest.TestCase ):
    def testNothing( self ):
        pass"
mk teardownmodule "def tearDownModule():
    $add
    raise Exception( 'tearDownModule error' )
class testA( unittest.TestCase ):
    def testNothing( self ):
        pass"
r=0
for t in method setupclass teardownclass setupmodule teardownmodule; do
    # pytest with conftest.py of examples/test, as for the example tests
    out=$(cd "$CHECK_DIR" && root env PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -v -p no:cacheprovider "$t" 2>&1)
    line=$(echo "$out" | grep -E 'test_b_check\.py::testNoBridge::testNoBridge ')
    echo "$t: ${line:-no result line of testNoBridge}"
    if ! echo "$line" | grep -q ' PASSED'; then
        echo "$out" | tail -n 25; r=1
    fi
done
echo "$(cat "$CHECK_DIR/teardown.txt" 2>/dev/null || echo 'tearDown did not run')"
[ $r = 0 ] || fail "conftest.py left the bridge of a failed test or fixture (output above)"
grep -q 'bridge in tearDown: yes' "$CHECK_DIR/teardown.txt" ||
    fail "the cleanup ran before tearDown() of the failed test"
pass "the bridge stayed until tearDown() and was gone before the next test in all 5 cases"
