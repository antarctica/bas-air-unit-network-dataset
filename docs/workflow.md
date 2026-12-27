# BAS Air Unit Network Utility (AirNet) - Workflow

## Overview

An opinionated Python workflow to generate reference outputs for access by end-users.

As a process the workflow:

- Fetches [Source Data](#source-data) from authoritative ArcGIS Online feature layers as GeoJSON feature collections
- parses features as [Routes](/docs/data-model.md#routes) and [Waypoints](/docs/data-model.md#waypoints) into a
  [Network](/docs/networks.md#bas-air-unit-travel-network)
- exports CSV, FPL, GPX and PDF [Outputs](#outputs) from the network to a temporary directory
- [Snapshots](#snapshots) outputs and source feature collections to enable point in time recovery
- [Deposits](#deposit) outputs in the MAGIC Resource Distribution service for secure access by end-users
- Updates and publishes a [Data Catalogue Record](#data-catalogue-record) describing outputs for discovery by end-users
- Optionally triggers an outgoing [Webhook](#webhook) on completion, enabling wider automation

Progress through the workflow can be tracked using a Python standard logger and optionally [Sentry](#sentry).

## Source data

Source data describing routes and waypoints is assumed to come from separate authoritative layers, accessible as ArcGIS
feature services.

Uses the [MAGIC Distribution ArcGIS Client](https://github.com/antarctica/lantern/blob/main/docs/libraries.md#arcgis)
to query layer features as GeoJSON feature collections.

## Outputs

An `packages.airnet_automation.workflow.Outputs` class is responsible for:

- [Loading](#loading-network) a [Network](/docs/networks.md)
- Generating CSV, FPL, GPX and PDF outputs to a temporary directory for further processing
- [Snapshotting](#snapshots) outputs
- [Depositing](#deposit) outputs as resource artefacts

Uses the core AirNet library to parse features, construct the network and generate outputs.

### Loading network

A [BAS Air Travel Network](/docs/networks.md#bas-air-unit-travel-network) instance is available as a cached property.

The network is loaded by:

- fetching [Source Data](#source-data) as GeoJSON feature collections
- parsing features into [Routes](/docs/data-model.md#routes) and [Waypoints](/docs/data-model.md#waypoints) models
- getting the last data edit time for the waypoints layer for the network last updated date
- constructing a network instance using these properties

## Snapshots

[Source](#source-data) layers (as GeoJSON feature collections) and [Outputs](#outputs) generated from these are
versioned as files within a SharePoint document library using stable file names to utilise SharePoint's built-in file
versioning capabilities.

These snapshots are intended for historical comparison (including reconstruction from source data as output generation
logic changes) and as a limited form of point in time recovery where source data is temporarily unsuitable.

<!-- pyml disable md028 -->
> [!CAUTION]
> This workflow and data access systems it utilises MUST NOT be relied upon for data recovery. Snapshots are created
> and maintained on a best efforts basis only.

> [!NOTE]
> Accessing snapshots and regenerating outputs etc. is a manual action this workflow does not cover.
<!-- pyml enable md028 -->

Uses a simple `packages.airnet_automation.workflow.SnapshotsClient`, extending the
[MAGIC Distribution SharePoint Client](https://github.com/antarctica/lantern/blob/main/docs/libraries.md#sharepoint),
to snapshot files.

> [!NOTE]
> This simple client does not check if a file has changed between versions, and so versions may not be distinct.

## Deposit

Generated [Outputs](#outputs) are deposited in the
[MAGIC Resource Distribution 🛡️](https://gitlab.data.bas.ac.uk/MAGIC/resource-distribution) service as file artefacts,
related to, and with access permissions set by, the relevant [Catalogue Record](#data-catalogue-record).

Uses the
[MAGIC Resource Distribution Client](https://github.com/antarctica/lantern/blob/main/docs/libraries.md#magic-resource-distribution).

## Data catalogue record

A BAS Data Catalogue record represents the main travel network, enabling discovery of [Outputs](#outputs) and
[Source Layers](#source-data), defining suitable constraints and linking to related resources.

Targeted properties are updated within a pre-existing/populated record including:

- revision date and metadata date stamp
- edition and citation
- geographic extent
- distribution options (for [Outputs](#outputs) and references to [Source Layers](#source-data))

> [!NOTE]
> Other record properties need to be updated
> [Manually](https://github.com/antarctica/lantern/blob/main/docs/supplemental/non-interactive-publishing.md#manually-updating-records).

The record is the published using the
[Lantern 🏮 Non-Interactive Publishing](https://github.com/antarctica/lantern/blob/main/docs/supplemental/non-interactive-publishing.md#manually-updating-records)
workflow, calling a [Webhook](#webhook).

An `packages.airnet_automation.workflow.AirNetRecord` class extends the base catalogue `Record` class with `loads` and
`publish` methods.

## Webhook

A webhook can be optionally configured to run on completed workflow executions.

If configured, the webhook is called by the internal [Catalogue Record](#data-catalogue-record) publishing workflow.

## Logging

The workflow requires a Python standard logger to pass to coordinated clients.

> [!TIP]
> Most messages are logged at the *INFO* level.

## Sentry

[Sentry](https://sentry.io/) can be optionally used for error monitoring and remote progress logging by configuring a
Python Sentry SDK instance. Sentry specific logging is defined for stages during the workflow with attached attributes for
progress monitoring, and to aid with troubleshooting.

<!-- pyml disable md028 -->
> [!TIP]
> Sentry can optionally include more verbose standard [Logging](#logging) messages using the `level` SDK option.
>
> Sentry can optionally raise logging messages >= to a level as errors using the `event_level` SDK option (in addition
> to any raised exceptions).

> [!IMPORTANT]
> Sentry error monitoring and logging is enabled when using the [Workflow Entrypoint](#workflow-entrypoint).
<!-- pyml enable md028 -->

## Usage

The workflow is triggered by calling the `packages.airnet_automation.workflow::run` function, which requires a
[Config](#config) object and various clients for acquiring, depositing and publishing data and catalogue records.

### Workflow entrypoint

> [!IMPORTANT]
> A reference/temporary entrypoint is defined in the `packages.airnet_automation.main::main` function.

## Setup

This workflow requires:

- ArcGIS feature layers enabled as feature services (for [Source Data](#source-data))
- a folder within a SharePoint document library (for storing [Snapshots](#snapshots))
- ArcGIS OAuth client credentials (developer credentials item), granted access to relevant feature layers
- Entra OAuth client credentials (app registration), granted write access via the `Sites.Selected` permission to:
  - the SharePoint site containing the document library and folder used for snapshots
  - the SharePoint site used for the MAGIC Resource Distribution service (for [Depositing Outputs](#deposit))
- a [Bootstrapped](https://github.com/antarctica/lantern/blob/main/docs/supplemental/non-interactive-publishing.md#bootstrapping)
  non-interactive publishing workflow with a record including:
  - suitable access, usage and security constraints
  - included in any relevant collections or other aggregations
- optionally, a [Sentry](#sentry) project (for remote error monitoring and/or logging)
- optionally, an endpoint serving as an outbound [Webhook](#webhook) (such as a Microsoft Power Automate flow)

> [!IMPORTANT]
> mention in readme usage that sentry logs provide visibility.
> Update refs to Lantern docs with 0.17.x tags not floating main

## Config

The workflow uses `packages.airnet_automation.workflow.Config` class combining:

- workflow specific settings (source layer IDs, optional webhook endpoint, etc.)
- [Lantern 🏮](https://github.com/antarctica/lantern/blob/main/docs/config.md) config (for the record publishing)

Required config values can be provided as environment variables, or as a `.env` file in the working directory.

<!-- pyml disable md028 -->
> [!TIP]
> See `packages/airnet-automation/.env.tpl` for a template and example of required variables.

> [!NOTE]
> Workflow config options are distinct from config options required by core library tasks and can be combined in a
> single `.env` file.
<!-- pyml enable md028 -->
