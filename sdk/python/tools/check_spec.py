"""Compare the live Merchant API spec with the repository's copy and with the SDK.

    python tools/check_spec.py             # report; exit 1 when the SDK methods would change
    python tools/check_spec.py --strict    # exit 1 on any difference, wording included
    python tools/check_spec.py --update    # write the live spec to openapi.json and regenerate

Three outcomes:
  in sync            the copy equals the live spec
  wording only       descriptions or defaults moved; the generated methods are the same
  methods changed    a method or an argument was added, removed or became required —
                     run with --update, bump src/tgpaycrypto/_version.py, release

Standard library only. ``--spec-file`` reads the "live" spec from a file instead
of the network.
"""
import argparse
import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gen_methods  # noqa: E402

LIVE_URL = "https://docs.tgpaycrypto.com/crypto-pay-openapi.json"


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "tgpaycrypto-sdk-spec-check"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def surface(spec):
    """method -> (http method, {argument: required})."""
    return {
        method: (http_method, {name: required for name, (required, _) in params.items()})
        for http_method, method, _, params in gen_methods.operations(spec)
    }


def changes(old, new):
    """What a caller of the SDK would notice between two specs, one line each."""
    before, after = surface(old), surface(new)
    out = []
    for method in sorted(set(after) - set(before)):
        out.append(f"+ {method}: new method")
    for method in sorted(set(before) - set(after)):
        out.append(f"- {method}: method removed (BREAKING)")
    for method in sorted(set(before) & set(after)):
        (verb_a, args_a), (verb_b, args_b) = before[method], after[method]
        if verb_a != verb_b:
            out.append(f"! {method}: {verb_a} became {verb_b}")
        for name in sorted(set(args_b) - set(args_a)):
            if args_b[name]:
                out.append(f"! {method}: new REQUIRED argument {name} (BREAKING)")
            else:
                out.append(f"+ {method}: new optional argument {name}")
        for name in sorted(set(args_a) - set(args_b)):
            out.append(f"- {method}: argument {name} removed (BREAKING)")
        for name in sorted(set(args_a) & set(args_b)):
            if args_a[name] != args_b[name]:
                if args_b[name]:
                    out.append(f"! {method}: argument {name} became required (BREAKING)")
                else:
                    out.append(f"+ {method}: argument {name} became optional")
    return out


def verdict(old, new):
    """('in sync' | 'wording only' | 'methods changed', lines)."""
    if old == new:
        return "in sync", []
    if gen_methods.render(old) == gen_methods.render(new):
        return "wording only", []
    lines = changes(old, new)
    return "methods changed", lines or ["~ argument types changed (see the regenerated _methods.py)"]


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Compare the live Merchant API spec with the repository's copy and with the SDK."
    )
    parser.add_argument("--url", default=LIVE_URL)
    parser.add_argument("--spec-file", help="read the live spec from this file instead of --url")
    parser.add_argument("--strict", action="store_true", help="fail on wording differences too")
    parser.add_argument("--update", action="store_true", help="write the live spec and regenerate")
    args = parser.parse_args(argv)

    raw = Path(args.spec_file).read_bytes() if args.spec_file else fetch(args.url)
    live = json.loads(raw)
    if not isinstance(live, dict) or "paths" not in live:
        print("the downloaded document is not an OpenAPI spec", file=sys.stderr)
        return 2
    repo = gen_methods.load()
    state, lines = verdict(repo, live)
    print(f"live {live['info']['version']} vs copy {repo['info']['version']}: {state}")
    for line in lines:
        print("  " + line)

    if args.update and state != "in sync":
        gen_methods.SPEC.write_bytes(raw)
        gen_methods.TARGET.write_text(gen_methods.render(live))
        print(f"updated {gen_methods.SPEC.name} and {gen_methods.TARGET.name}")
        if state == "methods changed":
            print("next: bump src/tgpaycrypto/_version.py, run pytest, release")
        return 0
    if state == "methods changed":
        return 1
    if state == "wording only" and args.strict:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
