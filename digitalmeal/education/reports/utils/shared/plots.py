from collections import Counter
from datetime import datetime, timedelta

import pandas as pd
from bokeh.embed import components
from bokeh.layouts import column
from bokeh.models import BasicTicker, PrintfTickFormatter, RangeTool
from bokeh.plotting import figure
from bokeh.transform import linear_cmap
from wordcloud import WordCloud

from digitalmeal.education.website.constants import COLOR_PALETTES, COLORS

days_de = [
    "Montag",
    "Dienstag",
    "Mittwoch",
    "Donnerstag",
    "Freitag",
    "Samstag",
    "Sonntag",
]
days_de_short = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
days_en_de = {
    "Monday": "Montag",
    "Tuesday": "Dienstag",
    "Wednesday": "Mittwoch",
    "Thursday": "Donnerstag",
    "Friday": "Freitag",
    "Saturday": "Samstag",
    "Sunday": "Sonntag",
}
days_en_de_short = {
    "Monday": "Mo",
    "Tuesday": "Di",
    "Wednesday": "Mi",
    "Thursday": "Do",
    "Friday": "Fr",
    "Saturday": "Sa",
    "Sunday": "So",
}


def get_timeseries_plot(
    date_series: pd.Series,
    bin_width: int = 1,
    date_min: datetime | None = None,
    date_max: datetime | None = None,
) -> dict:
    """
    Create timeseries bar plot.

    Args:
        date_series: Pandas Series of datetime objects and counts.
        bin_width: Width of bin in bar plot.
        date_min: Minimum date of date range on x-axis - if None
            is provided, minimum of data_series is used.
        date_max: Maximum date of date range on x-axis - if None
            is provided, maximum of data_series is used.

    Returns:
        dict: Dictionary containing bokeh script and bokeh plot
            ({'script': script, 'div': div}).
    """
    date_keys = date_series.keys()
    x_values = date_keys.to_list()
    y_values = date_series.values.tolist()

    bin_width = timedelta(days=bin_width)

    if date_min is None:
        date_min = date_keys.min()
    if date_max is None:
        date_max = date_keys.max()

    x_range = date_max - date_min
    x_upper_bound = date_max + timedelta(days=30)
    x_lower_bound = date_max - timedelta(days=(x_range.days / 3) * 2)

    y_max = max(y_values) + (0.05 * max(y_values))

    p = figure(
        x_range=(x_lower_bound, x_upper_bound),
        x_axis_type="datetime",
        height=300,
        toolbar_location=None,
        tools="xpan",
        sizing_mode="stretch_width",
    )
    p.vbar(
        x=x_values,
        top=y_values,
        fill_color=COLORS["LIGHTGREEN"],
        line_color=COLORS["LIGHTGREEN_DARKEST"],
        width=bin_width,
    )
    p.background_fill_color = None
    p.border_fill_color = None
    p.outline_line_color = None
    p.xgrid.grid_line_color = "white"
    p.xgrid.grid_line_dash = [6, 4]
    p.ygrid.grid_line_color = None
    p.ygrid.band_fill_color = COLORS["PURPLE_DARKER"]
    p.ygrid.band_fill_alpha = 0.5
    p.yaxis.minor_tick_line_color = None
    p.yaxis.major_tick_line_color = None

    p.y_range.start = 0
    p.y_range.end = y_max

    p.yaxis.axis_label = "Anzahl Videos"
    p.yaxis.axis_label_text_font_style = "normal"
    p.yaxis.axis_line_color = None
    p.yaxis.axis_label_text_font_size = "20px"
    p.yaxis.major_label_text_font_size = "15px"
    p.xaxis.major_label_text_font_size = "15px"
    p.xaxis.axis_line_color = COLORS["LIGHTGREEN_DARKER"]
    p.xaxis.major_tick_line_color = "white"
    p.x_range.bounds = (date_min, date_max)

    select = figure(
        height=70,
        y_range=p.y_range,
        y_axis_type=None,
        x_range=(date_min, date_max),
        x_axis_type="datetime",
        tools="",
        toolbar_location=None,
        sizing_mode="stretch_width",
    )
    range_tool = RangeTool(x_range=p.x_range)
    range_tool.overlay.fill_color = "white"
    range_tool.overlay.fill_alpha = 0.5

    select.x_range.min_interval = timedelta(days=1)
    select.x_range.max_interval = date_max - date_min
    select.x_range.bounds = (date_min, date_max)

    select.vbar(
        x=x_values,
        top=y_values,
        fill_color="white",
        line_color="white",
        width=bin_width,
    )
    select.ygrid.grid_line_color = None
    select.border_fill_alpha = 0
    select.background_fill_color = COLORS["LIGHTGREEN_DARKER"]
    select.add_tools(range_tool)

    plot = column(p, select, sizing_mode="stretch_width")
    script, div = components(plot)

    return {"script": script, "div": div}


def get_weekday_use_plot(data: list[datetime]) -> dict:
    dates = pd.Series(data).dt.day_name()

    value_counts = dates.value_counts()
    x_labels = value_counts.keys().to_list()
    y_values_abs = value_counts.values.tolist()

    y_values_rel = [v / sum(y_values_abs) * 100 for v in y_values_abs]

    df = pd.DataFrame(
        list(
            zip(
                x_labels,
                y_values_abs,
                y_values_rel,
                ["00:00"] * len(x_labels),
                strict=False,
            )
        ),
        columns=["Day", "Count", "Rate", "Dummy"],
    )
    df.replace({"Day": days_en_de}, inplace=True)

    tooltips = """
        <div style="font-size: 0.8rem; color: black">
            <div>
                <span style="font-weight: bold;">Anzahl Videos: </span>
                <span>@Count</span>
            </div>
            <div>
                <span style="font-weight: bold;">Anteil: </span>
                <span>@Rate%</span>
            </div>
        </div>
    """

    p = figure(
        x_range=days_de,
        y_range=["00:00"],
        x_axis_location=None,
        height=80,
        tools="hover,save,pan,box_zoom,reset,wheel_zoom",
        toolbar_location=None,
        tooltips=tooltips,
        sizing_mode="stretch_width",
    )

    p.grid.grid_line_color = None
    p.outline_line_color = None
    p.axis.axis_line_color = None
    p.axis.major_tick_line_color = None
    p.axis.major_label_text_font_size = "15px"
    p.yaxis.major_label_text_color = "#FFF0"

    r = p.rect(
        x="Day",
        y="Dummy",
        source=df,
        width=1,
        height=1,
        fill_color=linear_cmap("Rate", COLOR_PALETTES["GREEN"][::-1], low=10, high=20),
        line_color=None,
    )

    p.add_layout(
        r.construct_color_bar(
            major_label_text_font_size="9px",
            ticker=BasicTicker(desired_num_ticks=len(COLOR_PALETTES["GREEN"])),
            formatter=PrintfTickFormatter(format="%d%%"),
            label_standoff=6,
            border_line_color=None,
            background_fill_color=None,
            padding=5,
        ),
        "right",
    )
    p.border_fill_color = None

    # Disable touch controls
    p.toolbar.active_drag = None
    p.toolbar.active_scroll = None

    script, div = components(p)
    return {"script": script, "div": div}


def get_day_usetime_plot(data: list[datetime]) -> dict:
    # Prepare data.
    date_series = pd.Series(data)
    df = pd.DataFrame(
        {
            "Day": date_series.dt.day_name(),
            "Time": date_series.dt.strftime("%H:00"),
            "Count": 1,
        }
    )
    df.replace({"Day": days_en_de_short}, inplace=True)

    times = df.Time.sort_values(ascending=False).unique().tolist()
    df_grouped = df.groupby(["Day", "Time"]).count().reset_index()

    # Create figure.
    tooltips = """
        <div style="font-size: 0.8rem; color: black">
            <div>
                <span style="font-weight: bold;">Anzahl Videos: </span>
                <span>@Count</span>
            </div>
        </div>
        """

    p = figure(
        x_range=days_de_short,
        y_range=times,
        x_axis_location="above",
        height=500,
        tools="hover,save,pan,box_zoom,reset,wheel_zoom",
        toolbar_location=None,
        tooltips=tooltips,
        sizing_mode="stretch_width",
    )
    p.border_fill_color = None
    p.outline_line_color = None
    p.grid.grid_line_color = None
    p.xaxis.major_label_text_font_style = "bold"
    p.axis.axis_line_color = None
    p.axis.axis_label_text_color = COLORS["GREEN_DARKER"]
    p.axis.major_tick_line_color = None
    p.axis.major_label_text_font_size = "15px"

    r = p.rect(
        x="Day",
        y="Time",
        source=df_grouped,
        width=1,
        height=1,
        fill_color=linear_cmap(
            "Count",
            COLOR_PALETTES["GREEN"][::-1],
            low=df_grouped.Count.min(),
            high=df_grouped.Count.max(),
        ),
        line_color=None,
    )

    p.add_layout(
        r.construct_color_bar(
            major_label_text_font_size="10px",
            ticker=BasicTicker(desired_num_ticks=len(COLOR_PALETTES["GREEN"])),
            formatter=PrintfTickFormatter(format="%d"),
            label_standoff=6,
            border_line_color=None,
            background_fill_color=None,
            padding=5,
        ),
        "right",
    )

    # Disable touch controls
    p.toolbar.active_drag = None
    p.toolbar.active_scroll = None

    script, div = components(p)
    return {"script": script, "div": div}


def get_searches_plot(search_term_list: list) -> dict | None:
    search_terms = pd.Series(search_term_list)
    search_term_counts = search_terms.value_counts()

    y_labels = search_term_counts.keys().to_list()
    x_values = search_term_counts.values.tolist()

    if not y_labels:
        return None
    elif len(y_labels) > 15:
        y_labels = y_labels[:15][::-1]
        x_values = x_values[:15][::-1]
    else:
        y_labels = y_labels[::-1]
        x_values = x_values[::-1]

    p = figure(
        y_range=y_labels,
        height=53 * len(y_labels),
        width=1000,
        toolbar_location=None,
        tools="",
    )

    p.border_fill_color = None
    p.outline_line_color = None
    p.background_fill_color = None

    p.hbar(
        y=y_labels,
        right=x_values,
        height=0.15,
        fill_color=COLORS["ORANGE_DARKER"],
        line_color=None,
    )

    p.scatter(
        x_values,
        y_labels,
        marker="triangle",
        size=20,
        fill_color=COLORS["GREEN_BRIGHTER"],
        line_color=COLORS["ORANGE_DARKER"],
        line_width=2,
        angle=-1.5708,
    )

    p.axis.axis_line_color = None
    p.axis.major_tick_line_color = None
    p.axis.major_label_text_font_size = "15px"
    p.axis.minor_tick_line_color = None

    p.x_range.start = 0
    p.xaxis.axis_label = "Anzahl Suchen"
    p.xaxis.axis_label_text_font_size = "20px"
    p.xaxis.axis_label_text_font_style = "normal"

    p.ygrid.grid_line_color = None

    script, div = components(p)
    return {"script": script, "div": div}


def create_word_cloud(words: list[str]) -> str:
    """
    Creates a wordcloud from a given list of words.

    Args:
        words (list[str]): A list of words to be included in the wordcloud.

    Returns:
        str: The wordcloud as svg to include in html.
    """

    def get_word_color(
        word, font_size, position, orientation, random_state=None, **kwargs
    ):
        """
        Get color dependent on font size of a word. Smaller word (i.e., less
        frequent words) have lower opacity.
        """
        min_font_size = 14
        max_font_size = 100
        font_steps = max_font_size - min_font_size

        light_min = 0.5
        light_max = 1.0

        light_steps = (light_max - light_min) / font_steps
        light_adjustment = (light_max - light_min) - (
            (font_size - min_font_size) * light_steps
        )

        return f"rgba(242, 125, 36, {1 - light_adjustment})"

    wordcloud = WordCloud(
        font_path="digitalmeal/education/website/static/website/fonts/space_grotesk/SpaceGrotesk-VariableFont_wght.ttf",
        width=450,
        height=700,
        background_color=None,
        color_func=get_word_color,
        max_words=100,
        prefer_horizontal=0.7,
        min_font_size=14,
        max_font_size=100,
        include_numbers=True,
        regexp=r"\w+[\w'-]*",
        relative_scaling=0.7,
        scale=1,
    ).generate_from_frequencies(Counter(words))
    wordcloud_svg = wordcloud.to_svg(embed_font=False)
    return wordcloud_svg
