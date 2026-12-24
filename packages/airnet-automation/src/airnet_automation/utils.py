from __future__ import annotations

from typing import TYPE_CHECKING

from boto3 import client as S3Client  # noqa: N812
from lantern.catalogues.bas import BasCatalogue
from lantern.lib.magic_distribution.arcgis.client import ArcGisClient
from lantern.lib.magic_distribution.sharepoint.client import (
    MagicResourceDistributionClient,
)

from airnet_automation.workflow import SnapshotsClient

if TYPE_CHECKING:
    import logging

    from lantern.config import Config as LanternConfig

    from airnet_automation.config import Config


def init_clients(
    logger: logging.Logger, config: Config, config_lantern: LanternConfig
) -> tuple[ArcGisClient, MagicResourceDistributionClient, SnapshotsClient, BasCatalogue]:
    """Initialise clients for ArcGIS, MAGIC Resource Distribution, file snapshotting and the BAS Data Catalogue."""
    arc_client = ArcGisClient(
        logger=logger,
        app_client_id=config.ARCGIS_CLIENT_ID,
        app_client_secret=config.ARCGIS_CLIENT_SECRET,
    )

    deposit_client = MagicResourceDistributionClient(
        logger=logger,
        tenant_id=config.FILE_DEPOSIT_TENANT_ID,
        app_client_id=config.FILE_DEPOSIT_CLIENT_ID,
        app_client_secret=config.FILE_DEPOSIT_CLIENT_SECRET,
        site_id=config.FILE_DEPOSIT_SITE_ID,
        library_name=config.FILE_DEPOSIT_LIBRARY_NAME,
        proxy_url=config.FILE_DEPOSIT_ACCESS_PROXY_URL,
    )

    snapshots_client = SnapshotsClient(
        logger=logger,
        tenant_id=config.FILE_SNAPSHOT_TENANT_ID,
        app_client_id=config.FILE_SNAPSHOT_CLIENT_ID,
        app_client_secret=config.FILE_SNAPSHOT_CLIENT_SECRET,
        site_id=config.FILE_SNAPSHOT_SITE_ID,
        library_name=config.FILE_SNAPSHOT_LIBRARY_NAME,
        base_path=config.FILE_SNAPSHOT_BASE_PATH,
    )

    s3_client = S3Client(
        "s3",
        aws_access_key_id=config_lantern.SITE_UNTRUSTED_AWS_ACCESS_ID,
        aws_secret_access_key=config_lantern.SITE_UNTRUSTED_AWS_ACCESS_SECRET,
        region_name="eu-west-1",
    )
    catalogue_client = BasCatalogue(logger=logger, config=config_lantern, s3=s3_client)

    return arc_client, deposit_client, snapshots_client, catalogue_client
