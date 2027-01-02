# BAS Air Unit Network Utility (AirNet)

A Python library and workflow to process routes and waypoints used by the British Antarctic Survey (BAS) Air Unit.

## Overview

This project consists of:

- a library to create outputs for a network of routes and waypoints in a variety of formats
- a workflow to update a data catalogue record with deposited outputs created from source data using the library
- an API to trigger this workflow, ultimately for by GIS applications such as ArcGIS Experience Builder

<!-- pyml disable md028 -->
> [!NOTE]
> This project is focused on needs within the British Antarctic Survey. It has been open-sourced in case parts are of
> interest to others. Some resources, indicated with a '🛡' or '🔒' symbol, can only be accessed by BAS staff or
> project members respectively. Contact the [Project Maintainer](#project-maintainer) to request access.

> [!NOTE]
> This project is further focused on the needs of the BAS Air Unit and their main travel network, with outputs
> tailored to Air Unit requirements, constraints and conventions.
<!-- pyml enable md028 -->

### Background

This project was developed in response to discussions with the BAS Air Unit to simplify and ensure the sustainability
of the process used to generate outputs of their network in the formats required for their navigation instruments and
reference.

> [!TIP]
> BAS staff can read more about this background in
> [MAGIC/ops-support#134 🛡](https://gitlab.data.bas.ac.uk/MAGIC/ops-support/-/issues/134).

### Access

> [!TIP]
> Current travel network outputs are available to authorised users from the
> [BAS Data Catalogue](https://data.bas.ac.uk/items/38406391-12ed-4a0d-8145-12c541856e5d).

### Intended device support

[FPL](/docs/formats.md#fpl) outputs are intended for:

- Garmin 950 GPS units fitted to BAS aircraft
- Garmin 660 GPS units used by BAS pilots

## Installation

### Core library installation

The core `airnet` library requires:

- Python 3.12+
- `libxml2` and the `xmllint` binary available on your `$PATH`, for validating FPL outputs
- `weasyprint` [Dependencies](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html#installation), for
   generating PDF outputs

To install the core library via `uv` via a GitLab Python package index:

```text
% uv add airnet --index-url="https://gitlab.data.bas.ac.uk/api/v4/projects/984/packages/pypi/simple"
```

You may need to pin this package to this index if you are using multiple custom indexes:

```toml
dependencies = [
    "airnet>=0.6.0",
]

[[tool.uv.index]]
name = "airnet"
url = "https://gitlab.data.bas.ac.uk/api/v4/projects/984/packages/pypi/simple"

[tool.uv.sources]
airnet = { index = "airnet" }
```

### Automation installation

The [E2E workflow](/docs/workflow.md) is provided as a separate `airnet-automation` package, which depends on:

- the [Core Library](#core-library-installation)
- the [Lantern 🏮](https://github.com/antarctica/lantern) data catalogue

To install the core library via `uv` via a GitLab Python package index:

```text
% uv add airnet-automation --index-url="https://gitlab.data.bas.ac.uk/api/v4/projects/984/packages/pypi/simple"
```

<!-- pyml disable md028 -->
> [!TIP]
> See the [Core Library](#core-library-installation) for configuring this index in a `pyproject.toml` file, replacing
> `airnet = { index = "airnet" }` with `airnet-automation`.

> [!TIP]
> See the [API](/docs/api.md#deployment) documentation for deploying the automation API which uses this package.
<!-- pyml enable md028 -->

## Usage

### Core library usage

This library is intended for use within other applications rather than as a standalone utility.

Functionality is exposed through the `airnet.networks.bas_air_unit_main.BasAirUnitMainNetwork`
[Network](/docs/networks.md) class, which accepts a list of [Waypoints](/docs/data-model.md#waypoints),
[Routes](/docs/data-model.md#routes), a last data update date, and an output path. Class methods dump combinations of
waypoint and route features to files in [Supported Formats](/docs/formats.md#supported-formats) into the output path.

Input waypoints and routes are intended to come from GeoJSON feature collections. Expected properties are defined in
[Base Models](/docs/data-model.md), which can also load from GeoJSON features.

> [!TIP]
> It is strongly recommended to set a consistent coordinate precision when loading from GeoJSON.

### Core library example

For a minimal network of one waypoint used in one route, with required properties only:

```python
import sys
import json
import logging
from datetime import date
from pathlib import Path

import geojson

from airnet.models.base.route import Route
from airnet.models.base.waypoint import Waypoint
from airnet.networks.bas_air_unit_main import BasAirUnitMainNetwork

logger = logging.getLogger("app")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler(sys.stdout))

# 1. Simulate data

waypoints_data = {
    "features": [
        {
            "geometry": {"coordinates": [-75.19043, -70.830248], "type": "Point"},
            "properties": {"identifier": "A"},
            "type": "Feature",
        }
    ],
    "type": "FeatureCollection",
}
routes_data = {
    "features": [
        {
            "geometry": {
                "coordinates": [
                    waypoints_data["features"][0]["geometry"]["coordinates"],
                    waypoints_data["features"][0]["geometry"]["coordinates"],
                ],
                "type": "LineString",
            },
            "properties": {"identifier": "01 A TO A"},
            "type": "Feature",
        }
    ],
    "type": "FeatureCollection",
}
waypoints_raw = json.dumps(waypoints_data)
routes_raw = json.dumps(routes_data)
updated_at_raw = "2026-11-23"

# 2. load data, as GeoJSON, then as waypoint and route base models

waypoints_geojson = geojson.loads(waypoints_raw)
routes_geojson = geojson.loads(routes_raw)
waypoints = [Waypoint.loads_feature(wp) for wp in waypoints_geojson.features]
routes = [Route.loads_feature(feature=r, reference_waypoints=waypoints) for r in routes_geojson.features]

# 3. Create network instance with loaded data

updated_at = date.fromisoformat(updated_at_raw)
network = BasAirUnitMainNetwork(
    logger=logger, update_at=updated_at, output_path=Path("out"), waypoints=waypoints, routes=routes
)

# 4. Generate outputs

network.dump_waypoints_csv()
network.dump_network_gpx()
network.dump_waypoints_fpl()
network.dump_routes_fpl()
network.dump_waypoints_report_pdf()

# (debug)

network.log_summary()
network.log_distribution_context()
```

This will create as outputs:

```text
out/
├── CSV
│  ├── 00_WAYPOINTS_DDM_2026_11_23.csv
│  └── 00_WAYPOINTS_DD_2026_11_23.csv
├── FPL
│  ├── 00_WAYPOINTS_2026_11_23.fpl
│  └── 01_A_TO_A.fpl
├── GPX
│  └── 00_NETWORK_2026_11_23.gpx
└── PDF
   └── 00_WAYPOINTS_2026_11_23.pdf

5 directories, 6 files
```

#### Real network verification

To generate outputs for the real travel network for verification:

1. create and populate an `.env` file {1}
2. run the `verify` [Developer Task](/docs/dev.md#development-tasks)

> [!TIP]
> This will produce a local `out/` directory with generated outputs. Task logs include context for distribution options.

{1}

```dotenv
# create an AGOL developer credentials item with access to read all items (as waypoints have non-organisation sharing)
AIRNET_VERIFY_AGOL_CLIENT_ID="x"
AIRNET_VERIFY_AGOL_CLIENT_SECRET="x"

AIRNET_VERIFY_AGOL_LAYER_ID_WAYPOINTS="x"
AIRNET_VERIFY_AGOL_LAYER_ID_ROUTES="x"
```

#### Route waypoint matching troubleshooting

If a route fails to load due to waypoints not matching vertexes,

1. create and populate an `.env` file (see [Real Network Verification](#real-network-verification) task)
2. run the `check-route` [Developer Task](/docs/dev.md#development-tasks), with a flight plan index via `--index` {1}

{1}

```text
% uv run task check-route --index 13`
```

### ArcGIS Pro usage

This library can be used within ArcGIS Pro via a Python notebook in `resources/arcgis-local.ipynb`.

<!-- pyml disable md028 -->
> [!NOTE]
> This is intended for use by MAGIC team members to generate outputs locally as a fallback where wider automation is
> unavailable.

> [!TIP]
> Authorised users can access a pre-configured ArcGIS Project from
> [ArcGIS Online 🔒](https://bas.maps.arcgis.com/home/item.html?id=90a6a3a66ec9437cbe16b0f382a0eaa0#overview).
<!-- pyml enable md028 -->

### Automation usage

The [E2E Workflow](/docs/workflow.md) is intended to be accessed as an
[ArcGIS Geoprocessing Service](/docs/api.md#arcgis-service) via an underlying HTTP API.

> [!TIP]
> This geoprocessing service is intended to be integrated within GIS applications, namely experience builder for
> manually triggering the workflow when a source data editing session ends and new outputs are required.

## Implementation

See [Data Model](/docs/data-model.md) and [Formats](/docs/formats.md) documentation for the core library.

See [Workflow](/docs/workflow.md) documentation for the end-to-end (E2E) workflow.

See [API](/docs/api.md) documentation for the HTTP and ArcGIS geoprocessing APIs wrapping the workflow.

## Developing

See [Development](/docs/dev.md) documentation.

## Releases

- [all releases 🛡](https://gitlab.data.bas.ac.uk/MAGIC/air-unit-network-dataset/-/releases)
- [latest release 🛡](https://gitlab.data.bas.ac.uk/MAGIC/air-unit-network-dataset/-/releases/permalink/latest)

> [!NOTE]
> Starting in version 0.8.0, this project consists of multiple packages released together as a unified version.

## Related projects

Key related projects:

- [Operations GIS 🛡️](https://gitlab.data.bas.ac.uk/MAGIC/operations/operations-gis)
- [Lantern 🏮 (🛡)️](https://gitlab.data.bas.ac.uk/MAGIC/lantern)

## Project maintainer

Mapping and Geographic Information Centre ([MAGIC](https://www.bas.ac.uk/teams/magic)), British Antarctic Survey
([BAS](https://www.bas.ac.uk)).

Project lead: [@felnne](https://www.bas.ac.uk/profile/felnne).

## Data protection

A Data Protection Impact Assessment (DPIA) is not in place for this project.

## Licence

Copyright (c) 2022-2026 UK Research and Innovation (UKRI), British Antarctic Survey (BAS).

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
