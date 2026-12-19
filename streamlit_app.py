import requests
import streamlit as st
import folium
import html
import re
from urllib.parse import urlparse

from streamlit_folium import st_folium

from app.agents.coordinator import (
    ConversationState,
    coordinate_trip,
    select_transport_mode,
)


OPENVERSE_API = "https://api.openverse.org/v1/images/"


def normalize(text):
    return re.sub(
        r"[^a-z0-9 ]", " ", str(text).lower()
    ).split()

@st.cache_data(ttl=86400, show_spinner=False)
def find_place_image(place_name: str, location: str):
    """
    Search Openverse for an attraction photograph.

    Returns:
        (image_url, source_url) or (None, None)
    """

    headers = {
        "User-Agent": "TravelMind/1.0"
    }

    queries = [
        f"{place_name} {location}",
        place_name,
        f"{place_name} landmark",
    ]

    place_words = set(normalize(place_name))
    location_words = set(normalize(location))

    try:
        for query in queries:
            try:
                response = requests.get(
                    OPENVERSE_API,
                    params={
                        "q": query,
                        "page_size": 20,
                    },
                    headers=headers,
                    timeout=(5, 30),
                )

                response.raise_for_status()
                results = response.json().get("results", [])

            except requests.RequestException as error:
                print(f"Openverse search failed for '{query}': {error}")
                continue

            if not results:
                continue

            candidates = []

            for result in results:
                title = normalize(result.get("title") or "")

                tags = []
                for tag in result.get("tags", []):
                    tags.extend(normalize(tag.get("name") or ""))

                words = set(title + tags)

                place_matches = place_words & words

                # Ranking only: don't automatically reject
                # images with generic titles.
                score = len(place_matches)
                

                # Give preference to actual photographs.
                if result.get("category") == "photograph":
                    score += 2

                # Prefer landscape photographs.
                width = result.get("width") or 0
                height = result.get("height") or 0

                if height > 0 and width / height > 1.3:
                    score += 1

                image_url = result.get("url")
                source_url = result.get("foreign_landing_url")

                if not image_url:
                    continue

                candidates.append({
                    "score": score,
                    "image_url": image_url,
                    "source_url": source_url,
                    "title": result.get("title"),
                })

            if candidates:
                candidates.sort(
                    key=lambda x: x["score"],
                    reverse=True
                )

                best = candidates[0]

                return (
                    best["image_url"],
                    best["source_url"],
                )

        return None, None

    except requests.RequestException as error:
        print(f"Openverse request failed: {error}")
        return None, None

    except (ValueError, KeyError) as error:
        print(f"Openverse response error: {error}")
        return None, None



# --------------------------------------------------
# Page configuration
# --------------------------------------------------

st.set_page_config(
    page_title="TravelMind",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# --------------------------------------------------
# Session state
# --------------------------------------------------

if (
    "conversation" not in st.session_state
    or not isinstance(
        st.session_state.conversation,
        ConversationState,
    )
):
    st.session_state.conversation = ConversationState()

if "error_message" not in st.session_state:
    st.session_state.error_message = None


def reset_conversation():
    st.session_state.conversation = ConversationState()
    st.session_state.error_message = None


state = st.session_state.conversation
request = state.trip_state.request

def get_recommendation_lookup(trip):

    recommendations = trip.destination_recommendations

    if recommendations is None:
        return {}

    return {
        str(attraction.attraction_id): attraction
        for attraction in recommendations.attractions
    }


def get_research_lookup(trip):

    research = trip.research_results

    if research is None:
        return {}

    return {
        str(attraction.attraction_id): attraction
        for attraction in research.attractions
    }

# --------------------------------------------------
# Sidebar: trip overview
# --------------------------------------------------

def render_sidebar(state: ConversationState):

    trip = state.trip_state
    request = trip.request

    with st.sidebar:

        st.header("Trip overview")

        st.markdown("**Destination**")
        st.write(request.destination or "Not specified")

        st.markdown("**Travel period**")

        if request.start_date and request.end_date:
            st.write(
                f"{request.start_date} - {request.end_date}"
            )
        else:
            st.write(
                request.travel_period or "Not specified"
            )

        st.markdown("**Duration**")
        st.write(
            f"{request.duration_days} days"
            if request.duration_days is not None
            else "Not specified"
        )

        st.markdown("**Trip intensity**")
        st.write(request.trip_intensity.capitalize())

        st.markdown("**Transport mode**")

        if request.destination:

            transport_mode = select_transport_mode(request)

            icons = {
                "walking": "🚶",
                "driving": "🚗",
                "cycling": "🚲",
                "public_transport": "🚌",
            }

            icon = icons.get(transport_mode, "")

            st.write(
                f"{icon} {transport_mode.capitalize()}"
            )

            if not request.transport_preferences:
                st.caption(
                    "Automatically selected based on "
                    "the destination scope."
                )

        else:
            st.write("Not specified")

        if request.interests:

            st.markdown("**Interests**")

            for interest in request.interests:
                st.write(f"• {interest}")

        st.divider()

        st.markdown("**Planning status**")

        statuses = {
            "collecting_information": "Collecting information",
            "ready": "Ready to plan",
            "recommending": "Searching for attractions",
            "researching": "Researching attractions",
            "planning": "Optimizing itinerary",
            "completed": "Itinerary ready",
            "failed": "Planning failed",
        }

        st.write(
            statuses.get(state.status, state.status)
        )

        st.divider()

        st.button(
            "Start a new trip",
            on_click=reset_conversation,
            width='stretch',
        )



# --------------------------------------------------
# Main page
# --------------------------------------------------

st.title("Plan your next adventure")
st.markdown(
    "Tell me where you'd like to go, what you enjoy, "
    "and what kind of trip you're looking for."
)

st.divider()

# --------------------------------------------------
# Map
# --------------------------------------------------

def render_map_legend(selected_day):

    if selected_day == "Entire trip":

        st.caption(
            "🟢 Planned attractions"
            "     |     "
            "🔵 Unplanned attractions"
        )

    else:

        st.caption(
            f"🟠 {selected_day} attractions"
            "     |     "
            "🟢 Other planned attractions"
            "     |     "
            "🔵 Unplanned attractions"
        )


def render_map(trip):

    itinerary = trip.planned_itinerary
    recommendations = get_recommendation_lookup(trip)
    research_lookup = get_research_lookup(trip)

    if not recommendations:
        return

    # ==========================================
    # DAY SELECTION
    # ==========================================

    day_options = ["Entire trip"]

    if itinerary is not None:

        day_options += [
            f"Day {day.day_number}"
            for day in itinerary.days
        ]

    selected_day = st.selectbox(
        "Highlight attractions on map",
        options=day_options,
        key="map_day_selector",
    )

    # ==========================================
    # IDENTIFY PLANNED ATTRACTIONS
    # ==========================================

    planned_attractions = {}
    selected_day_attractions = set()

    if itinerary is not None:

        for day in itinerary.days:

            attraction_number = 0

            for activity in day.activities:

                if activity.activity_type != "attraction":
                    continue

                attraction_number += 1
                attraction_id = str(activity.attraction_id)

                planned_attractions.setdefault(
                    attraction_id, []
                ).append({
                    "day_number": day.day_number,
                    "order": attraction_number,
                    "activity": activity,
                })

                if selected_day == f"Day {day.day_number}":

                    selected_day_attractions.add(
                        attraction_id
                    )

    # ==========================================
    # COLLECT ALL MAP POINTS
    # ==========================================

    map_points = [
        (attraction_id, attraction)
        for attraction_id, attraction
        in recommendations.items()
        if attraction.latitude is not None
        and attraction.longitude is not None
    ]

    if not map_points:

        st.info("No attractions with available coordinates.")
        return

    center_lat = sum(
        attraction.latitude
        for _, attraction in map_points
    ) / len(map_points)

    center_lon = sum(
        attraction.longitude
        for _, attraction in map_points
    ) / len(map_points)

    trip_map = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=12,
        tiles="OpenStreetMap",
    )

    bounds = []
    selected_bounds = []

    # ==========================================
    # CREATE MARKERS
    # ==========================================

    for attraction_id, attraction in map_points:

        is_planned = attraction_id in planned_attractions

        is_selected = (
            attraction_id in selected_day_attractions
        )

        coordinates = [
            attraction.latitude,
            attraction.longitude,
        ]

        bounds.append(coordinates)

        # Select marker color and status.
        if is_selected:

            color = "orange"
            status = f"Planned for {selected_day}"
            selected_bounds.append(coordinates)

        elif is_planned:

            color = "green"
            status = "Included in itinerary"

        else:

            color = "blue"
            status = "Not included in itinerary"

        # ======================================
        # ATTRACTION DESCRIPTION
        # ======================================

        research = research_lookup.get(attraction_id)

        description = attraction.description or ""

        if research is not None:

            description = (
                research.attraction_description
                or description
            )

        # ======================================
        # SCHEDULE INFORMATION
        # ======================================

        schedule_html = ""

        if is_planned:

            for planned in planned_attractions[attraction_id]:

                activity = planned["activity"]
                day_number = planned["day_number"]
                order = planned["order"]

                start = activity.start_time.strftime("%H:%M")
                end = activity.end_time.strftime("%H:%M")

                schedule_html += f"""
                    <p>
                        <b>Day {day_number} · Stop {order}</b>
                        <br>
                        {start} – {end}
                    </p>
                """

        # ======================================
        # POPUP
        # ======================================

        popup_content = f"""
        <div style="width: 250px;">

            <h4>{html.escape(attraction.name)}</h4>

            <p style="color: {color};">
                <b>{html.escape(status)}</b>
            </p>

            {schedule_html}

            <p>
                {html.escape(description)}
            </p>

        </div>
        """

        folium.Marker(
            location=coordinates,
            tooltip=(
                f"{attraction.name} — {status}"
            ),
            popup=folium.Popup(
                popup_content,
                max_width=320,
            ),
            icon=folium.Icon(
                color=color,
                icon="info-sign",
            ),
            z_index_offset=1000 if is_selected else (
                500 if is_planned else 0
            ),
        ).add_to(trip_map)

    # ==========================================
    # ADJUST MAP VIEW
    # ==========================================

    if selected_bounds:

        if len(selected_bounds) > 1:

            trip_map.fit_bounds(
                selected_bounds,
                padding=(50, 50),
                max_zoom=15,
            )

        else:

            trip_map.location = selected_bounds[0]
            trip_map.options["zoom"] = 14

    elif len(bounds) > 1:

        trip_map.fit_bounds(
            bounds,
            padding=(30, 30),
        )

    # ==========================================
    # DISPLAY MAP
    # ==========================================

    st_folium(
        trip_map,
        height=450,
        width='stretch',
        returned_objects=[],
        key=f"trip_map_{selected_day}",
    )

    render_map_legend(selected_day)

# ==========================================
# TRAVEL
# ==========================================

def render_travel_leg(activity):

    travel = activity.travel_from_previous

    if travel is None:
        return

    icons = {
        "walking": "🚶",
        "driving": "🚗",
        "cycling": "🚲",
        "public_transport": "🚌",
    }

    icon = icons.get(travel.transport_mode, "➡️")

    parts = [
        f"{icon} {travel.transport_mode.capitalize()}",
        f"{travel.duration_minutes} min",
    ]

    if travel.distance_km is not None:
        parts.append(
            f"{travel.distance_km:.1f} km"
        )

    st.caption(" · ".join(parts))


def render_attraction_details(
    attraction,
    research=None,
):

    if attraction is None:
        return

    with st.expander("About this place"):

        image_key = (
            f"image_{attraction.attraction_id}"
            f"_{attraction.name}"
        )

        if st.button("Show photo", key=image_key):

            with st.spinner("Searching for photo..."):

                st.session_state[image_key] = find_place_image(
                    attraction.name,
                    attraction.location,
                )

        image_result = st.session_state.get(image_key)

    if image_result:

        image_url, source_url = image_result

        if image_url:
            st.image(image_url, use_container_width=True)

        if source_url:
            st.caption(f"[Image source]({source_url})")

        # Prefer the longer researched description.
        description = None

        if research is not None:
            description = research.attraction_description

        if not description:
            description = attraction.description

        if description:
            st.write(description)

        st.markdown("**Why visit?**")

        if attraction.reason_for_recommendation:
            st.write(
                attraction.reason_for_recommendation
            )

        if attraction.estimated_cost is not None:
            st.write(
                f"Estimated cost: "
                f"{attraction.estimated_cost}"
            )

def render_interday_travel(day):

    travel = day.travel_from_previous_day

    if travel is None:
        return

    icons = {
        "walking": "🚶",
        "driving": "🚗",
        "cycling": "🚲",
        "public_transport": "🚌",
    }

    icon = icons.get(travel.transport_mode, "➡️")

    with st.container(border=True):

        st.markdown(
            f"**{icon} Transfer from Day "
            f"{day.day_number - 1} to Day {day.day_number}**"
        )

        st.write(
            f"{travel.from_location} → "
            f"{travel.to_location}"
        )

        parts = [
            travel.transport_mode.replace(
                "_", " "
            ).capitalize(),
            f"{travel.duration_minutes} min",
        ]

        if travel.distance_km is not None:

            parts.append(
                f"{travel.distance_km:.1f} km"
            )

        st.caption(" · ".join(parts))

#=============================
# ACTIVITIES
#=============================

def render_activity(
    activity,
    recommendations,
    research_lookup,
):

    render_travel_leg(activity)

    start = activity.start_time.strftime("%H:%M")
    end = activity.end_time.strftime("%H:%M")

    icons = {
        "attraction": "📍",
        "meal": "🍽️",
        "break": "☕",
        "free_time": "🕒",
    }

    icon = icons.get(
        activity.activity_type,
        "•",
    )

    st.markdown(
        f"**{start} – {end} | "
        f"{icon} {activity.attraction_name}**"
    )

    st.caption(
        f"Duration: {activity.duration_minutes} min"
    )

    if activity.description:
        st.write(activity.description)

    if activity.activity_type == "attraction":

        attraction_id = str(activity.attraction_id)

        attraction = recommendations.get(
            attraction_id
        )

        research = research_lookup.get(
            attraction_id
        )

        render_attraction_details(
            attraction=attraction,
            research=research,
        )

def render_itinerary(state: ConversationState):

    trip = state.trip_state
    itinerary = trip.planned_itinerary

    if itinerary is None:

        st.info(
            "Your itinerary will appear here once "
            "the trip has been planned."
        )

        return

    recommendations = get_recommendation_lookup(trip)
    research_lookup = get_research_lookup(trip)

    st.header(f"Your trip to {itinerary.destination}")

    # ==========================================
    # TRIP STATISTICS
    # ==========================================

    activities = [
        activity
        for day in itinerary.days
        for activity in day.activities
    ]

    attraction_count = sum(
        1
        for activity in activities
        if activity.activity_type == "attraction"
    )

    total_visit_minutes = sum(
        activity.duration_minutes
        for activity in activities
        if activity.activity_type == "attraction"
    )

    daily_travel_minutes = sum(
        activity.travel_from_previous.duration_minutes
        for day in itinerary.days
        for activity in day.activities
        if activity.travel_from_previous is not None
    )

    interday_travel_minutes = (
        itinerary.total_interday_travel_minutes
    )

    total_travel_minutes = (
        daily_travel_minutes
        + interday_travel_minutes
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Days",
        len(itinerary.days),
    )

    col2.metric(
        "Attraction visits",
        attraction_count,
    )

    col3.metric(
        "Sightseeing",
        f"{total_visit_minutes / 60:.1f} h",
    )

    col4.metric(
        "Travel",
        f"{total_travel_minutes / 60:.1f} h",
    )

    # ==========================================
    # MAP
    # ==========================================

    render_map(trip)

    # ==========================================
    # DAILY SCHEDULE
    # ==========================================

    st.subheader("Day-by-day itinerary")

    for day in itinerary.days:

        # Display transfer between consecutive days.
        render_interday_travel(day)

        day_title = (
            f"Day {day.day_number} — {day.title}"
        )

        if day.date:
            day_title += (
                f" ({day.date.strftime('%d %b')})"
            )

        with st.expander(
            day_title,
            expanded=(day.day_number == 1),
        ):


            visit_minutes = sum(
                activity.duration_minutes
                for activity in day.activities
                if activity.activity_type == "attraction"
            )

            travel_minutes = sum(
                activity.travel_from_previous.duration_minutes
                for activity in day.activities
                if activity.travel_from_previous is not None
            )

            attraction_count = sum(
                1
                for activity in day.activities
                if activity.activity_type == "attraction"
            )

            day_col1, day_col2, day_col3 = st.columns(3)

            day_col1.metric(
                "Attractions",
                attraction_count,
            )

            day_col2.metric(
                "Sightseeing",
                f"{visit_minutes / 60:.1f} h",
            )

            day_col3.metric(
                "Travel",
                f"{travel_minutes} min",
            )

            st.divider()

            for index, activity in enumerate(
                day.activities
            ):

                render_activity(
                    activity=activity,
                    recommendations=recommendations,
                    research_lookup=research_lookup,
                )

                if index < len(day.activities) - 1:
                    st.divider()

def render_chat():

    st.subheader("Travel assistant")

    state = st.session_state.conversation

    # Create the chat container BEFORE the input box.
    chat_container = st.container()

    # Display conversation history.
    with chat_container:

        for message in state.messages:

            with st.chat_message(message.role):
                st.markdown(message.content)

    # Display the input below the chat container.
    user_message = st.chat_input(
        "Tell me about your trip...",
        key="travel_chat_input",
    )

    if user_message:

        # Render new messages inside the existing container.
        with chat_container:

            with st.chat_message("user"):
                st.markdown(user_message)

            with st.chat_message("assistant"):

                with st.spinner("Planning your trip..."):

                    try:

                        result = coordinate_trip(
                            user_message=user_message,
                            state=state,
                        )

                        st.session_state.conversation = (
                            result.state
                        )

                        st.session_state.error_message = (
                            result.state.error
                        )

                    except Exception as exc:

                        st.session_state.error_message = str(exc)

                        st.error(
                            "Something went wrong while "
                            "processing your request."
                        )

                        return

        st.rerun()

def main():

    st.title("🌍 TravelMind")

    st.caption(
        "Your intelligent travel planning assistant"
    )

    state = st.session_state.conversation

    render_sidebar(state)

    chat_column, itinerary_column = st.columns(
        [1, 2],
        gap="large",
    )

    with chat_column:

        render_chat()

        if st.session_state.error_message:
            with st.expander("Technical error details"):
                st.code(
                    st.session_state.error_message
                )

    with itinerary_column:

        render_itinerary(
            st.session_state.conversation
        )


if __name__ == "__main__":
    main()
