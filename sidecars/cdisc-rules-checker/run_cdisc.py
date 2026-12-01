# ruff: noqa: I001 - smoke mode must exit before importing the Qt application
import json
import sys


if __name__ == "__main__":
    if sys.argv[1:] == ["--smoke-test"]:
        raise SystemExit(0)
    if sys.argv[1:] == ["--probe-json"]:
        from cdisc_rules_checker.manifest import probe_payload

        print(json.dumps(probe_payload(), ensure_ascii=False, sort_keys=True))
        raise SystemExit(0)
    from cdisc_rules_checker.app import main

    raise SystemExit(main())
