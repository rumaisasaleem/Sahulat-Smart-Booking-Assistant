
import streamlit as st
import pandas as pd
from pathlib import Path
from datetime import datetime, date
import re

# =====================================================
# 1. PAGE CONFIGURATION
# =====================================================

st.set_page_config(
    page_title="Sahulat Smart Booking",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="expanded"
)

# =====================================================
# 2. PROJECT PATHS AND FILES
# =====================================================

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "clean_files"

CUSTOMERS_FILE = BASE_DIR / "new_customers.csv"
BOOKINGS_FILE = BASE_DIR / "new_bookings.csv"

CUSTOMER_COLUMNS = [
    "customer_id", "full_name", "gender", "email", "phone",
    "area", "city", "signup_date", "preferred_language"
]

BOOKING_COLUMNS = [
    "booking_id", "customer_id", "provider_id", "service_id",
    "area", "booked_at", "scheduled_for", "slot",
    "status", "quoted_price_pkr", "channel"
]

# =====================================================
# 3. LOAD DATA SAFELY
# =====================================================

@st.cache_data
def load_csv(file_path, **kwargs):
    """Read an unchanged source file once; phone columns must stay textual."""
    return pd.read_csv(file_path, **kwargs)


DATA_COLUMNS = {
    "customers.csv": CUSTOMER_COLUMNS,
    "services.csv": ["service_id", "category", "service_name", "min_price_pkr", "max_price_pkr"],
    "providers.csv": ["provider_id", "provider_name", "service_id", "category", "areas_served", "rating_avg", "years_experience", "verified", "joined_date"],
    "provider_availability.csv": ["provider_id", "date", "slot"],
    "bookings.csv": ["booking_id", "customer_id", "provider_id", "service_id", "area", "booked_at", "scheduled_for", "status", "quoted_price_pkr", "channel"],
    "payments.csv": ["payment_id", "booking_id", "method", "amount_pkr", "paid_at", "is_flagged_fraud"],
    "reviews.csv": ["review_id", "booking_id", "rating", "comment", "reviewed_at"],
}


def read_dataset(name):
    """Load a seed CSV without changing it; report missing or malformed data."""
    path = DATA_DIR / name
    if not path.exists():
        st.warning(f"Dataset {name} is missing. Its related feature will show no records.")
        return pd.DataFrame(columns=DATA_COLUMNS[name])
    try:
        frame = load_csv(path, dtype={"phone": str})
        for column in DATA_COLUMNS[name]:
            if column not in frame.columns:
                frame[column] = ""
        return frame
    except (OSError, pd.errors.ParserError, UnicodeError) as error:
        st.warning(f"Could not read {name}: {error}. Showing an empty dataset.")
        return pd.DataFrame(columns=DATA_COLUMNS[name])


def load_data():
    customers, services, providers, availability, bookings, payments, reviews = (
        read_dataset(name) for name in DATA_COLUMNS
    )

    return customers, services, providers, availability, bookings, payments, reviews


try:
    customers, services, providers, availability, bookings, payments, reviews = load_data()

    # These overlays are the only writable data files. Seed CSVs stay read-only.
    if not CUSTOMERS_FILE.exists():
        pd.DataFrame(columns=CUSTOMER_COLUMNS).to_csv(CUSTOMERS_FILE, index=False)
    if not BOOKINGS_FILE.exists():
        pd.DataFrame(columns=BOOKING_COLUMNS).to_csv(BOOKINGS_FILE, index=False)

    new_customers = pd.read_csv(CUSTOMERS_FILE, dtype={"phone": str})
    new_bookings = pd.read_csv(BOOKINGS_FILE, dtype={"customer_id": str, "provider_id": str, "service_id": str})

    for column in CUSTOMER_COLUMNS:
        if column not in new_customers.columns:
            new_customers[column] = ""

    for column in BOOKING_COLUMNS:
        if column not in new_bookings.columns:
            new_bookings[column] = ""

    new_customers = new_customers[CUSTOMER_COLUMNS]
    new_bookings = new_bookings[BOOKING_COLUMNS]

except Exception as e:
    st.error(f"Data loading error: {e}")
    st.stop()


# =====================================================
# 4. HELPER FUNCTIONS
# =====================================================

def save_customers():
    new_customers.to_csv(CUSTOMERS_FILE, index=False)


def save_bookings():
    new_bookings.to_csv(BOOKINGS_FILE, index=False)


def refresh_overlay_bookings():
    """Reload app-created bookings before a write to catch concurrent bookings."""
    global new_bookings
    try:
        new_bookings = pd.read_csv(
            BOOKINGS_FILE,
            dtype={"customer_id": str, "provider_id": str, "service_id": str},
        )
        for column in BOOKING_COLUMNS:
            if column not in new_bookings.columns:
                new_bookings[column] = ""
        new_bookings = new_bookings[BOOKING_COLUMNS]
    except (OSError, pd.errors.ParserError, UnicodeError) as error:
        st.error(f"Could not safely update your booking: {error}")
        st.stop()


def normalize_phone(phone):
    """Return supported Pakistani mobile formats in local 03XXXXXXXXX form."""
    value = re.sub(r"[\s()\-]", "", str(phone).strip())
    if not re.fullmatch(r"\+?[0-9]+", value):
        return ""
    digits = re.sub(r"\D", "", value)
    if digits.startswith("0092"):
        digits = digits[4:]
    elif digits.startswith("92"):
        digits = digits[2:]
    if len(digits) == 10 and digits.startswith("3"):
        digits = "0" + digits
    return digits


def valid_phone(phone):
    return bool(re.fullmatch(r"03\d{9}", normalize_phone(phone)))


def valid_email(email):
    return bool(
        re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            str(email).strip()
        )
    )


def get_all_bookings():
    return pd.concat(
        [bookings, new_bookings],
        ignore_index=True
    )


def get_customer(customer_id):
    combined = pd.concat(
        [customers, new_customers],
        ignore_index=True
    )
    result = combined[
        combined["customer_id"].astype(str) == str(customer_id)
    ]
    return result.iloc[0] if not result.empty else None


def get_customer_bookings(customer_id):
    all_bookings = get_all_bookings()

    return all_bookings[
        all_bookings["customer_id"].astype(str) == str(customer_id)
    ].copy()


def get_next_id(prefix, base_df, new_df, column):
    ids = pd.concat(
        [base_df[column], new_df[column]],
        ignore_index=True
    ).dropna().astype(str)

    numbers = []

    for item in ids:
        match = re.search(r"(\d+)$", item)
        if match:
            numbers.append(int(match.group(1)))

    next_number = max(numbers, default=0) + 1
    return f"{prefix}{next_number:05d}"


def verified_provider(value):
    return str(value).strip().lower() in ["true", "1", "yes"]


def get_provider_slots(provider_id, selected_date, exclude_booking_id=None):
    available = availability.copy()

    available["date"] = pd.to_datetime(
        available["date"], errors="coerce"
    ).dt.date

    slots = available[
        (available["provider_id"].astype(str) == str(provider_id))
        & (available["date"] == selected_date)
    ]["slot"].astype(str).tolist()

    all_bookings = get_all_bookings()

    if not all_bookings.empty:
        booked_dates = pd.to_datetime(
            all_bookings["scheduled_for"], errors="coerce"
        ).dt.date
        active = ~all_bookings["status"].astype(str).str.strip().str.lower().isin(
            ["cancelled", "completed"]
        )
        occupied = all_bookings[
            (all_bookings["provider_id"].astype(str) == str(provider_id))
            & (booked_dates == selected_date)
            & active
        ]

        if exclude_booking_id:
            occupied = occupied[
                occupied["booking_id"].astype(str) != str(exclude_booking_id)
            ]

        if "slot" in occupied.columns:
            occupied_slots = occupied["slot"].dropna().astype(str).tolist()
            slots = [slot for slot in slots if slot not in occupied_slots]

    # Hide appointments that are already in the past.
    if selected_date < date.today():
        return []
    if selected_date == date.today():
        slots = [slot for slot in slots if slot_is_future(slot)]
    return sorted(set(slots))


def slot_is_future(slot):
    """Handle the standard HH:MM format; leave unknown source formats usable."""
    try:
        slot_time = datetime.strptime(str(slot), "%H:%M").time()
        return datetime.combine(date.today(), slot_time) > datetime.now()
    except ValueError:
        return True


def get_matching_providers(service_id, area):
    area = str(area).strip().casefold()
    if not area:
        return providers.iloc[0:0].copy()

    result = providers[
        (providers["service_id"].astype(str) == str(service_id))
        & (providers["verified"].apply(verified_provider))
    ].copy()

    result = result[
        result["areas_served"].fillna("").astype(str).str.casefold().apply(
            lambda x: area in [a.strip() for a in x.split(";")]
        )
    ]

    result["rating_avg"] = pd.to_numeric(result["rating_avg"], errors="coerce")
    return result.sort_values("rating_avg", ascending=False, na_position="last")


def cancellation_fee(category, scheduled_for, slot):
    try:
        appointment = datetime.strptime(
            f"{scheduled_for} {slot}", "%Y-%m-%d %H:%M"
        )
        hours_left = (
            appointment - datetime.now()
        ).total_seconds() / 3600

        if hours_left >= 2:
            return 0, "Free cancellation: at least 2 hours before the appointment."

        if category == "Home Services":
            return 200, "Late cancellation fee: PKR 200."

        if category in ["Health", "Education"]:
            return 0, "No late cancellation fee applies to this category."

        return None, "Please contact support to confirm the applicable policy."

    except (TypeError, ValueError):
        return None, "Unable to calculate cancellation fee. Contact support."


def hours_until_appointment(scheduled_for, slot):
    """Return time remaining or None when the saved appointment is malformed."""
    try:
        appointment = datetime.strptime(
            f"{scheduled_for} {slot}", "%Y-%m-%d %H:%M"
        )
        return (appointment - datetime.now()).total_seconds() / 3600
    except (TypeError, ValueError):
        return None


def money(value):
    try:
        return f"PKR {float(value):,.0f}"
    except Exception:
        return "Not available"


# =====================================================
# 5. SESSION STATE
# =====================================================

if "customer_id" not in st.session_state:
    st.session_state.customer_id = None

if "customer_name" not in st.session_state:
    st.session_state.customer_name = None


# =====================================================
# 6. PROFESSIONAL DESIGN
# =====================================================

st.markdown("""
<style>
    .main-title {
        font-size: 34px;
        font-weight: 800;
        color: #14243A;
        margin-bottom: 4px;
    }

    .subtitle {
        color: #64748B;
        font-size: 15px;
        margin-bottom: 25px;
    }

    div.stButton > button {
        border-radius: 12px;
        font-weight: 600;
        min-height: 2.8rem;
        transition: transform 160ms ease, box-shadow 160ms ease;
    }

    div.stButton > button:hover {
        transform: translateY(-1px);
        box-shadow: 0 8px 20px rgba(20, 36, 58, 0.12);
    }

    .welcome-hero {
        position: relative;
        overflow: hidden;
        display: grid;
        grid-template-columns: minmax(0, 1.35fr) minmax(230px, 0.75fr);
        gap: 2rem;
        align-items: center;
        padding: clamp(2rem, 5vw, 4.2rem);
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-radius: 28px;
        background: radial-gradient(circle at 83% 18%, rgba(45, 212, 191, 0.23), transparent 27%),
                    linear-gradient(120deg, #102238 0%, #142F49 58%, #174D58 100%);
        box-shadow: 0 24px 60px rgba(20, 36, 58, 0.16);
        color: #F8FAFC;
    }

    .welcome-hero::after {
        position: absolute;
        right: -90px;
        bottom: -180px;
        width: 330px;
        height: 330px;
        border: 1px solid rgba(248, 250, 252, 0.12);
        border-radius: 50%;
        content: "";
        pointer-events: none;
    }

    .welcome-eyebrow {
        color: #F2D49A;
        font-size: 0.76rem;
        font-weight: 700;
        letter-spacing: 0.16em;
        text-transform: uppercase;
    }

    .welcome-heading {
        max-width: 680px;
        margin: 1rem 0 0.9rem;
        color: #FFFFFF;
        font-size: clamp(2.5rem, 5vw, 4.2rem);
        font-weight: 750;
        letter-spacing: -0.045em;
        line-height: 1.04;
    }

    .welcome-heading span {
        color: #73E0D1;
    }

    .welcome-copy {
        max-width: 600px;
        color: #D8E4ED;
        font-size: 1.08rem;
        line-height: 1.75;
    }

    .welcome-visual {
        position: relative;
        z-index: 1;
        padding: 1.5rem;
        border: 1px solid rgba(255, 255, 255, 0.18);
        border-radius: 22px;
        background: rgba(255, 255, 255, 0.09);
        box-shadow: inset 0 1px rgba(255, 255, 255, 0.12);
        backdrop-filter: blur(10px);
    }

    .welcome-visual-label {
        color: #C8D9E5;
        font-size: 0.8rem;
    }

    .welcome-visual-number {
        margin: 0.35rem 0 0;
        color: #FFFFFF;
        font-size: 2rem;
        font-weight: 750;
        letter-spacing: -0.04em;
    }

    .welcome-visual-divider {
        height: 1px;
        margin: 1rem 0;
        background: rgba(255, 255, 255, 0.17);
    }

    .welcome-section-title {
        margin: 2.6rem 0 0.35rem;
        color: #172B4D;
        font-size: 1.65rem;
        font-weight: 720;
        letter-spacing: -0.025em;
    }

    .welcome-section-copy {
        margin-bottom: 1.2rem;
        color: #52657B;
    }

    @keyframes welcomeFadeIn {
        from { opacity: 0; }
        to { opacity: 1; }
    }

    @keyframes welcomeRiseIn {
        from { opacity: 0; transform: translateY(30px); }
        to { opacity: 1; transform: translateY(0); }
    }

    @keyframes welcomeFloat {
        0%, 100% { transform: translateY(0); }
        50% { transform: translateY(-8px); }
    }

    @keyframes welcomeGradientShift {
        0% { background-position: 100% 50%; }
        100% { background-position: -120% 50%; }
    }

    @keyframes welcomeTextReveal {
        from { clip-path: inset(0 100% 0 0); }
        to { clip-path: inset(0 0 0 0); }
    }

    .st-key-welcome_page {
        animation: welcomeFadeIn 0.45s ease-out both;
    }

    .st-key-welcome_page .welcome-hero {
        isolation: isolate;
        animation: welcomeRiseIn 1.2s cubic-bezier(0.2, 0.7, 0.2, 1) both;
    }

    .st-key-welcome_page .welcome-hero::before {
        position: absolute;
        z-index: 0;
        inset: 0;
        background: linear-gradient(112deg, transparent 34%, rgba(255, 255, 255, 0.08) 48%, rgba(115, 224, 209, 0.13) 52%, transparent 66%);
        background-size: 230% 100%;
        content: "";
        pointer-events: none;
        animation: welcomeGradientShift 8s ease-in-out 0.8s infinite alternate;
    }

    .st-key-welcome_page .welcome-hero > div:first-child {
        position: relative;
        z-index: 1;
    }

    .st-key-welcome_page .welcome-heading span {
        display: inline-block;
        animation: welcomeTextReveal 1.05s cubic-bezier(0.2, 0.7, 0.2, 1) 0.45s both;
    }

    .st-key-welcome_page .welcome-visual {
        animation: welcomeFloat 6s ease-in-out 0.65s infinite;
    }

    .st-key-welcome_page .st-key-welcome_actions {
        margin-top: 32px;
    }

    .st-key-welcome_page div.stButton > button {
        transition: transform 320ms ease, box-shadow 320ms ease;
    }

    .st-key-welcome_page [class*="st-key-welcome_category_"] {
        animation: welcomeFadeIn 0.45s ease-out both;
        transition: transform 320ms ease, box-shadow 320ms ease;
    }

    .st-key-welcome_page [class*="st-key-welcome_category_"]:hover {
        transform: translateY(-3px);
        box-shadow: 0 12px 26px rgba(20, 36, 58, 0.1);
    }

    .st-key-welcome_page .st-key-welcome_category_1 { animation-delay: 0.06s; }
    .st-key-welcome_page .st-key-welcome_category_2 { animation-delay: 0.12s; }
    .st-key-welcome_page .st-key-welcome_category_3 { animation-delay: 0.18s; }
    .st-key-welcome_page .st-key-welcome_category_4 { animation-delay: 0.24s; }
    .st-key-welcome_page .st-key-welcome_category_5 { animation-delay: 0.30s; }
    .st-key-welcome_page .st-key-welcome_category_6 { animation-delay: 0.36s; }

    @media (max-width: 760px) {
        .st-key-welcome_page .st-key-welcome_actions { margin-top: 28px; }
    }

    @media (prefers-reduced-motion: reduce) {
        .st-key-welcome_page,
        .st-key-welcome_page *,
        div.stButton > button {
            animation: none !important;
            transition: none !important;
            scroll-behavior: auto !important;
        }
    }

    @media (max-width: 760px) {
        .welcome-hero { grid-template-columns: 1fr; gap: 1.4rem; }
    }

</style>
""", unsafe_allow_html=True)


# =====================================================
# 7. SIDEBAR
# =====================================================

def choose_page(target):
    """Let landing-page buttons use the same navigation as the sidebar."""
    st.session_state["navigation_guest"] = target


with st.sidebar:
    st.markdown("# 🏠 SAHULAT")
    st.caption("SMART SERVICE BOOKING")

    st.divider()

    if st.session_state.customer_id:
        st.success(
            f"Logged in as\n{st.session_state.customer_name}"
        )
        st.caption(f"Customer ID: {st.session_state.customer_id}")

        menu_options = [
            "Dashboard",
            "Browse Services",
            "Find Providers",
            "Check Availability",
            "Book a Service",
            "My Bookings",
            "Cancel Booking",
            "Reschedule Booking",
            "Payment Tracking",
            "My Reports"
        ]

        page = st.radio("NAVIGATION", menu_options, key="navigation_customer")

        if st.button("Logout", width="stretch"):
            st.session_state.customer_id = None
            st.session_state.customer_name = None
            st.rerun()

    else:
        st.info("Please register or login to continue.")
        page = st.radio(
            "NAVIGATION",
            ["Welcome", "Customer Registration", "Customer Login"],
            key="navigation_guest",
        )

    st.divider()
    st.caption("FemHack 2026 | Python Tool Track")


# =====================================================
# 8. WELCOME PAGE
# =====================================================

if page == "Welcome":
    with st.container(key="welcome_page"):
        st.markdown(
            f'''<section class="welcome-hero">
                <div>
                    <div class="welcome-eyebrow">Sahulat · local services, made simple</div>
                    <div class="welcome-heading">Everyday help,<br><span>closer to home.</span></div>
                    <div class="welcome-copy">Find a service, explore verified local providers, and book a time that works for you — all in one clear, friendly place.</div>
                </div>
                <div class="welcome-visual">
                    <div class="welcome-visual-label">Services to explore</div>
                    <div class="welcome-visual-number">{len(services):,}</div>
                    <div class="welcome-visual-divider"></div>
                    <div class="welcome-visual-label">Verified providers in the directory</div>
                    <div class="welcome-visual-number">{int(providers['verified'].apply(verified_provider).sum()):,}</div>
                </div>
            </section>''',
            unsafe_allow_html=True
        )

        with st.container(key="welcome_actions"):
            start_col, login_col, _ = st.columns([1.25, 1.25, 2.5])
            with start_col:
                st.button(
                    "Create your account",
                    type="primary",
                    width="stretch",
                    on_click=choose_page,
                    args=("Customer Registration",),
                    key="welcome_register",
                )
            with login_col:
                st.button(
                    "I already have an account",
                    width="stretch",
                    on_click=choose_page,
                    args=("Customer Login",),
                    key="welcome_login",
                )

        st.markdown('<div class="welcome-section-title">Start with what you need</div>', unsafe_allow_html=True)
        st.markdown('<div class="welcome-section-copy">Explore real service categories from the Sahulat directory.</div>', unsafe_allow_html=True)

        categories = sorted(services["category"].dropna().astype(str).unique().tolist())
        if categories:
            category_columns = st.columns(min(3, len(categories)))
            for index, category in enumerate(categories[:6]):
                category_services = services[services["category"].astype(str) == category]
                with category_columns[index % len(category_columns)]:
                    with st.container(border=True, key=f"welcome_category_{index + 1}"):
                        st.subheader(category)
                        st.caption(f"{len(category_services)} listed service(s)")
                        st.write(", ".join(category_services["service_name"].dropna().astype(str).head(3)))
        else:
            st.info("Service categories will appear here when directory data is available.")

        st.markdown('<div class="welcome-section-title">A smoother way to book</div>', unsafe_allow_html=True)
        feature_columns = st.columns(3)
        feature_cards = [
            ("01 · Discover", "Browse services and find verified providers who serve your area."),
            ("02 · Choose a time", "See provider schedules and select an open appointment slot."),
            ("03 · Stay in control", "Review booking history, manage changes, and track recorded payments."),
        ]
        for column, (heading, description) in zip(feature_columns, feature_cards):
            with column:
                with st.container(border=True):
                    st.markdown(f"#### {heading}")
                    st.write(description)

        st.caption("Prices are shown as estimates where available. Providers confirm the final quote before work begins.")


    # =====================================================
    # 9. CUSTOMER REGISTRATION
    # =====================================================

elif page == "Customer Registration":
    st.title("Create Your Sahulat Account")
    st.write("Register to discover and book everyday services.")

    with st.form("registration_form"):
        full_name = st.text_input("Full Name")
        phone = st.text_input("Pakistani Mobile Number", placeholder="03XXXXXXXXX")
        email = st.text_input("Email Address")
        city = st.text_input("City", value="Karachi")
        area = st.text_input("Area")
        preferred_language = st.selectbox(
            "Preferred Language", ["English", "Urdu", "Roman Urdu"]
        )

        register = st.form_submit_button(
            "Create Account", width="stretch"
        )

    if register:
        phone_clean = normalize_phone(phone)

        if not all([full_name.strip(), phone_clean, email.strip(), city.strip(), area.strip()]):
            st.error("Please fill in all required fields.")

        elif not valid_phone(phone_clean):
            st.error("Enter a valid 11-digit Pakistani mobile number starting with 03.")

        elif not valid_email(email):
            st.error("Please enter a valid email address.")

        else:
            all_customers = pd.concat(
                [customers, new_customers],
                ignore_index=True
            )

            existing_phones = all_customers["phone"].apply(
                normalize_phone
            )

            if phone_clean in existing_phones.values:
                st.error("This phone number is already registered. Please login.")

            else:
                customer_id = get_next_id(
                    "C", customers, new_customers, "customer_id"
                )

                new_row = {
                    "customer_id": customer_id,
                    "full_name": full_name.strip(),
                    "gender": "",
                    "email": email.strip(),
                    "phone": phone_clean,
                    "area": area.strip(),
                    "city": city.strip(),
                    "signup_date": date.today().isoformat(),
                    "preferred_language": preferred_language
                }

                new_customers = pd.concat(
                    [new_customers, pd.DataFrame([new_row])],
                    ignore_index=True
                )

                save_customers()

                st.success("Your account has been created successfully!")
                st.write(f"Your Customer ID: **{customer_id}**")
                st.info("Now go to Customer Login and enter your phone number.")


# =====================================================
# 10. CUSTOMER LOGIN
# =====================================================

elif page == "Customer Login":
    st.title("Customer Login")
    st.write("Login using your registered Pakistani mobile number.")

    with st.form("login_form"):
        login_phone = st.text_input(
            "Mobile Number", placeholder="03XXXXXXXXX"
        )
        login_button = st.form_submit_button(
            "Login", width="stretch"
        )

    if login_button:
        phone_clean = normalize_phone(login_phone)

        if not valid_phone(phone_clean):
            st.error("Please enter a valid Pakistani mobile number.")

        else:
            all_customers = pd.concat(
                [customers, new_customers],
                ignore_index=True
            )

            matched = all_customers[
                all_customers["phone"].apply(normalize_phone) == phone_clean
            ]

            if matched.empty:
                st.error("Customer not found. Please register first.")

            else:
                customer = matched.iloc[0]

                st.session_state.customer_id = str(customer["customer_id"])
                st.session_state.customer_name = str(customer["full_name"])

                st.success(f"Welcome, {customer['full_name']}!")
                st.rerun()


# =====================================================
# 11. LOGGED-IN CUSTOMER PAGES
# =====================================================

elif st.session_state.customer_id:

    customer_id = st.session_state.customer_id
    customer = get_customer(customer_id)
    customer_bookings = get_customer_bookings(customer_id)

    if customer is None:
        st.error("Your customer record could not be found. Please log in again.")
        st.session_state.customer_id = None
        st.session_state.customer_name = None
        st.stop()

    if services.empty and page in {"Browse Services", "Find Providers", "Check Availability", "Book a Service"}:
        st.warning("Service data is unavailable, so this page cannot show results right now.")

    # -----------------------------------------------
    # DASHBOARD
    # -----------------------------------------------

    if page == "Dashboard":
        st.markdown(
            f'<div class="main-title">Hello, {st.session_state.customer_name} 👋</div>',
            unsafe_allow_html=True
        )
        st.markdown(
            '<div class="subtitle">Welcome to your Sahulat dashboard.</div>',
            unsafe_allow_html=True
        )

        total = len(customer_bookings)

        if total:
            statuses = customer_bookings["status"].astype(str).str.lower()
            pending = int((statuses == "pending").sum())
            completed = int((statuses == "completed").sum())
            cancelled = int((statuses == "cancelled").sum())
        else:
            pending = completed = cancelled = 0

        c1, c2, c3, c4 = st.columns(4)

        c1.metric("Total Bookings", total)
        c2.metric("Pending", pending)
        c3.metric("Completed", completed)
        c4.metric("Cancelled", cancelled)

        st.subheader("Quick Actions")

        a, b, c = st.columns(3)

        a.info("🛠️ Browse available services")
        b.info("📅 Book your next appointment")
        c.info("📋 Manage your bookings")

        st.subheader("Recent Bookings")

        if not customer_bookings.empty:
            st.dataframe(
                customer_bookings.sort_values(
                    "booked_at", ascending=False
                ).head(5),
                width="stretch",
                hide_index=True
            )
        else:
            st.info("You have not created any bookings yet.")

        st.subheader("Available Service Categories")
        categories = sorted(services["category"].dropna().astype(str).unique())
        st.write(", ".join(categories) if categories else "No service categories are available yet.")


    # -----------------------------------------------
    # BROWSE SERVICES
    # -----------------------------------------------

    elif page == "Browse Services":
        st.title("Explore Our Services")

        categories = ["All"] + sorted(
            services["category"].dropna().unique().tolist()
        )

        selected_category = st.selectbox(
            "Choose a Category", categories
        )

        displayed_services = services.copy()

        if selected_category != "All":
            displayed_services = displayed_services[
                displayed_services["category"] == selected_category
            ]

        search = st.text_input("Search for a service")

        if search:
            displayed_services = displayed_services[
                displayed_services["service_name"].str.contains(
                    search, case=False, na=False, regex=False
                )
            ]

        for _, service in displayed_services.iterrows():
            with st.container(border=True):
                left, right = st.columns([3, 1])

                with left:
                    st.subheader(service["service_name"])
                    st.caption(service["category"])
                    st.write(
                        f"Price range: {money(service['min_price_pkr'])} – "
                        f"{money(service['max_price_pkr'])}"
                    )

                with right:
                    st.metric(
                        "Verified providers",
                        int((
                            (providers["service_id"].astype(str) == str(service["service_id"]))
                            & providers["verified"].apply(verified_provider)
                        ).sum())
                    )


    # -----------------------------------------------
    # FIND PROVIDERS
    # -----------------------------------------------

    elif page == "Find Providers" and not services.empty:
        st.title("Find Verified Providers")

        service_name = st.selectbox(
            "Select Service",
            services["service_name"].tolist()
        )

        selected_service = services[
            services["service_name"] == service_name
        ].iloc[0]

        provider_area = st.text_input(
            "Your Area", value=str(customer["area"])
        )

        if st.button("Search Providers", width="stretch"):
            matches = get_matching_providers(
                selected_service["service_id"],
                provider_area
            )

            if matches.empty:
                st.warning(
                    "No verified provider was found for this service in your area."
                )
            else:
                st.success(f"{len(matches)} verified provider(s) found.")

                for _, provider in matches.iterrows():
                    with st.container(border=True):
                        st.subheader(provider["provider_name"])
                        st.write(
                            f"⭐ Rating: {provider['rating_avg']} / 5"
                        )
                        st.write(
                            f"Experience: {provider['years_experience']} years"
                        )
                        st.write(f"Areas: {provider['areas_served']}")
                        st.caption("Verified provider")


    # -----------------------------------------------
    # CHECK AVAILABILITY
    # -----------------------------------------------

    elif page == "Check Availability" and not services.empty:
        st.title("Check Provider Availability")
        st.write("Choose a service and area to see open appointment times.")

        service_name = st.selectbox(
            "Select Service", services["service_name"].tolist(), key="availability_service"
        )
        selected_service = services[
            services["service_name"] == service_name
        ].iloc[0]
        area = st.text_input("Your Area", value=str(customer["area"]), key="availability_area")
        matches = get_matching_providers(selected_service["service_id"], area)

        if matches.empty:
            st.info("No verified providers were found for this service in your area.")
        else:
            provider_labels = {
                f"{row['provider_name']} | {row['provider_id']}": row["provider_id"]
                for _, row in matches.iterrows()
            }
            chosen_label = st.selectbox(
                "Choose Provider", list(provider_labels.keys()), key="availability_provider"
            )
            provider_id = provider_labels[chosen_label]
            dates = pd.to_datetime(
                availability.loc[
                    availability["provider_id"].astype(str) == str(provider_id), "date"
                ],
                errors="coerce",
            ).dropna().dt.date.unique().tolist()
            dates = sorted(d for d in dates if d >= date.today())

            if not dates:
                st.info("No upcoming availability dates were found for this provider.")
            else:
                selected_date = st.selectbox(
                    "Choose Date", dates, key="availability_date"
                )
                slots = get_provider_slots(provider_id, selected_date)
                if slots:
                    st.success(f"{len(slots)} open time slot(s) on {selected_date}.")
                    st.write(", ".join(slots))
                else:
                    st.info("No free slots on this date. Choose another available date.")


    # -----------------------------------------------
    # BOOK A SERVICE
    # -----------------------------------------------

    elif page == "Book a Service" and not services.empty:
        st.title("Book a Service")
        st.write("Select your service, provider, date, and available slot.")

        service_name = st.selectbox(
            "Choose Service",
            services["service_name"].tolist()
        )

        selected_service = services[
            services["service_name"] == service_name
        ].iloc[0]

        booking_area = st.text_input(
            "Service Area", value=str(customer["area"])
        )

        matches = get_matching_providers(
            selected_service["service_id"],
            booking_area
        )

        if matches.empty:
            st.warning(
                "No verified provider is currently available in this area."
            )

        else:
            provider_labels = {
                f"{row['provider_name']} | ⭐ {row['rating_avg']} | {row['provider_id']}":
                row["provider_id"]
                for _, row in matches.iterrows()
            }

            chosen_label = st.selectbox(
                "Choose Provider", list(provider_labels.keys())
            )

            provider_id = provider_labels[chosen_label]

            provider_dates = availability[
                availability["provider_id"].astype(str) == str(provider_id)
            ]["date"]

            provider_dates = pd.to_datetime(
                provider_dates, errors="coerce"
            ).dropna().dt.date.unique().tolist()

            provider_dates = sorted(
                d for d in provider_dates if d >= date.today()
            )

            if not provider_dates:
                st.warning("No availability dates found for this provider.")

            else:
                selected_date = st.selectbox(
                    "Choose Date", provider_dates
                )

                slots = get_provider_slots(
                    provider_id, selected_date
                )

                if not slots:
                    st.warning("No free slots on this date. Please choose another date.")

                else:
                    selected_slot = st.selectbox(
                        "Choose Time Slot", slots
                    )

                    min_price = pd.to_numeric(
                        selected_service["min_price_pkr"], errors="coerce"
                    )
                    max_price = pd.to_numeric(
                        selected_service["max_price_pkr"], errors="coerce"
                    )

                    if pd.isna(min_price) or pd.isna(max_price) or min_price < 0 or max_price < min_price:
                        st.warning("This service has an invalid price range, so booking is unavailable. Please contact support.")
                    else:
                        estimated_price = (min_price + max_price) / 2
                        st.info(
                            f"Estimated price: {money(estimated_price)}. "
                            "The provider confirms the final quote before service."
                        )

                        if st.button("Confirm Booking", width="stretch"):
                            refresh_overlay_bookings()
                            still_free = get_provider_slots(provider_id, selected_date)

                            if selected_slot not in still_free:
                                st.warning("That time was just booked. Please choose another available slot.")
                            elif not booking_area.strip():
                                st.error("Enter the service area before confirming the booking.")
                            else:
                                booking_id = get_next_id(
                                    "B", bookings, new_bookings, "booking_id"
                                )

                                new_booking = {
                                    "booking_id": booking_id,
                                    "customer_id": customer_id,
                                    "provider_id": provider_id,
                                    "service_id": selected_service["service_id"],
                                    "area": booking_area.strip(),
                                    "booked_at": datetime.now().isoformat(timespec="seconds"),
                                    "scheduled_for": selected_date.isoformat(),
                                    "slot": selected_slot,
                                    "status": "Pending",
                                    "quoted_price_pkr": estimated_price,
                                    "channel": "Streamlit App"
                                }

                                new_bookings = pd.concat(
                                    [new_bookings, pd.DataFrame([new_booking])],
                                    ignore_index=True
                                )
                                save_bookings()

                                st.success("Your booking has been created!")
                                st.write(f"Booking ID: **{booking_id}**")
                                st.write(f"Date: {selected_date}")
                                st.write(f"Time: {selected_slot}")
                                st.write(f"Estimated price: {money(estimated_price)}")


    # -----------------------------------------------
    # MY BOOKINGS
    # -----------------------------------------------

    elif page == "My Bookings":
        st.title("My Booking History")

        if customer_bookings.empty:
            st.info("You do not have any bookings yet.")

        else:
            st.dataframe(
                customer_bookings.sort_values(
                    "booked_at", ascending=False
                ),
                width="stretch",
                hide_index=True
            )


    # -----------------------------------------------
    # CANCEL BOOKING
    # -----------------------------------------------

    elif page == "Cancel Booking":
        st.title("Cancel a Booking")

        eligible = customer_bookings[
            ~customer_bookings["status"].astype(str).str.lower().isin(
                ["cancelled", "completed", "in progress", "no-show"]
            )
        ]

        if eligible.empty:
            st.info("You have no bookings available for cancellation.")

        else:
            booking_options = {
                f"{row['booking_id']} | {row['scheduled_for']} | {row['status']}":
                row["booking_id"]
                for _, row in eligible.iterrows()
            }

            selected_label = st.selectbox(
                "Select Your Booking", list(booking_options.keys())
            )

            selected_id = booking_options[selected_label]

            if st.button("Cancel Selected Booking"):
                fee = None
                message = "Cancellation policy could not be determined."

                selected_row = eligible[
                    eligible["booking_id"].astype(str) == str(selected_id)
                ].iloc[0]

                service_row = services[
                    services["service_id"].astype(str)
                    == str(selected_row["service_id"])
                ]

                if "slot" in selected_row.index and pd.notna(selected_row["slot"]):
                    slot = str(selected_row["slot"])
                else:
                    slot = ""

                if not slot:
                    st.warning(
                        "This booking has no recorded time slot. "
                        "Please contact support before cancellation."
                    )
                else:
                    category = (
                        service_row.iloc[0]["category"]
                        if not service_row.empty else ""
                    )
                    mask = (
                        new_bookings["booking_id"].astype(str)
                        == str(selected_id)
                    )

                    if mask.any():
                        refresh_overlay_bookings()
                        mask = new_bookings["booking_id"].astype(str) == str(selected_id)
                        if not mask.any():
                            st.warning("This booking is no longer available to update.")
                            st.stop()
                        current = new_bookings.loc[mask].iloc[0]
                        current_status = str(current["status"]).strip().casefold()
                        hours_left = hours_until_appointment(
                            current["scheduled_for"], current.get("slot", "")
                        )
                        if current_status in {"cancelled", "completed", "in progress", "no-show"}:
                            st.warning("This booking is no longer eligible for cancellation.")
                        elif hours_left is None:
                            st.warning("The saved booking time is invalid, so it cannot be cancelled safely.")
                        elif hours_left <= 0:
                            st.warning("This appointment has already started or passed and cannot be cancelled here.")
                        else:
                            fee, message = cancellation_fee(
                                category, str(current["scheduled_for"]), str(current["slot"])
                            )
                            if fee is None:
                                st.warning(message)
                            else:
                                new_bookings.loc[mask, "status"] = "Cancelled"
                                save_bookings()
                                st.success("Booking cancelled successfully.")
                                st.write(f"Cancellation fee: {money(fee)}")
                                st.info(message)

                    else:
                        st.warning(
                            "This booking belongs to the original dataset. "
                            "It is displayed for reference but is not editable in this app."
                        )


    # -----------------------------------------------
    # RESCHEDULE BOOKING
    # -----------------------------------------------

    elif page == "Reschedule Booking":
        st.title("Reschedule a Booking")

        editable = new_bookings[
            (new_bookings["customer_id"].astype(str) == str(customer_id))
            & (~new_bookings["status"].astype(str).str.lower().isin(
                ["cancelled", "completed"]
            ))
        ]

        if editable.empty:
            st.info("No editable bookings available for rescheduling.")

        else:
            options = {
                f"{row['booking_id']} | {row['scheduled_for']} | {row['slot']}":
                row["booking_id"]
                for _, row in editable.iterrows()
            }

            chosen = st.selectbox(
                "Select Booking", list(options.keys())
            )

            booking_id = options[chosen]

            selected_booking = editable[
                editable["booking_id"].astype(str) == str(booking_id)
            ].iloc[0]

            provider_id = selected_booking["provider_id"]

            dates = availability[
                availability["provider_id"].astype(str) == str(provider_id)
            ]["date"]

            dates = sorted(
                d for d in pd.to_datetime(dates, errors="coerce")
                .dropna().dt.date.unique().tolist()
                if d >= date.today()
            )

            if dates:
                new_date = st.selectbox(
                    "New Date", dates
                )

                new_slots = get_provider_slots(
                    provider_id,
                    new_date,
                    exclude_booking_id=booking_id
                )

                if new_slots:
                    new_slot = st.selectbox(
                        "New Time Slot", new_slots
                    )

                    if st.button("Confirm Reschedule"):
                        hours_left = hours_until_appointment(
                            selected_booking["scheduled_for"],
                            selected_booking.get("slot", ""),
                        )
                        refresh_overlay_bookings()
                        mask = new_bookings["booking_id"].astype(str) == str(booking_id)

                        if hours_left is None:
                            st.warning("The saved booking time is invalid, so it cannot be rescheduled safely.")
                        elif hours_left < 2:
                            st.warning("Rescheduling is available free of charge up to 2 hours before the appointment. Contact support for help with a late change.")
                        elif not mask.any():
                            st.warning("This booking is no longer available to update.")
                        elif new_slot not in get_provider_slots(
                            provider_id, new_date, exclude_booking_id=booking_id
                        ):
                            st.warning("That time was just booked. Please choose another available slot.")
                        else:
                            new_bookings.loc[mask, "scheduled_for"] = new_date.isoformat()
                            new_bookings.loc[mask, "slot"] = new_slot
                            save_bookings()

                            st.success("Your booking has been rescheduled!")
                            st.write(f"New date: {new_date}")
                            st.write(f"New time: {new_slot}")

                else:
                    st.warning("No available slots on this date.")

            else:
                st.warning("No availability dates found for this provider.")


    # -----------------------------------------------
    # PAYMENT TRACKING
    # -----------------------------------------------

    elif page == "Payment Tracking":
        st.title("Payment Tracking")

        if customer_bookings.empty:
            st.info("No bookings found.")

        else:
            st.write(
                "Payment information is displayed only when a matching payment record exists."
            )

            payment_rows = payments.merge(
                customer_bookings[["booking_id"]],
                on="booking_id",
                how="inner"
            )

            if payment_rows.empty:
                st.info(
                    "No payment records are available for your bookings yet."
                )

            else:
                st.dataframe(
                    payment_rows,
                    width="stretch",
                    hide_index=True
                )


    # -----------------------------------------------
    # CUSTOMER REPORT
    # -----------------------------------------------

    elif page == "My Reports":
        st.title("My Booking Report")

        if customer_bookings.empty:
            st.info("No booking data is available for your report.")

        else:
            statuses = customer_bookings["status"].astype(str).str.lower()

            report = pd.DataFrame([{
                "customer_id": customer_id,
                "customer_name": customer["full_name"],
                "total_bookings": len(customer_bookings),
                "pending_bookings": int((statuses == "pending").sum()),
                "completed_bookings": int((statuses == "completed").sum()),
                "cancelled_bookings": int((statuses == "cancelled").sum()),
                "estimated_booking_amount_pkr": pd.to_numeric(
                    customer_bookings["quoted_price_pkr"],
                    errors="coerce"
                ).sum()
            }])

            st.dataframe(
                report,
                width="stretch",
                hide_index=True
            )

            csv_data = report.to_csv(index=False).encode("utf-8")

            st.download_button(
                "Download My Report (CSV)",
                data=csv_data,
                file_name="customer_booking_report.csv",
                mime="text/csv",
                width="stretch"
            )


# =====================================================
# 12. FOOTER
# =====================================================

st.divider()

st.caption(
    "Sahulat Smart Booking Assistant | FemHack 2026 | "
    "Synthetic educational dataset"
)
