"""Runs the real migrations on a throwaway Postgres container."""

from pathlib import Path
from uuid import uuid4

import docker
import psycopg
import pytest
from psycopg import errors, sql
from testcontainers.postgres import PostgresContainer

pytestmark = pytest.mark.db

STUB = Path(__file__).with_name("supabase_stub.sql")
MIGRATIONS = sorted((Path(__file__).parents[1] / "supabase" / "migrations").glob("*.sql"))

RPC_CALLS = {
    "sync_profile": "select sync_profile(%(user)s, 'x@example.com')",
    "redeem_coupon": "select redeem_coupon(%(user)s, 'SID_DRDROID')",
    "grant_payment_credits": "select grant_payment_credits(%(user)s, 'cs_1', null, 500, 'usd', 999)",
}


@pytest.fixture(scope="module")
def server():
    try:
        docker.from_env(timeout=5).ping()
    except Exception:
        pytest.skip("Docker is not running")
    with PostgresContainer("postgres:16-alpine", driver=None) as container:
        url = container.get_connection_url()
        # Roles are server-wide, so the stub runs once and tests copy this template.
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute("create database stub")
        with psycopg.connect(url, dbname="stub", autocommit=True) as conn:
            conn.execute(STUB.read_text())
        yield url


@pytest.fixture
def make_db(server):
    connections = []

    def make(migrations):
        name = f"test_{uuid4().hex}"
        with psycopg.connect(server, autocommit=True) as conn:
            conn.execute(sql.SQL("create database {} template stub").format(sql.Identifier(name)))
        conn = psycopg.connect(server, dbname=name, autocommit=True)
        connections.append(conn)
        for migration in migrations:
            conn.execute(migration.read_text())
        return conn

    yield make
    for conn in connections:
        conn.close()


@pytest.fixture
def db(make_db):
    return make_db(MIGRATIONS)


def new_user(db):
    user = uuid4()
    db.execute("insert into auth.users values (%s)", [user])
    return user


def scalar(db, query, *params):
    return db.execute(query, params).fetchone()[0]


def credits(db, user):
    return scalar(db, "select credits from entitlements where user_id = %s", user)


def ledger(db, user):
    return db.execute(
        "select delta, reason, reference_id from credit_ledger where user_id = %s order by reference_id", [user]
    ).fetchall()


def pay(db, user, session_id):
    return scalar(db, "select grant_payment_credits(%s, %s, 'cus_1', 500, 'usd', 5)", user, session_id)


def redeem(db, user, code="SID_DRDROID"):
    return scalar(db, "select redeem_coupon(%s, %s)", user, code)


def test_sync_profile_creates_inactive_entitlement(db):
    user = new_user(db)

    db.execute("select sync_profile(%s, 'a@example.com')", [user])

    row = db.execute("select credits, status from entitlements where user_id = %s", [user]).fetchone()
    assert row == (0, "inactive")


def test_sync_profile_updates_email_and_keeps_credits(db):
    user = new_user(db)
    db.execute("select sync_profile(%s, 'old@example.com')", [user])
    redeem(db, user)

    db.execute("select sync_profile(%s, 'new@example.com')", [user])

    assert credits(db, user) == 5
    assert scalar(db, "select email from profiles where user_id = %s", user) == "new@example.com"


def test_coupon_grants_credits_once(db):
    user = new_user(db)

    assert redeem(db, user) == {"credits": 5, "status": "active"}
    with pytest.raises(errors.RaiseException, match="coupon_already_redeemed"):
        redeem(db, user)

    assert credits(db, user) == 5
    assert ledger(db, user) == [(5, "coupon", "SID_DRDROID")]


def test_coupon_can_be_used_by_each_user(db):
    first, second = new_user(db), new_user(db)
    redeem(db, first)
    redeem(db, second)

    assert (credits(db, first), credits(db, second)) == (5, 5)


def test_unknown_or_inactive_coupon_is_rejected(db):
    user = new_user(db)
    db.execute("insert into coupons (code, credits, active) values ('EXPIRED', 5, false)")

    for code in ("NOPE", "EXPIRED"):
        with pytest.raises(errors.RaiseException, match="invalid_coupon"):
            redeem(db, user, code)

    assert ledger(db, user) == []


def test_repeated_payment_webhook_grants_credits_once(db):
    user = new_user(db)

    assert pay(db, user, "cs_1") == {"credits": 5, "status": "active"}
    assert pay(db, user, "cs_1") == {"credits": 0, "status": "already_processed"}

    assert credits(db, user) == 5
    assert ledger(db, user) == [(5, "stripe_payment", "cs_1")]


def test_payments_and_coupon_add_up(db):
    user = new_user(db)
    redeem(db, user)
    pay(db, user, "cs_1")
    pay(db, user, "cs_2")

    assert credits(db, user) == 15
    assert scalar(db, "select sum(delta) from credit_ledger where user_id = %s", user) == 15


@pytest.mark.parametrize(
    "table", ["profiles", "entitlements", "coupon_redemptions", "payments", "credit_ledger"]
)
def test_users_read_only_their_own_rows(db, table):
    me, other = new_user(db), new_user(db)
    for user in (me, other):
        db.execute("select sync_profile(%s, 'a@example.com')", [user])
        redeem(db, user)
        pay(db, user, f"cs_{user}")
    query = sql.SQL("select distinct user_id from {}").format(sql.Identifier(table))

    db.execute("set role authenticated")
    db.execute("select set_config('request.jwt.claim.sub', %s, false)", [str(me)])
    assert db.execute(query).fetchall() == [(me,)]

    db.execute("select set_config('request.jwt.claim.sub', '', false)")
    db.execute("set role anon")
    assert db.execute(query).fetchall() == []


def test_users_cannot_edit_their_credits(db):
    user = new_user(db)
    redeem(db, user)

    db.execute("set role authenticated")
    db.execute("select set_config('request.jwt.claim.sub', %s, false)", [str(user)])
    db.execute("update entitlements set credits = 999")
    with pytest.raises(errors.InsufficientPrivilege):
        db.execute("insert into credit_ledger (user_id, delta, reason) values (%s, 999, 'x')", [user])

    db.execute("reset role")
    assert credits(db, user) == 5


@pytest.mark.parametrize("function", RPC_CALLS)
@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_clients_cannot_call_credit_functions(db, role, function):
    user = new_user(db)
    db.execute(sql.SQL("set role {}").format(sql.Identifier(role)))

    with pytest.raises(errors.InsufficientPrivilege, match="permission denied for function"):
        db.execute(RPC_CALLS[function], {"user": user})


@pytest.mark.parametrize("function", RPC_CALLS)
def test_backend_can_call_credit_functions(db, function):
    user = new_user(db)
    db.execute("set role service_role")

    db.execute(RPC_CALLS[function], {"user": user})


def test_first_migration_alone_lets_anyone_grant_credits(make_db):
    """Documents why 0002 exists, and shows the stub reproduces Supabase's default grants."""
    db = make_db(MIGRATIONS[:1])
    user = new_user(db)

    db.execute("set role anon")
    db.execute(RPC_CALLS["grant_payment_credits"], {"user": user})

    db.execute("reset role")
    assert credits(db, user) == 999


def new_thread(db, user):
    return scalar(
        db, "insert into threads (user_id, title, provider, model) values (%s, 't', 'groq', 'm') returning id", user
    )


def add_message(db, user, thread):
    db.execute("insert into messages (thread_id, user_id, role, content) values (%s, %s, 'user', 'hi')", [thread, user])


def act_as(db, user):
    db.execute("set role authenticated")
    db.execute("select set_config('request.jwt.claim.sub', %s, false)", [str(user)])


def test_threads_and_messages_are_private(db):
    me, other = new_user(db), new_user(db)
    for user in (me, other):
        add_message(db, user, new_thread(db, user))

    act_as(db, me)

    assert db.execute("select user_id from threads").fetchall() == [(me,)]
    assert db.execute("select user_id from messages").fetchall() == [(me,)]


def test_message_cannot_be_added_to_another_users_thread(db):
    me, other = new_user(db), new_user(db)

    with pytest.raises(errors.ForeignKeyViolation):
        add_message(db, me, new_thread(db, other))


def test_deleting_a_thread_deletes_its_messages(db):
    user = new_user(db)
    thread = new_thread(db, user)
    add_message(db, user, thread)

    db.execute("delete from threads where id = %s", [thread])

    assert scalar(db, "select count(*) from messages") == 0


def test_provider_keys_are_hidden_from_clients(db):
    user = new_user(db)
    db.execute(
        "insert into provider_keys (user_id, provider, base_url, model, encrypted_key, key_hint)"
        " values (%s, 'groq', 'u', 'm', 'c', 'h')",
        [user],
    )

    act_as(db, user)

    assert db.execute("select * from provider_keys").fetchall() == []
