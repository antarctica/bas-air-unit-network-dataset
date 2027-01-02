from __future__ import annotations

import fcntl
import time
from datetime import UTC, datetime
from enum import Enum
from hmac import compare_digest
from http import HTTPStatus
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any, cast

import sentry_sdk.logger
from environs import ValidationError
from flask import Flask, Response, jsonify, request, url_for
from lantern.config import Config as LanternConfig
from marshmallow.validate import Length
from sentry_sdk.integrations.logging import LoggingIntegration
from werkzeug.exceptions import HTTPException

from airnet_automation.config import Config
from airnet_automation.utils import init_clients
from airnet_automation.workflow import run as run_airnet_workflow

if TYPE_CHECKING:
    from flask.typing import ResponseReturnValue
    from werkzeug.datastructures import Authorization
    from werkzeug.exceptions import InternalServerError


class WorkflowBusyError(Exception):
    """Raised when the workflow is already running."""


class WorkflowApiErrorTag(Enum):
    """Tags for API error types."""

    UNKNOWN = "unknown-error"
    REQUEST_FAILED = "request-failed"
    UNAUTHORISED = "unauthorised"
    WORKFLOW_FAILED = "workflow-failed"
    WORKFLOW_LOCKED = "workflow-locked"


class WorkflowApiConfig(Config):
    """
    AirNet workflow API configuration.

    Extends the AirNet workflow configuration with properties used by the API.
    """

    def dumps_safe(self) -> dict:
        """Dump config for output to the user with sensitive data redacted."""
        return dict(
            sorted(
                {
                    **super().dumps_safe(),
                    "API_AUTH_PASSWORD": self.API_AUTH_PASSWORD_SAFE,
                    "API_AUTH_USERNAME": self.API_AUTH_USERNAME,
                    "API_ENVIRONMENT": self.API_ENVIRONMENT,
                    "API_LOCK_PATH": str(self.API_LOCK_PATH.resolve()),
                }.items()
            )
        )

    @staticmethod
    def _lock_path_validator(n: Path) -> None:
        """Parent directory for a path must exist."""
        if not n.parent.exists() or not n.parent.is_dir():
            msg = "Parent directory must exist."
            raise ValidationError(msg)

    @property
    def API_AUTH_USERNAME(self) -> str:
        """Fixed username value for API basic auth access control."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("API_"):
            return "api"

    @property
    def API_AUTH_PASSWORD(self) -> str:
        """Password value for API basic auth access control."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("API_"):
            return self._env.str("PASSWORD", validate=Length(min=1))

    @property
    def API_AUTH_PASSWORD_SAFE(self) -> str:
        """API_AUTH_PASSWORD_SAFE with value redacted."""
        return self._safe_value if self.API_AUTH_PASSWORD else ""

    @property
    def API_ENVIRONMENT(self) -> str:
        """API Environment label."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("API_"):
            return self._env.str("ENVIRONMENT", validate=Length(min=1))

    @property
    def SENTRY_ENVIRONMENT(self) -> str:
        """Link to API_ENVIRONMENT."""
        return self.API_ENVIRONMENT

    @property
    def API_LOCK_PATH(self) -> Path:
        """Path to use for a file lock to prevent concurrent workflow executions."""
        with self._env.prefixed(self._app_prefix), self._env.prefixed("API_"):
            return self._env.path("LOCK_PATH", validate=self._lock_path_validator)


class WorkflowApi(Flask):
    """AirNet workflow API."""

    def __init__(self) -> None:
        super().__init__(__name__, static_folder=None)
        self.app_config = WorkflowApiConfig()
        self.lantern_config = LanternConfig()

        self._api_version = "v1"
        self._contact_email = "magicdev@bas.ac.uk"
        self._tag_base = f"tag:{self._contact_email},2026-12-31"
        self._info_description = "API for running and monitoring the AirNet workflow."
        self._info_links = {"about": "https://github.com/antarctica/airnet"}

        self.add_url_rule("/", view_func=self._bare_index, methods=["GET"])
        self.add_url_rule(f"/{self._api_version}/", view_func=self._index, methods=["GET"])
        self.add_url_rule(f"/{self._api_version}/-/health", view_func=self._health, methods=["GET"])
        self.add_url_rule(f"/{self._api_version}/workflow/check", view_func=self._check, methods=["HEAD"])
        self.add_url_rule(f"/{self._api_version}/workflow/run", view_func=self._run, methods=["POST"])
        self.register_error_handler(500, self._server_error_handler)
        self.register_error_handler(HTTPException, self._base_error_handler)

        self._post_init()

    def _post_init(self) -> None:
        """Initialise Sentry and validate configuration."""
        self.logger.info("Starting AirNet workflow API ...")
        self.app_config.validate()
        self.lantern_config.validate()
        self.logger.info(self.app_config.dumps_safe())
        self.logger.info(self.lantern_config.dumps_safe())

        sentry_sdk.init(
            dsn=self.app_config.SENTRY_DSN if self.app_config.ENABLE_FEATURE_SENTRY else "",
            release=self.app_config.VERSION,
            environment=self.app_config.API_ENVIRONMENT,
            integrations=[LoggingIntegration(level=self.app_config.SENTRY_FORWARD_LOG_LEVEL)],
            data_collection={"user_info": False},
            traces_sample_rate=0,
            profile_session_sample_rate=0,
        )
        sentry_sdk.logger.info(
            "Starting API",
            attributes={
                **{f"config.{k}": v for k, v in self.app_config.dumps_safe().items()},
                **{f"config_lantern.{k}": v for k, v in self.lantern_config.dumps_safe().items()},
            },
        )

        self._api_start = time.monotonic()

    @staticmethod
    def _check_digest(a: str, b: str) -> bool:
        """Securely check if two strings are equal."""
        return compare_digest(a.encode(), b.encode())

    def _check_basic_auth(self, auth: Authorization | None) -> bool:
        """Check if a username/password combination is valid."""
        if not auth or auth.type != "basic" or not auth.username or not auth.password:
            return False
        return self._check_digest(auth.username, self.app_config.API_AUTH_USERNAME) and self._check_digest(
            auth.password, self.app_config.API_AUTH_PASSWORD
        )

    def _http_problem(
        self,
        tag_id: WorkflowApiErrorTag,
        title: str,
        status: HTTPStatus,
        code: int | str | None = None,
        detail: str | None = None,
    ) -> Response:
        """
        Return an HTTP problem formatted response.

        Set `tag_id` to complete the problem type member, along with title and optionally code (for Flask) and detail.

        As per the proposed RFC: https://www.rfc-editor.org/info/rfc9457/

        Uses the TAG URI scheme as per the RFC: https://www.rfc-editor.org/info/rfc4151
        (Ref: https://www.rfc-editor.org/info/rfc9457/#section-3.1.1-6)
        """
        payload: dict = {"type": f"{self._tag_base}:{tag_id.value}", "status": status, "title": title}
        if code:
            payload["code"] = code
        if detail:
            payload["detail"] = detail
        response = jsonify(payload)
        response.status_code = status
        response.content_type = "application/problem+json"
        return response

    def _run_workflow(self) -> None:
        """
        Execute workflow if idle.

        Idle status determined by a file lock, raising `WorkflowBusyError` if locked / already running.

        Data and service clients are re-initialised on each run to avoid stale API tokens.
        """
        self.logger.info("Running workflow")

        self.app_config.API_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
        with self.app_config.API_LOCK_PATH.open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise WorkflowBusyError from exc

            arc_client, deposit_client, snapshot_client, catalogue = init_clients(
                logger=self.logger, config=self.app_config, config_lantern=self.lantern_config
            )
            with TemporaryDirectory() as tmp_dir:
                run_airnet_workflow(
                    logger=self.logger,
                    config=self.app_config,
                    catalogue=catalogue,
                    arc_client=arc_client,
                    deposit_client=deposit_client,
                    snapshot_client=snapshot_client,
                    base_path=Path(tmp_dir),
                )

    # routes

    def _base_error_handler(self, error: HTTPException) -> ResponseReturnValue:
        """Return JSON instead of HTML for HTTP errors."""
        # start with the correct headers and status code from the error
        response = error.get_response()
        return self._http_problem(
            tag_id=WorkflowApiErrorTag.UNKNOWN,
            title=error.name,
            code=error.code,
            detail=error.description,
            status=HTTPStatus(response.status_code),
        )

    def _server_error_handler(self, _error: InternalServerError) -> ResponseReturnValue:
        """Error handler for unhandled exceptions."""
        t = WorkflowApiErrorTag.WORKFLOW_FAILED if request.endpoint == "_run" else WorkflowApiErrorTag.REQUEST_FAILED
        return self._http_problem(
            tag_id=t, title=t.value.replace("_", " ").title(), status=HTTPStatus.INTERNAL_SERVER_ERROR
        )

    def _bare_index(self) -> ResponseReturnValue:
        """
        Provide basic API entrypoint and information (no version).

        Redirect to current API version index.
        """
        return self.redirect(url_for("_index"), code=HTTPStatus.FOUND)

    def _health(self) -> ResponseReturnValue:
        """
        Report API health.

        Response formatted as per draft RFC: https://datatracker.ietf.org/doc/html/draft-inadarei-api-health-check-06
        """
        status_code = HTTPStatus.OK

        payload = cast(
            "dict[str, Any]",
            {
                "status": "pass",
                "version": self._api_version.replace("v", ""),
                "releaseId": self.app_config.VERSION,
                "notes": [],
                "description": self._info_description,
                "checks": {
                    "uptime": [
                        {
                            "componentType": "system",
                            "observedValue": round(time.monotonic() - self._api_start, 2),
                            "observedUnit": "s",
                            "status": "pass",
                            "time": datetime.now(tz=UTC).isoformat(),
                        }
                    ],
                },
                "links": self._info_links,
            },
        )

        if self.app_config.API_LOCK_PATH.exists():
            workflow_duration = round(time.monotonic() - self.app_config.API_LOCK_PATH.stat().st_ctime, 2)
            threshold = 5 * 60  # 5m

            payload["status"] = "warn"
            payload["notes"].append("Workflow is locked and should be running.")
            payload["checks"]["workflowLock"] = {
                "componentType": "component",
                "observedValue": workflow_duration,
                "observedUnit": "s",
                "status": "warn",
                "time": datetime.now(tz=UTC).isoformat(),
            }

            if workflow_duration > threshold:
                status_code = HTTPStatus.INTERNAL_SERVER_ERROR
                payload["status"] = "fail"
                payload["notes"].append(
                    "Workflow has been locked longer than expected any may have stalled, check for failures."
                )
                payload["checks"]["workflowLock"]["status"] = "fail"

        response = jsonify(payload)
        response.status_code = status_code
        response.content_type = "application/health+json"
        return response

    def _index(self) -> ResponseReturnValue:
        """
        Provide basic API entrypoint and information (current version).

        Tags are based on UKRI Terraform conventions, where relevant, for consistency.
        """
        return {
            "description": self._info_description,
            "tags": {
                "Project": self.app_config.NAME,
                "Environment": self.app_config.API_ENVIRONMENT,
                "ServiceOwner": self._contact_email,
                "TechLead": self._contact_email,
                "DataClassification": "OFFICIAL-SENSITIVE",
            },
            "links": self._info_links,
        }, HTTPStatus.OK

    def _check(self) -> ResponseReturnValue:
        """Report whether the workflow is running and therefore locked."""
        status = HTTPStatus.LOCKED if self.app_config.API_LOCK_PATH.exists() else HTTPStatus.OK
        return "", status

    def _run(self) -> ResponseReturnValue:
        """API wrapper around workflow execution."""
        start = time.monotonic()

        if not self._check_basic_auth(request.authorization):
            response = self._http_problem(
                tag_id=WorkflowApiErrorTag.UNAUTHORISED,
                title="Unauthorised",
                detail="Invalid credentials. Check values are encoded as HTTP basic auth.",
                status=HTTPStatus.UNAUTHORIZED,
            )
            response.headers["WWW-Authenticate"] = 'Basic realm="AirNet"'
            return response

        try:
            self._run_workflow()
        except WorkflowBusyError:
            return self._http_problem(
                tag_id=WorkflowApiErrorTag.WORKFLOW_LOCKED,
                title="Workflow Locked",
                detail="Workflow is already running and is locked. Try again later or contact support if this persists.",
                status=HTTPStatus.LOCKED,
            )

        return {
            "type": f"{self._tag_base}:workflow-successful",
            "title": "Workflow Successful",
            "status": HTTPStatus.OK,
            "duration": round(time.monotonic() - start, 2),
        }, HTTPStatus.OK


def create_app() -> WorkflowApi:
    """For `flask run` CLI and `pytest-flask` compatibility."""
    return WorkflowApi()
