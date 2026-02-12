import argparse
import logging
from pathlib import Path

from exitlight.common.errors import ExitLightError, OutputError
from exitlight.core.services import (
    generate_batch_report_json,
    generate_batch_report_plain,
    generate_url_report_json,
    generate_url_report_plain,
)
from exitlight.crawler.models import CrawlOptions

logger = logging.getLogger(__name__)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    defaults = CrawlOptions()
    parser = argparse.ArgumentParser(
        prog="exitlight",
        description="Tool to find privacy policies for websites and collect contact information to request data deletion.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "target",
        type=str,
        help="Source URL (single mode) or a file path (batch mode, one URL per line).",
    )
    parser.add_argument(
        "--max-candidates",
        type=int,
        default=defaults.max_candidates,
        help="Max privacy policy candidates returned by the filter.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=defaults.timeout,
        help="Timeout (seconds) for each page visit.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=defaults.delay,
        help="Delay (seconds) between page visits.",
    )
    parser.add_argument(
        "--user-agent",
        type=str,
        default=defaults.user_agent,
        help="Override the default User-Agent header (advanced; use with care).",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="stdout",
        help="Output file path.",
    )
    parser.add_argument(
        "--format",
        type=str,
        default="json",
        choices=["json", "plain"],
        help="Output format.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging.",
    )
    parser.add_argument(
        "--no-resources-block",
        action="store_false",
        dest="block_resources",
        default=defaults.block_resources,
        help="Disable resource blocking (images, media, fonts).",
    )
    parser.add_argument(
        "--ignore-robots",
        action="store_true",
        default=defaults.ignore_robots,
        help="Ignore robots.txt (manual testing only).",
    )

    args = parser.parse_args(argv)
    args.prog = parser.prog
    args.log_level = logging.DEBUG if args.verbose else logging.INFO

    return args


def _configure_logging(level: int) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _write_output(content: str, output_path: str) -> None:
    if output_path == "stdout":
        print(content)
    else:
        try:
            with open(output_path, "w", encoding="utf-8") as handle:
                handle.write(content)
        except OSError as exc:
            raise OutputError(
                f"Failed to write output to {output_path}: {exc}"
            ) from exc


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    _configure_logging(args.log_level)
    if args.ignore_robots:
        logger.warning("Ignoring robots.txt (manual testing only).")
    if args.user_agent != CrawlOptions().user_agent:
        logger.warning("Overriding User-Agent via --user-agent.")
    try:
        # Batch mode is selected when `target` is an existing local file path (otherwise treat as URL).
        is_batch = Path(args.target).is_file()
        is_plain = args.format == "plain"

        common_kwargs = {
            "max_candidates": args.max_candidates,
            "timeout": args.timeout,
            "block_resources": args.block_resources,
            "delay": args.delay,
            "ignore_robots": args.ignore_robots,
            "user_agent": args.user_agent,
        }

        if is_batch and is_plain:
            content, exit_code = generate_batch_report_plain(
                args.target, **common_kwargs
            )
        elif is_batch and not is_plain:
            content, exit_code = generate_batch_report_json(
                args.target, **common_kwargs
            )
        elif not is_batch and is_plain:
            content, exit_code = generate_url_report_plain(args.target, **common_kwargs)
        else:
            content, exit_code = generate_url_report_json(args.target, **common_kwargs)

        _write_output(content, args.output)
        return exit_code
    except ExitLightError as exc:
        logger.error("%s: %s", args.prog, exc)
        return exc.exit_code
    except KeyboardInterrupt:
        logger.error("%s: interrupted", args.prog)
        return 130
    except Exception:
        if args.verbose:
            logger.exception("Unhandled error")
        else:
            logger.error(
                "%s: unexpected error; re-run with --verbose for traceback.", args.prog
            )
        return 1
