from __future__ import annotations

import logging
from pathlib import Path
from tempfile import TemporaryDirectory

import sentry_sdk
import sentry_sdk.logger
from lantern.config import Config as LanternConfig
from sentry_sdk.integrations.logging import LoggingIntegration

from airnet_automation.config import Config
from airnet_automation.utils import init_clients
from airnet_automation.workflow import run as run_airnet_workflow


def _init_logging(config: Config) -> logging.Logger:
    """Initialise logging and Sentry if enabled."""
    sentry_sdk.init(
        dsn=config.SENTRY_DSN if config.ENABLE_FEATURE_SENTRY else "",
        release=config.VERSION,
        environment=config.SENTRY_ENVIRONMENT,
        integrations=[LoggingIntegration(level=logging.WARNING, event_level=logging.ERROR)],
    )

    logging.basicConfig(
        level=config.LOG_LEVEL,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.StreamHandler()],
    )
    return logging.getLogger("app")


def main() -> None:
    """Entrypoint."""
    config = Config()
    config_lantern = LanternConfig()
    logger = _init_logging(config)

    logger.info("Initialising ...")
    config.validate()
    config_lantern.validate()
    logger.info(config.dumps_safe())
    logger.info(config_lantern.dumps_safe())
    sentry_sdk.logger.info(
        "Initialising",
        attributes={
            **{f"config.{k}": v for k, v in config.dumps_safe().items()},
            **{f"config_lantern.{k}": v for k, v in config_lantern.dumps_safe().items()},
        },
    )

    arc_client, deposit_client, snapshot_client, catalogue = init_clients(
        logger=logger, config=config, config_lantern=config_lantern
    )
    logger.info("Initialised")

    with TemporaryDirectory() as tmp_dir:
        run_airnet_workflow(
            logger=logger,
            config=config,
            catalogue=catalogue,
            arc_client=arc_client,
            deposit_client=deposit_client,
            snapshot_client=snapshot_client,
            base_path=Path(tmp_dir),
        )

    logger.info("Script exited normally.")


if __name__ == "__main__":
    main()
