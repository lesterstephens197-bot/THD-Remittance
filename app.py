
import streamlit as st
import pandas as pd
import numpy as np
from io import BytesIO

# ==========================================
# THD Remittance 回款 & 最终业务利润率核算
# ==========================================

st.set_page_config(
    page_title="THD回款利润核算",
    page_icon="📊",
    layout="wide"
)

st.title("THD Remittance 回款利润率核算")
st.caption("Waykar / THD | USD 回款转 RMB | 自动匹配 PO、SKU、运营")

# ------------------------------------------
# 1. 汇率设置
# ------------------------------------------

st.sidebar.header("核算设置")

exchange_rate = st.sidebar.number_input(
    "USD → RMB 汇率",
    min_value=0.0001,
    max_value=100.0,
    value=6.7146,
    step=0.0001,
    format="%.4f"
)

st.sidebar.caption("修改汇率后，核算结果自动更新。")

# ------------------------------------------
# 2. 文件上传
# ------------------------------------------

st.header("上传核算文件")

col1, col2, col3 = st.columns(3)

with col1:
    rem_file = st.file_uploader(
        "Remittance 回款表",
        type=["csv", "xlsx", "xls"]
    )

with col2:
    cost_file = st.file_uploader(
        "产品成本表",
        type=["csv", "xlsx", "xls"]
    )

with col3:
    sales_file = st.file_uploader(
        "销售出单表",
        type=["csv", "xlsx", "xls"]
    )

if not rem_file or not cost_file or not sales_file:
    st.info("请上传三张表后开始计算。")
    st.stop()

# ------------------------------------------
# 3. 文件读取
# ------------------------------------------

def read_file(file):

    if file.name.lower().endswith(".csv"):

        try:
            return pd.read_csv(file, encoding="utf-8-sig")

        except UnicodeDecodeError:
            file.seek(0)
            return pd.read_csv(file, encoding="gb18030")

    return pd.read_excel(file)


rem = read_file(rem_file)
cost = read_file(cost_file)
sales = read_file(sales_file)

rem.columns = rem.columns.astype(str).str.strip()
cost.columns = cost.columns.astype(str).str.strip()
sales.columns = sales.columns.astype(str).str.strip()

# ------------------------------------------
# 4. 检查表头
# ------------------------------------------

rem_required = [
    "Doc Type",
    "Transaction Value",
    "Cash Discount Amount",
    "Clearing Document Number",
    "Payment/Chargeback Date",
    "PO Number",
    "Payment Number"
]

cost_required = [
    "采购sku",
    "采购单价",
    "头程单价"
]

sales_required = [
    "Order Date",
    "PO Number",
    "采购sku",
    "运营"
]

def check_columns(df, required, name):

    missing = [
        c for c in required
        if c not in df.columns
    ]

    if missing:
        st.error(
            f"{name} 缺少表头：{missing}"
        )
        st.stop()


check_columns(rem, rem_required, "Remittance")
check_columns(cost, cost_required, "产品成本表")
check_columns(sales, sales_required, "销售出单表")

# ------------------------------------------
# 5. 数据清洗
# ------------------------------------------

def clean_po(x):

    if pd.isna(x):
        return ""

    x = str(x).strip()

    if x.endswith(".0"):
        x = x[:-2]

    x = x.replace("'", "")

    # THD PO 前缀 00
    if x.startswith("00"):
        x = x[2:]

    return x


def clean_sku(x):

    if pd.isna(x):
        return ""

    x = str(x).strip()

    if x.endswith(".0"):
        x = x[:-2]

    return x.upper()


def number(x):

    return pd.to_numeric(
        x.astype(str)
        .str.replace(",", "", regex=False)
        .str.replace("$", "", regex=False)
        .str.strip(),
        errors="coerce"
    ).fillna(0)


rem["PO_norm"] = rem["PO Number"].apply(clean_po)

rem["Doc Type"] = (
    rem["Doc Type"]
    .astype(str)
    .str.strip()
    .str.upper()
)

rem["Transaction Value"] = number(
    rem["Transaction Value"]
)

rem["Cash Discount Amount"] = number(
    rem["Cash Discount Amount"]
)

cost["SKU_norm"] = cost["采购sku"].apply(clean_sku)

cost["采购单价"] = number(cost["采购单价"])

cost["头程单价"] = number(cost["头程单价"])

cost["单位总成本RMB"] = (
    cost["采购单价"] + cost["头程单价"]
)

sales["PO_norm"] = sales["PO Number"].apply(clean_po)

sales["SKU_norm"] = sales["采购sku"].apply(clean_sku)

sales["运营"] = sales["运营"].fillna("").astype(str)

sales["Order Date"] = sales["Order Date"].fillna("").astype(str)

# ------------------------------------------
# 6. 销售数量
# ------------------------------------------

st.header("销售数量确认")

st.info(
    "如果销售出单表没有销售数量，请在下方补充。"
    "产品成本表是单位成本，必须乘以实际销售数量才能计算总成本。"
)

if "销售数量" not in sales.columns:

    sales["销售数量"] = 0

sales_edit = st.data_editor(
    sales[
        [
            "Order Date",
            "PO Number",
            "采购sku",
            "运营",
            "销售数量"
        ]
    ],
    use_container_width=True,
    num_rows="dynamic",
    column_config={
        "销售数量": st.column_config.NumberColumn(
            "销售数量",
            min_value=0,
            step=1
        )
    }
)

sales_edit["PO_norm"] = sales_edit["PO Number"].apply(clean_po)

sales_edit["SKU_norm"] = sales_edit["采购sku"].apply(clean_sku)

sales_edit["销售数量"] = number(
    sales_edit["销售数量"]
)

# ------------------------------------------
# 7. 成本表匹配
# ------------------------------------------

cost_map = cost.groupby(
    "SKU_norm",
    as_index=False
).agg(
    {
        "采购单价": "mean",
        "头程单价": "mean",
        "单位总成本RMB": "mean"
    }
)

sales_cost = sales_edit.merge(
    cost_map,
    on="SKU_norm",
    how="left"
)

sales_cost["总采购成本RMB"] = (
    sales_cost["采购单价"]
    * sales_cost["销售数量"]
)

sales_cost["总头程成本RMB"] = (
    sales_cost["头程单价"]
    * sales_cost["销售数量"]
)

sales_cost["总成本RMB"] = (
    sales_cost["总采购成本RMB"]
    + sales_cost["总头程成本RMB"]
)

# ------------------------------------------
# 8. Remittance 交易类型分类
# ------------------------------------------

rem["Z0"] = np.where(
    rem["Doc Type"] == "Z0",
    rem["Transaction Value"],
    0
)

rem["Z1"] = np.where(
    rem["Doc Type"] == "Z1",
    rem["Transaction Value"],
    0
)

rem["SA_KG"] = np.where(
    rem["Doc Type"].isin(["SA", "KG"]),
    rem["Transaction Value"],
    0
)

rem["ZP"] = np.where(
    rem["Doc Type"] == "ZP",
    rem["Transaction Value"],
    0
)

rem["Cash Discount"] = np.where(
    rem["Doc Type"] == "Z0",
    rem["Cash Discount Amount"],
    0
)

# ------------------------------------------
# 9. Clearing Document / Payment 分组
# ------------------------------------------

rem["Clearing Document Number"] = (
    rem["Clearing Document Number"]
    .fillna("")
    .astype(str)
    .str.strip()
)

rem["Payment Number"] = (
    rem["Payment Number"]
    .fillna("")
    .astype(str)
    .str.strip()
)

rem["回款批次"] = np.where(
    rem["Clearing Document Number"] != "",
    rem["Clearing Document Number"],
    rem["Payment Number"]
)

batch = rem.groupby(
    "回款批次",
    as_index=False
).agg(
    {
        "Z0": "sum",
        "Z1": "sum",
        "SA_KG": "sum",
        "ZP": "sum",
        "Cash Discount": "sum"
    }
)

# ------------------------------------------
# 10. 回款对账
# ------------------------------------------

batch["理论ZP"] = (
    batch["Z0"]
    - batch["Cash Discount"]
    + batch["Z1"]
    + batch["SA_KG"]
)

batch["对账差异USD"] = (
    batch["理论ZP"] - batch["ZP"]
)

batch["ZP实际到账RMB"] = (
    batch["ZP"] * exchange_rate
)

batch["Z1退款RMB"] = (
    batch["Z1"] * exchange_rate
)

batch["广告费用RMB"] = (
    batch["SA_KG"] * exchange_rate
)

batch["Cash Discount RMB"] = (
    batch["Cash Discount"] * exchange_rate
)

# ------------------------------------------
# 11. 还原收入基数
# ------------------------------------------

# 根据你提供的逻辑：
# ZP 已扣除退款、THD佣金、广告费
#
# 还原收入时需要加回这些已扣款项
#
# 由于 THD 佣金金额没有明确独立字段，
# 这里暂不自动加回佣金。
#
# Z1 / SA-KG 使用原始正负号：
# 如果扣款是负数，减去负数即可加回。

batch["还原收入RMB"] = (
    batch["ZP实际到账RMB"]
    - batch["Z1退款RMB"]
    - batch["广告费用RMB"]
    + batch["Cash Discount RMB"]
)

# ------------------------------------------
# 12. 成本与利润
# ------------------------------------------

total_revenue = batch["还原收入RMB"].sum()

total_zp = batch["ZP实际到账RMB"].sum()

total_cost = sales_cost["总成本RMB"].sum()

total_purchase_cost = (
    sales_cost["总采购成本RMB"].sum()
)

total_shipping_cost = (
    sales_cost["总头程成本RMB"].sum()
)

# 如果 Remittance 中的 ZP 已扣 THD 佣金，
# 但没有独立佣金金额，则最终利润暂按 ZP 现金口径计算。
# 收入还原口径需要在拿到准确佣金金额后进一步修正。

final_profit = total_zp - total_cost

final_margin = (
    final_profit / total_zp * 100
    if total_zp != 0
    else 0
)

# ------------------------------------------
# 13. 展示结果
# ------------------------------------------

st.header("核算结果")

c1, c2, c3, c4 = st.columns(4)

c1.metric(
    "实际到账 RMB",
    f"¥{total_zp:,.2f}"
)

c2.metric(
    "产品采购成本 RMB",
    f"¥{total_purchase_cost:,.2f}"
)

c3.metric(
    "头程成本 RMB",
    f"¥{total_shipping_cost:,.2f}"
)

c4.metric(
    "最终利润率（现金口径）",
    f"{final_margin:.2f}%"
)

st.metric(
    "最终业务利润 RMB（现金口径）",
    f"¥{final_profit:,.2f}"
)

st.metric(
    "还原收入基数 RMB",
    f"¥{total_revenue:,.2f}"
)

st.warning(
    "当前最终利润按实际到账 ZP 减产品采购成本和头程计算。"
    "若需要完整的扣款前利润率，请补充 THD 佣金独立金额，"
    "并确认退款、广告费、Cash Discount 的正负号和回款批次归属，避免重复还原收入。"
)

# ------------------------------------------
# 14. 异常数据
# ------------------------------------------

st.header("异常检查")

missing_cost = sales_cost[
    sales_cost["单位总成本RMB"].isna()
]

st.subheader("未匹配成本 SKU")

st.dataframe(
    missing_cost,
    use_container_width=True
)

st.subheader("回款对账差异")

st.dataframe(
    batch[
        [
            "回款批次",
            "Z0",
            "Z1",
            "SA_KG",
            "Cash Discount",
            "理论ZP",
            "ZP",
            "对账差异USD"
        ]
    ],
    use_container_width=True
)

# ------------------------------------------
# 15. 下载结果
# ------------------------------------------

def to_excel():

    output = BytesIO()

    with pd.ExcelWriter(
        output,
        engine="openpyxl"
    ) as writer:

        batch.to_excel(
            writer,
            index=False,
            sheet_name="回款批次核对"
        )

        sales_cost.to_excel(
            writer,
            index=False,
            sheet_name="SKU成本核算"
        )

        rem.to_excel(
            writer,
            index=False,
            sheet_name="Remittance明细"
        )

    output.seek(0)

    return output.getvalue()


st.download_button(
    label="下载完整核算 Excel",
    data=to_excel(),
    file_name="THD_Remittance_核算结果.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)

st.success("核算完成")
