import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT.parents[1] / "openapi.json"

pytestmark = pytest.mark.skipif(not SPEC.exists(), reason="runs inside the repository, next to openapi.json")


@pytest.fixture(scope="module")
def check():
    sys.path.insert(0, str(ROOT / "tools"))
    spec = importlib.util.spec_from_file_location("check_spec", ROOT / "tools" / "check_spec.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def base():
    return json.loads(SPEC.read_text())


def body(spec, method):
    ref = spec["paths"][f"/{method}"]["post"]["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    return spec["components"]["schemas"][ref.rsplit("/", 1)[-1]]


def test_the_same_spec_is_in_sync(check, base):
    assert check.verdict(base, copy.deepcopy(base)) == ("in sync", [])


def test_a_reworded_description_is_wording_only(check, base):
    live = copy.deepcopy(base)
    live["paths"]["/withdraw"]["post"]["description"] = "Reworded."
    body(live, "createInvoice")["properties"]["description"]["description"] = "Reworded too."
    assert check.verdict(base, live) == ("wording only", [])


def test_a_new_optional_argument_is_reported(check, base):
    live = copy.deepcopy(base)
    body(live, "transfer")["properties"]["memo_tag"] = {"type": "string"}
    state, lines = check.verdict(base, live)
    assert state == "methods changed"
    assert lines == ["+ transfer: new optional argument memo_tag"]


def test_breaking_changes_are_marked(check, base):
    live = copy.deepcopy(base)
    transfer = body(live, "transfer")
    del transfer["properties"]["comment"]
    transfer["required"] = list(transfer["required"]) + ["payload"]
    transfer["properties"]["network"] = {"type": "string"}
    transfer["required"].append("network")
    del live["paths"]["/getStats"]
    live["paths"]["/getRefunds"] = copy.deepcopy(base["paths"]["/getChecks"])
    live["paths"]["/getRefunds"]["get"]["operationId"] = "getRefunds"
    state, lines = check.verdict(base, live)
    assert state == "methods changed"
    assert lines == [
        "+ getRefunds: new method",
        "- getStats: method removed (BREAKING)",
        "! transfer: new REQUIRED argument network (BREAKING)",
        "- transfer: argument comment removed (BREAKING)",
        "! transfer: argument payload became required (BREAKING)",
    ]


def test_cli_exit_codes_and_update(check, base, tmp_path, monkeypatch, capsys):
    same = tmp_path / "same.json"
    same.write_text(SPEC.read_text())
    assert check.main(["--spec-file", str(same)]) == 0

    reworded = copy.deepcopy(base)
    reworded["paths"]["/withdraw"]["post"]["description"] = "Reworded."
    wording = tmp_path / "wording.json"
    wording.write_text(json.dumps(reworded))
    assert check.main(["--spec-file", str(wording)]) == 0
    assert check.main(["--spec-file", str(wording), "--strict"]) == 1

    changed = copy.deepcopy(base)
    body(changed, "transfer")["properties"]["memo_tag"] = {"type": "string"}
    methods = tmp_path / "methods.json"
    methods.write_text(json.dumps(changed))
    assert check.main(["--spec-file", str(methods)]) == 1
    assert "new optional argument memo_tag" in capsys.readouterr().out

    spec_copy, target = tmp_path / "openapi.json", tmp_path / "_methods.py"
    spec_copy.write_text(SPEC.read_text())
    monkeypatch.setattr(check.gen_methods, "SPEC", spec_copy)
    monkeypatch.setattr(check.gen_methods, "TARGET", target)
    assert check.main(["--spec-file", str(methods), "--update"]) == 0
    assert json.loads(spec_copy.read_text()) == changed
    assert "memo_tag: Optional[str] = None," in target.read_text()

    bad = tmp_path / "bad.json"
    bad.write_text("[]")
    assert check.main(["--spec-file", str(bad)]) == 2
