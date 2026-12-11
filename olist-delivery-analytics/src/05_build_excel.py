# %% [markdown]
# # 05 - Excel KPI Tracker
# Builds `excel/Last_Mile_KPI_Tracker.xlsx`. Raw aggregates live on a `Data` sheet; every KPI, variance, status
# and seller tier is a **live formula**, so changing the target on the `Guide` sheet re-colours the whole tracker.

# %%
import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import LineChart, BarChart, Reference
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from config import PROCESSED, SQL_OUT, REPORTS, ROOT, OTD_TARGET

OUT = ROOT / "excel"
OUT.mkdir(exist_ok=True)

master = pd.read_csv(PROCESSED / "delivery_master.csv", parse_dates=["purchase_month"])
df = master[master.in_scope & (master.purchase_month >= "2017-01-01") & (master.purchase_month <= "2018-08-01")].copy()
df["month"] = df.purchase_month.dt.strftime("%Y-%m")
data = (df.groupby(["month", "customer_region"])
        .agg(orders=("order_id", "size"), late_orders=("is_late", "sum"), days_late=("days_late", "sum"),
             freight=("freight_total", "sum"), freight_orders=("freight_total", "count"),
             delivery_days=("delivery_days", "sum")).reset_index())
months = sorted(data.month.unique())
regions = ["Southeast", "South", "Center-West", "Northeast", "North"]

sellers = pd.read_csv(SQL_OUT / "05_seller_scorecard.csv").sort_values("late_pct", ascending=False)
os_ = pd.read_csv(PROCESSED / "order_seller.csv")
os_ = os_[(os_.in_scope) & os_.is_late.notna()]
nat_seller_late = float(os_.is_late.mean())
routes = pd.read_csv(REPORTS / "route_anomalies_flagged.csv").sort_values("late_orders", ascending=False)
tests = pd.read_csv(REPORTS / "hypothesis_tests.csv")

# %% [markdown]
# ## Styles

# %%
FONT = "Arial"
f_base = Font(name=FONT, size=10)
f_bold = Font(name=FONT, size=10, bold=True)
f_title = Font(name=FONT, size=14, bold=True, color="0E3D7E")
f_head = Font(name=FONT, size=10, bold=True, color="FFFFFF")
f_input = Font(name=FONT, size=10, color="0000FF", bold=True)
f_note = Font(name=FONT, size=9, italic=True, color="666666")
fill_head = PatternFill("solid", fgColor="1B64BE")
fill_input = PatternFill("solid", fgColor="FFFF00")
fill_total = PatternFill("solid", fgColor="E8F0FB")
thin = Side(style="thin", color="D0D0D0")
border = Border(bottom=thin)
RED_F, AMB_F, GRN_F = PatternFill("solid", bgColor="F8C9C9"), PatternFill("solid", bgColor="FCE8B2"), PatternFill("solid", bgColor="CDEBD3")


def header(ws, row, labels, start_col=1):
    for i, lab in enumerate(labels):
        c = ws.cell(row=row, column=start_col + i, value=lab)
        c.font, c.fill = f_head, fill_head
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = 32


def style_range(ws, rng, fmt=None, font=f_base, fill=None, align=None):
    for row in ws[rng]:
        for c in row:
            c.font = font
            if fmt:
                c.number_format = fmt
            if fill:
                c.fill = fill
            if align:
                c.alignment = Alignment(horizontal=align)


def widths(ws, ws_widths):
    for i, w in enumerate(ws_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def status_cf(ws, rng):
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"On target"'], fill=GRN_F))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Watch"'], fill=AMB_F))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Breach"'], fill=RED_F))


wb = Workbook()

# %% [markdown]
# ## Guide sheet (assumptions + legend)

# %%
g = wb.active
g.title = "Guide"
g["A1"], g["A1"].font = "Last-Mile Delivery KPI Tracker", f_title
g["A2"], g["A2"].font = "Olist Brazilian e-commerce, delivered orders purchased Jan-2017 to Aug-2018.", f_note
g["A4"], g["A4"].font = "Editable assumptions (blue text on yellow)", f_bold
rows = [
    ("On-time delivery target", OTD_TARGET, "0.0%", "ASSUMPTION - not from the dataset. Olist publishes no SLA; 95% is a common marketplace benchmark."),
    ("'Watch' band below target (pp as fraction)", 0.03, "0.0%", "ASSUMPTION - OTD within this distance below target is 'Watch'; further below is 'Breach'."),
    ("Seller 'Critical' multiplier", 2, "0.0", "ASSUMPTION - seller is Critical when its late % >= this multiple of the national late %."),
    ("National late % at seller-order grain", nat_seller_late, "0.00%", "Computed from order x seller table (Python, step 01). Used for seller tiers so they match the SQL scorecard."),
]
for i, (lab, val, fmt, note) in enumerate(rows, start=5):
    g.cell(i, 1, lab).font = f_base
    c = g.cell(i, 2, val)
    c.number_format = fmt
    c.font = f_input
    if i < 8:
        c.fill = fill_input
    g.cell(i, 3, note).font = f_note
g["A10"], g["A10"].font = "Sheets", f_bold
for i, (n, d) in enumerate([
    ("KPI_Tracker", "Monthly OTD %, variance vs target, RAG status, avg days late, delivery days, freight (formulas over Data)"),
    ("Region_Summary", "Same KPIs by destination macro-region, with gap vs national"),
    ("Seller_Scorecard", "627 sellers with 30+ delivered orders; tier recalculates from the assumptions above"),
    ("Route_Watchlist", "17 routes statistically above the national late rate (BH-FDR q < 0.05)"),
    ("Hypothesis_Tests", "Results of the statistical tests (static output from src/04)"),
    ("Data", "Month x region aggregates computed in Python from data/processed/delivery_master.csv"),
], start=11):
    g.cell(i, 1, n).font = f_bold
    g.cell(i, 2, d).font = f_base
g["A18"], g["A18"].font = "Definitions", f_bold
for i, t in enumerate([
    "Late = delivered date later than the estimated delivery date (date-level). OTD % = 1 - late orders / delivered orders.",
    "Avg days late = total days late / late orders (early orders excluded). Freight = freight_value summed over order items.",
    "Statuses: On target (OTD >= target) | Watch (within the band) | Breach (below band).",
], start=19):
    g.cell(i, 1, t).font = f_base
widths(g, [44, 16, 110])

# %% [markdown]
# ## Data sheet

# %%
d = wb.create_sheet("Data")
header(d, 1, ["Month", "Region", "Delivered orders", "Late orders", "Total days late", "Total freight (R$)",
              "Orders with freight", "Total delivery days"])
for r, row in enumerate(data.itertuples(index=False), start=2):
    vals = [row.month, row.customer_region, int(row.orders), int(row.late_orders), float(row.days_late),
            round(float(row.freight), 2), int(row.freight_orders), round(float(row.delivery_days), 2)]
    for c, v in enumerate(vals, 1):
        cell = d.cell(r, c, v)
        cell.font = f_base
    d.cell(r, 3).number_format = d.cell(r, 4).number_format = d.cell(r, 7).number_format = "#,##0"
    for c in (5, 6, 8):
        d.cell(r, c).number_format = "#,##0.0"
widths(d, [10, 14, 16, 12, 16, 18, 18, 18])
d.freeze_panes = "A2"
d.auto_filter.ref = f"A1:H{len(data) + 1}"
d.cell(len(data) + 3, 1, "Source: delivery_master.csv (in-scope delivered orders), aggregated by purchase month x customer region.").font = f_note

# %% [markdown]
# ## KPI_Tracker (monthly)

# %%
k = wb.create_sheet("KPI_Tracker", 1)
k["A1"], k["A1"].font = "Monthly KPI Tracker - National", f_title
k["A2"], k["A2"].font = "Target and bands are set on the Guide sheet. Green = on target, amber = watch, red = breach.", f_note
hdr = ["Month", "Delivered orders", "Late orders", "On-time %", "Target", "Variance vs target (pp)", "Status",
       "Avg days late (late orders)", "Avg delivery days", "Avg freight / order (R$)", "MoM OTD change (pp)"]
header(k, 3, hdr)
first, last = 4, 3 + len(months)
for i, m in enumerate(months):
    r = first + i
    k.cell(r, 1, m)
    k.cell(r, 2, f"=SUMIFS(Data!$C:$C,Data!$A:$A,$A{r})")
    k.cell(r, 3, f"=SUMIFS(Data!$D:$D,Data!$A:$A,$A{r})")
    k.cell(r, 4, f"=IF(B{r}=0,0,1-C{r}/B{r})")
    k.cell(r, 5, "=Guide!$B$5")
    k.cell(r, 6, f"=(D{r}-E{r})*100")
    k.cell(r, 7, f'=IF(D{r}>=E{r},"On target",IF(D{r}>=E{r}-Guide!$B$6,"Watch","Breach"))')
    k.cell(r, 8, f"=IF(C{r}=0,0,SUMIFS(Data!$E:$E,Data!$A:$A,$A{r})/C{r})")
    k.cell(r, 9, f"=IF(B{r}=0,0,SUMIFS(Data!$H:$H,Data!$A:$A,$A{r})/B{r})")
    k.cell(r, 10, f"=IF(SUMIFS(Data!$G:$G,Data!$A:$A,$A{r})=0,0,SUMIFS(Data!$F:$F,Data!$A:$A,$A{r})/SUMIFS(Data!$G:$G,Data!$A:$A,$A{r}))")
    k.cell(r, 11, "" if i == 0 else f"=(D{r}-D{r-1})*100")
tot = last + 1
k.cell(tot, 1, "All months")
k.cell(tot, 2, f"=SUM(B{first}:B{last})")
k.cell(tot, 3, f"=SUM(C{first}:C{last})")
k.cell(tot, 4, f"=IF(B{tot}=0,0,1-C{tot}/B{tot})")
k.cell(tot, 5, "=Guide!$B$5")
k.cell(tot, 6, f"=(D{tot}-E{tot})*100")
k.cell(tot, 7, f'=IF(D{tot}>=E{tot},"On target",IF(D{tot}>=E{tot}-Guide!$B$6,"Watch","Breach"))')
k.cell(tot, 8, f"=IF(C{tot}=0,0,SUM(Data!$E:$E)/C{tot})")
k.cell(tot, 9, f"=IF(B{tot}=0,0,SUM(Data!$H:$H)/B{tot})")
k.cell(tot, 10, f"=IF(SUM(Data!$G:$G)=0,0,SUM(Data!$F:$F)/SUM(Data!$G:$G))")
style_range(k, f"A{first}:K{tot}")
for col, fmt in {"B": "#,##0", "C": "#,##0", "D": "0.0%", "E": "0.0%", "F": "+0.0;-0.0;0.0", "H": "0.0", "I": "0.0",
                 "J": "0.00", "K": "+0.0;-0.0;0.0"}.items():
    for r in range(first, tot + 1):
        k[f"{col}{r}"].number_format = fmt
for c in range(1, 12):
    k.cell(tot, c).font = f_bold
    k.cell(tot, c).fill = fill_total
for r in range(first, tot + 1):
    k.cell(r, 7).alignment = Alignment(horizontal="center")
status_cf(k, f"G{first}:G{tot}")
widths(k, [12, 14, 12, 11, 9, 15, 11, 16, 13, 15, 14])
k.freeze_panes = "B4"

lc = LineChart()
lc.title = "Monthly on-time delivery % vs target"
lc.height, lc.width = 8.5, 20
lc.add_data(Reference(k, min_col=4, min_row=3, max_row=last), titles_from_data=True)
lc.add_data(Reference(k, min_col=5, min_row=3, max_row=last), titles_from_data=True)
lc.set_categories(Reference(k, min_col=1, min_row=first, max_row=last))
lc.y_axis.number_format = "0%"
lc.y_axis.scaling.min, lc.y_axis.scaling.max = 0.75, 1.0
lc.y_axis.title = "On-time %"
lc.series[0].graphicalProperties.line.solidFill = "257DE0"
lc.series[0].graphicalProperties.line.width = 28000
lc.series[1].graphicalProperties.line.solidFill = "9C9C9C"
lc.series[1].graphicalProperties.line.dashStyle = "dash"
lc.series[0].smooth = False
lc.series[1].smooth = False
lc.roundedCorners = False
lc.legend.overlay = False
lc.legend.position = "b"
lc.title.overlay = False
lc.y_axis.title.overlay = False
lc.x_axis.delete = False
lc.y_axis.delete = False
k.add_chart(lc, f"A{tot + 3}")

# %% [markdown]
# ## Region_Summary

# %%
rs = wb.create_sheet("Region_Summary", 2)
rs["A1"], rs["A1"].font = "Performance by Destination Region", f_title
rs["A2"], rs["A2"].font = "Gap vs national in percentage points of late %: positive = worse than national.", f_note
header(rs, 3, ["Region", "Delivered orders", "Late orders", "On-time %", "Late %", "Gap vs national (pp)", "Status",
               "Share of all late orders", "Avg days late", "Avg delivery days", "Avg freight / order (R$)"])
r0 = 4
for i, reg in enumerate(regions):
    r = r0 + i
    rs.cell(r, 1, reg)
    rs.cell(r, 2, f"=SUMIFS(Data!$C:$C,Data!$B:$B,$A{r})")
    rs.cell(r, 3, f"=SUMIFS(Data!$D:$D,Data!$B:$B,$A{r})")
    rs.cell(r, 4, f"=IF(B{r}=0,0,1-C{r}/B{r})")
    rs.cell(r, 5, f"=1-D{r}")
    rs.cell(r, 6, f"=(E{r}-(1-KPI_Tracker!$D${tot}))*100")
    rs.cell(r, 7, f'=IF(D{r}>=Guide!$B$5,"On target",IF(D{r}>=Guide!$B$5-Guide!$B$6,"Watch","Breach"))')
    rs.cell(r, 8, f"=IF($C${r0 + 5}=0,0,C{r}/$C${r0 + 5})")
    rs.cell(r, 9, f"=IF(C{r}=0,0,SUMIFS(Data!$E:$E,Data!$B:$B,$A{r})/C{r})")
    rs.cell(r, 10, f"=IF(B{r}=0,0,SUMIFS(Data!$H:$H,Data!$B:$B,$A{r})/B{r})")
    rs.cell(r, 11, f"=IF(SUMIFS(Data!$G:$G,Data!$B:$B,$A{r})=0,0,SUMIFS(Data!$F:$F,Data!$B:$B,$A{r})/SUMIFS(Data!$G:$G,Data!$B:$B,$A{r}))")
rt = r0 + 5
rs.cell(rt, 1, "National")
rs.cell(rt, 2, f"=SUM(B{r0}:B{rt - 1})")
rs.cell(rt, 3, f"=SUM(C{r0}:C{rt - 1})")
rs.cell(rt, 4, f"=IF(B{rt}=0,0,1-C{rt}/B{rt})")
rs.cell(rt, 5, f"=1-D{rt}")
rs.cell(rt, 6, 0)
rs.cell(rt, 7, f'=IF(D{rt}>=Guide!$B$5,"On target",IF(D{rt}>=Guide!$B$5-Guide!$B$6,"Watch","Breach"))')
rs.cell(rt, 8, f"=SUM(H{r0}:H{rt - 1})")
rs.cell(rt, 9, f"=IF(C{rt}=0,0,SUM(Data!$E:$E)/C{rt})")
rs.cell(rt, 10, f"=IF(B{rt}=0,0,SUM(Data!$H:$H)/B{rt})")
rs.cell(rt, 11, "=IF(SUM(Data!$G:$G)=0,0,SUM(Data!$F:$F)/SUM(Data!$G:$G))")
style_range(rs, f"A{r0}:K{rt}")
for col, fmt in {"B": "#,##0", "C": "#,##0", "D": "0.0%", "E": "0.0%", "F": "+0.0;-0.0;0.0", "H": "0.0%", "I": "0.0",
                 "J": "0.0", "K": "0.00"}.items():
    for r in range(r0, rt + 1):
        rs[f"{col}{r}"].number_format = fmt
for c in range(1, 12):
    rs.cell(rt, c).font = f_bold
    rs.cell(rt, c).fill = fill_total
for r in range(r0, rt + 1):
    rs.cell(r, 7).alignment = Alignment(horizontal="center")
status_cf(rs, f"G{r0}:G{rt}")
widths(rs, [14, 14, 12, 11, 10, 16, 11, 16, 12, 14, 16])

bc = BarChart()
bc.type = "bar"
bc.title = "Late % by destination region"
bc.height, bc.width = 7.5, 16
bc.add_data(Reference(rs, min_col=5, min_row=3, max_row=rt - 1), titles_from_data=True)
bc.set_categories(Reference(rs, min_col=1, min_row=r0, max_row=rt - 1))
bc.y_axis.number_format = "0%"
bc.series[0].graphicalProperties.solidFill = "EC4647"
bc.legend = None
bc.roundedCorners = False
bc.title.overlay = False
bc.x_axis.delete = False
bc.y_axis.delete = False
rs.add_chart(bc, f"A{rt + 3}")

# %% [markdown]
# ## Seller_Scorecard

# %%
s = wb.create_sheet("Seller_Scorecard", 3)
s["A1"], s["A1"].font = "Seller Scorecard (sellers with 30+ delivered orders)", f_title
s["A2"], s["A2"].font = "Sorted by late % (worst first). Tier is a formula driven by the Guide assumptions. Use the filters to drill down by state or tier.", f_note
header(s, 3, ["Seller ID", "State", "Region", "Delivered orders", "Late orders", "On-time %", "Late %", "Avg days late",
              "Avg handling days", "Missed ship-by %", "Avg freight (R$)", "GMV (R$)", "Avg review", "Tier"])
for i, row in enumerate(sellers.itertuples(index=False)):
    r = 4 + i
    vals = [row.seller_id, row.seller_state, row.seller_region, int(row.orders), int(row.late_orders),
            f"=1-E{r}/D{r}", f"=E{r}/D{r}", row.avg_days_late if pd.notna(row.avg_days_late) else None,
            row.avg_handling_days if pd.notna(row.avg_handling_days) else None,
            row.missed_ship_by_pct / 100 if pd.notna(row.missed_ship_by_pct) else None,
            row.avg_freight, row.gmv, row.avg_review if pd.notna(row.avg_review) else None,
            f'=IF(G{r}>=Guide!$B$7*Guide!$B$8,"Critical",IF(G{r}>Guide!$B$8,"Watch","Healthy"))']
    for c, v in enumerate(vals, 1):
        cell = s.cell(r, c, v)
        cell.font = f_base
    for c, fmt in {4: "#,##0", 5: "#,##0", 6: "0.0%", 7: "0.0%", 8: "0.0", 9: "0.0", 10: "0.0%", 11: "0.00",
                   12: "#,##0", 13: "0.00"}.items():
        s.cell(r, c).number_format = fmt
slast = 3 + len(sellers)
s.conditional_formatting.add(f"N4:N{slast}", CellIsRule(operator="equal", formula=['"Critical"'], fill=RED_F))
s.conditional_formatting.add(f"N4:N{slast}", CellIsRule(operator="equal", formula=['"Watch"'], fill=AMB_F))
s.conditional_formatting.add(f"N4:N{slast}", CellIsRule(operator="equal", formula=['"Healthy"'], fill=GRN_F))
widths(s, [36, 7, 12, 12, 10, 10, 9, 11, 12, 13, 12, 12, 10, 10])
s.freeze_panes = "B4"
s.auto_filter.ref = f"A3:N{slast}"
s.cell(slast + 2, 1, "Source: sql/05_seller_scorecard.sql. Seller grain = order x seller (multi-seller orders count for each seller).").font = f_note

# %% [markdown]
# ## Route_Watchlist

# %%
w = wb.create_sheet("Route_Watchlist", 4)
w["A1"], w["A1"].font = "Route Watchlist - statistically elevated late %", f_title
w["A2"], w["A2"].font = "Routes (seller state -> customer state) with 50+ orders whose late rate is above national at FDR q < 0.05. 'Promise gap' = P90 actual days minus average promised days.", f_note
header(w, 3, ["Route", "Delivered orders", "Late orders", "Late %", "Gap vs national (pp)", "Share of all late orders",
              "Avg promised days", "Median actual days", "P90 actual days", "P90 minus promise (days)", "q-value"])
for i, row in enumerate(routes.itertuples(index=False)):
    r = 4 + i
    vals = [row.route, int(row.orders), int(row.late_orders), f"=C{r}/B{r}",
            f"=(D{r}-(1-KPI_Tracker!$D${tot}))*100", f"=C{r}/KPI_Tracker!$C${tot}",
            row.avg_promised_days, row.median_actual_days, row.p90_actual_days, f"=I{r}-G{r}", row.q_value]
    for c, v in enumerate(vals, 1):
        w.cell(r, c, v).font = f_base
    for c, fmt in {2: "#,##0", 3: "#,##0", 4: "0.0%", 5: "+0.0;-0.0;0.0", 6: "0.0%", 7: "0.0", 8: "0.0", 9: "0.0",
                   10: "+0.0;-0.0;0.0", 11: "0.0000"}.items():
        w.cell(r, c).number_format = fmt
wlast = 3 + len(routes)
w.cell(wlast + 1, 1, "Total watchlist").font = f_bold
w.cell(wlast + 1, 2, f"=SUM(B4:B{wlast})")
w.cell(wlast + 1, 3, f"=SUM(C4:C{wlast})")
w.cell(wlast + 1, 4, f"=C{wlast + 1}/B{wlast + 1}")
w.cell(wlast + 1, 6, f"=SUM(F4:F{wlast})")
for c, fmt in {2: "#,##0", 3: "#,##0", 4: "0.0%", 6: "0.0%"}.items():
    w.cell(wlast + 1, c).number_format = fmt
for c in range(1, 12):
    w.cell(wlast + 1, c).font = f_bold
    w.cell(wlast + 1, c).fill = fill_total
widths(w, [14, 14, 12, 10, 16, 16, 15, 15, 14, 18, 10])
w.freeze_panes = "B4"

# %% [markdown]
# ## Hypothesis_Tests

# %%
h = wb.create_sheet("Hypothesis_Tests", 5)
h["A1"], h["A1"].font = "Hypothesis Test Results", f_title
h["A2"], h["A2"].font = "Static output of src/04_statistical_analysis.py. With ~96k orders p-values are tiny; judge importance by effect size.", f_note
header(h, 3, ["ID", "Question", "Test", "Statistic", "p-value", "Effect size type", "Effect size", "Magnitude", "Finding"])
for i, row in enumerate(tests.itertuples(index=False)):
    r = 4 + i
    vals = [row.id, row.question, row.test, row.statistic, row.p_value, row.effect_size_type, row.effect_size,
            row.effect_magnitude, row.finding]
    for c, v in enumerate(vals, 1):
        cell = h.cell(r, c, v)
        cell.font = f_base
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    h.cell(r, 4).number_format = "#,##0.0"
    h.cell(r, 5).number_format = "0.0E+00"
    h.cell(r, 7).number_format = "0.000"
widths(h, [6, 42, 20, 12, 11, 16, 11, 12, 90])

# order: Guide, KPI_Tracker, Region_Summary, Seller_Scorecard, Route_Watchlist, Hypothesis_Tests, Data
wb.move_sheet("Data", offset=len(wb.sheetnames))
wb.save(OUT / "Last_Mile_KPI_Tracker.xlsx")
print("saved", OUT / "Last_Mile_KPI_Tracker.xlsx", wb.sheetnames)
