"""Bootstrap and explicitly selected local deterministic fixture demonstration."""

import argparse
from importlib.metadata import version
import sys
from pathlib import Path

from open_intelligence.config import Settings
from open_intelligence.logging import configure_logging


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in ("research", "acquire", "originals", "dip", "caselaw", "lobby",
                                                 "workspace"):
        from open_intelligence.acquisition import cli as acquisition_cli
        return acquisition_cli.main(sys.argv[1:])
    if len(sys.argv) > 1 and sys.argv[1] == "graph":
        from open_intelligence.graph import cli as graph_cli
        return graph_cli.main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "analyze-original":
        from open_intelligence.ai import cli as ai_cli
        return ai_cli.main(sys.argv[2:])
    parser = argparse.ArgumentParser(description="Open Intelligence bootstrap")
    parser.add_argument(
        "--version", action="version", version=version("open-intelligence")
    )
    parser.add_argument("command", nargs="?", choices=("analyze-fixture", "analyze-lei",
                        "persist-lei", "read-stored-lei", "delete-stored-lei", "analyze-sec", "read-stored-sec"))
    parser.add_argument("--source", type=Path, help="explicit local SEC original (never a URL fetch)")
    parser.add_argument("--source-id", help="caller-bound original source identity, e.g. its official URL")
    parser.add_argument("--sha256", help="expected original digest fixed before execution")
    parser.add_argument("--byte-length", type=int, help="expected original length fixed before execution")
    parser.add_argument("--role-scope", choices=('first', 'first-two'), default='first',
                        help="bounded SEC signature role scope (default: first)")
    parser.add_argument("--store", type=Path, help="explicit trusted local original-store directory")
    parser.add_argument("--storage-operation", help="immutable persistence operation identity")
    parser.add_argument("--deny-storage-read", action="store_true",
                        help="explicit negative authority demonstration for read-stored-lei")
    parser.add_argument("--pack", choices=("founding-year", "assertion-inventory"), default="founding-year",
                        help="explicit trusted local analytical Pack selection")
    parser.add_argument("--composition", choices=("sequential-review", "branched-review"),
                        help="trusted predefined analysis (requires founding-year Pack)")
    parser.add_argument("--actor", help="actual local operator identity for the fixture demonstration")
    parser.add_argument("--dataset", choices=("original-conflict", "matching-years", "different-conflict"),
                        default="original-conflict", help="explicit trusted local input dataset selection")
    parser.add_argument("--fixture-root", type=Path, default=Path.cwd(),
                        help="repository root containing the two exact fixtures")
    parser.add_argument("--json", action="store_true", help="inspect permitted mandatory Provenance")
    args = parser.parse_args()

    if args.command in {"analyze-sec", "read-stored-sec"}:
        from open_intelligence.core.foundation import SourceIdentity, SourceVersion
        from open_intelligence.data.persistence import StorageFailure
        from open_intelligence.runtime import sec_profile as sec
        from open_intelligence.runtime.presentation import render_json, render_text
        from open_intelligence.runtime.runner import PreflightRefusal, run
        from open_intelligence.runtime.records import encode
        if (not args.actor or not args.actor.strip() or not args.source_id or not args.source_id.strip()
                or args.sha256 is None or args.byte_length is None):
            parser.error("SEC commands require --actor, --source-id, --sha256 and --byte-length")
        source_version = SourceVersion(SourceIdentity(args.source_id), args.sha256, args.byte_length)
        if not source_version.valid():
            parser.error("invalid expected SEC source version")
        if args.composition or args.pack != 'founding-year' or args.dataset != 'original-conflict':
            parser.error("SEC uses its fixed reported-role profile; fixture options are incompatible")
        if args.command == 'analyze-sec' and (args.source is None or args.deny_storage_read
                or bool(args.store) != bool(args.storage_operation)):
            parser.error("analyze-sec requires --source; optional --store and --storage-operation must be paired")
        if args.command == 'read-stored-sec' and (args.source is not None or not args.store or not args.storage_operation):
            parser.error("read-stored-sec requires --store and --storage-operation, without --source")
        basis = 'explicit local CLI SEC role inspection/retention harness grant/v1'
        try:
            if args.command == 'read-stored-sec':
                result, policy = sec.read_original(args.store, args.storage_operation, source_version,
                    actor=args.actor, authorization_basis=basis, deny_read=args.deny_storage_read, role_scope=args.role_scope)
            else:
                definition = sec.define_sec_run(args.source, source_version, actor=args.actor,
                    authorization_basis=basis, role_scope=args.role_scope)
                policy = sec.local_sec_policy(definition)
                result = run(definition, policy_provider=lambda _: policy)
                if result.fulfilled and args.store:
                    ctx, storage_policy = sec.storage_access(definition, args.storage_operation)
                    sec.persist_original(result, args.store, args.storage_operation, context=ctx, policy=storage_policy)
            print((render_json if args.json else render_text)(result, policy=policy))
            return 0 if result.fulfilled else 1
        except PreflightRefusal as error:
            print(encode(error).decode() if args.json else 'Preflight REFUSED: ' + '; '.join(error.reasons))
            return 2
        except StorageFailure as error:
            print('Storage refused: ' + error.code, file=sys.stderr)
            return 2
        except (ValueError, OSError):
            print('SEC profile requirements unavailable', file=sys.stderr)
            return 2
    if (args.source is not None or args.source_id is not None or args.sha256 is not None
            or args.byte_length is not None or args.role_scope != 'first'):
        parser.error("source version options require an explicit SEC command")

    storage_command = args.command in {"persist-lei", "read-stored-lei", "delete-stored-lei"}
    if not storage_command and (args.store or args.storage_operation or args.deny_storage_read):
        parser.error("storage options require an explicit storage command")
    if storage_command:
        from open_intelligence.data.persistence import StorageFailure
        from open_intelligence.runtime import persistent_lei
        from open_intelligence.runtime.presentation import render_json, render_text
        from open_intelligence.runtime.runner import PreflightRefusal
        if not args.actor or not args.actor.strip() or not args.store or not args.storage_operation:
            parser.error("storage commands require --actor, --store and --storage-operation")
        if (args.composition or args.pack != "founding-year" or args.dataset != "original-conflict"
                or args.deny_storage_read and args.command != "read-stored-lei"):
            parser.error("incompatible options for the fixed local persistence profile")
        try:
            if args.command == "persist-lei":
                print(persistent_lei.persist(args.store, args.storage_operation, args.actor))
            elif args.command == "delete-stored-lei":
                persistent_lei.delete(args.store, args.storage_operation, args.actor)
                print("deleted from active logical storage; physical erasure not guaranteed")
            else:
                result, policy = persistent_lei.read(args.store, args.storage_operation, args.actor,
                    deny_read=args.deny_storage_read)
                print((render_json if args.json else render_text)(result, policy=policy))
                return 0 if result.fulfilled else 1
        except StorageFailure as error:
            print("Storage refused: " + error.code, file=sys.stderr)
            return 2
        except (PreflightRefusal, ValueError, OSError):
            print("Storage refused: local profile requirements unavailable", file=sys.stderr)
            return 2
        return 0

    try:
        settings = Settings.from_env()
    except ValueError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2

    if args.command == "analyze-fixture":
        from open_intelligence.runtime.definition import define_run, local_policy
        from open_intelligence.runtime.presentation import render_json, render_text
        from open_intelligence.runtime.runner import PreflightRefusal, run
        if not args.actor or not args.actor.strip():
            parser.error("analyze-fixture requires --actor identifying the actual local operator")
        try:
            definition = define_run(args.fixture_root, actor=args.actor, selection=args.pack, dataset=args.dataset,
                composition=args.composition,
                authorization_basis="explicit local CLI fixture-test harness grant/v1")
        except ValueError as error:
            parser.error(str(error))
        policy = local_policy(definition)
        try:
            result = run(definition, policy_provider=lambda boundary: policy)
        except PreflightRefusal as refusal:
            from open_intelligence.runtime.records import encode
            if args.json:
                print(encode(refusal).decode())
            else:
                print(f"Preflight REFUSED: {refusal.run_id}; actor={refusal.actor}; "
                      f"local authority={refusal.authorization_basis}; {refusal.timestamp}; "
                      + "; ".join(refusal.reasons))
            return 2
        print((render_json if args.json else render_text)(result, policy=policy))
        return 0 if result.fulfilled else 1

    if args.command == "analyze-lei":
        from open_intelligence.runtime.lei_profile import define_lei_run, local_lei_policy
        from open_intelligence.runtime.presentation import render_json, render_text
        from open_intelligence.runtime.runner import PreflightRefusal, run
        if not args.actor or not args.actor.strip():
            parser.error("analyze-lei requires --actor identifying the actual local operator")
        if args.composition or args.pack != "founding-year" or args.dataset != "original-conflict":
            parser.error("analyze-lei uses the fixed LEI profile; Pack/dataset/composition options apply to analyze-fixture")
        try:
            definition = define_lei_run(actor=args.actor,
                authorization_basis="explicit local CLI LEI example-inspection harness grant/v1")
            policy = local_lei_policy(definition)
            result = run(definition, policy_provider=lambda _: policy)
        except (PreflightRefusal, ValueError, OSError):
            print('{"preflight":"refused; LEI requirements unavailable"}' if args.json else
                  "Preflight REFUSED: LEI requirements unavailable.")
            return 2
        print((render_json if args.json else render_text)(result, policy=policy))
        return 0 if result.fulfilled else 1

    logger = configure_logging(settings.log_level)
    logger.info("bootstrap_ready")
    print("Open Intelligence bootstrap ready.")
    return 0
