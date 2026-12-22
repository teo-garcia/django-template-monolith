#!/usr/bin/env python
import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "app.config.settings")
    from django.core.management import execute_from_command_line

    from app.config.env import get_settings
    from app.shared.logging.config import configure_logging, get_logger
    from app.shared.telemetry import configure_telemetry

    try:
        settings = get_settings()
        configure_logging(settings.log_level, json_output=settings.log_json)
        configure_telemetry(settings)
        execute_from_command_line(sys.argv)
    except Exception:
        # Invalid settings can fail before Django loads the seed command.
        if sys.argv[1:2] != ["seed"]:
            raise
        configure_logging()
        get_logger("seed").error("seed_failed")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
