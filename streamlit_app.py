import requests
import streamlit as st
import folium
import html

from streamlit_folium import st_folium

from app.services.geocoding import geocode_attraction

from app.agents.coordinator import (
    ConversationState,
    coordinate_trip,
)

@st.cache_data(ttl=86400, show_spinner=False)
def find_place_image(place_name: str, location: str):
    """
    Search Wikimedia Commons for a photograph of a place.

    Returns:
        (image_url, source_url) or (None, None)
    """

    api_url = "https://commons.wikimedia.org/w/api.php";

    headers = {
        "User-Agent": "TravelMind/1.0 (travel planning application)"
    }

    try:
        # Search for images matching the attraction.
        search_response = requests.get(
            api_url,
            params={
                "action": "query",
                "format": "json",
                "list": "search",
                "srsearch": f"{place_name} {location}",
                "srnamespace": 6,
                "srlimit": 5,
            },
            headers=headers,
            timeout=10,
        )

        search_response.raise_for_status()
        search_data = search_response.json()

        results = search_data.get("query", {}).get("search", [])

        if not results:
            return None, None

        # Retrieve image URLs for the search results.
        page_ids = "|".join(
            str(result["pageid"]) for result in results
        )

        image_response = requests.get(
            api_url,
            params={
                "action": "query",
                "format": "json",
                "pageids": page_ids,
                "prop": "imageinfo",
                "iiprop": "url",
                "iiurlwidth": 1000,
            },
            headers=headers,
            timeout=10,
        )

        image_response.raise_for_status()
        image_data = image_response.json()

        pages = image_data.get("query", {}).get("pages", {})

        for result in results:
            page = pages.get(str(result["pageid"]), {})
            image_info = page.get("imageinfo", [])

            if image_info:
                return (
                    image_info[0].get("thumburl")
                    or image_info[0].get("url"),
                    image_info[0].get("descriptionurl"),
                )

        return None, None

    except requests.RequestException:
        return None, None


# --------------------------------------------------
# Page configuration
# --------------------------------------------------

st.set_page_config(
    page_title="TravelBot",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# --------------------------------------------------
# Session state
# --------------------------------------------------

if "conversation" not in st.session_state:
    st.session_state.conversation = ConversationState()

if "error_message" not in st.session_state:
    st.session_state.error_message = None


def reset_conversation():
    st.session_state.conversation = ConversationState()
    st.session_state.error_message = None


state = st.session_state.conversation
request = state.trip_request


# --------------------------------------------------
# Sidebar: trip overview
# --------------------------------------------------

with st.sidebar:
    st.title("✈️ TravelBot")
    st.caption("Your AI travel planning assistant")

    st.divider()

    st.subheader("Your trip")

    if request.destination:
        st.markdown(f"**Destination:** {request.destination}")
    else:
        st.caption("Destination not selected yet")

    if request.duration_days:
        st.markdown(f"**Duration:** {request.duration_days} days")

    if request.travel_period:
        st.markdown(f"**Travel period:** {request.travel_period}")

    if request.start_date and request.end_date:
        st.markdown(
            f"**Dates:** {request.start_date} – {request.end_date}"
        )

    if request.budget is not None:
        st.markdown(
            f"**Budget:** {request.budget:.2f} {request.currency}"
        )

    if request.interests:
        st.markdown("**Interests:**")
        st.write(", ".join(request.interests))

    if request.preferences:
        st.markdown("**Preferences:**")
        st.write(", ".join(request.preferences))

    if request.transport_preferences:
        st.markdown("**Transport:**")
        st.write(", ".join(request.transport_preferences))

    if request.constraints:
        st.markdown("**Constraints:**")
        st.write(", ".join(request.constraints))

    st.divider()

    if state.status == "completed":
        st.success("Itinerary generated")
    else:
        st.info("Collecting trip details")

    if st.button("Start a new trip", use_container_width=True):
        reset_conversation()
        st.rerun()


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
# Conversation history
# --------------------------------------------------

chat_container = st.container()

with chat_container:
    for message in state.messages:
        with st.chat_message(message.role):
            st.markdown(message.content)


# --------------------------------------------------
# Error display
# --------------------------------------------------

if st.session_state.error_message:
    st.error(st.session_state.error_message)



# --------------------------------------------------
# Chat input
# --------------------------------------------------

user_message = st.chat_input(
    "Describe your ideal trip...",
    key="chat_input",
)

if user_message:

    # Display the user's message immediately.
    with st.chat_message("user"):
        st.markdown(user_message)

    # Show the thinking indicator while agents work.
    with st.chat_message("assistant"):
        with st.spinner("TravelBot is thinking..."):

            try:
                result = coordinate_trip(
                    user_message=user_message,
                    state=st.session_state.conversation,
                )

                st.session_state.conversation = result.state
                st.session_state.error_message = None

            except Exception as error:
                st.session_state.error_message = (
                    f"Something went wrong: {error}"
                )

    # Refresh the page to display the updated conversation.
    st.rerun()




# --------------------------------------------------
# Itinerary
# --------------------------------------------------

if state.itinerary is not None:

    st.divider()
    st.header(f"Your trip to {state.itinerary.destination}")

    st.markdown(state.itinerary.summary)

    # --------------------------------------------------
    # Interactive map
    # --------------------------------------------------

    if state.recommendations is not None and state.recommendations.attractions:
        st.subheader("Explore recommended places")

        # Let the user focus the map on one day without hiding other places.
        day_options = ["Entire trip"] + [
            f"Day {day.day_number}: {day.title}"
            for day in state.itinerary.days
        ]

        selected_day_label = st.selectbox(
            "Select the day",
            options=day_options,
            key="map_day_filter",
            help=(
                "Choose a day to highlight its planned attractions. "
                "Other recommendations remain visible."
            ),
        )

        selected_day_number = None
        if selected_day_label != "Entire trip":
            selected_day_number = state.itinerary.days[
                day_options.index(selected_day_label) - 1
            ].day_number

        # Build name sets from the itinerary.
        all_itinerary_names = {
            activity.attraction_name.strip().casefold()
            for day in state.itinerary.days
            for activity in day.activities
        }

        highlighted_day_names = set()
        if selected_day_number is not None:
            highlighted_day_names = {
                activity.attraction_name.strip().casefold()
                for day in state.itinerary.days
                if day.day_number == selected_day_number
                for activity in day.activities
            }

        map_object = None
        mapped_locations = []

        for attraction in state.recommendations.attractions:
            coordinates = geocode_attraction(
                name=attraction.name,
                location=attraction.location,
                destination=(
                    state.trip_request.destination
                    or state.itinerary.destination
                ),
            )

            if coordinates is None:
                continue

            latitude, longitude = coordinates
            mapped_locations.append([latitude, longitude])

        if mapped_locations:
            map_object = folium.Map(
                location=mapped_locations[0],
                zoom_start=7,
                tiles="OpenStreetMap",
            )

            for attraction in state.recommendations.attractions:
                attraction_key = attraction.name.strip().casefold()
                coordinates = geocode_attraction(
                    name=attraction.name,
                    location=attraction.location,
                    destination=(
                        state.trip_request.destination
                        or state.itinerary.destination
                    ),
                )

                if coordinates is None:
                    continue

                is_in_itinerary = attraction_key in all_itinerary_names
                is_in_selected_day = attraction_key in highlighted_day_names

                if selected_day_number is not None:
                    if is_in_selected_day:
                        marker_color = "green"
                    elif is_in_itinerary:
                        marker_color = "lightgray"
                    else:
                        marker_color = "blue"
                else:
                    marker_color = "green" if is_in_itinerary else "blue"

                itinerary_status = (
                    "Included in the itinerary"
                    if is_in_itinerary
                    else "Recommended, not scheduled"
                )

                popup_html = (
                    f"<b>{html.escape(attraction.name)}</b><br>"
                    f"{html.escape(attraction.category)}<br>"
                    f"{html.escape(attraction.location)}<br><br>"
                    f"{html.escape(attraction.description)}<br><br>"
                    f"<i>{itinerary_status}</i>"
                )

                folium.Marker(
                    location=coordinates,
                    tooltip=attraction.name,
                    popup=folium.Popup(popup_html, max_width=320),
                    icon=folium.Icon(
                        color=marker_color,
                        icon="map-marker",
                        prefix="fa",
                    ),
                ).add_to(map_object)

            if len(mapped_locations) > 1:
                map_object.fit_bounds(mapped_locations)

            st_folium(
                map_object,
                width=1000,
                height=550,
                key="travelmind_interactive_map",
            )

            st.caption(
                "🟢 Included in the selected day / trip  ·  "
                "🔵 Other recommendations  ·  "
                "⚪ Planned on another day"
                if selected_day_number is not None
                else "🟢 Included in itinerary  ·  "
                     "🔵 Other recommendations"
            )

        else:
            st.warning("No recommended places could be located.")

    # Trip statistics
    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Duration",
        f"{len(state.itinerary.days)} days",
    )

    col2.metric(
        "Estimated activity costs",
        (
            f"{state.itinerary.estimated_total_cost:.2f} "
            f"{state.itinerary.currency}"
            if state.itinerary.estimated_total_cost is not None
            else "Not available"
        ),
    )

    col3.metric(
        "Activities",
        sum(
            len(day.activities)
            for day in state.itinerary.days
        ),
    )

    st.divider()
    st.subheader("Your itinerary")

    # Create a lookup dictionary for recommendations.
    recommendations = {}

    if state.recommendations is not None:
        recommendations = {
            attraction.name.strip().lower(): attraction
            for attraction in state.recommendations.attractions
        }

    for day in state.itinerary.days:

        date_label = (
            f" · {day.date}"
            if day.date is not None
            else ""
        )

        with st.expander(
            f"{day.title}{date_label}",
            expanded=(day.day_number == 1),
        ):

            if not day.activities:
                st.caption("No activities planned for this day.")

            for activity in day.activities:

                st.markdown(f"### {activity.attraction_name}")

                if activity.start_time:
                    st.caption(f"🕒 {activity.start_time}")

                st.write(activity.description)

                details = []

                if activity.duration_minutes:
                    details.append(
                        f"⏱️ {activity.duration_minutes} minutes"
                    )

                if activity.estimated_cost is not None:
                    details.append(
                        f"💰 {activity.estimated_cost:.2f} "
                        f"{state.itinerary.currency}"
                    )

                if details:
                    st.caption(" · ".join(details))

                # Find the corresponding recommendation.
                attraction = recommendations.get(
                    activity.attraction_name.strip().lower()
                )

                if attraction is not None:

                    with st.expander("📍 About this place"):

                        image_url, source_url = find_place_image(
                            attraction.name,
                            attraction.location,
                        )

                        if image_url:
                            st.image(
                                image_url,
                                width="stretch",
                            )

                            if source_url:
                                st.caption(
                                    f"Photo source: {source_url}"
                                )
                        else:
                            st.info(
                                "No photograph found for this place."
                            )

                        st.markdown(
                            f"**Location:** {attraction.location}"
                        )

                        st.markdown(
                            f"**Category:** {attraction.category}"
                        )

                        st.markdown("**Why it's recommended**")
                        st.write(
                            attraction.reason_for_recommendation
                        )

                st.divider()