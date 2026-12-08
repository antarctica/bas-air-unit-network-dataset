# BAS Air Unit Network Dataset - Data model

## Waypoints

Features representing landing sites used by the Air Unit, usually co-located with a BAS Operations depot, field camp
or science/monitoring instrument. A waypoint MAY be part of many [Routes](#routes).

For example: *Rothera*, *Fossil Bluff*.

<!-- pyml disable md013 -->
| Property           | Name             | Type                           | Occurrence | Length | Description                                                | Example                                  |
|--------------------|------------------|--------------------------------|------------|--------|------------------------------------------------------------|------------------------------------------|
| `identifier`       | Identifier       | String                         | 1          | 1-6  | Unique reference                                           | 'ALPHA'                                  |
| `geometry`         | Geometry         | Geometry (2D Point, EPSG:4326) | 1          | 1      | Position or location as a single coordinate                | 'SRID=4326;Point(-75.014648 -69.915214)' |
| `name`             | Name             | String                         | 0-1        | 1-17 | Full or formal name                                        | 'Alpha 001'                              |
| `colocated_with`   | Co-located With  | String                         | 0-1        | 1-.. | Features (from other domains) associated with the waypoint | 'Depot: Foo'                             |
| `last_accessed_at` | Last Accessed At | Date                           | 0-1        | 1-.. | When the Waypoint was last accessed or visited             | '2014-12-24'                             |
| `last_accessed_by` | Last Accessed By | String                         | 0-1        | 1-.. | Who last accessed or visited the Waypoint                  | 'Conwat'                                 |
| `fuel`             | Fuel             | Integer                        | 0-1        | 1-.. | Fuel (amount)                                              | '10'                                     |
| `elevation_ft`     | Elevation (ft)   | Integer                        | 0-1        | 1-.. | Elevation (in feet)                                        | 1200                                     |
| `comment`          | Comment          | String                         | 0-1        | 1-.. | Freetext description or comments                           | 'Alpha 001 is on a high ridge ...'       |
| `category`         | Category         | String                         | 0-1        | 1-.. | Grouping label                                             | 'Islands'                                |
<!-- pyml enable md013 -->

### Waypoint identifier

Identifiers:

* MUST be between 1 and 6 uppercase alphanumeric characters without spaces (A-Z, 0-9)
* MUST be unique across all waypoints

### Waypoint geometry

Geometries:

* MUST consist of a longitude (X) and latitude (Y) coordinate (2D point)
* MUST be expressed in decimal degrees using the EPSG:4326 projection
* MUST be unique across all waypoints

### Waypoint name

If specified, names:

* MUST be between 1 and 17 uppercase alphanumeric or space characters (A-Z, 0-9, ' ')

### Waypoint last accessed at

If specified, last accessed at:

* MUST be expressed as an [ISO 8601-1:2019](https://www.iso.org/standard/70907.html) date instant

> [!NOTE]
> Both or neither of the 'last accessed at' and 'last accessed by' properties MUST be set, not one or the other.

### Waypoint last accessed by

If specified, last accessed by:

* SHOULD unambiguously reference an individual

> [!NOTE]
> Both or neither of the 'last accessed at' and 'last accessed by' properties MUST be set, not one or the other.

### Waypoint fuel

If specified, fuel:

* MUST be a positive integer

### Waypoint elevation

If specified, elevation:

* MUST be a positive integer
* MUST be expressed in feet

## Routes

Features representing formally defined, frequently travelled, paths between two or more Waypoints, as opposed to ad-hoc
paths. A route MUST contain one or more [Waypoints](#waypoints).

For example: 'ROTHERA TO FOSSIL BLUFF'.

<!-- pyml disable md013 -->
| Property          | Name      | Type                      | Occurrence | Length | Description           | Example                      |
|-------------------|------------------|-------------------------------------|------------|-----------|----------------------------|------------------------------------------|
| `name`            | Name      | String                    | 1          | 1-25 | Name or reference     | '01 ALPHA TO BRAVO'          |
| `geometry`         | Geometry         | Geometry (2D Linestring, EPSG:4326) | 1          | 1      | Ordered set of coordinates | 'SRID=4326;LINESTRING((-75.014648 -69.915214),...)' |
| `waypoints`       | Waypoints | List of Waypoint entities | 1        | 1..*      | Sequence of Waypoints | -                            |
<!-- pyml enable md013 -->

### Route name (Route)

Names:

* MUST be between 1 and 25 uppercase alphanumeric or space characters (A-Z, 0-9, ' ')
* MUST start with a zero padded flight plan number between 1 and 98, separated by a space from other name elements
* MUST be unique across all routes

### Route geometry

Route geometries MUST be calculated from member [Waypoints](#route-waypoints), with each waypoint forming a node.

### Route waypoints

Route waypoints:

* MUST be a subset of the set of [Waypoints](#waypoints)
  * i.e. waypoints in routes MUST be drawn from a common set, rather than defined ad-hoc or inline within a Route
* MAY be included multiple times
  * i.e. the start and end of a route CAN be the same waypoint

## Base models

`bas_air_unit_network_dataset.models.base`

Python dataclasses implementing the [Waypoint](#waypoints) (`waypoint.Waypoint`) and [Route](#routes) (`route.Route`)
entities are available as base models.

The `Route` class contains an ordered list of `Waypoint` instances, with multiple routes able to contain the same
waypoints (including multiple times within the same route).

These dataclasses include:

* post validation methods to check maximum lengths and other requirements
* properties for derived properties where applicable (e.g. for geometries)
* `loads_feature()` methods to construct instances from applicable GeoJSON features

Additional utility models are provided for:

* Waypoint categories (`category.Category`, `categories.Categories`)
* [Networks](/docs/networks.md) (`network.Network`) of waypoints and routes

Separate models are used for each supported [Format](/docs/formats.md).

### Loading route features

To load waypoints for a route from a route linestring feature, a list of possible waypoint features is needed. When
loading, each vertex is matched to the corresponding waypoint by coordinate rather than identifier (as routes are
represented as linestring geometries).

Coordinates are matched ideally exactly, or to account for differences in rounding at differing source precision, a
nearest coordinate match, within ±0.001 on any axis.

> [!TIP]
> For example `-69.8454999` and `-69.8455001` round to either `-69.845` or `-69.846` at a target precision of three
> decimal places.

Non-matching, or ambiguous matching, vertexes are ignored. Waypoints are ordered as they appear within the linestring.

> [!WARNING]
> If waypoints are moved, route geometries MUST be updated to match or the entire route will not be generated.
