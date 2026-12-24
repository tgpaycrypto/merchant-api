import importlib.util
import inspect
import json
from pathlib import Path

import pytest

from tgpaycrypto import TgPayCrypto
from tgpaycrypto._methods import Methods

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT.parents[1] / "openapi.json"

pytestmark = pytest.mark.skipif(not SPEC.exists(), reason="runs inside the repository, next to openapi.json")


def generator():
    spec = importlib.util.spec_from_file_location("gen_methods", ROOT / "tools" / "gen_methods.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_generated_file_matches_the_spec():
    gen = generator()
    assert gen.TARGET.read_text() == gen.render(gen.load()), "run python tools/gen_methods.py"


def test_every_operation_has_a_method_with_the_required_arguments():
    gen = generator()
    spec = json.loads(SPEC.read_text())
    seen = 0
    for http_method, method, op, params in gen.operations(spec):
        func = getattr(Methods, gen.snake(op["operationId"]))
        signature = inspect.signature(func)
        assert set(signature.parameters) - {"self"} == set(params), method
        for name, (required, _) in params.items():
            has_default = signature.parameters[name].default is not inspect.Parameter.empty
            assert has_default != required, f"{method}.{name}"
        seen += 1
    assert seen == len(spec["paths"])


def test_methods_reach_the_client_call():
    calls = []

    class Probe(TgPayCrypto):
        def _call(self, http_method, method, params):
            calls.append((http_method, method, params))

    api = Probe("tok_1")
    api.get_me()
    api.withdraw(asset="USDT", amount="10", spend_id="w-1", address="T...", network="TRC20")
    assert calls[0] == ("GET", "getMe", {})
    assert calls[1][:2] == ("POST", "withdraw")
    assert calls[1][2]["address"] == "T..." and calls[1][2]["memo"] is None
