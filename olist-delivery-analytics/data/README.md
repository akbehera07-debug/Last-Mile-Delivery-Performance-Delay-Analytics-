# Data

## Source
**Brazilian E-Commerce Public Dataset by Olist** - ~100k orders placed at multiple marketplaces in Brazil, 2016-2018
(Kaggle: *olistbr/brazilian-ecommerce*). Licence: **CC BY-NC-SA 4.0** (non-commercial, attribution, share-alike).

## Folders
| Folder | Content | In Git? |
|---|---|---|
| `raw/` | the 9 original files: orders, order_items, order_payments, order_reviews, customers, sellers, products, geolocation, category translation | No - download from Kaggle and drop here |
| `processed/` | cleaned tables produced by `src/01_data_cleaning.py`: `delivery_master` (1 row per order, 47 cols), `order_seller`, `dim_seller`, `dim_state`, `dim_date`, `data_quality_log` | small files yes; the two large CSVs (45 MB, 18 MB) are regenerated |
| `powerbi/` | star-schema CSVs for the dashboard (`fact_orders`, `fact_order_seller`, dims, scorecard, route watchlist) | small files yes; `fact_*.csv` regenerated |
| `sample/` | 1,000-row random sample of `delivery_master` so you can inspect the schema without running the pipeline | yes |

## Key derived columns (`delivery_master`)
| Column | Definition |
|---|---|
| `in_scope` | status = delivered **and** a delivery date exists (96,470 orders) |
| `delay_days` | delivered date − estimated date (calendar days); > 0 = late |
| `is_late` | `delay_days > 0` |
| `handling_days` / `transit_days` | purchase → carrier pickup / pickup → customer delivery |
| `seller_missed_ship_limit` | carrier pickup later than the seller's `shipping_limit_date` |
| `distance_km` | haversine distance between seller and customer ZIP-prefix centroids |
| `route`, `route_type` | `seller_state -> customer_state`; same state / same region / cross-region |
| `delay_bucket`, `distance_band` | banded versions for charts |

## Reproduce
```bash
pip install -r requirements.txt
# place the 9 raw files in data/raw/ (unzip olist_geolocation_dataset.zip)
./run_all.sh
```
