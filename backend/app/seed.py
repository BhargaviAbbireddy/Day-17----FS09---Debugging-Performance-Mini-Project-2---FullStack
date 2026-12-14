from __future__ import annotations

import hashlib
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Comment, Ticket, User
from app.services.embeddings import knowledge_base


def hash_password(raw: str) -> str:
    return hashlib.sha256(f"fs09-salt:{raw}".encode("utf-8")).hexdigest()


RESOLVED_KB_TICKETS: list[dict[str, str]] = [
    {
        "title": "Corporate VPN handshake fails with TLS cert expired error",
        "category": "VPN & Network",
        "priority": "high",
        "status": "resolved",
        "requester_name": "ananya.rao",
        "description": "AnyConnect VPN disconnects immediately from home Wi-Fi with ERR_TLS_CERT_EXPIRED.",
        "resolution": "Renewed the user machine client certificate in MDM Self-Service, cleared AnyConnect cached profile, and reconnected via the secondary EU/US gateway.",
    },
    {
        "title": "Split-tunnel VPN blocks internal Git and Jira hostnames",
        "category": "VPN & Network",
        "priority": "medium",
        "status": "resolved",
        "requester_name": "david.kim",
        "description": "Connected to WireGuard VPN but internal DNS names *.corp.local fail to resolve.",
        "resolution": "Added corp.local search domain to the WireGuard interface DNS config and flushed local DNS cache (ipconfig /flushdns).",
    },
    {
        "title": "Office Wi-Fi drops every 10 minutes on MacBook after OS update",
        "category": "VPN & Network",
        "priority": "medium",
        "status": "resolved",
        "requester_name": "sarah.lin",
        "description": "Corporate 802.1X wireless network prompts for credentials repeatedly and disconnects.",
        "resolution": "Removed stale RADIUS profile from System Keychain and pushed updated 802.1X Wi-Fi profile via Jamf.",
    },
    {
        "title": "Firewall blocks outbound Docker Hub pulls on dev VLAN",
        "category": "VPN & Network",
        "priority": "low",
        "status": "resolved",
        "requester_name": "rohit.verma",
        "description": "Running docker compose build times out trying to reach registry-1.docker.io:443.",
        "resolution": "Configured internal Harbor pull-through proxy mirror in Docker daemon.json and restarted the Docker service.",
    },
    {
        "title": "Okta SSO redirects in infinite loop returning HTTP 401",
        "category": "Auth & SSO",
        "priority": "critical",
        "status": "resolved",
        "requester_name": "priya.nair",
        "description": "Employees signing into the analytics portal get trapped in SAML redirect loop and 401 unauthorized.",
        "resolution": "Synchronized clock skew on the reverse proxy via NTP and updated SAML Assertion Consumer Service URL to HTTPS.",
    },
    {
        "title": "MFA authenticator app codes rejected after phone replacement",
        "category": "Auth & SSO",
        "priority": "high",
        "status": "resolved",
        "requester_name": "lucas.meyer",
        "description": "New mobile device TOTP six-digit codes return invalid MFA token during SSO login.",
        "resolution": "Verified user identity via manager approval, reset enrolled TOTP factor in Okta Admin, and guided enrollment on the new device.",
    },
    {
        "title": "JWT access token expires prematurely during long file uploads",
        "category": "Auth & SSO",
        "priority": "medium",
        "status": "resolved",
        "requester_name": "meera.iyer",
        "description": "API returns 403 invalid session token halfway through bulk CSV import.",
        "resolution": "Enabled automatic silent refresh token rotation in the frontend API client when remaining TTL drops below 120 seconds.",
    },
    {
        "title": "Service account locked out after repeated failed CI logins",
        "category": "Auth & SSO",
        "priority": "high",
        "status": "resolved",
        "requester_name": "alex.chen",
        "description": "Nightly deployment bot triggered account lockout policy with stale rotated password.",
        "resolution": "Unlocked service principal in IAM, stored rotated secret in GitHub Actions encrypted secrets, and updated CI workflow.",
    },
    {
        "title": "ThinkPad laptop battery drains rapidly and fan runs loudly",
        "category": "Laptop & Hardware",
        "priority": "medium",
        "status": "resolved",
        "requester_name": "neha.kulkarni",
        "description": "Battery drops from 100% to 15% in 90 minutes with high CPU thermal throttling and fan noise.",
        "resolution": "Updated BIOS/UEFI firmware to v1.42, switched power mode to Balanced, and killed runaway background indexing daemon.",
    },
    {
        "title": "USB-C docking station fails to detect dual external monitors",
        "category": "Laptop & Hardware",
        "priority": "medium",
        "status": "resolved",
        "requester_name": "carlos.silva",
        "description": "External HDMI and DisplayPort displays stay black when plugging in the Dell USB-C dock.",
        "resolution": "Installed DisplayLink manager driver and updated USB-C dock Thunderbolt firmware, then power-cycled dock for 30 seconds.",
    },
    {
        "title": "Laptop refuses to charge via USB-C port on left side",
        "category": "Laptop & Hardware",
        "priority": "high",
        "status": "resolved",
        "requester_name": "emily.watson",
        "description": "Power LED does not illuminate with 65W charger plugged into primary Thunderbolt port.",
        "resolution": "Performed EC/SMC hardware power reset by holding power button 20 seconds and replaced frayed USB-C PD cable.",
    },
    {
        "title": "External keyboard and trackpad lag intermittently over Bluetooth",
        "category": "Laptop & Hardware",
        "priority": "low",
        "status": "resolved",
        "requester_name": "omar.farooq",
        "description": "Input devices stutter for 2-3 seconds while on video calls.",
        "resolution": "Disabled USB 3.0 2.4GHz interference mode and re-paired peripherals on Bluetooth 5.2 low-energy profile.",
    },
    {
        "title": "GET /orders endpoint suffers N+1 queries and 504 timeout",
        "category": "Database & API",
        "priority": "critical",
        "status": "resolved",
        "requester_name": "vikram.patel",
        "description": "Fetching 200 orders fires 201 SQL queries causing p95 latency above 4 seconds and gateway timeouts.",
        "resolution": "Replaced lazy loop queries with SQLAlchemy selectinload eager loading and added composite index on (customer_id, created_at).",
    },
    {
        "title": "SQLite database locked errors under concurrent FastAPI requests",
        "category": "Database & API",
        "priority": "high",
        "status": "resolved",
        "requester_name": "hannah.park",
        "description": "Parallel POST requests fail with OperationalError: database is locked.",
        "resolution": "Enabled SQLite WAL mode (PRAGMA journal_mode=WAL), configured busy_timeout=5000, and converted routes to async aiosqlite.",
    },
    {
        "title": "PostgreSQL connection pool exhausted during morning traffic spike",
        "category": "Database & API",
        "priority": "critical",
        "status": "resolved",
        "requester_name": "kevin.brooks",
        "description": "API logs QueuePool limit of size 5 overflow 10 reached, connection timed out.",
        "resolution": "Increased SQLAlchemy pool_size=20, max_overflow=10, enabled pool_pre_ping=True, and fixed unclosed session context in worker.",
    },
    {
        "title": "Alembic migration fails with duplicate column on staging DB",
        "category": "Database & API",
        "priority": "medium",
        "status": "resolved",
        "requester_name": "sophia.martinez",
        "description": "Deploying release v2.4 failed because due_date column already existed from manual hotfix.",
        "resolution": "Stamped staging alembic_version after schema diff audit and added idempotent column check guard in migration script.",
    },
    {
        "title": "Password reset notification emails never arrive in Outlook",
        "category": "Email & Collaboration",
        "priority": "high",
        "status": "resolved",
        "requester_name": "arjun.menon",
        "description": "Users click Forgot Password but transactional SMTP emails are missing from inbox and junk.",
        "resolution": "Fixed expired SendGrid SPF/DKIM DNS TXT record and rotated SMTP relay API credential in environment config.",
    },
    {
        "title": "Calendar meeting invites from external partners blocked as spam",
        "category": "Email & Collaboration",
        "priority": "medium",
        "status": "resolved",
        "requester_name": "claire.dubois",
        "description": "Client ICS invites are quarantined by mail gateway DMARC policy.",
        "resolution": "Added verified partner domain to Exchange transport allowlist with strict DKIM signature verification.",
    },
    {
        "title": "Slack ticket webhook posts duplicate alerts on status update",
        "category": "Email & Collaboration",
        "priority": "low",
        "status": "resolved",
        "requester_name": "tarun.gupta",
        "description": "Every ticket comment triggers two identical Slack channel messages.",
        "resolution": "Removed legacy webhook listener from worker queue and enforced idempotency key deduplication on event ID.",
    },
    {
        "title": "Shared mailbox permissions missing after department transfer",
        "category": "Email & Collaboration",
        "priority": "medium",
        "status": "resolved",
        "requester_name": "nina.patel",
        "description": "Transferred agent cannot view support-escalation@company.com shared inbox.",
        "resolution": "Added user to AD security group SG-Support-SharedMailbox and forced Outlook autodiscover cache refresh.",
    },
    {
        "title": "JetBrains IntelliJ license seat activation quota exceeded",
        "category": "Billing & Licensing",
        "priority": "medium",
        "status": "resolved",
        "requester_name": "ethan.wright",
        "description": "New backend engineer sees No available floating license seats in JetBrains Toolbox.",
        "resolution": "Reclaimed 6 inactive seats from offboarded contractors in JetBrains Account portal and assigned new seat.",
    },
    {
        "title": "Cursor Pro team seat missing after onboarding approval",
        "category": "Billing & Licensing",
        "priority": "low",
        "status": "resolved",
        "requester_name": "zoe.adams",
        "description": "Approved AI IDE license invite link returned expired token.",
        "resolution": "Re-issued organization SSO seat invite from Cursor Team Admin dashboard and verified seat assignment.",
    },
    {
        "title": "Docker container killed with exit code 137 OOM during build",
        "category": "CI/CD & Docker",
        "priority": "high",
        "status": "resolved",
        "requester_name": "liam.oconnor",
        "description": "Frontend Vite production bundle crashes in GitHub Actions runner due to out-of-memory.",
        "resolution": "Set NODE_OPTIONS=--max-old-space-size=4096 in workflow, enabled multi-stage Docker build, and pruned dev dependencies.",
    },
    {
        "title": "GitHub Actions deploy step fails with missing environment variable",
        "category": "CI/CD & Docker",
        "priority": "high",
        "status": "resolved",
        "requester_name": "maya.sharma",
        "description": "Backend container crashes at startup with KeyError: DATABASE_URL after merge.",
        "resolution": "Added startup config validation in FastAPI lifespan and mapped DATABASE_URL secret in GitHub deployment environment.",
    },
]

OPEN_TICKETS: list[dict[str, str]] = [
    {
        "title": "Cannot reach internal corporate tools over VPN from home",
        "category": "VPN & Network",
        "priority": "high",
        "status": "open",
        "requester_name": "kiran.reddy",
        "description": "AnyConnect shows certificate expiration warning and fails to resolve internal Jira URLs remotely.",
    },
    {
        "title": "Analytics dashboard API times out when loading order history",
        "category": "Database & API",
        "priority": "critical",
        "status": "in_progress",
        "requester_name": "sneha.kapoor",
        "description": "Loading 150 records takes over 4 seconds and triggers 504 gateway timeout in browser DevTools.",
    },
    {
        "title": "MacBook overheating with fast battery drain on video calls",
        "category": "Laptop & Hardware",
        "priority": "medium",
        "status": "open",
        "requester_name": "dev.malhotra",
        "description": "Laptop fan spins loudly and battery loses 70% charge in one hour while dual monitor dock is attached.",
    },
    {
        "title": "Password reset email link missing and SSO returns 401",
        "category": "Auth & SSO",
        "priority": "high",
        "status": "open",
        "requester_name": "olivia.grant",
        "description": "After changing phone, authenticator codes fail and password recovery emails never arrive in Outlook.",
    },
]


async def seed_initial_data(db: AsyncSession) -> None:
    """Populate realistic users, 24 resolved KB tickets, 4 open tickets, and comments."""
    existing_count = (await db.execute(select(func.count(Ticket.id)))).scalar_one()
    if existing_count > 0:
        await knowledge_base.sync_resolved_tickets(db, force=False)
        return

    users = [
        User(
            username="agent",
            email="agent@company.local",
            role="agent",
            password_hash=hash_password("agent123"),
        ),
        User(
            username="employee",
            email="employee@company.local",
            role="employee",
            password_hash=hash_password("employee123"),
        ),
    ]
    db.add_all(users)

    created_tickets: list[Ticket] = []
    for item in [*RESOLVED_KB_TICKETS, *OPEN_TICKETS]:
        ticket = Ticket(
            title=item["title"],
            description=item["description"],
            category=item["category"],
            priority=item["priority"],
            status=item["status"],
            requester_name=item["requester_name"],
            resolution=item.get("resolution"),
        )
        db.add(ticket)
        created_tickets.append(ticket)

    await db.flush()

    comments: list[Comment] = []
    for idx, ticket in enumerate(created_tickets, start=1):
        comments.append(
            Comment(
                ticket_id=ticket.id,
                author=ticket.requester_name,
                body=f"Initial report logged for ticket #{idx}: {ticket.title[:60]}.",
            )
        )
        if ticket.status == "resolved":
            comments.append(
                Comment(
                    ticket_id=ticket.id,
                    author="support.agent",
                    body=f"Verified fix applied: {ticket.resolution}",
                )
            )
    db.add_all(comments)
    await db.commit()

    await knowledge_base.sync_resolved_tickets(db, force=True)
