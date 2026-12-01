"""
pytest setup of the example tests: they run as root, mn -c runs before the
first test and after each test that failed or had a fixture error, and the
mark slow names the tests that take more than about 30 seconds

sudo env PATH="$PATH" pytest -v examples/test        # all example tests
sudo env PATH="$PATH" pytest -m 'not slow' examples/test
"""

import os

import pytest
from mininet.clean import cleanup


def pytest_configure( config ):
    config.addinivalue_line( 'markers',
                             'slow: the test takes more than about 30 seconds' )


@pytest.fixture( scope='session', autouse=True )
def cleanFirst():
    "Clean up before the first example test"
    if os.getuid() != 0:
        pytest.exit( 'the example tests must run as root', returncode=1 )
    cleanup()


@pytest.hookimpl( hookwrapper=True )
def pytest_runtest_makereport( item, call ):
    """Clean up after the teardown of a test that failed, so that the
       teardown still sees the network of the test"""
    report = ( yield ).get_result()
    item.mnFailed = getattr( item, 'mnFailed', False ) or report.failed
    if call.when == 'teardown' and item.mnFailed:
        cleanup()
