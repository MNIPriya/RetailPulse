"""Sports venue and player analytics. Run: streamlit run app.py"""
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Sports venue analytics", page_icon="🏸", layout="wide")

ROOT = Path(__file__).parent
GREEN = "#0F6B50"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@st.cache_data
def load():
    b = pd.read_csv(ROOT / "bookings_clean.csv", parse_dates=["booking_date"])
    return b, pd.read_csv(ROOT / "users.csv"), pd.read_csv(ROOT / "venues.csv")


def show(fig, height=340):
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=40, b=0),
                      xaxis_title=None, yaxis_title=None)
    st.plotly_chart(fig, width="stretch")


def bar(data, x, y, title, horizontal=False):
    if horizontal:
        fig = px.bar(data, x=y, y=x, orientation="h", title=title)
        fig.update_yaxes(autorange="reversed")
    else:
        fig = px.bar(data, x=x, y=y, title=title)
    fig.update_traces(marker_color=GREEN)
    show(fig)


def total(data, by, col="final_amount", how="sum"):
    return data.groupby(by)[col].agg(how).sort_values(ascending=False).reset_index()


try:
    bookings, users, venues = load()
except FileNotFoundError as e:
    st.error(f"Missing file: {e.filename}. Put app.py in the same folder as the CSV files.")
    st.stop()

# Filters
st.sidebar.header("Filters")
cities = st.sidebar.multiselect("City", sorted(bookings.city.unique()), placeholder="All cities")
sports = st.sidebar.multiselect("Sport", sorted(bookings.sport.unique()), placeholder="All sports")
first, last = bookings.booking_date.min().date(), bookings.booking_date.max().date()
dates = st.sidebar.date_input("Booking dates", (first, last), first, last)
start, end = (dates[0], dates[-1]) if dates else (first, last)

df = bookings[bookings.booking_date.between(pd.Timestamp(start), pd.Timestamp(end))]
if cities:
    df = df[df.city.isin(cities)]
if sports:
    df = df[df.sport.isin(sports)]

st.title("Who plays, where and when")
st.caption("Sports venue bookings and player analysis, by Priya Baradwaj")
if df.empty:
    st.info("No bookings match these filters. Widen the dates or clear a filter.")
    st.stop()

done = df[df.is_cancelled == 0]
k = st.columns(5)
k[0].metric("Bookings", f"{len(df):,}")
k[1].metric("Completed revenue", f"₹{done.final_amount.sum() / 1e6:.2f}M")
k[2].metric("Players", f"{df.user_id.nunique():,}")
k[3].metric("Venues", f"{df.venue_id.nunique():,}")
k[4].metric("Cancellation rate", f"{df.is_cancelled.mean():.1%}")

overview, venue_tab, player_tab, cancel_tab = st.tabs(
    ["Demand", "Venues", "Players", "Cancellations"])

with overview:
    heat = pd.crosstab(df.weekday, df.booking_hour).reindex(DAYS, fill_value=0)
    fig = px.imshow(heat, aspect="auto", color_continuous_scale=["#EAF2EF", GREEN, "#08261D"],
                    labels=dict(x="Hour", y="Day", color="Bookings"),
                    title="When courts are busy (bookings by day and hour)")
    show(fig, 380)

    monthly = done.groupby(done.booking_date.dt.to_period("M")).final_amount.sum()
    monthly.index = monthly.index.astype(str)
    fig = px.line(monthly.reset_index(), x="booking_date", y="final_amount",
                  markers=True, title="Completed revenue by month (₹)")
    fig.update_traces(line_color=GREEN)
    fig.update_xaxes(type="category")
    fig.update_yaxes(rangemode="tozero")
    show(fig)

    a, b = st.columns(2)
    with a:
        bar(total(df, "sport", "booking_id", "count"), "sport", "booking_id", "Bookings by sport")
        bar(total(df, "payment_method", "booking_id", "count"),
            "payment_method", "booking_id", "Bookings by payment method")
    with b:
        bar(total(done, "sport"), "sport", "final_amount", "Revenue by sport (₹)")
        bar(total(df, "booking_source", "booking_id", "count"),
            "booking_source", "booking_id", "Bookings by source")

with venue_tab:
    a, b = st.columns(2)
    with a:
        bar(total(done, "city"), "city", "final_amount", "Revenue by city (₹)")
    with b:
        bar(total(done, "area").head(10), "area", "final_amount", "Top 10 areas by revenue (₹)", True)

    st.subheader("Venue performance")
    stats = df.groupby("venue_id").agg(
        bookings=("booking_id", "count"), cancel_rate=("is_cancelled", "mean"),
        rating=("rating", "mean"))
    money = done.groupby("venue_id").agg(
        revenue=("final_amount", "sum"), hours=("duration_hours", "sum"))
    table = stats.join(money).fillna({"revenue": 0, "hours": 0}).join(
        venues.set_index("venue_id")[["venue_name", "city", "area", "sport",
                                      "number_of_courts", "opening_time", "closing_time"]])
    open_hours = table.closing_time.str[:2].astype(int) - table.opening_time.str[:2].astype(int)
    days = (end - start).days + 1
    table["utilisation"] = 100 * table.hours / (open_hours * table.number_of_courts * days)
    table["cancel_rate"] *= 100
    cols = ["venue_name", "city", "area", "sport", "bookings", "revenue",
            "utilisation", "cancel_rate", "rating"]
    st.dataframe(
        table[cols].sort_values("revenue", ascending=False), hide_index=True,
        width="stretch",
        column_config={
            "venue_name": "Venue", "city": "City", "area": "Area", "sport": "Sport",
            "bookings": "Bookings",
            "revenue": st.column_config.NumberColumn("Revenue (₹)", format="%d"),
            "utilisation": st.column_config.NumberColumn("Court use", format="%.1f%%"),
            "cancel_rate": st.column_config.NumberColumn("Cancelled", format="%.1f%%"),
            "rating": st.column_config.NumberColumn("Avg booking rating", format="%.2f"),
        })
    st.caption("Court use = completed booked hours ÷ (courts × daily open hours × days selected).")

with player_tab:
    per_player = df.groupby("user_id").size()
    players = users[users.user_id.isin(per_player.index)]
    m = st.columns(3)
    m[0].metric("Repeat players", f"{(per_player > 1).mean():.1%}")
    m[1].metric("Bookings per player", f"{per_player.mean():.1f}")
    m[2].metric("Median age", f"{players.age.median():.0f}")

    a, b = st.columns(2)
    with a:
        fig = px.histogram(players, x="age", nbins=14, title="Player ages")
        fig.update_traces(marker_color=GREEN)
        show(fig)
        for col, title in [("membership_type", "Players by membership")]:
            bar(players[col].value_counts().reset_index(), col, "count", title)
    with b:
        bar(players.gender.value_counts().reset_index(), "gender", "count", "Players by gender")
        bar(players.acquisition_channel.value_counts().reset_index(),
            "acquisition_channel", "count", "How players found the platform")

    st.subheader("Top 20 players by spend")
    top = done.groupby("user_id").agg(
        completed=("booking_id", "count"), spend=("final_amount", "sum")
    ).nlargest(20, "spend").join(users.set_index("user_id")[["city", "membership_type"]])
    st.dataframe(top.reset_index(), hide_index=True, width="stretch",
                 column_config={"user_id": "Player", "completed": "Completed bookings",
                                "spend": "Spend (₹)", "city": "Home city",
                                "membership_type": "Membership"})

with cancel_tab:
    lost = df[df.is_cancelled == 1]
    if lost.empty:
        st.info("No cancellations match these filters.")
    else:
        st.metric("Value of cancelled bookings", f"₹{lost.final_amount.sum():,.0f}")
        a, b = st.columns(2)
        with a:
            bar(total(lost, "cancellation_reason", "booking_id", "count"),
                "cancellation_reason", "booking_id", "Cancellations by reason")
        with b:
            rate = total(df, "sport", "is_cancelled", "mean")
            rate["is_cancelled"] *= 100
            bar(rate, "sport", "is_cancelled", "Cancellation rate by sport (%)")

st.sidebar.download_button("Download filtered bookings", df.to_csv(index=False),
                           "filtered_bookings.csv", "text/csv")
