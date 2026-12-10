import argparse
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password
from app.clock import SystemClock, today_local
from app.config import get_settings
from app.db import get_engine
from app.models import Item, User, UserRole
from app.services import alerts as alerts_service
from app.services import items as items_service
from app.services import loans as loans_service

BACKEND_DIR = Path(__file__).resolve().parents[1]

DEMO_LIBRARIANS: tuple[tuple[str, str, str], ...] = (
    ("kiran.deshmukh@example.com", "Kiran Deshmukh", "shelf-check-84"),
    ("ananya.iyer@example.com", "Ananya Iyer", "lens-vault-51"),
    ("vikram.nair@example.com", "Vikram Nair", "rack-audit-63"),
)

DEMO_MEMBERS: tuple[tuple[str, str, str], ...] = (
    ("sneha.pillai@example.com", "Sneha Pillai", "studio-loan-29"),
    ("rohit.chawla@example.com", "Rohit Chawla", "field-kit-42"),
    ("meera.joshi@example.com", "Meera Joshi", "rig-pass-17"),
    ("arjun.kapoor@example.com", "Arjun Kapoor", "sound-desk-91"),
    ("priya.menon@example.com", "Priya Menon", "light-grid-38"),
    ("dev.kulkarni@example.com", "Dev Kulkarni", "tripod-bay-74"),
    ("nisha.verma@example.com", "Nisha Verma", "focus-ring-56"),
    ("kabir.sharma@example.com", "Kabir Sharma", "boom-pole-68"),
)

# Keep compatibility with Day 1 tests/imports expecting DEMO_USERS.
DEMO_USERS: tuple[tuple[str, str, UserRole, str], ...] = (
    (DEMO_LIBRARIANS[0][0], DEMO_LIBRARIANS[0][1], UserRole.LIBRARIAN, DEMO_LIBRARIANS[0][2]),
    (DEMO_MEMBERS[0][0], DEMO_MEMBERS[0][1], UserRole.MEMBER, DEMO_MEMBERS[0][2]),
)

CATALOGUE_SPEC: tuple[tuple[str, str, str], ...] = (
    # Cameras (9)
    ("CAM-01", "Sony Alpha A7S III Body", "Cameras"),
    ("CAM-02", "Sony FX3 Cinema Body", "Cameras"),
    ("CAM-03", "Canon EOS R5 C Mirrorless", "Cameras"),
    ("CAM-04", "Blackmagic Pocket 6K Pro", "Cameras"),
    ("CAM-05", "Fujifilm X-H2S Body", "Cameras"),
    ("CAM-06", "Panasonic Lumix GH6", "Cameras"),
    ("CAM-07", "GoPro HERO12 Black", "Cameras"),
    ("CAM-08", "Insta360 X4 Action Cam", "Cameras"),
    ("CAM-09", "Sony ZV-E10 Vlogging Kit", "Cameras"),
    # Lenses (8)
    ("LNS-01", "Sony FE 24-70mm f/2.8 GM II", "Lenses"),
    ("LNS-02", "Sony FE 70-200mm f/2.8 GM", "Lenses"),
    ("LNS-03", "Sony FE 50mm f/1.2 GM", "Lenses"),
    ("LNS-04", "Canon RF 24-105mm f/4L IS", "Lenses"),
    ("LNS-05", "Sigma 35mm f/1.4 Art", "Lenses"),
    ("LNS-06", "Sigma 18-35mm f/1.8 EF", "Lenses"),
    ("LNS-07", "Laowa 24mm Probe Macro", "Lenses"),
    ("LNS-08", "Rokinon 85mm T1.5 Cine", "Lenses"),
    # Audio (9)
    ("AUD-01", "Zoom H6 Six-Track Recorder", "Audio"),
    ("AUD-02", "Sound Devices MixPre-3 II", "Audio"),
    ("AUD-03", "Sennheiser MKH 416 Shotgun", "Audio"),
    ("AUD-04", "Rode NTG5 Boom Kit", "Audio"),
    ("AUD-05", "Rode Wireless PRO Dual Set", "Audio"),
    ("AUD-06", "Sony UWP-D21 Lavalier Kit", "Audio"),
    ("AUD-07", "Shure SM7B Dynamic Vocal Mic", "Audio"),
    ("AUD-08", "Sony MDR-7506 Headphones", "Audio"),
    ("AUD-09", "Zoom F3 Field Recorder", "Audio"),
    # Lighting (8)
    ("LGT-01", "Aputure 600d Pro LED Cob", "Lighting"),
    ("LGT-02", "Aputure 300x Bi-Color Light", "Lighting"),
    ("LGT-03", "Aputure MC 4-Light Travel Kit", "Lighting"),
    ("LGT-04", "Godox SL60IID Studio LED", "Lighting"),
    ("LGT-05", "Nanlite PavoTube II 30X Pair", "Lighting"),
    ("LGT-06", "Aputure Light Dome II Softbox", "Lighting"),
    ("LGT-07", "Neewer 5-in-1 Reflector 110cm", "Lighting"),
    ("LGT-08", "Amaran 200d S Daylight LED", "Lighting"),
    # Support (8)
    ("SUP-01", "Sachtler Flowtech 75 Tripod", "Support"),
    ("SUP-02", "Manfrotto 502AH Video Head", "Support"),
    ("SUP-03", "DJI RS 4 Pro Gimbal", "Support"),
    ("SUP-04", "Peak Design Carbon Tripod", "Support"),
    ("SUP-05", "Matthews C-Stand 40-inch", "Support"),
    ("SUP-06", "Rode PSA1+ Studio Boom Arm", "Support"),
    ("SUP-07", "Edelkrone SliderONE v2", "Support"),
    ("SUP-08", "SmallRig Shoulder Rig Kit", "Support"),
    # Field Tools & Projectors (8)
    ("TLS-01", "BenQ TK700 4K Projector", "Tools"),
    ("TLS-02", "Epson EB-FH52 Meeting Projector", "Tools"),
    ("TLS-03", "Atomos Ninja V 5-inch Monitor", "Tools"),
    ("TLS-04", "Hollyland Mars 4K Wireless TX", "Tools"),
    ("TLS-05", "Fluke 117 True-RMS Multimeter", "Tools"),
    ("TLS-06", "Bosch GLL 3-80 Laser Level", "Tools"),
    ("TLS-07", "Makita 18V Cordless Drill Kit", "Tools"),
    ("TLS-08", "Pelican 1510 Waterproof Case", "Tools"),
)


def _ensure_user(
    db: Session,
    *,
    email: str,
    name: str,
    role: UserRole,
    password: str,
    now: datetime,
) -> User:
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        return existing
    user = User(
        email=email,
        name=name,
        password_hash=hash_password(password),
        role=role,
        created_at=now,
    )
    db.add(user)
    db.flush()
    return user


def seed_v1(db: Session, now: datetime) -> list[User]:
    """Ensure baseline demo librarian and member accounts exist idempotently."""
    return [
        _ensure_user(db, email=email, name=name, role=role, password=password, now=now)
        for email, name, role, password in DEMO_USERS
    ]


def seed_demo(db: Session, anchor_now: datetime, tz: ZoneInfo) -> dict[str, int]:
    """Populate realistic multi-week lending history through domain services."""
    start_now = anchor_now - timedelta(days=56)

    librarians = [
        _ensure_user(
            db,
            email=email,
            name=name,
            role=UserRole.LIBRARIAN,
            password=password,
            now=start_now,
        )
        for email, name, password in DEMO_LIBRARIANS
    ]
    members = [
        _ensure_user(
            db,
            email=email,
            name=name,
            role=UserRole.MEMBER,
            password=password,
            now=start_now,
        )
        for email, name, password in DEMO_MEMBERS
    ]

    existing_items = db.scalar(select(func.count()).select_from(Item)) or 0
    if existing_items > 0:
        return {"users": len(librarians) + len(members), "items": existing_items, "skipped": 1}

    primary_lib, second_lib, third_lib = librarians

    items_by_code: dict[str, int] = {}
    for idx, (code, title, category) in enumerate(CATALOGUE_SPEC):
        created = items_service.create_item(
            db,
            primary_lib,
            start_now + timedelta(minutes=idx),
            code=code,
            title=title,
            category=category,
        )
        items_by_code[code] = created.id

        # Leave ~10 items unassigned; assign single or dual custodians to the rest
        t_cust = start_now + timedelta(hours=1, minutes=idx)
        t_today = today_local(t_cust, tz)
        if idx % 5 == 0:
            custodians = [primary_lib.id, second_lib.id]
        elif idx % 5 == 1:
            custodians = [primary_lib.id]
        elif idx % 5 == 2:
            custodians = [second_lib.id]
        elif idx % 5 == 3:
            custodians = [third_lib.id]
        else:
            custodians = []
        if custodians:
            items_service.set_item_custodians(
                db,
                primary_lib,
                t_cust,
                t_today,
                created.id,
                custodians,
            )

    # Archive 2 older items (neither has an open loan)
    for arch_code in ("CAM-09", "TLS-08"):
        t_arch = start_now + timedelta(days=2)
        items_service.archive_item(
            db,
            primary_lib,
            t_arch,
            today_local(t_arch, tz),
            items_by_code[arch_code],
        )

    # Historical returns across the last 8 local Monday weeks, skipping week offset 4 (1 empty week)
    anchor_today = today_local(anchor_now, tz)
    current_monday = anchor_today - timedelta(days=anchor_today.weekday())

    def _at_week(weeks_ago: int, day_offset: int = 1, hour: int = 11) -> datetime:
        target_date = current_monday - timedelta(weeks=weeks_ago) + timedelta(days=day_offset)
        dt = datetime(target_date.year, target_date.month, target_date.day, hour, 0, tzinfo=tz)
        candidate_utc = dt.astimezone(anchor_now.tzinfo)
        return min(candidate_utc, anchor_now - timedelta(hours=1))

    weekly_return_plan: tuple[tuple[int, str, int, str | None], ...] = (
        (7, "CAM-01", 0, "Returned with cleaned sensor"),
        (7, "LNS-01", 1, None),
        (6, "AUD-01", 2, "Checked battery bay"),
        (6, "LGT-01", 3, None),
        (6, "SUP-01", 4, None),
        (5, "CAM-02", 5, None),
        (5, "LNS-02", 6, "Filter ring inspected"),
        # weeks_ago == 4 intentionally empty (0 returns)
        (3, "AUD-02", 7, None),
        (3, "LGT-02", 0, None),
        (3, "TLS-01", 1, "Lamp hours logged"),
        (2, "SUP-02", 2, None),
        (2, "CAM-03", 3, None),
        (2, "LNS-03", 4, None),
        (2, "AUD-03", 5, None),
        (1, "LGT-03", 6, None),
        (1, "TLS-02", 7, "HDMI cable verified"),
        (0, "SUP-03", 0, "Counter check-in OK"),
        (0, "CAM-04", 1, None),
    )

    for step_idx, (wk_ago, code, mem_idx, ret_note) in enumerate(weekly_return_plan):
        issue_ts = _at_week(wk_ago, day_offset=0, hour=10) - timedelta(days=2)
        issue_today = today_local(issue_ts, tz)
        loan = loans_service.create_direct_loan(
            db,
            librarians[step_idx % len(librarians)],
            issue_ts,
            issue_today,
            item_id=items_by_code[code],
            borrower_id=members[mem_idx].id,
            due_date=issue_today + timedelta(days=5),
            note="Standard kit checkout",
        )
        return_ts = _at_week(wk_ago, day_offset=min(2, step_idx % 3), hour=15)
        loans_service.return_loan(
            db,
            librarians[(step_idx + 1) % len(librarians)],
            return_ts,
            today_local(return_ts, tz),
            loan.id,
            note=ret_note,
        )

    # One item that went Missing (lost loan #1), then later Found, and stays clean for history
    t_found_issue = _at_week(4, day_offset=0, hour=9)
    lost_then_found = loans_service.create_direct_loan(
        db,
        second_lib,
        t_found_issue,
        today_local(t_found_issue, tz),
        item_id=items_by_code["AUD-08"],
        borrower_id=members[4].id,
        due_date=today_local(t_found_issue, tz) + timedelta(days=3),
    )
    t_lost1 = t_found_issue + timedelta(days=4)
    loans_service.mark_loan_lost(
        db,
        second_lib,
        t_lost1,
        today_local(t_lost1, tz),
        lost_then_found.id,
        note="Reported missing after edit bay wrap",
    )
    t_found = t_lost1 + timedelta(days=3)
    loans_service.mark_item_found(
        db,
        primary_lib,
        t_found,
        today_local(t_found, tz),
        items_by_code["AUD-08"],
        note="Located in sound cabinet B",
    )

    # One item currently Missing (lost loan never found)
    t_still_lost = anchor_now - timedelta(days=12)
    still_lost_loan = loans_service.create_direct_loan(
        db,
        primary_lib,
        t_still_lost,
        today_local(t_still_lost, tz),
        item_id=items_by_code["TLS-05"],
        borrower_id=members[5].id,
        due_date=today_local(t_still_lost, tz) + timedelta(days=3),
    )
    t_lost2 = anchor_now - timedelta(days=5)
    loans_service.mark_loan_lost(
        db,
        primary_lib,
        t_lost2,
        today_local(t_lost2, tz),
        still_lost_loan.id,
        note="Case returned without multimeter",
    )

    # Two cancelled requests (one by member, one by librarian with note)
    t_can1 = anchor_now - timedelta(days=9)
    can1 = loans_service.request_loan(
        db,
        members[0],
        t_can1,
        today_local(t_can1, tz),
        item_id=items_by_code["LNS-07"],
    )
    loans_service.cancel_loan(
        db,
        members[0],
        t_can1 + timedelta(hours=3),
        today_local(t_can1 + timedelta(hours=3), tz),
        can1.id,
    )
    t_can2 = anchor_now - timedelta(days=6)
    can2 = loans_service.request_loan(
        db,
        members[6],
        t_can2,
        today_local(t_can2, tz),
        item_id=items_by_code["SUP-06"],
    )
    loans_service.cancel_loan(
        db,
        third_lib,
        t_can2 + timedelta(hours=5),
        today_local(t_can2 + timedelta(hours=5), tz),
        can2.id,
        note="Shoot postponed by production team",
    )

    # Re-issued overdue story (Goal 10): returned loan #1 -> re-issued loan #2 now overdue
    t_re1 = anchor_now - timedelta(days=20)
    re1 = loans_service.create_direct_loan(
        db,
        primary_lib,
        t_re1,
        today_local(t_re1, tz),
        item_id=items_by_code["CAM-05"],
        borrower_id=members[1].id,
        due_date=today_local(t_re1, tz) + timedelta(days=2),
    )
    loans_service.return_loan(
        db,
        primary_lib,
        t_re1 + timedelta(days=3),
        today_local(t_re1 + timedelta(days=3), tz),
        re1.id,
        note="First loan returned after reminder",
    )
    t_re2 = anchor_now - timedelta(days=6)
    re2 = loans_service.create_direct_loan(
        db,
        second_lib,
        t_re2,
        today_local(t_re2, tz),
        item_id=items_by_code["CAM-05"],
        borrower_id=members[0].id,
        due_date=today_local(t_re2, tz) + timedelta(days=2),
        note="Weekend documentary shoot",
    )
    loans_service.add_loan_note(
        db,
        primary_lib,
        anchor_now - timedelta(days=1),
        today_local(anchor_now - timedelta(days=1), tz),
        re2.id,
        text="Follow-up email sent to Sneha",
    )

    # Overdue loan with a dismissed alert + 2 active overdue alerts (including re2 above)
    t_dis = anchor_now - timedelta(days=10)
    dis_loan = loans_service.create_direct_loan(
        db,
        third_lib,
        t_dis,
        today_local(t_dis, tz),
        item_id=items_by_code["AUD-04"],
        borrower_id=members[2].id,
        due_date=today_local(t_dis, tz) + timedelta(days=3),
    )
    alerts_service.dismiss_alert(
        db,
        primary_lib,
        anchor_now - timedelta(days=2),
        today_local(anchor_now - timedelta(days=2), tz),
        dis_loan.id,
    )

    t_over2 = anchor_now - timedelta(days=5)
    loans_service.create_direct_loan(
        db,
        primary_lib,
        t_over2,
        today_local(t_over2, tz),
        item_id=items_by_code["LGT-04"],
        borrower_id=members[3].id,
        due_date=today_local(t_over2, tz) + timedelta(days=2),
    )

    # Three on-time currently issued loans (one requested -> then issued with note)
    t_req_iss = anchor_now - timedelta(days=2)
    req_then_iss = loans_service.request_loan(
        db,
        members[0],
        t_req_iss,
        today_local(t_req_iss, tz),
        item_id=items_by_code["LNS-04"],
    )
    loans_service.issue_loan(
        db,
        primary_lib,
        t_req_iss + timedelta(hours=2),
        today_local(t_req_iss + timedelta(hours=2), tz),
        req_then_iss.id,
        due_date=anchor_today + timedelta(days=5),
        note="Verified front element clean",
    )

    for offset_idx, (code, mem_idx, days_left) in enumerate(
        (
            ("SUP-04", 0, 4),
            ("TLS-03", 1, 6),
        )
    ):
        t_out = anchor_now - timedelta(days=1, hours=offset_idx + 1)
        loans_service.create_direct_loan(
            db,
            librarians[offset_idx],
            t_out,
            today_local(t_out, tz),
            item_id=items_by_code[code],
            borrower_id=members[mem_idx].id,
            due_date=anchor_today + timedelta(days=days_left),
        )

    # Three open requested loans awaiting librarian issue
    for req_idx, (code, mem_idx) in enumerate(
        (
            ("CAM-06", 0),
            ("AUD-05", 2),
            ("TLS-04", 7),
        )
    ):
        t_req = anchor_now - timedelta(hours=8 - req_idx)
        loans_service.request_loan(
            db,
            members[mem_idx],
            t_req,
            today_local(t_req, tz),
            item_id=items_by_code[code],
        )

    return {
        "users": len(librarians) + len(members),
        "items": len(CATALOGUE_SPEC),
        "skipped": 0,
    }


def reset_and_migrate() -> None:
    """Drop and recreate the public schema and run all Alembic migrations (pre-submission only)."""
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    command.upgrade(alembic_cfg, "head")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Asset Lending demo database.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Drop and recreate public schema, migrate to head, and seed realistic history.",
    )
    args = parser.parse_args()

    if args.reset:
        reset_and_migrate()

    now = SystemClock().now()
    tz = get_settings().tz
    engine = get_engine()
    with Session(bind=engine, autocommit=False, autoflush=False) as db, db.begin():
        summary = seed_demo(db, now, tz)
    print(f"Seed complete: {summary}")


if __name__ == "__main__":
    main()
