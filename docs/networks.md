# BAS Air Unit Network Dataset - Networks

Networks combine a set of waypoint and route features into a named entity (e.g. a network of project sites vs. station
runways).

## Network Model

`bas_air_unit_network_dataset.models.base.network.Network`

A [Base](/docs/data-model.md#base-models) is available, intended as a super class for per network classes providing
specific functionality.

These subclasses SHOULD define methods to generate/render and save outputs for relevant [Formats](/docs/formats.md).

## BAS Air Unit travel network

`bas_air_unit_network_dataset.networks.bas_air_unit_main.BasAirUnitMainNetwork`

> [!NOTE]
> This is the only network supported by this library.

Generates a set of outputs specific to the requirements of the BAS Air Unit, for their main network of routes and
waypoints. Outputs for this network use specific file naming and coordinate formatting.

File names (except FPL routes), and some file contents, incorporate a revision date indicating when source data for the
network last changed.
