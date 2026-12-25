# Tomorrow's electricity: the data

The file that the teams of the course *Evaluation, Deployment and Monitoring of Models* read every day: [`data.csv`](data.csv). How their services are doing: [STATUS.md](STATUS.md).

It has one row for each day since 1 January 2026, and it is new every morning. **The last row is tomorrow.** Of today and tomorrow we only know the weather forecast, so the other columns are empty. Yesterday can be empty too, when Red Eléctrica is late: we make the file again several times, until the early afternoon.

| Column | What it is | Unit |
|---|---|---|
| `date` | The day | |
| `renewable` | Part of the electricity made in Spain that is renewable | % |
| `wind`, `solar`, `hydro`, `gas` | Electricity made with the wind, with solar panels, with water and with gas (combined cycle) | GWh |
| `demand` | Electricity that is used | GWh |
| `co2` | CO2 that goes into the air for each MWh made | kg |
| `wind_…`, `sun_…`, `temp_…` | Average wind (10 m), sun and temperature of the day at eight places, **as they were forecast the day before** | km/h, W/m², °C |

The places are Galicia, Valladolid, Zaragoza, Navarra, Albacete, Cádiz, Sevilla and Toledo.

It is real life: the file comes from other people's computers, and nobody promises that it will always come well.

## Where the data come from

- Electricity: [Red Eléctrica](https://www.ree.es/en/datos), REData.
- Weather: [Open-Meteo](https://open-meteo.com), licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We have calculated the average of each day.

`make_data.py` makes the file, and `make_status.py`, the table of the teams.

## For the teams

- **Where are you?** In *Issues*, *New issue*, fill in the form *Our team*, once for each team. If an address changes, edit it.
- **Every evening, at nine**, we write down in `snapshots.csv` what each team says about the next day, and whether its page answers. A prediction that comes later does not count.
- **Please read this file and not the sources**: if we all go there at once, they stop answering. As a plan B, for a day on which the file fails, you can.
