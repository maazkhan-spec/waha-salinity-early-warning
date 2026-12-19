# Related work and how WAHA fits

Satellite crop monitoring, in-field sensors, and agricultural extension already exist. These examples describe documented capabilities, not a complete feature comparison or a claim that WAHA is the first of its kind.

| Example | Documented capability |
|---|---|
| [EOSDA Crop Monitoring](https://eos.com/products/crop-monitoring/) | Satellite vegetation indices such as NDVI, field history, and crop scouting tools. |
| [OneSoil](https://help.onesoil.ai/en/articles/5237693-what-is-onesoil) | Satellite NDVI monitoring and mobile field scouting. |
| [Farmonaut](https://farmonaut.com/satellite-crop-monitoring) | Satellite crop monitoring and farm advisory for topics such as irrigation. |
| [CropX Apex](https://cropx.com/cropx-platform/precision-soil-sensor-apex/) | In-soil sensors for moisture, temperature, and electrical conductivity (EC). |
| [ADAFSA agricultural extension](https://www.adafsa.gov.ae/en/work/agricultural-sustainability/Pages/default.aspx) | Technical guidance and remote consultation for Abu Dhabi farmers. |
| [Environment Agency – Abu Dhabi (EAD)](https://www.ead.gov.ae/en/Media-Centre/News/022021-Groundwater-Feature) | Groundwater monitoring, including salinity and water levels in Abu Dhabi. |
| [International Center for Biosaline Agriculture (ICBA)](https://www.biosaline.org/news/2024-04-26-14581) | Field research on date palms under saline irrigation. |

## What the WAHA prototype adds

WAHA combines three things for **mapped date-palm blocks in Liwa**: a historical canopy-decline alert rule using Sentinel-2 images, a visit-priority list for the shipped satellite snapshot, and bilingual owner text plus sample worker audio in seven languages that a person can forward manually. The satellite screening step uses no farm-installed sensors; the [proposed field pilot](../pilot/blind-field/README.md) would still take on-farm soil EC measurements.

In the [published replay](../proof/backtest/README.md), 86 of 102 blocks that later met the satellite-defined collapse threshold had a first flag at least three months earlier. Separately, 97 of 980 blocks that ended the record healthy had a flag at some point. These are observations of changes in canopy, not diagnoses of salinity or confirmation that a farm was abandoned. No consented on-farm soil EC readings are published, and receipt of alerts or farm outcomes has not been verified.

## Regional context

The [EAD presentation on salinity and agriculture at FAO's GSOWA 2023](https://www.fao.org/fileadmin/user_upload/GSP/GSOWA23/GSOWA23_Presentations/DAY_2/Theme2-03-_Bayan_Athamneh-GSOWA23-_Abu_Dhabi_s_Integrated_Approach.pdf) and [Iqbal et al.'s Liwa groundwater study](https://doi.org/10.1016/j.gsd.2018.06.004) explain the local motivation. They are not ground truth for the blocks in WAHA's replay.
