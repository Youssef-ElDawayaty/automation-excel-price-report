import argparse
import logging


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate price PDFs from a Word document.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--once",
        action="store_true",
        help="Generate the four separate PDFs from the configured Word file.",
    )
    modes.add_argument(
        "--watch",
        action="store_true",
        help="Run background file watching and scheduled updates.",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if not args.once and not args.watch:
        from app import main as run_desktop_app

        run_desktop_app()
        return

    from automation import UpdateCoordinator, run_automation

    if args.once:
        outputs = UpdateCoordinator().run_once()
        for output in outputs:
            print(output)
    else:
        run_automation()


if __name__ == "__main__":
    main()

