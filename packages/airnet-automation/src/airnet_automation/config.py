from __future__ import annotations

import logging
from importlib.metadata import version
from pathlib import PurePath

from bas_metadata_library.standards.magic_administration.v1.utils import AdministrationKeys
from environs import Env
from jwskate import Jwk


class Config:
    """
    AirNet workflow configuration.

    Using environment variables and/or a `.env` file.

    Properties are validated on access, see `validate()` for details and/or how to force checks.
    """

    def __init__(self, read_dotenv: bool = True) -> None:
        """Create Config instance and load options from possible .env file."""
        self._app_prefix = "AIRNET_"
        self._app_package = "airnet-automation"
        self._safe_value = "[**REDACTED**]"
        self._disabled_value = "[**DISABLED**]"

        self._env = Env()
        if read_dotenv:
            self._env.read_env()

    def dumps_safe(self) -> dict:
        """Dump config for output to the user with sensitive data redacted."""
        return {
            "NAME": self.NAME,
            "VERSION": self.VERSION,
            "LOG_LEVEL": self.LOG_LEVEL,
            "LOG_LEVEL_NAME": self.LOG_LEVEL_NAME,
            "SENTRY_DSN": self.SENTRY_DSN,
            "ENABLE_FEATURE_SENTRY": self.ENABLE_FEATURE_SENTRY,
            "SENTRY_ENVIRONMENT": self.SENTRY_ENVIRONMENT,
            "SENTRY_FORWARD_LOG_LEVEL": self.SENTRY_FORWARD_LOG_LEVEL or self._disabled_value,
            "SENTRY_FORWARD_LOG_LEVEL_NAME": self.SENTRY_FORWARD_LOG_LEVEL_NAME or "N/A",
            "DATA_SRC_LAYER_WAYPOINTS_ID": self.DATA_SRC_LAYER_WAYPOINTS_ID,
            "DATA_SRC_LAYER_ROUTES_ID": self.DATA_SRC_LAYER_ROUTES_ID,
            "DATA_TARGET_METADATA_RECORD_ID": self.DATA_TARGET_METADATA_RECORD_ID,
            "DATA_TARGET_METADATA_BRANCH": self.DATA_TARGET_METADATA_BRANCH,
            "DATA_WEBHOOK": self.DATA_WEBHOOK,
            "DATA_LOGS_URL": self.DATA_LOGS_URL,
            "ADMIN_METADATA_KEYS_ENCRYPTION_KEY_PRIVATE": self.ADMIN_METADATA_KEYS_ENCRYPTION_KEY_PRIVATE_SAFE,
            "ADMIN_METADATA_KEYS_SIGNING_KEY_PUBLIC": self.ADMIN_METADATA_KEYS.signing_public.to_json(compact=True),
            "ARCGIS_CLIENT_ID": self.ARCGIS_CLIENT_ID,
            "ARCGIS_CLIENT_SECRET": self.ARCGIS_CLIENT_SECRET_SAFE,
            "FILE_DEPOSIT_TENANT_ID": self.FILE_DEPOSIT_TENANT_ID,
            "FILE_DEPOSIT_CLIENT_ID": self.FILE_DEPOSIT_CLIENT_ID,
            "FILE_DEPOSIT_CLIENT_SECRET": self.FILE_DEPOSIT_CLIENT_SECRET_SAFE,
            "FILE_DEPOSIT_SITE_ID": self.FILE_DEPOSIT_SITE_ID,
            "FILE_DEPOSIT_LIBRARY_NAME": self.FILE_DEPOSIT_LIBRARY_NAME,
            "FILE_DEPOSIT_ACCESS_PROXY_URL": self.FILE_DEPOSIT_ACCESS_PROXY_URL,
            "FILE_SNAPSHOT_TENANT_ID": self.FILE_SNAPSHOT_TENANT_ID,
            "FILE_SNAPSHOT_CLIENT_ID": self.FILE_SNAPSHOT_CLIENT_ID,
            "FILE_SNAPSHOT_CLIENT_SECRET": self.FILE_SNAPSHOT_CLIENT_SECRET_SAFE,
            "FILE_SNAPSHOT_SITE_ID": self.FILE_SNAPSHOT_SITE_ID,
            "FILE_SNAPSHOT_LIBRARY_NAME": self.FILE_SNAPSHOT_LIBRARY_NAME,
            "FILE_SNAPSHOT_BASE_PATH": self.FILE_SNAPSHOT_BASE_PATH,
        }

    def validate(self) -> None:
        """
        Prompt config validation.

        Trigger validation of all properties by trying to access them.

        Undefined required properties will raise `environs.exceptions.EnvError`.

        Invalid property values will raise a `environs.exceptions.EnvValidationError` (an `EnvError` subclass).

        Validation is set on each property, using a combination of default environs/marshmallow and custom validators.
        Validation is basic/limited, for example we check credentials aren't empty, not that they work.
        """
        self.dumps_safe()

    @property
    def NAME(self) -> str:
        """Application name."""
        return self._app_package

    @property
    def VERSION(self) -> str:
        """
        Application version.

        Read from package metadata.
        """
        return version(self.NAME)

    @property
    def LOG_LEVEL(self) -> int:
        """Logging level."""
        with self._env.prefixed(self._app_prefix):
            return self._env.log_level("LOG_LEVEL", default=logging.WARNING)

    @property
    def LOG_LEVEL_NAME(self) -> str:
        """Logging level name."""
        return logging.getLevelName(self.LOG_LEVEL)

    @property
    def SENTRY_DSN(self) -> str:
        """
        Connection string for Sentry monitoring.

        This value is not sensitive.
        """
        return "https://b874a19c9ba2cffda7f02d799264c20f@o39753.ingest.us.sentry.io/4512395683823616"

    @property
    def ENABLE_FEATURE_SENTRY(self) -> bool:
        """Controls whether Sentry monitoring is used."""
        with self._env.prefixed(self._app_prefix):
            return self._env.bool("ENABLE_FEATURE_SENTRY", default=False)

    @property
    def SENTRY_ENVIRONMENT(self) -> str:
        """Controls whether Sentry monitoring is used."""
        with self._env.prefixed(self._app_prefix):
            return self._env.str("SENTRY_ENVIRONMENT", default="development")

    @property
    def SENTRY_FORWARD_LOG_LEVEL(self) -> int | None:
        """Optional level at which logs are forwarded to Sentry."""
        with self._env.prefixed(self._app_prefix):
            return self._env.log_level("SENTRY_FORWARD_LOG_LEVEL", default=None)

    @property
    def SENTRY_FORWARD_LOG_LEVEL_NAME(self) -> str | None:
        """Sentry optional log forwarding level name."""
        level = self.SENTRY_FORWARD_LOG_LEVEL
        return logging.getLevelName(level) if level is not None else "None"

    @property
    def DATA_SRC_LAYER_WAYPOINTS_ID(self) -> str:
        """ID of AGOL layer containing source waypoint features used to generate outputs."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("DATA_"):
            return self._env.str("SRC_LAYER_ID_WAYPOINTS")

    @property
    def DATA_SRC_LAYER_ROUTES_ID(self) -> str:
        """
        ID of AGOL layer containing source route features used to generate outputs.

        AIRNET_DATA_TARGET_RECORD_ID="38406391-12ed-4a0d-8145-12c541856e5d"
        """
        with self._env.prefixed(self._app_prefix), self._env.prefixed("DATA_"):
            return self._env.str("SRC_LAYER_ID_ROUTES")

    @property
    def DATA_TARGET_METADATA_RECORD_ID(self) -> str:
        """File identifier of catalogue record representing outputs as a resource."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("DATA_"):
            return self._env.str("TARGET_RECORD_ID")

    @property
    def DATA_TARGET_METADATA_BRANCH(self) -> str:
        """Branch to publish catalogue records within."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("DATA_"):
            return self._env.str("TARGET_RECORD_BRANCH", default="main")

    @property
    def DATA_WEBHOOK(self) -> str:
        """Endpoint to call as a webhook after publishing catalogue records."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("DATA_"):
            return self._env.str("WEBHOOK")

    @property
    def DATA_LOGS_URL(self) -> str:
        """Endpoint for users to access workflow logs."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("DATA_"):
            return self._env.str("LOGS_URL")

    @property
    def ADMIN_METADATA_KEYS(self) -> AdministrationKeys:
        """
        JSON Web Keys for decrypting and verifying administrative metadata.

        Keys are cached JWKs for performance. Use setter if changing keys (for tests etc.).
        """
        if "_admin_metadata_keys" in self.__dict__:
            return self.__dict__["_admin_metadata_keys"]
        with (
            self._env.prefixed(self._app_prefix),
            self._env.prefixed("CAT_ADMIN_METADATA_"),
        ):
            keys = AdministrationKeys(
                encryption_private=Jwk(self._env.json("ENCRYPTION_KEY_PRIVATE")),
                signing_public=Jwk(self._env.json("SIGNING_KEY_PUBLIC")),
            )
            self.__dict__["_admin_metadata_keys"] = keys
            return keys

    @property
    def ADMIN_METADATA_KEYS_ENCRYPTION_KEY_PRIVATE_SAFE(self) -> str:
        """ADMIN_METADATA_ENCRYPTION_KEY_PRIVATE with value redacted."""
        return self._safe_value if self.ADMIN_METADATA_KEYS.encryption_private else ""

    @property
    def ARCGIS_CLIENT_ID(self) -> str:
        """Client ID for ArcGIS Online OAuth application used for accessing feature data."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("AGOL_"):
            return self._env.str("CLIENT_ID")

    @property
    def ARCGIS_CLIENT_SECRET(self) -> str:
        """Client secret for ArcGIS Online OAuth application used for accessing feature data."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("AGOL_"):
            return self._env.str("CLIENT_SECRET")

    @property
    def ARCGIS_CLIENT_SECRET_SAFE(self) -> str:
        """ARCGIS_CLIENT_SECRET with value redacted."""
        return self._safe_value if self.ARCGIS_CLIENT_SECRET else ""

    @property
    def FILE_DEPOSIT_TENANT_ID(self) -> str:
        """Tenant ID containing the Entra app registration used in FILE_DEPOSIT_CLIENT_ID."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_DEPOSIT_"):
            return self._env.str("TENANT_ID")

    @property
    def FILE_DEPOSIT_CLIENT_ID(self) -> str:
        """
        Client ID for the Entra app registration allowing used for depositing file outputs.

        Entra app registration requires the `sites.selected` application permission configured to access the SharePoint
        site used for file deposits.
        """
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_DEPOSIT_"):
            return self._env.str("CLIENT_ID")

    @property
    def FILE_DEPOSIT_CLIENT_SECRET(self) -> str:
        """Client secret corresponding to the Entra app registration for `FILE_DEPOSIT_CLIENT_ID`."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_DEPOSIT_"):
            return self._env.str("CLIENT_SECRET")

    @property
    def FILE_DEPOSIT_CLIENT_SECRET_SAFE(self) -> str:
        """FILE_DEPOSIT_CLIENT_SECRET with value redacted."""
        return self._safe_value if self.FILE_DEPOSIT_CLIENT_SECRET else ""

    @property
    def FILE_DEPOSIT_SITE_ID(self) -> str:
        """Site ID for SharePoint site used for depositing file outputs."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_DEPOSIT_"):
            return self._env.str("SITE_ID")

    @property
    def FILE_DEPOSIT_LIBRARY_NAME(self) -> str:
        """
        Document library within the SharePoint site used for depositing file outputs.

        Library names are case-sensitive and SHOULD use a supported environment name ('Main' or 'Test').
        """
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_DEPOSIT_"):
            return self._env.str("LIBRARY_NAME")

    @property
    def FILE_DEPOSIT_ACCESS_PROXY_URL(self) -> str | None:
        """Optional proxy URL endpoint required for accessing unrestricted file outputs deposited in SharePoint."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_DEPOSIT_"):
            return self._env.str("PROXY_URL")

    @property
    def FILE_DEPOSIT_GROUPS_MAPPING(self) -> dict[str, list[str]]:
        r"""
        Mapping of well-known group aliases to group ID(s) URL compatible with the MAGIC resources SharePoint site.

        Structured as a JSON encoded object where keys are aliases and values are lists of group IDs.
        E.g. `..._GROUPS_MAPPING="{\"x\": [\"123\"]}"`, which is returned as `{'x': ['123']}`.
        """
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_DEPOSIT_"):
            raw = self._env.json("GROUPS_MAPPING", {})
            if not isinstance(raw, dict):
                msg = "Group mapping MUST be a dict."
                raise TypeError(msg) from None
            return raw

    @property
    def FILE_SNAPSHOT_TENANT_ID(self) -> str:
        """Tenant ID containing the Entra app registration used in FILE_SNAPSHOT_CLIENT_ID."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_SNAPSHOT_"):
            return self._env.str("TENANT_ID")

    @property
    def FILE_SNAPSHOT_CLIENT_ID(self) -> str:
        """
        Client ID for the Entra app registration allowing used for snapshotting file outputs.

        Entra app registration requires the `sites.selected` application permission configured to access the SharePoint
        site used for file snapshots.
        """
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_SNAPSHOT_"):
            return self._env.str("CLIENT_ID")

    @property
    def FILE_SNAPSHOT_CLIENT_SECRET(self) -> str:
        """Client secret corresponding to the Entra app registration for `FILE_SNAPSHOT_CLIENT_ID`."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_SNAPSHOT_"):
            return self._env.str("CLIENT_SECRET")

    @property
    def FILE_SNAPSHOT_CLIENT_SECRET_SAFE(self) -> str:
        """FILE_SNAPSHOT_CLIENT_SECRET with value redacted."""
        return self._safe_value if self.FILE_SNAPSHOT_CLIENT_SECRET else ""

    @property
    def FILE_SNAPSHOT_SITE_ID(self) -> str:
        """Site ID for SharePoint site used for snapshotting file outputs."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_SNAPSHOT_"):
            return self._env.str("SITE_ID")

    @property
    def FILE_SNAPSHOT_LIBRARY_NAME(self) -> str:
        """
        Document library within the SharePoint site used for snapshotting file outputs.

        Library names are case-sensitive.
        """
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_SNAPSHOT_"):
            return self._env.str("LIBRARY_NAME")

    @property
    def FILE_SNAPSHOT_BASE_PATH(self) -> PurePath:
        """Location within `FILE_SNAPSHOT_LIBRARY_NAME` to upload file output snapshots."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("FILE_SNAPSHOT_"):
            return PurePath(self._env.str("BASE_PATH"))
