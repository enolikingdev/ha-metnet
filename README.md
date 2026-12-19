# MetNet.hu for Home Assistant

Custom integration that brings current weather station measurements from
[MetNet.hu](https://www.metnet.hu/) into Home Assistant, using MetNet's
**official, free widget API** ([elvihető tartalmak](https://www.metnet.hu/elviheto-tartalmak)).

**Forrás / Source: [MetNet.hu](https://www.metnet.hu/)**. Every sensor carries this
attribution. The data is provided by MetNet's volunteer observers and station owners.

## What you get

Choose a Hungarian settlement; the integration follows the **automatic station
nearest to it** (as MetNet's API reports it). Each settlement becomes a device with:

| Sensor | Unit |
| --- | --- |
| Temperature | °C |
| Humidity | % |
| Wind speed | km/h |
| Pressure | hPa (unknown if the station has no barometer) |
| Measured at | timestamp |
| Station | name of the nearest station (attributes: distance, station page) |
| Station distance | km (disabled by default) |

Each device also has a **weather entity** (`weather.metnet_<settlement>`) with MetNet's computer
forecast (`/szamitogepes` endpoint):

* current condition, feels-like temperature, gusts and wind direction from the
  model; temperature, humidity and wind speed from the nearest station when it
  reports them (otherwise from the model), pressure from the station only;
* **hourly** forecast (MetNet gives 3-hour steps for about a day) and **daily**
  forecast (min/max, precipitation, chance of precipitation);
* attribute `forecast_summary`: MetNet's written daily summaries in Hungarian.

The forecast is fetched every 30 minutes through the same rate limiter. MetNet's
icon codes are not documented, so the condition is derived from the Hungarian
weather description.

Add the integration again to follow more settlements.

> The API cannot target a station directly, only a settlement. Stations that are
> not the nearest one to any settlement cannot be selected.

## Fair use

MetNet asks API users to query **at most once per minute**. The integration
enforces this with one shared rate limiter for all configured settlements:

* default update interval: 2 minutes per settlement (configurable, 2–120 min);
* requests are always at least 60 s apart, so with more than two settlements
  each one is simply updated a bit less often;
* the API itself caches answers for 5 minutes, so polling faster would not help.

## Installation

### Marketplace / HACS (custom repository)

Home Assistant 2026.11+: *Settings → Marketplace* → add custom repository
`https://github.com/enolikingdev/ha-metnet` (type *Integration*), install **MetNet.hu**,
then restart Home Assistant. On older versions do the same in HACS → ⋮ → *Custom repositories*.

### Manual

Copy `custom_components/metnet` into your `config/custom_components/` folder and restart.

## Configuration

*Settings → Devices & services → Add integration → MetNet.hu*, then type a settlement
(for example `Ráckeresztúr`). Leave it empty to use your Home Assistant location. The
last step shows the nearest station and its current reading before you add it.

## Dashboard card

The integration ships a dashboard card and loads it on every dashboard by itself;
no resource needs to be added. Edit a dashboard → *Add card* → *By card* → search
for **MetNet**, or pick any MetNet entity under *By entity* and scroll to *Community*.

![MetNet card](docs/card.png)

```yaml
type: custom:metnet-card
device_id: <optional: a MetNet device; the first one is used if omitted>
name: <optional title; defaults to the settlement>
```

The card shows the settlement, the nearest station and its distance, the
temperature, humidity, wind and pressure (values the station does not measure
are left out) and the time of the measurement, with a warning when it is more
than 30 minutes old. Tap a value for its history. The *Forrás: MetNet.hu* link
is always shown, as MetNet's terms require.

## Notes

`custom_components/metnet/api.py` has no Home Assistant dependency (only `aiohttp`).

This project is not affiliated with MetNet Hungary Kft.
