def pytest_configure( config ):
    "Register the marks of test_checks.py"
    config.addinivalue_line( 'markers', 'slow: a check that takes more than 5 minutes' )
