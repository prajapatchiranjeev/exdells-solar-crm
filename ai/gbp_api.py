from datetime import datetime, timezone

from google.auth.transport.requests import AuthorizedSession

from .google_oauth import load_credentials


ACCOUNT_API = (
    "https://mybusinessaccountmanagement.googleapis.com/v1"
)

BUSINESS_INFO_API = (
    "https://mybusinessbusinessinformation.googleapis.com/v1"
)


def get_session():
    credentials = load_credentials()

    if not credentials or not credentials.valid:
        raise RuntimeError(
            "Google account is not connected or credentials are invalid."
        )

    return AuthorizedSession(credentials)


def list_accounts():
    session = get_session()

    response = session.get(
        f"{ACCOUNT_API}/accounts",
        params={"pageSize": 20},
        timeout=30
    )

    response.raise_for_status()
    return response.json().get("accounts", [])



def list_locations(account_name):
    if not account_name.startswith("accounts/"):
        raise ValueError("Invalid Google Business Profile account name.")

    session = get_session()

    response = session.get(
        f"{BUSINESS_INFO_API}/{account_name}/locations",
        params={
            "pageSize": 100,
            "readMask": (
                "name,"
                "title,"
                "storeCode,"
                "websiteUri,"
                "phoneNumbers,"
                "storefrontAddress,"
                "categories,"
                "regularHours,"
                "specialHours,"
                "serviceArea,"
                "profile,"
                "serviceItems,"
                "openInfo,"
                "metadata"
            )
        },
        timeout=30
    )

    response.raise_for_status()

    return response.json().get("locations", [])


REVIEWS_API = "https://mybusiness.googleapis.com/v4"


def list_reviews(account_name, location_id, page_size=50):
    if not account_name.startswith("accounts/"):
        raise ValueError("Invalid account name.")

    if not location_id.startswith("locations/"):
        raise ValueError("Invalid location ID.")

    session = get_session()

    parent = f"{account_name}/{location_id}"

    response = session.get(
        f"{REVIEWS_API}/{parent}/reviews",
        params={
            "pageSize": min(page_size, 50),
            "orderBy": "updateTime desc"
        },
        timeout=30
    )

    response.raise_for_status()
    return response.json()


from datetime import date, timedelta

PERFORMANCE_API = (
    "https://businessprofileperformance.googleapis.com/v1"
)


def get_location_performance(location_id, days=30):
    if not location_id.startswith("locations/"):
        raise ValueError("Invalid location ID.")

    end_date = date.today() - timedelta(days=3)
    start_date = end_date - timedelta(days=days - 1)

    metrics = [
        "BUSINESS_IMPRESSIONS_DESKTOP_MAPS",
        "BUSINESS_IMPRESSIONS_MOBILE_MAPS",
        "BUSINESS_IMPRESSIONS_DESKTOP_SEARCH",
        "BUSINESS_IMPRESSIONS_MOBILE_SEARCH",
        "WEBSITE_CLICKS",
        "CALL_CLICKS",
        "BUSINESS_DIRECTION_REQUESTS",
    ]

    params = [
        ("dailyMetrics", metric) for metric in metrics
    ]

    params.extend([
        ("dailyRange.startDate.year", start_date.year),
        ("dailyRange.startDate.month", start_date.month),
        ("dailyRange.startDate.day", start_date.day),
        ("dailyRange.endDate.year", end_date.year),
        ("dailyRange.endDate.month", end_date.month),
        ("dailyRange.endDate.day", end_date.day),
    ])

    session = get_session()

    response = session.get(
        f"{PERFORMANCE_API}/{location_id}:fetchMultiDailyMetricsTimeSeries",
        params=params,
        timeout=45
    )

    response.raise_for_status()
    return response.json()


def get_location_search_keywords(location_id, months=3):
    if not location_id.startswith("locations/"):
        raise ValueError("Invalid location ID.")

    end_month = date.today().replace(day=1) - timedelta(days=1)
    end_month = end_month.replace(day=1)

    start_month = (
        end_month.replace(day=1)
        - timedelta(days=32 * (months - 1))
    ).replace(day=1)

    session = get_session()

    response = session.get(
        f"{PERFORMANCE_API}/{location_id}/searchkeywords/impressions/monthly",
        params={
            "monthlyRange.startMonth.year": start_month.year,
            "monthlyRange.startMonth.month": start_month.month,
            "monthlyRange.endMonth.year": end_month.year,
            "monthlyRange.endMonth.month": end_month.month,
            "pageSize": 100,
        },
        timeout=45
    )

    response.raise_for_status()
    return response.json()



def create_local_post(
    account_name,
    location_id,
    summary,
    action_url=None,
    scheduled_time=None,
):
    if not account_name.startswith("accounts/"):
        raise ValueError("Invalid Google account name.")

    if not location_id.startswith("locations/"):
        raise ValueError("Invalid Google location ID.")

    summary = summary.strip()

    if not summary:
        raise ValueError("Post content cannot be empty.")

    if len(summary) > 1500:
        raise ValueError("Post content is too long.")

    payload = {
        "languageCode": "en-US",
        "summary": summary,
        "topicType": "STANDARD",
    }

    # Validate and attach Google scheduled publishing time.
    if scheduled_time:
        try:
            scheduled_dt = datetime.fromisoformat(
                scheduled_time.replace("Z", "+00:00")
            )
        except ValueError:
            raise ValueError(
                "Invalid scheduled time. Use RFC3339 format."
            )

        if scheduled_dt.tzinfo is None:
            raise ValueError(
                "Scheduled time must include a timezone."
            )

        if scheduled_dt.astimezone(timezone.utc) <= datetime.now(
            timezone.utc
        ):
            raise ValueError(
                "Scheduled time must be in the future."
            )

        payload["scheduledTime"] = scheduled_dt.isoformat()

    if action_url:
        if not action_url.startswith("https://"):
            raise ValueError("Action URL must use HTTPS.")

        payload["callToAction"] = {
            "actionType": "LEARN_MORE",
            "url": action_url,
        }

    session = get_session()
    parent = f"{account_name}/{location_id}"

    response = session.post(
        f"{REVIEWS_API}/{parent}/localPosts",
        json=payload,
        timeout=45,
    )

    response.raise_for_status()
    return response.json()



def list_local_posts(
    account_name,
    location_id,
    page_size=100,
    max_pages=10,
):
    if not account_name.startswith("accounts/"):
        raise ValueError("Invalid Google account name.")

    if not location_id.startswith("locations/"):
        raise ValueError("Invalid Google location ID.")

    if not 1 <= page_size <= 100:
        raise ValueError("Page size must be between 1 and 100.")

    if max_pages < 1:
        raise ValueError("max_pages must be at least 1.")

    session = get_session()
    parent = f"{account_name}/{location_id}"

    all_posts = []
    page_token = None
    seen_tokens = set()

    for _ in range(max_pages):
        params = {"pageSize": page_size}

        if page_token:
            params["pageToken"] = page_token

        response = session.get(
            f"{REVIEWS_API}/{parent}/localPosts",
            params=params,
            timeout=30,
        )

        response.raise_for_status()
        data = response.json()

        all_posts.extend(data.get("localPosts", []))

        next_token = data.get("nextPageToken")

        if not next_token:
            break

        if next_token in seen_tokens:
            raise RuntimeError(
                "Google returned a repeated pagination token."
            )

        seen_tokens.add(next_token)
        page_token = next_token

    return all_posts

def find_matching_google_post(
    account_name,
    location_id,
    summary,
    scheduled_time,
):
    """
    Read-only reconciliation helper.
    Never creates or modifies a Google post.
    """

    if not summary or not summary.strip():
        raise ValueError("Post summary cannot be empty.")

    if not scheduled_time:
        raise ValueError("Scheduled time is required.")

    expected_summary = summary.strip()

    expected_dt = datetime.fromisoformat(
        scheduled_time.replace("Z", "+00:00")
    )

    if expected_dt.tzinfo is None:
        raise ValueError("Scheduled time must include timezone.")

    posts = list_local_posts(
        account_name,
        location_id,
        page_size=100,
        max_pages=10,
    )

    matches = []

    for post in posts:
        google_summary = post.get("summary", "").strip()
        google_time = post.get("scheduledTime")

        if not google_time:
            continue

        try:
            google_dt = datetime.fromisoformat(
                google_time.replace("Z", "+00:00")
            )
        except ValueError:
            continue

        if (
            google_summary == expected_summary
            and google_dt == expected_dt
        ):
            matches.append(post)

    if len(matches) == 1:
        return {
            "status": "MATCH_FOUND",
            "post": matches[0],
            "match_count": 1,
        }

    if len(matches) > 1:
        return {
            "status": "MULTIPLE_MATCHES",
            "post": None,
            "match_count": len(matches),
        }

    return {
        "status": "NO_MATCH",
        "post": None,
        "match_count": 0,
    }
def publish_review_reply(account_name, location_id, review_id, comment):
    """Publish an explicitly approved reply without overwriting an existing reply."""

    if not account_name.startswith("accounts/"):
        raise ValueError("Invalid Google Business Profile account name.")

    if not location_id.startswith("locations/"):
        raise ValueError("Invalid Google Business Profile location ID.")

    if not review_id or "/" in review_id:
        raise ValueError("Invalid Google review ID.")

    comment = (comment or "").strip()

    if not comment:
        raise ValueError("Reply cannot be empty.")

    if len(comment.encode("utf-8")) > 4096:
        raise ValueError("Reply exceeds Google's 4096-byte limit.")

    session = get_session()
    review_name = f"{account_name}/{location_id}/reviews/{review_id}"

    current = session.get(
        f"{REVIEWS_API}/{review_name}",
        timeout=30
    )
    current.raise_for_status()

    review_data = current.json()
    existing_reply = review_data.get("reviewReply") or {}

    if existing_reply.get("comment", "").strip():
        raise RuntimeError(
            "This review already has a business reply. Publishing blocked."
        )

    response = session.put(
        f"{REVIEWS_API}/{review_name}/reply",
        json={"comment": comment},
        timeout=30
    )
    response.raise_for_status()

    return response.json() if response.content else {"success": True}
