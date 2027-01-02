# BAS Air Unit Network Utility (AirNet) - API

## Overview

An simple [Flask](https://flask.palletsprojects.com) HTTP API is available to trigger the
[Automation Workflow](workflow.md) from a remote client.

The API is intended to:

- simplify integration with other systems by:
  - avoiding clients needing to install large numbers of dependencies
  - avoiding clients needing access to all the various downstream services called by the workflow
- prevent concurrent [Workflow](#workflow) executions by multiple callers

## Versioning

The API is versioned with a URL path prefix, e.g. `/v1/...`. The current and supported version is `/v1`.

## OpenAPI definition

An OpenAPI definition is available in `packages/airnet-automation/resources/api.openapi.yml` and acts as a canonical
reference for resources and endpoints the API provides.

## Health check

A health check endpoint is available at `/v1/-/health` conforming to the draft
[API Health Check](https://datatracker.ietf.org/doc/html/draft-inadarei-api-health-check) specification.

This endpoint is intended to:

- demonstrate the API is running and able to respond to requests (for use by monitoring tools and reverse proxies)
- report its configured environment, API version and package version (for verification during [Deployments](#deployment))
- report whether and how long the [Workflow](#workflow) is currently [Locked](#workflow-locking) (for troubleshooting)

## Errors

API errors are returned as JSON, conforming to the proposed
[Problem Details for HTTP APIs](https://datatracker.ietf.org/doc/html/rfc9457) specification.

Errors use API specific `type` property values via the [Tag URI Scheme](https://datatracker.ietf.org/doc/html/rfc4151)
specification, using `tag:magicdev@bas.ac.uk,2026-12-31` as a base.

Supported errors are:

- `tag:magicdev@bas.ac.uk,2026-12-31:unknown-error`
- `tag:magicdev@bas.ac.uk,2026-12-31:request-failed`
- `tag:magicdev@bas.ac.uk,2026-12-31:unauthorised`
- `tag:magicdev@bas.ac.uk,2026-12-31:workflow-failed`
- `tag:magicdev@bas.ac.uk,2026-12-31:workflow-locked`

## Workflow

The API wraps the [Automation Workflow](workflow.md) and:

- [Authenticates](#workflow-authentication) requests
- prevents concurrent workflow executions via [Locking](#workflow-locking)
- returns a suitable JSON response to report success or failure

<!-- pyml disable md028 -->
> [!CAUTION]
> The underlying automation workflow does not support cancellation once triggered.

> [!WARNING]
> Ensure any client request timeouts do not fail the request before it completes (typically 1-3 minutes).
<!-- pyml enable md028 -->

### Workflow authentication

The workflow trigger endpoint is restricted to authorised clients using HTTP basic authentication.

### Workflow locking

To guard against side effects from concurrent workflow executions (depositing outputs and publishing catalogue records),
the API implements a simple file locking mechanism.

Where idle, a workflow execution creates a lock file beefore executing, removing it when complete. Requests from other
clients are rejected with a `423 Locked` response while the lock file exists.

<!-- pyml disable md028 -->
> [!WARNING]
> To fail-safe, the lock file is not automatically removed if the workflow execution fails or is interrupted, making it
> unavailable until manually cleared.

> [!TIP]
> The presence and age of the lock file is included as a [Health](#health-check) check for use with
> [Monitoring](#monitoring) tools.
<!-- pyml enable md028 -->

## Usage

> [!NOTE]
> The API is intended to be used as a [ArcGIS Geoprocessing Service](#arcgis-service) but SHOULD integrate with other
> services.

A generic calling pattern is:

- check whether the workflow is currently locked (via a HEAD request to `/v1/workflow/check`)
- if not, trigger the workflow (via a long-lived, authenticated, POST request to `/v1/workflow/run`)
- check the execution was successful by status code (`200 OK`) and a
  `"type": "tag:magicdev@bas.ac.uk,2026-12-31:workflow-successful"` body property
- handle any [Errors](#errors) as appropriate, including workflow [Locking](#workflow-locking)

> [!TIP]
> Successful workflow responses include how long the workflow took to complete for information.

### ArcGIS service

...

### Deployment

...

### Monitoring

...

## Testing

See [Development](dev.md#automation-api-tests) documentation.
