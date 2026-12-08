from ai.ollama_client import generate_profile_optimization
from ai.gbp_api import (
    create_local_post,
    list_local_posts,
    find_matching_google_post,
)
from ai.ollama_client import generate_gbp_post
import hashlib
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import streamlit as st

from ai.gbp_api import (
    list_accounts,
    list_locations,
    list_reviews,
    get_location_performance,
    get_location_search_keywords,
    publish_review_reply,
)
from ai.streamlit_google_auth import render_google_connection
from ai.ollama_client import generate_review_reply

from database.pg_compat import connect
from utils.ui import apply_branding

st.set_page_config(
    page_title="Exdells | Local Growth AI",
    page_icon="??",
    layout="wide"
)

from utils.auth import require_auth
require_auth("3_Exdells_Local_Growth_AI.py")


apply_branding()
ACCOUNT_NAME = "accounts/110930601493937548344"

LOCATION_OPTIONS = {
    "Jaipur": "locations/10176597697493692955",
    "Bharatpur": "locations/4790458717016478550",
    "Alwar": "locations/3588114196615076070",
}



def initialize_growth_ai():
    # Supabase tables are already migrated; no runtime DDL required.
    pass


def save_activity(module, title, content, status="Draft"):
    with connect() as con:
        con.execute("""
            INSERT INTO growth_ai_activity
            (module, title, content, status, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (
            module, title, content, status,
            datetime.now().isoformat(timespec="seconds")
        ))


def check_gbp_post_policy(content):
    import re

    flags = []
    content = content.strip()

    if not content:
        flags.append("BLOCK: Post content is empty.")

    if len(content) > 1500:
        flags.append("BLOCK: Post exceeds 1500 characters.")

    risky_claims = {
        "guaranteed subsidy": "Verify subsidy eligibility; do not guarantee approval.",
        "100% free": "Verify the offer and all conditions.",
        "guaranteed savings": "Savings claims need supporting calculations.",
        "mnre certified": "Verify the exact certification before publishing.",
        "25-year warranty": "Verify the product and warranty documentation.",
        "24/7 support": "Confirm actual support availability.",
        "100% subsidy": "Do not promise a guaranteed subsidy.",
    }

    text_lower = content.lower()

    for phrase, message in risky_claims.items():
        if phrase in text_lower:
            flags.append(f"REVIEW: {message}")

    if re.search(r"\b(?:\+91[- ]?)?[6-9]\d{9}\b", content):
        flags.append(
            "REVIEW: Phone number detected. Verify it belongs to this location."
        )

    urls = re.findall(r"https?://\S+", content)

    for url in urls:
        if not url.startswith("https://"):
            flags.append("BLOCK: Only HTTPS links are allowed.")

    if len(content) > 1500:
        return {
            "passed": False,
            "flags": flags,
            "requires_human_review": True,
        }

    blocked = any(flag.startswith("BLOCK:") for flag in flags)

    return {
        "passed": not blocked,
        "flags": flags,
        "requires_human_review": bool(flags),
    }


def save_gbp_post_to_queue(
    location_name,
    location_id,
    campaign,
    content,
    policy_result,
):
    content = content.strip()

    if not content:
        raise ValueError("Post content cannot be empty.")

    content_hash = hashlib.sha256(
        content.encode("utf-8")
    ).hexdigest()

    now = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()

    with connect() as con:
        existing = con.execute(
            """
            SELECT id FROM gbp_post_queue
            WHERE location_id = ?
              AND content_hash = ?
              AND status NOT IN ('REJECTED', 'FAILED')
            LIMIT 1
            """,
            (location_id, content_hash),
        ).fetchone()

        if existing:
            raise ValueError(
                f"Duplicate post already exists in queue. Queue ID: {existing[0]}"
            )

        status = (
            "POLICY_REVIEW"
            if policy_result["requires_human_review"]
            else "PENDING_APPROVAL"
        )

        cur = con.execute(
            """
            INSERT INTO gbp_post_queue (
                location_name,
                location_id,
                campaign,
                content,
                content_hash,
                status,
                policy_flags,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """ + " RETURNING id",
            (
                location_name,
                location_id,
                campaign,
                content,
                content_hash,
                status,
                json.dumps(policy_result["flags"]),
                now,
                now,
            ),
        )

        return cur.fetchone()["id"]



def get_rating_number(value):
    return {
        "ONE": 1,
        "TWO": 2,
        "THREE": 3,
        "FOUR": 4,
        "FIVE": 5,
    }.get(value, 0)


def review_is_replied(review):
    return bool(
        review.get("reviewReply", {}).get("comment", "").strip()
    )


def render_review(review, location_label):
    reviewer = review.get("reviewer", {})
    reply = review.get("reviewReply", {})

    name = reviewer.get("displayName", "Google Customer")
    rating = get_rating_number(review.get("starRating"))
    comment = review.get("comment", "")
    review_id = review.get("reviewId", "")
    replied = review_is_replied(review)

    st.markdown(f"**{name}**")
    st.write(f"{'⭐' * rating} ({rating}/5)")

    if comment:
        st.write(comment)
    else:
        st.caption("Customer left a rating without written feedback.")

    if replied:
        st.success("Business has already replied")
        with st.expander("View existing reply"):
            st.write(reply.get("comment", ""))
    else:
        st.warning("Reply pending")

    language = st.selectbox(
        "AI reply language",
        ["Hinglish", "English", "Hindi"],
        key=f"language_{location_label}_{review_id}"
    )

    if st.button(
        "Generate AI Reply",
        key=f"generate_{location_label}_{review_id}",
        disabled=not review_id
    ):
        try:
            draft = generate_review_reply(
                comment or "Customer left a star rating without written feedback.",
                rating,
                language
            )
            st.session_state[f"draft_{review_id}"] = draft
        except Exception as exc:
            st.error(str(exc))

    draft_key = f"draft_{review_id}"

    if draft_key in st.session_state:
        edited = st.text_area(
            "Edit AI reply before saving",
            value=st.session_state[draft_key],
            height=140,
            key=f"editor_{location_label}_{review_id}",
            on_change=lambda: st.session_state.__setitem__(
                f"approve_publish_{location_label}_{review_id}", False
            )
        )

        approved_to_publish = st.checkbox(
            "I have reviewed this reply and authorize publishing it to Google.",
            key=f"approve_publish_{location_label}_{review_id}",
            disabled=(not review_id or replied)
        )

        st.caption(
            "Publishing sends this reply directly to the selected Google "
            "Business Profile review. Please verify the customer and text."
        )

        if st.button(
            "Publish Reply to Google",
            key=f"publish_{location_label}_{review_id}",
            type="primary",
            disabled=(
                not review_id
                or replied
                or not edited.strip()
                or not approved_to_publish
            )
        ):
            try:
                with st.spinner("Publishing approved reply to Google..."):
                    publish_review_reply(
                        ACCOUNT_NAME,
                        LOCATION_OPTIONS[location_label],
                        review_id,
                        edited.strip()
                    )

                st.success("Reply successfully published to Google.")
                st.rerun()

            except Exception as exc:
                st.error(f"Could not publish reply: {exc}")

        if st.button(
            "Save Draft for Approval",
            key=f"save_{location_label}_{review_id}"
        ):
            save_activity(
                "Review Manager",
                f"Reply to {name} - {location_label}",
                edited,
                "Draft"
            )
            st.success("Draft saved in Activity Log. Not published to Google.")


initialize_growth_ai()

st.title("Exdells Local Growth AI")
st.caption("Live Google Business Profile workspace | Exdells India Pvt. Ltd.")

st.info(
    "Google Business Profile API Basic Access is approved. "
    "Live account integration is active. Review replies can be published "
    "manually after explicit human approval. AI never publishes replies automatically."
)

# Always render OAuth connection/reconnection controls before API calls.
render_google_connection()

if not st.session_state.get("google_connected", False):
    st.stop()

try:
    accounts = list_accounts()
    st.success(f"Google account connected · {len(accounts)} account(s) accessible")
except Exception as exc:
    st.error(f"Google account connection error: {exc}")
    st.stop()


st.divider()


st.divider()
st.header("Google Business Profile — Growth Analytics")
st.caption("Live Google data · Last 30 reported days")

ANALYTICS_LOCATIONS = {
    "Jaipur": "locations/10176597697493692955",
    "Bharatpur": "locations/4790458717016478550",
    "Alwar": "locations/3588114196615076070",
}

if st.button("Refresh Google Analytics", type="primary"):
    st.cache_data.clear()

analytics_rows = []
all_keywords = []
analytics_errors = []

with st.spinner("Fetching Google performance for all 3 locations..."):
    for city, loc_id in ANALYTICS_LOCATIONS.items():
        try:
            perf = get_location_performance(loc_id, days=30)
            totals = {}

            for group in perf.get("multiDailyMetricTimeSeries", []):
                for metric in group.get("dailyMetricTimeSeries", []):
                    metric_name = metric.get("dailyMetric", "")
                    values = metric.get("timeSeries", {}).get(
                        "datedValues", []
                    )
                    totals[metric_name] = sum(
                        int(v.get("value", 0)) for v in values
                    )

            search_impressions = (
                totals.get("BUSINESS_IMPRESSIONS_MOBILE_SEARCH", 0)
                + totals.get("BUSINESS_IMPRESSIONS_DESKTOP_SEARCH", 0)
            )
            maps_impressions = (
                totals.get("BUSINESS_IMPRESSIONS_MOBILE_MAPS", 0)
                + totals.get("BUSINESS_IMPRESSIONS_DESKTOP_MAPS", 0)
            )

            analytics_rows.append({
                "Location": city,
                "Search Impressions": search_impressions,
                "Maps Impressions": maps_impressions,
                "Calls": totals.get("CALL_CLICKS", 0),
                "Website Clicks": totals.get("WEBSITE_CLICKS", 0),
                "Direction Requests": totals.get(
                    "BUSINESS_DIRECTION_REQUESTS", 0
                ),
            })

        except Exception as exc:
            analytics_errors.append(f"{city} performance: {exc}")

        try:
            keyword_data = get_location_search_keywords(
                loc_id, months=3
            )
            for item in keyword_data.get("searchKeywordsCounts", []):
                all_keywords.append({
                    "Location": city,
                    "Search Keyword": item.get("searchKeyword", ""),
                    "API Threshold": item.get(
                        "insightsValue", {}
                    ).get("threshold", "N/A"),
                })
        except Exception as exc:
            analytics_errors.append(f"{city} keywords: {exc}")

if analytics_rows:
    total_search = sum(
        r["Search Impressions"] for r in analytics_rows
    )
    total_maps = sum(
        r["Maps Impressions"] for r in analytics_rows
    )
    total_calls = sum(r["Calls"] for r in analytics_rows)
    total_website = sum(
        r["Website Clicks"] for r in analytics_rows
    )
    total_directions = sum(
        r["Direction Requests"] for r in analytics_rows
    )

    a1, a2, a3 = st.columns(3)
    a1.metric("Search Impressions", total_search)
    a2.metric("Maps Impressions", total_maps)
    a3.metric("Call Clicks", total_calls)

    a4, a5 = st.columns(2)
    a4.metric("Website Clicks", total_website)
    a5.metric("Direction Requests", total_directions)

    st.subheader("Location-wise Performance")
    st.dataframe(
        analytics_rows,
        use_container_width=True,
        hide_index=True
    )

    st.subheader("Search vs Maps")
    chart_data = {
        row["Location"]: {
            "Google Search": row["Search Impressions"],
            "Google Maps": row["Maps Impressions"],
        }
        for row in analytics_rows
    }
    st.bar_chart(chart_data)

if all_keywords:
    st.subheader("Google Search Keyword Intelligence")
    st.caption(
        "Google returns threshold values, not exact keyword search counts."
    )
    st.dataframe(
        all_keywords,
        use_container_width=True,
        hide_index=True
    )

if analytics_errors:
    with st.expander("API warnings"):
        for error in analytics_errors:
            st.warning(error)

if not analytics_rows:
    st.error("No performance data could be fetched.")


from ai.ollama_client import generate_growth_analysis

st.divider()
st.header("AI Growth Advisor")
st.caption(
    "Qwen AI · Analyses live Google Business Profile data "
    "for Jaipur, Bharatpur and Alwar"
)

if st.button("Generate Growth Report", type="primary"):
    performance_report = {}
    keyword_report = {}
    report_errors = []

    with st.spinner("Collecting Google data..."):
        for city, loc_id in LOCATION_OPTIONS.items():
            try:
                data = get_location_performance(loc_id, days=30)
                totals = {}

                for group in data.get("multiDailyMetricTimeSeries", []):
                    for metric in group.get("dailyMetricTimeSeries", []):
                        name = metric.get("dailyMetric", "")
                        values = metric.get("timeSeries", {}).get(
                            "datedValues", []
                        )
                        totals[name] = sum(
                            int(v.get("value", 0)) for v in values
                        )

                performance_report[city] = totals

            except Exception as exc:
                report_errors.append(
                    f"{city} performance: {exc}"
                )

            try:
                keyword_data = get_location_search_keywords(
                    loc_id, months=3
                )
                keyword_report[city] = [
                    {
                        "keyword": item.get("searchKeyword", ""),
                        "threshold": item.get(
                            "insightsValue", {}
                        ).get("threshold", "N/A")
                    }
                    for item in keyword_data.get(
                        "searchKeywordsCounts", []
                    )
                ]

            except Exception as exc:
                report_errors.append(
                    f"{city} keywords: {exc}"
                )

    if performance_report:
        with st.spinner(
            "Qwen AI is analysing Exdells growth opportunities..."
        ):
            try:
                report = generate_growth_analysis(
                    performance_report,
                    keyword_report
                )

                st.session_state["gbp_growth_report"] = report

            except Exception as exc:
                st.error(f"AI report error: {exc}")

    if report_errors:
        with st.expander("Google API warnings"):
            for error in report_errors:
                st.warning(error)

if st.session_state.get("gbp_growth_report"):
    st.markdown(st.session_state["gbp_growth_report"])

    st.download_button(
        "Download Growth Report",
        data=st.session_state["gbp_growth_report"],
        file_name="Exdells_GBP_Growth_Report.txt",
        mime="text/plain"
    )


st.divider()


st.divider()
st.header("AI Google Business Profile Audit")

st.caption(
    "Live profile information and optimization opportunities "
    "for all Exdells locations."
)

if st.button("Run Live Profile Audit", type="primary"):
    try:
        with st.spinner("Fetching all Exdells business profiles..."):
            profiles = list_locations(ACCOUNT_NAME)

        st.session_state["gbp_profiles_audit"] = profiles
        st.success(f"Successfully fetched {len(profiles)} profiles.")

    except Exception as exc:
        st.error(f"Profile audit error: {exc}")

profiles = st.session_state.get("gbp_profiles_audit", [])

if profiles:
    profile_names = {}

    for profile in profiles:
        title = profile.get("title", "Unnamed Location")
        profile_names[title] = profile

    selected_profile_name = st.selectbox(
        "Select Business Profile",
        list(profile_names.keys()),
        key="gbp_audit_location"
    )

    profile = profile_names[selected_profile_name]

    address = profile.get("storefrontAddress", {})
    categories = profile.get("categories", {})
    primary_category = categories.get("primaryCategory", {})
    description = profile.get("profile", {}).get("description", "")
    phone = profile.get("phoneNumbers", {}).get("primaryPhone", "")
    website = profile.get("websiteUri", "")
    hours = profile.get("regularHours", {}).get("periods", [])
    service_areas = profile.get("serviceArea", {}).get(
        "places", {}
    ).get("placeInfos", [])

    address_text = ", ".join(
        address.get("addressLines", [])
        + [
            address.get("locality", ""),
            address.get("administrativeArea", ""),
            address.get("postalCode", "")
        ]
    )

    additional_categories = categories.get(
        "additionalCategories", []
    )

    audit_checks = {
        "Business Name": bool(profile.get("title")),
        "Phone Number": bool(phone),
        "Website": bool(website),
        "Business Address": bool(address_text.strip()),
        "Primary Category": bool(primary_category.get("displayName")),
        "Business Description": bool(description.strip()),
        "Opening Hours": bool(hours),
        "Service Areas": bool(service_areas),
    }

    completed = sum(audit_checks.values())
    total = len(audit_checks)
    score = round((completed / total) * 100)

    st.subheader(selected_profile_name)

    c1, c2, c3 = st.columns(3)
    c1.metric("Profile Completeness", f"{score}%")
    c2.metric("Fields Available", f"{completed}/{total}")
    c3.metric("Service Areas", len(service_areas))

    st.progress(score / 100)

    st.subheader("Live Business Information")

    st.write("**Business Name:**", profile.get("title", "Missing"))
    st.write("**Phone:**", phone or "Missing")
    st.write("**Website:**", website or "Missing")
    st.write("**Address:**", address_text or "Missing")
    st.write(
        "**Primary Category:**",
        primary_category.get("displayName", "Missing")
    )
    st.write(
        "**Additional Categories:**",
        ", ".join(
            item.get("displayName", "")
            for item in additional_categories
        ) or "None returned"
    )

    st.subheader("Business Description")
    st.write(description or "No description available.")

    st.subheader("Opening Hours")
    st.write(hours or "No regular hours returned.")

    st.subheader("Service Areas")
    if service_areas:
        for area in service_areas:
            st.write("•", area.get("placeName", "Unknown"))
    else:
        st.info("No service areas returned.")

    st.subheader("Audit Checklist")
    for field, present in audit_checks.items():
        if present:
            st.success(f"{field}: Available")
        else:
            st.warning(f"{field}: Missing")

    issues = []

    if selected_profile_name.startswith("“"):
        issues.append(
            "Business name begins with an unusual quotation mark. "
            "Verify the intended official business name."
        )

    if website.startswith("http://"):
        issues.append(
            "Website uses HTTP instead of HTTPS. Verify the secure URL "
            "and redirect before suggesting an update."
        )

    if hours:
        all_day_periods = [
            period for period in hours
            if period.get("openTime", {}) == {}
            and period.get("closeTime", {}).get("hours") == 24
        ]

        if all_day_periods:
            issues.append(
                "Some opening periods appear to be configured as "
                "24 hours. Confirm actual operating hours."
            )

    st.subheader("Optimization Opportunities")

    if issues:
        for issue in issues:
            st.warning(issue)
    else:
        st.success(
            "No automatic formatting or configuration flags detected."
        )

    st.caption(
        "This is a data-completeness audit, not a Google ranking score. "
        "No profile information has been changed."
    )


    st.divider()
    st.subheader("AI Profile Optimization Engine")

    if st.button(
        "Generate AI Optimization Report",
        type="primary",
        key="generate_profile_optimization"
    ):
        with st.spinner("Qwen AI is analysing this business profile..."):
            try:
                report = generate_profile_optimization(
                    profile,
                    selected_profile_name
                )

                st.session_state["gbp_profile_optimization"] = report
                st.session_state["gbp_profile_optimization_location"] = (
                    selected_profile_name
                )

            except Exception as exc:
                st.error(f"AI optimization error: {exc}")

    if (
        st.session_state.get("gbp_profile_optimization")
        and st.session_state.get("gbp_profile_optimization_location")
        == selected_profile_name
    ):
        st.subheader("AI Optimization Recommendations")

        edited_report = st.text_area(
            "Review and edit AI recommendations",
            value=st.session_state["gbp_profile_optimization"],
            height=400,
            key="gbp_profile_optimization_editor"
        )

        if st.button("Save Optimization Report as Draft"):
            save_activity(
                "Profile Optimization",
                f"AI Profile Audit - {selected_profile_name}",
                edited_report,
                "Draft"
            )
            st.success("Optimization report saved as Draft.")


st.header("Google Business Profile — AI Posts Manager")

st.caption(
    "AI content generation · Policy checks · Human approval · Scheduled publishing"
)

st.info(
    "Public publishing requires individual human approval. "
    "Posts are never automatically approved by AI."
)

# --------------------------------------------------
# 1. CREATE POST DRAFT
# --------------------------------------------------

post_location = st.selectbox(
    "Select Business Location",
    list(LOCATION_OPTIONS.keys()),
    key="gbp_post_location"
)

post_campaign = st.selectbox(
    "Select Campaign",
    [
        "Residential Solar Solutions",
        "Commercial Solar Solutions",
        "Industrial Solar Solutions",
        "Free Solar Site Survey",
        "PM Surya Ghar Solar Subsidy Assistance",
        "Solar Awareness",
        "Custom Campaign"
    ],
    key="gbp_post_campaign"
)

post_offer = st.text_area(
    "Offer / Additional Details (Optional)",
    placeholder="Enter only verified prices, offers and campaign details.",
    key="gbp_post_offer"
)

if st.button("Generate AI Google Post", type="primary"):
    with st.spinner("Qwen AI is generating your post..."):
        try:
            generated_post = generate_gbp_post(
                location=post_location,
                campaign=post_campaign,
                offer=post_offer,
                language="English"
            )

            st.session_state["gbp_post_editor"] = generated_post

        except Exception as exc:
            st.error(f"Post generation error: {exc}")

# --------------------------------------------------
# 2. POLICY CHECK AND QUEUE SAVE
# --------------------------------------------------

if "gbp_post_editor" in st.session_state:

    st.subheader("Review and Edit Your Post")

    edited_post = st.text_area(
        "Post Content",
        key="gbp_post_editor",
        height=220
    )

    st.caption(f"Characters: {len(edited_post)} / 1500")

    policy_result = check_gbp_post_policy(edited_post)

    if policy_result["passed"]:
        st.success("Basic automated policy checks passed.")
    else:
        st.error("Policy check found blocking issues.")

    if policy_result["flags"]:
        st.warning("Please review these policy flags:")
        for flag in policy_result["flags"]:
            st.write(f"- {flag}")

    if policy_result["requires_human_review"]:
        st.info(
            "Human review is mandatory before this post can be approved."
        )

    if st.button("Save to GBP Approval Queue"):
        if not edited_post.strip():
            st.warning("Post content cannot be empty.")

        elif not policy_result["passed"]:
            st.error(
                "Resolve blocking policy issues before saving for approval."
            )

        else:
            try:
                queue_id = save_gbp_post_to_queue(
                    location_name=post_location,
                    location_id=LOCATION_OPTIONS[post_location],
                    campaign=post_campaign,
                    content=edited_post.strip(),
                    policy_result=policy_result
                )

                st.success(
                    f"Post saved in approval queue. Queue ID: {queue_id}"
                )

            except Exception as exc:
                st.error(f"Could not save post: {exc}")

# --------------------------------------------------
# 3. APPROVAL QUEUE
# --------------------------------------------------

st.divider()
st.subheader("GBP Human Approval Queue")

with connect() as con:
    queue_rows = con.execute(
        """
        SELECT
            id,
            location_name,
            campaign,
            content,
            status,
            policy_flags,
            scheduled_time,
            approved_by,
            google_post_name,
            google_post_state,
            error_message
        FROM gbp_post_queue
        ORDER BY id DESC
        LIMIT 100
        """
    ).fetchall()

if not queue_rows:
    st.info("No posts are currently in the approval queue.")

else:
    queue_options = {
        f"#{row[0]} · {row[1]} · {row[4]}": row[0]
        for row in queue_rows
    }

    selected_queue_label = st.selectbox(
        "Select Queue Item",
        list(queue_options.keys()),
        key="gbp_queue_selected"
    )

    selected_queue_id = queue_options[selected_queue_label]

    selected_post = next(
        row for row in queue_rows
        if row[0] == selected_queue_id
    )

    (
        queue_id,
        queue_location,
        queue_campaign,
        queue_content,
        queue_status,
        queue_flags,
        queue_schedule,
        queue_approver,
        queue_google_name,
        queue_google_state,
        queue_error
    ) = selected_post

    st.write(f"**Location:** {queue_location}")
    st.write(f"**Campaign:** {queue_campaign}")
    st.write(f"**Queue Status:** {queue_status}")

    st.text_area(
        "Queued Post Content",
        value=queue_content,
        height=180,
        disabled=True,
        key=f"queued_content_{queue_id}"
    )

    try:
        parsed_flags = json.loads(queue_flags or "[]")
    except (ValueError, TypeError):
        parsed_flags = ["Could not read policy flags."]

    if parsed_flags:
        st.warning("Policy review:")
        for flag in parsed_flags:
            st.write(f"- {flag}")
    else:
        st.success("No automated policy flags.")

    if queue_error:
        st.error(f"Last error: {queue_error}")

    if queue_status in ("PENDING_APPROVAL", "POLICY_REVIEW"):

        approver_name = st.text_input(
            "Approver Name",
            key=f"approver_{queue_id}",
            placeholder="Enter the name of the person approving this post"
        )

        override_review = False

        if queue_status == "POLICY_REVIEW":
            override_review = st.checkbox(
                "I have manually reviewed all policy flags and authorize this specific post.",
                key=f"override_{queue_id}"
            )

        col_approve, col_reject = st.columns(2)

        with col_approve:
            if st.button(
                "Approve This Post",
                type="primary",
                key=f"approve_{queue_id}"
            ):
                if not approver_name.strip():
                    st.error("Approver name is required.")

                elif (
                    queue_status == "POLICY_REVIEW"
                    and not override_review
                ):
                    st.error(
                        "Review all policy flags and confirm before approval."
                    )

                else:
                    now = datetime.now(
                        ZoneInfo("Asia/Kolkata")
                    ).isoformat()

                    with connect() as con:
                        con.execute(
                            """
                            UPDATE gbp_post_queue
                            SET status = 'APPROVED',
                                approved_by = ?,
                                approved_at = ?,
                                updated_at = ?,
                                error_message = NULL
                            WHERE id = ?
                              AND status IN (
                                  'PENDING_APPROVAL',
                                  'POLICY_REVIEW'
                              )
                            """,
                            (
                                approver_name.strip(),
                                now,
                                now,
                                queue_id
                            )
                        )

                    st.success("Post approved. It can now be scheduled.")
                    st.rerun()

        with col_reject:
            if st.button(
                "Reject Post",
                key=f"reject_{queue_id}"
            ):
                now = datetime.now(
                    ZoneInfo("Asia/Kolkata")
                ).isoformat()

                with connect() as con:
                    con.execute(
                        """
                        UPDATE gbp_post_queue
                        SET status = 'REJECTED',
                            updated_at = ?
                        WHERE id = ?
                          AND status IN (
                              'PENDING_APPROVAL',
                              'POLICY_REVIEW'
                          )
                        """,
                        (now, queue_id)
                    )

                st.warning("Post rejected.")
                st.rerun()

    # --------------------------------------------------
    # 4. SCHEDULE APPROVED POST ON GOOGLE
    # --------------------------------------------------

    elif queue_status == "APPROVED":

        st.success(
            f"Approved by: {queue_approver}"
        )

        st.subheader("Schedule Approved Post")

        kolkata = ZoneInfo("Asia/Kolkata")
        current_kolkata = datetime.now(kolkata)

        schedule_date = st.date_input(
            "Publishing Date",
            value=current_kolkata.date(),
            key=f"schedule_date_{queue_id}"
        )

        schedule_time = st.time_input(
            "Publishing Time (India)",
            value=current_kolkata.replace(
                minute=0,
                second=0,
                microsecond=0
            ).time(),
            key=f"schedule_time_{queue_id}"
        )

        st.caption("Timezone: Asia/Kolkata (IST, UTC+05:30)")

        if st.button(
            "Submit Approved Post to Google Schedule",
            type="primary",
            key=f"submit_schedule_{queue_id}"
        ):

            scheduled_dt = datetime.combine(
                schedule_date,
                schedule_time,
                tzinfo=kolkata
            )

            if scheduled_dt <= current_kolkata:
                st.error("Choose a future publishing date and time.")

            else:
                # Claim the queue item before making the API request.
                # This prevents accidental duplicate submissions on reruns.

                now = current_kolkata.isoformat()

                with connect() as con:
                    cursor = con.execute(
                        """
                        UPDATE gbp_post_queue
                        SET status = 'SUBMITTING',
                            scheduled_time = ?,
                            updated_at = ?,
                            error_message = NULL
                        WHERE id = ?
                          AND status = 'APPROVED'
                          AND google_post_name IS NULL
                        """,
                        (
                            scheduled_dt.isoformat(),
                            now,
                            queue_id
                        )
                    )

                    claimed = cursor.rowcount == 1

                if not claimed:
                    st.error(
                        "This item is no longer eligible for submission. Refresh the page."
                    )

                else:
                    try:
                        with st.spinner(
                            "Submitting approved post to Google..."
                        ):
                            result = create_local_post(
                                ACCOUNT_NAME,
                                LOCATION_OPTIONS[queue_location],
                                queue_content,
                                action_url="https://www.exdells.com",
                                scheduled_time=scheduled_dt.isoformat()
                            )

                        google_name = result.get("name")
                        google_state = result.get("state", "SCHEDULED")

                        now = datetime.now(kolkata).isoformat()

                        with connect() as con:
                            con.execute(
                                """
                                UPDATE gbp_post_queue
                                SET status = 'SCHEDULED',
                                    google_post_name = ?,
                                    google_post_state = ?,
                                    updated_at = ?,
                                    error_message = NULL
                                WHERE id = ?
                                  AND status = 'SUBMITTING'
                                """,
                                (
                                    google_name,
                                    google_state,
                                    now,
                                    queue_id
                                )
                            )

                        st.success(
                            "Google accepted the scheduled post request."
                        )
                        st.json(result)

                    except Exception as exc:
                        now = datetime.now(kolkata).isoformat()

                        with connect() as con:
                            con.execute(
                                """
                                UPDATE gbp_post_queue
                                SET status = 'RECONCILIATION_REQUIRED',
                                    error_message = ?,
                                    updated_at = ?
                                WHERE id = ?
                                  AND status = 'SUBMITTING'
                                """,
                                (
                                    str(exc)[:1000],
                                    now,
                                    queue_id
                                )
                            )

                        st.warning(
                            "Google submission outcome is uncertain. "
                            "Automatic retry has been blocked."
                        )
                        st.error(
                            "Manual reconciliation is required before "
                            "another submission."
                        )
                        st.exception(exc)

    elif queue_status == "SCHEDULED":
        st.success("Post submitted to Google for scheduled publishing.")
        st.write(f"Google Post: {queue_google_name}")
        st.write(f"Google State: {queue_google_state}")
        st.write(f"Scheduled Time: {queue_schedule}")

    elif queue_status == "RECONCILIATION_REQUIRED":
        st.error(
            "Submission outcome is uncertain. "
            "Do not retry this post until Google Posts are checked."
        )
        st.warning(
            "Manual reconciliation required. "
            "Automatic resubmission is disabled."
        )
        
        if st.button(
            "Check Google for Existing Post",
            type="primary",
            key=f"reconcile_{queue_id}"
        ):
            try:
                with st.spinner(
                    "Checking existing Google Business Profile posts..."
                ):
                    reconciliation = find_matching_google_post(
                        ACCOUNT_NAME,
                        LOCATION_OPTIONS[queue_location],
                        queue_content,
                        queue_schedule,
                    )

                match_status = reconciliation["status"]

                if match_status == "MATCH_FOUND":
                    matched_post = reconciliation["post"]

                    google_name = matched_post.get("name")
                    google_state = matched_post.get("state", "UNKNOWN")

                    if not google_name:
                        st.error(
                            "Google returned a match without a Post ID. "
                            "Manual verification is required."
                        )
                    else:
                        now = datetime.now(kolkata).isoformat()

                        with connect() as con:
                            cursor = con.execute(
                                """
                                UPDATE gbp_post_queue
                                SET status = 'SCHEDULED',
                                    google_post_name = ?,
                                    google_post_state = ?,
                                    updated_at = ?,
                                    error_message = NULL
                                WHERE id = ?
                                  AND status = 'RECONCILIATION_REQUIRED'
                                  AND google_post_name IS NULL
                                """,
                                (
                                    google_name,
                                    google_state,
                                    now,
                                    queue_id,
                                )
                            )

                        if cursor.rowcount == 1:
                            st.success(
                                "Existing Google post matched and linked "
                                "to this queue item. No new post was created."
                            )
                            st.json(matched_post)
                            st.rerun()
                        else:
                            st.warning(
                                "Queue item changed. Refresh and verify its status."
                            )

                elif match_status == "MULTIPLE_MATCHES":
                    st.error(
                        f"{reconciliation['match_count']} matching Google posts found. "
                        "Manual investigation is required."
                    )

                else:
                    st.warning(
                        "No exact match found in the posts currently returned "
                        "by Google. This does NOT prove that Google rejected "
                        "the submission. Do not retry yet."
                    )

            except Exception as exc:
                st.error(
                    f"Google reconciliation check failed: {exc}"
                )

    elif queue_status in ("SUBMITTING", "PUBLISHED"):
        st.info(f"Current queue status: {queue_status}")

    elif queue_status in ("REJECTED", "FAILED"):
        st.warning(f"Queue item status: {queue_status}")

st.divider()

st.subheader("Recent GBP Queue Activity")

for row in queue_rows[:10]:
    st.write(
        f"**#{row[0]}** · {row[1]} · {row[2]} · "
        f"Status: {row[4]}"
    )

st.divider()

st.header("Live Google Reviews Dashboard")

location_label = st.selectbox(
    "Select Exdells Business Location",
    list(LOCATION_OPTIONS.keys())
)

location_id = LOCATION_OPTIONS[location_label]

try:
    with st.spinner(f"Fetching live reviews for {location_label}..."):
        data = list_reviews(ACCOUNT_NAME, location_id, page_size=50)

    reviews = data.get("reviews", [])
    total_reviews = data.get("totalReviewCount", len(reviews))
    average_rating = data.get("averageRating", 0)

except Exception as exc:
    st.error(f"Could not fetch reviews: {exc}")
    st.stop()


replied_count = sum(review_is_replied(r) for r in reviews)
unreplied_count = len(reviews) - replied_count
negative_count = sum(
    get_rating_number(r.get("starRating")) <= 2
    for r in reviews
)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Total Reviews", total_reviews)
m2.metric("Average Rating", f"{average_rating:.1f}/5" if average_rating else "N/A")
m3.metric("Replied", replied_count)
m4.metric("Unreplied", unreplied_count)

st.caption(
    f"{location_label} · {negative_count} negative reviews (1–2 stars) "
    f"among currently fetched reviews"
)

st.divider()

review_filter = st.selectbox(
    "Filter Reviews",
    ["All Reviews", "Unreplied", "Replied", "Negative Reviews"]
)

if review_filter == "Unreplied":
    filtered_reviews = [r for r in reviews if not review_is_replied(r)]
elif review_filter == "Replied":
    filtered_reviews = [r for r in reviews if review_is_replied(r)]
elif review_filter == "Negative Reviews":
    filtered_reviews = [
        r for r in reviews
        if get_rating_number(r.get("starRating")) <= 2
    ]
else:
    filtered_reviews = reviews

st.write(f"Showing {len(filtered_reviews)} fetched reviews")

if not filtered_reviews:
    st.info("No reviews found for this filter.")

for index, review in enumerate(filtered_reviews):
    reviewer_name = review.get("reviewer", {}).get(
        "displayName", "Google Customer"
    )
    rating = get_rating_number(review.get("starRating"))

    with st.expander(
        f"{'⭐' * rating} · {reviewer_name}",
        expanded=(rating <= 2 and not review_is_replied(review))
    ):
        render_review(review, location_label)

st.divider()


st.divider()
st.header("Saved Google Business Profile Posts")

with connect() as con:
    saved_posts = con.execute("""
        SELECT id, title, content, status, created_at
        FROM growth_ai_activity
        WHERE module = 'GBP Posts'
        ORDER BY id DESC
        LIMIT 50
    """).fetchall()

if not saved_posts:
    st.info("No GBP post drafts saved yet.")
else:
    st.caption(f"{len(saved_posts)} saved post(s)")

    for item in saved_posts:
        activity_id = item["id"]
        title = item["title"]
        content = item["content"]
        status = item["status"]
        created_at = item["created_at"]

        with st.expander(f"#{activity_id} · {title}"):
            st.caption(f"{status} · {created_at}")
            st.text_area(
                "Saved Post Content",
                value=content,
                height=150,
                key=f"saved_gbp_post_{activity_id}",
                disabled=True
            )

st.divider()


st.header("Saved Review Drafts")

with connect() as con:
    logs = con.execute("""
        SELECT id, title, content, status, created_at
        FROM growth_ai_activity
        WHERE module = 'Review Manager'
        ORDER BY id DESC
        LIMIT 50
    """).fetchall()

if not logs:
    st.info("No saved review drafts yet.")
else:
    for item in logs:
        activity_id = item["id"]
        title = item["title"]
        content = item["content"]
        status = item["status"]
        created_at = item["created_at"]
        with st.expander(f"#{activity_id} · {title}"):
            st.caption(f"{status} · {created_at}")
            st.text_area(
                "Saved reply",
                content,
                height=120,
                key=f"saved_review_{activity_id}"
            )

st.divider()
st.caption(
    "Exdells Local Growth AI · Live GBP data · "
    "AI drafts require human approval · Auto publishing disabled"
)


