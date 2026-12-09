# Data licences and attributions

This repository holds code, documentation, trained models and model results. **It does not contain the third-party raw data** they were built from: those are downloaded to `data/raw/` on the user's computer (see the README) and stay under their sources' licences, listed below with the attribution each requires.

| Content | Licence |
|---|---|
| Source code (`twin/`, `tests/`, `research/lit_gap/lit_gap.py`) | MIT — see [`LICENSE`](LICENSE) |
| Trained models (`models/`) and model results (`results/`) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); they are derived from the İBB, ERA5 and Nager.Date data below, whose attributions also apply |
| Documentation (`*.md`) and the synthetic data produced by this code (`output/`: CSV, parquet, reports, plots, videos) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Third-party raw data (`data/raw/`, not in the repository) | Each file stays under its source's licence — see the table below |

> **Synthetic data notice.** The microplastic concentrations, sensor counts, campus population, vehicle counts and pond values under `output/` are **not measurements**; they are produced by the model and simulator in this repository. Do not present them as real measurements. Details: [`DATA_CARD.md`](DATA_CARD.md).

## Third-party data (`data/raw/`, downloaded locally, not distributed)

| File | Source | Licence | Required attribution |
|---|---|---|---|
| `buildings_osm.geojson`, `osm_layers.json`, `itu_campus_boundary.json` | [OpenStreetMap](https://www.openstreetmap.org) (Overpass API, Nominatim) | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) — these files and databases derived from them remain under ODbL | © OpenStreetMap contributors — <https://www.openstreetmap.org/copyright> |
| `openmeteo_2025.json` | [Open-Meteo](https://open-meteo.com) Historical Weather API (ERA5 / ERA5-Land) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Weather data by Open-Meteo.com. Contains modified Copernicus Climate Change Service information 2025. |
| `cams_2025.json` | Open-Meteo Air Quality API (CAMS European pollen forecast) and Historical Weather API (ERA5 radiation, cloud cover) | CC BY 4.0 (Open-Meteo); Copernicus product licence | Generated using Copernicus Atmosphere Monitoring Service information 2025. Contains modified Copernicus Climate Change Service information 2025. Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains. |
| `elevation_points.json`, `dem_grid.json` | Open-Meteo Elevation API (Copernicus DEM GLO-90) | Copernicus DEM free licence; CC BY 4.0 (Open-Meteo) | Produced using Copernicus WorldDEM™-90 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. |
| `ibb_traffic_cells.csv` | [İBB Open Data Portal](https://data.ibb.gov.tr/dataset/hourly-traffic-density-data-set) (Istanbul Metropolitan Municipality) — Hourly Traffic Density Data Set (filtered to the Arı Gate geohash cell) | [İBB Open Data Licence v1.0](https://data.ibb.gov.tr/license) | Required wording (Turkish, as set by the licence): "Atıf 4.0 Uluslararası (CC BY 4.0) kapsamında lisanslanan kamu sektörü bilgilerini içerir." — Contains public sector information licensed under Attribution 4.0 International (CC BY 4.0). Source: Istanbul Metropolitan Municipality (İBB). İBB does not endorse or support this work. |
| `maslak/ibb_aq_maslak_2023_2024.csv` | [İBB Open Data Portal](https://data.ibb.gov.tr/dataset/hava-kalitesi-istasyon-olcum-sonuclari-web-servisi) — Air Quality Station Measurement Results Web Service, İBB Maslak station, hourly 2023–2024 (as served by the API; not the ministry's validated series) | [İBB Open Data Licence v1.0](https://data.ibb.gov.tr/license) | Same wording as `ibb_traffic_cells.csv`. Source: Istanbul Metropolitan Municipality (İBB). İBB does not endorse or support this work. |
| `maslak/ibb_traffic_maslak_2023_2024.csv` | İBB Open Data Portal — Hourly Traffic Density Data Set, 2023–2024, filtered to the geohash cells around the Maslak station that have records (`sxk9u3`, `sxk9ud`, `sxk9u9`) and the Arı Gate cell (`sxk9u7`); the station's own cell `sxk9u6` has none | [İBB Open Data Licence v1.0](https://data.ibb.gov.tr/license) | Same wording as `ibb_traffic_cells.csv`. |
| `maslak/era5_maslak_2023_2024.json` | Open-Meteo Historical Weather API (`models=era5`) at the Maslak station, 2 Nov 2022–31 Dec 2024 (the first 60 days are a spin-up for the dry-days feature) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Weather data by Open-Meteo.com. Contains modified Copernicus Climate Change Service information 2022–2024. Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains. |
| `maslak/ibb_aq_maslak_2025.csv` | İBB Open Data Portal — Air Quality Station Measurement Results Web Service, İBB Maslak station, hourly 2025 (as served by the API; not the ministry's validated series). Used for the calibrated background | [İBB Open Data Licence v1.0](https://data.ibb.gov.tr/license) | Same wording as `ibb_traffic_cells.csv`. |
| `maslak/era5_maslak_2025.json` | Open-Meteo Historical Weather API (`models=era5`) at the Maslak station, 31 Jan–31 Dec 2025 (the first 60 days are a spin-up for the dry-days feature) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Weather data by Open-Meteo.com. Contains modified Copernicus Climate Change Service information 2025. Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains. |
| `maslak/holidays_2023_TR.json` | [Nager.Date](https://date.nager.at) | Factual data (public holiday dates) | Nager.Date |
| `holidays_2024_TR.json`, `holidays_2025_TR.json` | [Nager.Date](https://date.nager.at) | Factual data (public holiday dates) | Nager.Date |
| `prayer_times_2025.json` | [AlAdhan API](https://aladhan.com) (times computed with the Diyanet method) | Factual data (computed times) | AlAdhan |
| `itu_events_raw.json` | [etkinlik.itu.edu.tr](https://etkinlik.itu.edu.tr) — title, date, venue and category only | Factual metadata; content rights belong to İTÜ. Downloaded locally by `twin.fetch` for event dates and attendance; never distributed | Source: İTÜ Event Calendar |

**Not distributed in the repository**
- **OpenStreetMap map tiles** (`data/raw/tiles/`): the [OSMF Tile Usage Policy](https://operations.osmfoundation.org/policies/tiles/) forbids distributing tile archives. Tiles are downloaded to this computer on first use and stay in the local cache. Rendered images show the "© OpenStreetMap contributors" attribution.
- **Article abstracts:** `research/lit_gap/` holds bibliographic metadata only (title, DOI, year, journal, authors, citation count). Abstract copyrights belong to the publishers; they can be read through the DOI. The metadata was collected with the [Europe PMC REST API](https://europepmc.org/RestfulWebService).

## Literature formulas

The equations and coefficients used in the model (EMEP/EEA 2023, US EPA AP-42, Briggs 1973, Macdonald 1998 and 2000, Egodawatta 2007, Monahan & O'Muircheartaigh 1980, etc.) are listed with their sources in [`PARAMETERS.md`](PARAMETERS.md), [`LITERATURE.md`](LITERATURE.md) and [`params.yaml`](params.yaml).

*This page is not legal advice. Licence terms can change; check the sources' current licence pages before reuse.*
