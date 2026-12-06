from asr.execution.pytest_runner import ASSERTION, EXCEPTION, TEST_ERROR, classify_message, parse_junit

XML = """<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest" tests="4">
<testcase classname="tests.test_x.TestA" name="test_ok[asyncio]" time="0.01"/>
<testcase classname="tests.test_x.TestA" name="test_bad[trio]" time="0.02"><failure message="AssertionError: directory leaked&#10;assert not True">tb</failure></testcase>
<testcase classname="tests.test_x" name="test_err" time="0.0"><failure message="NameError: name 'foo' is not defined">tb</failure></testcase>
<testcase classname="tests.test_x" name="test_skip" time="0.0"><skipped message="no uvloop"/></testcase>
</testsuite></testsuites>"""


def test_parse_junit(tmp_path):
    p = tmp_path / "junit.xml"
    p.write_text(XML)
    outcomes, coll = parse_junit(p)
    assert not coll
    by = {o.nodeid: o for o in outcomes}
    assert by["tests/test_x.py::TestA::test_ok[asyncio]"].outcome == "passed"
    assert by["tests/test_x.py::TestA::test_bad[trio]"].kind == ASSERTION
    assert by["tests/test_x.py::test_err"].kind == TEST_ERROR
    assert by["tests/test_x.py::test_skip"].outcome == "skipped"


def test_classify():
    assert classify_message("Failed: DID NOT RAISE <class 'Cancelled'>") == ASSERTION
    assert classify_message("FileNotFoundError: [Errno 2]") == EXCEPTION
    assert classify_message("E       fixture 'foo' not found") == TEST_ERROR
