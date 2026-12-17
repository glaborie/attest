from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .evaluate import evaluate
from .evidence import Bundle
from .ledger import append, verify
from .pack import render_markdown


def _cmd_evaluate(args: argparse.Namespace) -> int:
    bundle = Bundle.load(Path(args.scenario))
    pack = evaluate(
        bundle,
        Path(args.rules),
        as_of=args.as_of,
        generated_at=args.generated_at,
    )
    scenario_dir = Path(args.scenario)
    out_prefix = Path(args.out) if args.out else Path("build") / scenario_dir.name
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    ledger_path = Path(args.ledger) if args.ledger else out_prefix.parent / "ledger.jsonl"
    payload = {
        "pack_id": pack.pack_id,
        "scenario": pack.scenario,
        "as_of": pack.as_of,
        "content_digest": pack.content_digest,
        "summary": pack.summary,
    }
    entry = append(ledger_path, payload)
    pack.ledger = {
        "ledger_path": str(ledger_path),
        "seq": entry["seq"],
        "prev_hash": entry["prev_hash"],
        "entry_hash": entry["hash"],
    }
    json_path = out_prefix.with_suffix(".pack.json")
    md_path = out_prefix.with_suffix(".pack.md")
    json_path.write_text(
        json.dumps(pack.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8"
    )
    md_path.write_text(render_markdown(pack), encoding="utf-8")
    print(
        json.dumps(
            {
                "pack": str(json_path),
                "markdown": str(md_path),
                "ledger": str(ledger_path),
                "pack_id": pack.pack_id,
                "content_digest": pack.content_digest,
                "summary": pack.summary,
                "entry_hash": entry["hash"],
            },
            indent=2,
        )
    )
    return 0


def _cmd_verify_ledger(args: argparse.Namespace) -> int:
    errors = verify(Path(args.ledger))
    if errors:
        print(json.dumps({"ledger": args.ledger, "ok": False, "errors": errors}, indent=2))
        return 1
    print(json.dumps({"ledger": args.ledger, "ok": True, "errors": []}))
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from .web.app import create_app

    app = create_app(
        scenario_dir=Path(args.scenario) if args.scenario else None,
        rules_dir=Path(args.rules) if args.rules else None,
        ledger_path=Path(args.ledger) if args.ledger else None,
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="attest", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    ev = sub.add_parser("evaluate", help="produce an evidence pack for one scenario")
    ev.add_argument("--scenario", required=True, help="path to a scenario directory")
    ev.add_argument("--rules", default="rules", help="directory holding vendored rule packs")
    ev.add_argument("--as-of", default=None, help="override scope.yaml as_of date")
    ev.add_argument("--out", default=None, help="output prefix, e.g. build/demo")
    ev.add_argument(
        "--ledger", default=None, help="ledger JSONL path (default: build/ledger.jsonl)"
    )
    ev.add_argument(
        "--generated-at", default=None, help="fixed RFC3339 timestamp for reproducible runs"
    )
    ev.set_defaults(func=_cmd_evaluate)
    vl = sub.add_parser("verify-ledger", help="verify a hash-chained ledger")
    vl.add_argument("--ledger", default="build/ledger.jsonl")
    vl.set_defaults(func=_cmd_verify_ledger)
    sv = sub.add_parser("serve", help="serve the read-only evidence pack demo")
    sv.add_argument("--scenario", default=None, help="scenario directory to display")
    sv.add_argument("--rules", default="rules", help="directory holding vendored rule packs")
    sv.add_argument(
        "--ledger", default=None, help="ledger JSONL path (default: build/ledger.jsonl)"
    )
    sv.add_argument("--host", default="127.0.0.1", help="bind host")
    sv.add_argument(
        "--port", type=int, default=int(os.environ.get("PORT", "8000")), help="bind port"
    )
    sv.add_argument("--log-level", default="info", help="uvicorn log level")
    sv.set_defaults(func=_cmd_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    result: int = args.func(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
