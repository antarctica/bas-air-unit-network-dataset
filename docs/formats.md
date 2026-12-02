# BAS Air Unit Network Dataset - Formats

## Supported formats

Format use-cases:

| Format | Use Case                               |
|--------|----------------------------------------|
| CSV    | Human readable, unformatted            |
| GPX    | Machine readable, handheld GPS         |
| FPL    | Machine readable, aircraft GPS         |
| PDF    | Human readable, formatted for printing |

Format details:

<!-- pyml disable md013 -->
| Format | Name                     | Version | File Type | Encoding    | Open Format          | Restricted Attributes | Extensions Available | Extensions Used |
|--------|--------------------------|---------|-----------|-------------|----------------------|-----------------------|----------------------|-----------------|
| CSV    | Comma Separated Value    | N/A     | Text      | UTF-8 + BOM | Yes                  | No                    | No                   | N/A             |
| GPX    | GPS Exchange Format      | 1.1     | XML       | UTF-8       | Yes                  | Yes                   | Yes                  | No              |
| FPL    | (Garmin) Flight Plan     | 1.0     | XML       | UTF-8       | No (Vendor Specific) | Yes                   | Yes                  | No              |
| PDF    | Portable Document Format | ?       | Binary    | UTF-8       | No (Vendor Specific) | No                    | Yes                   | No             |
<!-- pyml enable md013 -->

Outputs produced for each format:

| Format | Each Waypoint | Each Route | All Waypoints (Only) | All Routes (Only) | Waypoints and Routes (Combined) |
|--------|---------------|------------|----------------------|-------------------|---------------------------------|
| CSV    | ❌            | ❌         | ✅                  | ❌            | ❌                              |
| GPX    | ❌            | ❌         | ❌               | ❌            | ✅                             |
| FPL    | ❌            | ✅        | ✅                  | ❌                | ❌                              |
| PDF    | ❌            | ❌         | ✅                  | ❌                | ❌                              |

## Format models

`bas_air_unit_network_dataset.models.formats`

Python dataclasses for each format are used to implement format specific conventions and logic for
[Base Entities](/docs/data-model.md#base-models). These classes include:

* `loads()` methods to construct instances from applicable base models (i.e. a waypoint or route)
* `dumps()` methods to return format specific instances of a waypoint or route

> [!NOTE]
> Models do not produce outputs themselves, see [Networks](/docs/networks.md).

## Exporters

`bas_air_unit_network_dataset.exporters`

Where possible, in-built or third-party packages are used for generating outputs in each format.

Where unavailable or specific functionality is needed, an exporter class is used.

## CSV

Generated using the built-in Python dict writer module.

Notes:

* for compatibility with Microsoft Excel, CSV outputs include the UTF-8 Byte Order Mark (BOM)
* CSV outputs use the first row as a column names header
* waypoint geometries can be included as separate latitude (Y) and longitude (X) columns in either:
  * decimal degrees (`latitude_dd`, `longitude_dd` columns) - native format
  * degrees, decimal minutes (`latitude_ddm`, `longitude_ddm` columns) - format used in aviation
* uses a `-` as a placeholder for null properties

Limitations:

* all properties are encoded as strings
* CSV outputs are not validated

## GPX

Generated using the third-party `gpxpy` package.

Notes:

* GPX outputs are validated against the GPX XSD schema automatically

Limitations:

* GPX metadata fields (author, last updated, etc.) are not populated
* the GPX comment field is set to the waypoint name property only, as GPS devices used by the Air Unit only support
  comments of upto 16 characters

## FPL

Generated using an internal [Exporter](#exporters) using `lxml`.

FPL outputs consist of:

* a waypoints file, listing all waypoints and their geometries
* per route files, referencing waypoints from the waypoints file via identifier

Notes:

* FPL outputs are validated against a custom version of the Garmin [FPL XSD schema](#fpl-xml-schema) automatically
* route names will use spaces instead of underscores in FPL outputs, as underscores aren't allowed

Limitations:

* FPL files support a maximum of 98 unique flight plan indexes for routes
* each route supports a maximum of 3,000 waypoints
* route names are limited to 25 characters
* waypoint 'colocated with' 'last accessed at', 'last accessed by', fuel, elevation, comment and category properties
  are not included in FPL waypoints due to limited space in allowed properties
* underscore ('_') characters are stripped from route names *within* FPL files (rather than the names *of* FPL
  files), any underscores are replaced with spaces (' ') to work around this limitation
* FPL metadata fields (author, last updated, etc.) are not populated

### FPL XML schema

A copy of the Garmin FPL [XML/XSD Schema](http://www8.garmin.com/xmlschemas/FlightPlanv1.xsd), is included locally in
this project to validate generated FPL outputs. This schema cannot be used for validation in its raw published form, as
it contains invalid regular expressions. A modified version, with corrected regular expressions, is therefore used,
which hopefully matches Garmin's intentions.

To produce FPL files that match those produced by earlier processing scripts used by the BAS Air Unit, a
number of other changes have been made to the local version of the FPL schema. These include:

* removing the requirement for a `<waypoint-table>` element to be included in all FPL files (relevant to route FPLs)
* removing the requirement for all `<waypoint>` elements within `<route>` elements to be included in a
  `<waypoint-table>` element (as a consequence of the above)
* altering the regular expression used for the `<country-code>` element to allow `_` characters

> [!IMPORTANT]
> These latter modifications SHOULD be removed in future through testing with the in-aircraft GPS. See
> [#12 🛡](https://gitlab.data.bas.ac.uk/MAGIC/air-unit-network-dataset/-/issues/32) for more information.

## PDF

Generated as a two-step process:

* HTML is generated using `jinja` templates via the HTML [Exporter](#exporters)
* this content is converted into a PDF using `weasyprint` via the PDF [Exporter](#exporters)

Notes:

* waypoint categories are assigned a unique colour, in a predefined order
* waypoint 'last_accessed_at' is formatted as `YYYY-MMM-DD` where the month is a short name (e.g. `APR` for `April`)
* waypoint geometries are formatted in degrees, decimal minutes (DDM) which fixed precision/padding
* uses a '-' as a placeholder for null properties

Limitations:

* limited to a specific report required by the Air Unit for listing waypoints
* waypoint category names are converted to slugs to create CSS classes, values using only special characters will be
  conflated (e.g. `#` and `!!!` will both have a slug `-`)
* waypoint categories slugs are case-insensitive (e.g. `foo` and `FOO` will both have a slug `foo`)
* due to limited space, some waypoint property names are truncated (`co-located` -> `colocated`, `elevation_ft` ->
  `Elv (Ft)`, `last_accessed_at` -> `Last Visit At`, `last_accessed_by` -> `Last Visit By`)
* waypoint category colours are limited to a maximum of 15, with any additional categories using a fallback (grey)
