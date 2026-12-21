"""Session-scoped SQL persistence and serialized demo mutations."""
import os
from threading import RLock

from dotenv import load_dotenv
from sqlalchemy import JSON, Column, ForeignKey, Integer, MetaData, String, Table, create_engine, event

load_dotenv()
engine = create_engine(os.getenv("REKHA_DATABASE", "sqlite:///./rekha.sqlite"))
if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

schema = MetaData()
sessions = Table("sessions", schema, Column("id", String(40), primary_key=True),
                 Column("expires", String(40), nullable=False),
                 Column("data", JSON, nullable=False))
members = Table("role_memberships", schema, Column("digest", String(64), primary_key=True),
                Column("session_id", ForeignKey("sessions.id", ondelete="CASCADE"), index=True),
                Column("role", String(12), nullable=False))
invitations = Table("invitations", schema, Column("digest", String(64), primary_key=True),
                    Column("session_id", ForeignKey("sessions.id", ondelete="CASCADE"), index=True),
                    Column("expires", String(40), nullable=False))
lock = RLock()


def scoped(name):
    return Table(name, schema,
                 Column("session_id", ForeignKey("sessions.id", ondelete="CASCADE"), primary_key=True),
                 Column("id", String(90), primary_key=True),
                 Column("data", JSON, nullable=False))


events = scoped("events")
cases = scoped("risk_cases")
snapshots = scoped("risk_snapshots")
profiles = scoped("behaviour_profiles")
transactions = scoped("transactions")
recommendations = scoped("recommendations")
decisions = scoped("review_decisions")
receipts = scoped("idempotency_keys")
updates = Table("live_updates", schema,
                Column("session_id", ForeignKey("sessions.id", ondelete="CASCADE"), primary_key=True),
                Column("sequence", Integer, primary_key=True), Column("audience", String(12)),
                Column("data", JSON, nullable=False))
schema.create_all(engine)

