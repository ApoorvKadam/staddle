"""The work record: one item for each thing staff have to do, drawn from the records that already say so.

Staff work lives in several places (a collections task, a renting task, an overlock that is due, a rental not finished, a gate code
not confirmed, a unit waiting for its old code to go). `conditions` reads each of them off the books as it stands and gives every
one a stable key, so a condition is one item however often it is read. Nothing old is rewritten and nothing is invented: an item
is a reading of a record that exists.

An item closes only when its completion check reads true on the record it is about (the overlock is lifted, the plan is decided, the
code is read back). Acknowledging is not finishing. Where no record can show the work (a call made, a promise judged), staff finish
the item by saying what they checked, and the item says it was staff attested. If the problem comes back the same item reopens.

Sources: collections, overlock, reservation, rental, refund, access, turnover, walk (what staff saw on the floor against the records), maintenance,
and protection (policy evidence to review or lapsing, a plan charge nothing covers, a disputed plan charge, a plan still active after move-out).

Events (all in the copy's own stream): work.opened, work.closed, work.reopened, work.changed, work.cleared written by `sweep`, and work.assigned, work.acknowledged,
work.started, work.noted, work.attested written by a staff command through the gate (`run`). The books and renting ignore them."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, timedelta

from . import delinquency as col
from . import auction, leads, liens, protection, reconcile, renting, shop
from .billing import Ledger
from .books import PROTECTION, Books, local
from .evidence import clock, day, money
from .gate import STAFF_ROLES, WHO, WORK_SCOPE, Decision
from .store import Store

CLOSED = ("done", "cancelled")                  # the other states: open, assigned, in progress, waiting for evidence, blocked, reopened
FRONT, OFFICE = "front_desk", col.OWNER_ROLE
NOTE_MAX = 300
# collections: what each kind of task is called on the page, how it ends, and whether a record can show that it ended. The kinds
# that name a plan, a payment in flight or a promise read the record; the rest (a call back, a lien file, the sale money) end when staff say.
WORDS = {"plan breached": "Payment plan breached", "plan needs staff": "Payment plan needs a decision",
         "returned payment needs staff": "Returned payment not applied", "payment uncertain": "Payment waiting for the card processor",
         "call back": "Promise to pay missed: call back", "exemption ended": "Exemption ended"}
CLOSES = {"breached": "Staff reinstate or end the plan.", "review": "Staff decide the plan.",
          "short": "The held or closed charge is settled, or staff say they decided.", "uncertain": "The card processor answers.",
          "callback": "The promised payment arrives, or staff say they called."}
CHECKED = ("breached", "review", "short", "uncertain", "callback")     # a record shows these end
ATTESTED = ("short", "callback")                                       # and staff may also say so where the record cannot


@dataclass
class Cond:
    """One thing that needs doing, read off the books now."""
    key: str                        # the source condition, stable for as long as it is the same condition
    source: str                     # collections, overlock, reservation, rental, refund, access, turnover
    ref: str                        # the record it is about
    kind: str
    what: str                       # the headline in words
    why: str
    closes: str                     # what closes it, in words
    role: str
    due: date
    tone: str = "plain"
    unit: str | None = None
    tenant: str | None = None
    lease: str | None = None
    waits: bool = False             # the work is out of staff's hands for now (a processor, a move-in day, a renter's hold)
    blocked: bool = False           # a hold stops the work until it is settled
    attest: bool = False            # staff may finish it by saying what they checked
    closed_by: str = "The record no longer shows it."
    stale_through: str | None = None    # a staff word said on or before this day (ISO) does not hold the item: the condition became a new problem that day


def _dated(d: date, year: int) -> str:
    return day(d) if d.year == year else f"{day(d)}, {d.year}"


# a rental's payment, as the page and the queue both read it ------------------------------------------------------------------
def pay_state(rent: renting.Rent, r) -> str:
    """Where a rental's payment stands: paid, waiting for the card processor, returned by the bank (every payment it had came back),
    declined (the last attempt), or not paid yet."""
    if rent.paid(r):
        return "paid"
    if rent.uncertain(r):
        return "waiting"
    if r.payments:
        return "returned"
    return "declined" if r.pay_ops and "declined" in (rent.ops[r.pay_ops[-1]].result or {}) else "unpaid"


def move_in(rent: renting.Rent, r, now: datetime) -> date | None:
    """The day a paid and signed rental that has not started is waiting for, when that day has not come; else None."""
    if not r.quote:
        return None
    start = date.fromisoformat(r.quote["start"])
    return start if r.state in renting.WAITING and r.accepted and pay_state(rent, r) == "paid" and start > local(now).date() else None


def stage(rent: renting.Rent, r, now: datetime) -> str:
    """Where a rental that has not started stands, in one sentence: its payment and its agreement."""
    pay = pay_state(rent, r)
    if move_in(rent, r, now):
        return "Waiting for the move-in day"
    if pay == "paid" and r.accepted:
        return "Paid and accepted, but the rental has not started"
    words = {"paid": "paid", "waiting": "payment waiting for the card processor", "returned": "payment returned by the bank",
             "declined": "card declined", "unpaid": "not paid yet"}[pay]
    text = f"{words}, agreement {'accepted' if r.accepted else 'not accepted'}"
    return text[:1].upper() + text[1:]


# the conditions ------------------------------------------------------------------------------------------------------------
def _collections(b: Books, today: date) -> list[Cond]:
    st, out = col.state(b), []
    for t in st.tasks.values():
        head, _, rest = t.ref.partition(":")
        sub = rest.split(":")[0]
        plan = st.plans.get(sub) if head in ("breached", "review", "short", "uncertain") else None
        blocked = waits = False
        if head == "breached":
            live = plan is not None and plan.state == "breached"
        elif head == "review":
            live = plan is not None and plan.state == "review"
        elif head == "short":
            live = plan is not None and plan.state in col.OPEN_PLAN and any(b.held(c["charge"]) or b.charges[c["charge"]].closed for c in plan.covered)
            blocked = True
        elif head == "uncertain":
            live, waits = col.unsettled(b, t.tenant), True
        elif head == "callback":
            promise = st.promises.get(sub)
            live = promise is None or col.promise_paid(b, promise) < promise.cents
        else:
            live = True                     # no record shows it: it ends when staff say, as an acknowledgement always did
        attest = head not in CHECKED or head in ATTESTED
        if (t.acknowledged and attest) or not live:         # an old acknowledgement is staff saying so, where no record can
            continue
        lease = plan.covered[0]["lease"] if plan and plan.covered else None
        out.append(Cond(f"collections:{t.ref}", "collections", t.id, t.kind, WORDS.get(t.kind, t.kind[:1].upper() + t.kind[1:]),
                        t.why[:1].upper() + t.why[1:], CLOSES.get(head, "Staff say what they checked."), t.owner, t.due, "act",
                        b.leases[lease].unit if lease else None, t.tenant, lease, waits, blocked, attest,
                        "Staff decided the plan." if head in ("breached", "review") else "The record shows it settled."))
    return out


def _overlocks(b: Books, now: datetime, today: date) -> list[Cond]:
    st, out = col.state(b), []
    days = (st.schedule or {}).get("overlock_days")
    for x in b.leases.values():
        if x.ended is not None:
            continue
        late = col.days_past_due(b, x.id, now)
        if st.overlocks.get(x.id):
            if late is None and col.enforcement_hold(b, x.id, "overlock", now) is None:
                out.append(Cond(f"overlock:{x.id}", "overlock", x.id, "lift overlock", "Overlock can come off",
                                f"{b.tenants[x.tenant].name} has paid what was past due, so the overlock on unit {x.unit} can come off. "
                                "Staff take the lock off, then record it.", "The overlock is lifted on the unit.", OFFICE, today, "act",
                                x.unit, x.tenant, x.id))
        elif (step := col.step_state(b, x.id, "overlock", now))[0] == "eligible":
            out.append(Cond(f"overlock:{x.id}", "overlock", x.id, "overlock", "Overlock due", step[1][:1].upper() + step[1][1:],
                            "The overlock is recorded on the unit.", OFFICE, date.fromordinal(today.toordinal() - (late - days)), "act",
                            x.unit, x.tenant, x.id))
    return out

def _lien_steps(b: Books, now: datetime, today: date) -> list[Cond]:
    """A unit due for lien eligibility on the owner's schedule, then its lien file to open: the same checks the tenant page's two
    buttons pass, so Today and Collections never disagree on who is ready for a lien."""
    st, out = col.state(b), []
    for x in b.leases.values():
        where, why = col.step_state(b, x.id, "lien", now)
        if where == "eligible":
            late = col.days_past_due(b, x.id, now) - st.schedule["lien_days"]
            out.append(Cond(f"lien:due:{x.id}", "lien", x.id, "lien eligibility", "Lien eligibility due", why[:1].upper() + why[1:],
                            "Lien eligibility is flagged on the unit; flagging opens no lien file and sends no notice.", OFFICE, date.fromordinal(today.toordinal() - late), "act",
                            x.unit, x.tenant, x.id))
        elif where == "recorded" and not liens.active_case(b, x.id) and (due := col.step_state(b, x.id, "lien", now, ignore_recorded=True))[0] == "eligible":
            out.append(Cond(f"lien:open:{x.id}", "lien", x.id, "open lien file", "Lien file to open",
                            f"Flagged lien-eligible, and no lien file is open yet: {due[1]}", "A lien file is opened for the unit.", OFFICE,
                            local(st.liens[x.id]["at"]).date(), "act", x.unit, x.tenant, x.id))
    return out


def _renting(b: Books, rent: renting.Rent, now: datetime, today: date) -> list[Cond]:
    out, year = [], today.year
    why: dict[str, list[str]] = {}
    for t in rent.tasks.values():
        if t.open and t.kind in ("payment", "hold", "activation", "refund"):
            why.setdefault(t.about, []).append(t.reason)
    for r in rent.reservations.values():
        if rent.holder(r.unit, now) == ("reservation", r.id):
            needs = local(r.expires_at).date() <= today
            out.append(Cond(f"reservation:{r.id}", "reservation", r.id, "reservation held", "Reservation held",
                            f"Held until {clock(r.expires_at)}; the unit is released if no rental starts by then.",
                            "A rental starts from the hold, or the hold ends.", FRONT, local(r.expires_at).date(), "plain",
                            r.unit, r.tenant, None, not needs))
    for r in rent.rentals.values():
        if r.state in renting.WAITING and rent.holder(r.unit, now) == ("rental", r.id):
            where, day_in = stage(rent, r, now), move_in(rent, r, now)
            ends = (f"The hold on the unit ends {clock(r.expires_at)}." if now < r.expires_at else
                    f"The hold time ended {clock(r.expires_at)}; the unit stays held while a payment is waiting or paid for.")
            needs = not day_in and not (now < r.expires_at <= now + renting.CHECKOUT) and (
                pay_state(rent, r) in ("paid", "returned", "declined") or local(r.expires_at).date() <= today)
            out.append(Cond(f"rental:{r.id}", "rental", r.id, "rental not finished", where,
                            f"Paid and signed; the rental starts on its move-in day, {_dated(day_in, year)}." if day_in else " ".join(why.get(r.id, [])) or ends,
                            "The rental starts, or it is cancelled and any payment refunded.", FRONT, local(r.expires_at).date(),
                            "act" if where.startswith(("Card declined", "Payment returned", "Paid and accepted")) else "wait",
                            r.unit, r.tenant, r.lease, not needs))
    for t in rent.tasks.values():
        r = rent.rentals.get(t.about)
        if t.open and t.kind == "refund" and r is not None:
            out.append(Cond(f"refund:{t.about}:{t.key or ''}", "refund", r.id, "refund to make",
                            "Cancelled after payment, refund to make" if r.state == "cancelled" else "Moved out, refund to make", t.reason,
                            "The refund is confirmed paid.", t.role, t.due, "act", r.unit, r.tenant, r.lease,
                            closed_by="The refund was confirmed."))
        a = rent.access.get(t.about)
        r = rent.rentals.get(a.rental if a else t.about)
        if t.open and t.kind == "access" and r is not None and r.state in ("active", "ending"):
            out.append(Cond(f"access:{t.about}", "access", r.id, "gate code not confirmed", "Gate code not confirmed", t.reason,
                            "The code is read back from the access system.", t.role, t.due, "act", r.unit, r.tenant, r.lease))
    for r in rent.rentals.values():
        if r.state == "ended" and rent.holder(r.unit, now) == ("rental", r.id):
            m = rent.moveouts.get(r.moveout or "")
            what = f"Moved out {_dated(m.on, year)}" if m else "Moved to another unit"
            if r.access is None:            # from before Staddle: its old code is not on record, so staff check the gate system
                task = next((t for t in rent.tasks.values() if t.open and t.kind == "clearance" and t.about == r.id), None)
                text, tone = (task.reason if task else "The gate code from before Staddle is not on record; staff check the gate system before the unit is rented again."), "act"
                closes = "Staff confirm the old gate code is gone."
            else:
                a = rent.access[r.access]
                task = next((t for t in rent.tasks.values() if t.open and t.kind == "revoke" and t.about == a.id), None)
                text = task.reason if task else "The old code is not revoked on the gate system yet, so the unit cannot be rented again."
                tone = "act" if task or a.state == "revocation_failed" else "wait"
                closes = "The old code is revoked on the gate system."
            out.append(Cond(f"turnover:{r.id}", "turnover", r.id, "waiting for old gate code", what, text, closes, task.role if task else FRONT,
                            m.on if m else today, tone, r.unit, r.tenant, r.lease, tone == "wait", closed_by="The old gate code is gone."))
    return out


def _walk(b: Books, rent: renting.Rent, now: datetime) -> list[Cond]:
    """One item for each place what staff saw on the floor disagrees with the records (core/reconcile.py). It reads the records and
    writes none; it closes when a later look or a record change makes them agree, or when staff say what they checked."""
    # the headline is the finding's short kind, as every other item's is; the records that disagree are in its why
    return [Cond(f.key, "walk", f.ref, f.kind, f.kind[:1].upper() + f.kind[1:], f.why, f.closes, f.role, f.due, "act", f.unit, f.tenant_id, f.lease, attest=True,
                 closed_by="A later look found the records agree, or a record changed so they do.") for f in reconcile.compare(b, rent, now)]


def _name(source: str) -> str:
    return source.removeprefix("staff:").removeprefix("person:").replace("_", " ")


def _maintenance(rent: renting.Rent) -> list[Cond]:
    """One item for each work order that is not closed. It closes when the order does, and an order closes only after the staff check."""
    out = []
    for o in rent.floor.orders.values():
        if o.state == "closed":
            continue
        says = {"reported": "Not triaged yet.", "triaged": "Triaged, not assigned yet.", "assigned": f"Assigned to {_name(o.assigned_to or '')}; no work recorded yet.",
                "work recorded": "Work is recorded; staff have not checked it yet.", "staff checked": "Staff checked the work; the order is not closed yet."}[o.state]
        again = " ".join(f"Reported again {clock(r.at)} by {_name(r.by)}: {r.text}" for r in o.reports[1:])
        # the chip is short like every other item's; the problem and where the order stands are in the line below
        out.append(Cond(f"maintenance:{o.id}", "maintenance", o.id, "work order", "Work order open",
                        f"Reported {clock(o.reported)} by {_name(o.reported_by)}: {o.problem} {says}{' ' + again if again else ''}",
                        "The order is closed after staff checked the work.", o.assigned_to if o.assigned_to in STAFF_ROLES else col.OWNER_ROLE,
                        local(o.reported).date(), "act", o.unit, closed_by="The work order was closed after staff checked the work."))
    return out


def _protection(b: Books, today: date) -> list[Cond]:
    """Policy evidence staff have not reviewed, a reviewed policy ending or ended with no renewal reviewed, a plan charge no accepted plan covers
    (the books hold it, so collecting it is refused), a plan charge under a dispute, and a plan still active after its lease ended. Each is read
    off the protection records and closes when they show the work done."""
    st, out = protection.state(b), []

    def about(lease: str) -> dict:
        x = b.leases[lease]
        return {"unit": x.unit, "tenant": x.tenant, "lease": x.id}
    for e in st.evidence.values():
        if e.status not in protection.OPEN_STATES or (e.document is None and protection.document_arrived(st, e)):
            continue            # a statement's request closes when the document uploaded against it passes review
        who, due = b.tenants[e.tenant].name, local(e.recorded_at).date() + timedelta(days=protection.REVIEW_DUE_DAYS)
        if e.document is None:
            what, why = "Policy document needed", (f'{who} said on {day(e.recorded_at)}: "{e.statement}" No document is on file for unit {e.unit}, so there is '
                                                   "nothing to review yet; ask for the policy document.")
            closes = "The document arrives and staff review it, or staff reject the statement."
        else:
            flags = "".join(f" {protection.FLAG_WORDS[f]}" for f in e.flags)
            what ="Policy number looks like a placeholder" if "placeholder number" in e.flags else "Policy to review"
            why = (f"{who} gave a policy document for unit {e.unit} on {day(e.recorded_at)}: {e.carrier}, policy number {e.number}"
                   f"{', ends ' + day(e.expires) if e.expires else ''}. Staff have not reviewed it.{flags}")
            closes = "Staff review the document and record the result."
        out.append(Cond(f"protection:review:{e.id}", "protection", e.id, "policy to review", what, why, closes, FRONT, due, "act", **about(e.lease),
                        closed_by="Staff reviewed the document and recorded the result."))
    for lease in dict.fromkeys(e.lease for e in st.evidence.values()):
        e = protection.last_reviewed(st, lease)
        if e is None or e.expires is None or b.leases[lease].ended is not None:
            continue
        lapsed = e.status == "expired" or e.expires < today
        if lapsed or e.expires <= today + timedelta(days=protection.EXPIRY_WINDOW_DAYS):
            out.append(Cond(f"protection:expiring:{e.id}", "protection", e.id, "policy expiring", "Policy expired" if lapsed else "Policy expires soon",
                            f"{b.tenants[e.tenant].name}'s own policy ({e.carrier}, number {e.number}) {'ended' if lapsed else 'ends'} {day(e.expires)}. Until a "
                            "renewal is reviewed, there is no reviewed policy on file for unit " + e.unit + ".",
                            "A renewal is reviewed, or staff say they asked the tenant.", FRONT, e.expires, "act", **about(lease), attest=True,
                            closed_by="A renewal was reviewed.",
                            stale_through=e.expires.isoformat() if lapsed else None))     # "we asked for a renewal" was about the policy running, not the lapse
    for c in b.charges.values():
        if c.kind == PROTECTION and (why := protection.unsupported(b, c.id)):
            out.append(Cond(f"protection:charge:{c.id}", "protection", c.id, "plan charge without plan", "Plan charge with no plan behind it",
                            f"The {money(c.cents)} protection plan charge due {day(c.due)} on unit {b.leases[c.lease].unit} has nothing behind it: {why}. "
                            "Collecting it is held until staff correct it.", "The charge is corrected, or an accepted plan covers it.", OFFICE, c.due, "act",
                            **about(c.lease), blocked=True, closed_by="The charge was corrected or an accepted plan now covers it."))
    for d in b.disputes.values():
        c = b.charges[d.charge]
        if d.outcome is None and c.kind == PROTECTION:
            out.append(Cond(f"protection:dispute:{d.id}", "protection", d.id, "plan charge disputed", "Plan charge disputed",
                            f'{b.tenants[d.tenant].name} disputes the {money(c.cents)} protection plan charge: "{d.quote}" The charge is held until staff decide.',
                            "Staff decide the dispute.", OFFICE, d.review_by, "act", **about(c.lease), blocked=True, closed_by="Staff decided the dispute."))
    for e in st.enrolments.values():
        x = b.leases[e.lease]
        if e.state == "active" and x.ended is not None:
            out.append(Cond(f"protection:ended-lease:{e.id}", "protection", e.id, "plan active after move-out", "Plan still active after move-out",
                            f"The lease on unit {x.unit} ended {day(x.ended)}, but the protection plan {e.id} is still active, so charges could run on.",
                            "Staff end the plan at the move-out date.", FRONT, x.ended, "act", **about(e.lease), closed_by="The plan was ended."))
    return out


def _lien_evidence(b: Books) -> list[Cond]:
    out = []
    for case in liens.state(b).cases.values():
        if case.closed or not case.copies:
            continue
        ad = next((f for f in liens.findings(b, case) if f.requirement == "the newspaper advertisement"), None)
        if ad and ad.status != "met":
            what = "Publisher affidavit needed" if ad.status == "missing" else "Publisher affidavit needs review"      # nothing to review until one is recorded
            out.append(Cond(f"lien:evidence:{case.id}", "lien", case.id, liens.TASK, what,
                            f"The newspaper advertisement needs verified publisher evidence: {ad.detail}",
                            "The lien file verifies the newspaper advertisement.", OFFICE, local(case.opened_at).date(), "act",
                            case.unit, case.tenant, case.lease, closed_by="The lien file verifies the newspaper advertisement."))
    return out


# an open lien file's next step while it waits on staff, in the file page's words: the address, the notice copy, the records the
# packet lists, a manager's approval, the listing. A held, listed, sold or changed file, the newspaper proof and legal stops are left
# to their own rows, so each file shows one row for what staff do next
LIEN_FILE_KINDS = ("lien address", "lien notice copy", "lien records", "lien approval", "lien listing")


def _lien_files(b: Books, now: datetime) -> list[Cond]:
    out = []
    for case in liens.state(b).cases.values():
        where, _ = liens.case_state(b, case, now)
        # the gate refuses every file step while the unit is not due on the owner's schedule now, so no row asks for one
        if where not in ("review", "evidence incomplete", "packet assembled", "approved") or \
                col.step_state(b, case.lease, "lien", now, ignore_recorded=True)[0] != "eligible":
            continue
        if where == "review" and not case.addresses:
            step = ("lien address", "Lien address to record", f"The lien file on unit {case.unit} is open. Record the written address from the "
                    "signed agreement or a written change of address; the notice copy comes next.", "A written address is on the lien file.")
        elif where == "review":
            step = ("lien notice copy", "Lien notice copy to prepare", "The written address is on file; the notice copy has not been prepared yet.",
                    "A notice copy is prepared on the lien file.")
        elif where == "evidence incomplete":
            gaps = [f.requirement for f in liens.findings(b, case) if f.status != "met" and f.requirement != "the newspaper advertisement"]
            if not gaps:
                continue
            step = ("lien records", "Lien records to add", "The packet still needs: " + ", ".join(gaps) + ".",
                    "Every record the packet lists is on the lien file.")
        elif where == "packet assembled":
            step = ("lien approval", "Lien file to approve", "Every record the packet lists is on the file; a manager approves it as it stands.",
                    "A manager approves the lien file.")
        elif where == "approved" and not auction.listed_ever(auction.auction_of(b, case)) and auction.forward_refusal(b, case, now) is None:
            step = ("lien listing", "Lien file to list", "A manager approved the file as it stands; staff list the unit on the auction platform from the file.",
                    "The unit is listed on the auction platform.")
        else:
            continue
        kind, what, why, closes = step
        role = liens.APPROVER.removeprefix("staff:") if kind == "lien approval" else OFFICE      # only a manager approves a file
        out.append(Cond(f"lien:file:{case.id}:{kind.split()[-1]}", "lien", case.id, kind, what, why, closes, role,
                        local(case.opened_at).date(), "act", case.unit, case.tenant, case.lease, closed_by=closes))
    return out


def _legal_stops(b: Books) -> list[Cond]:
    out = []
    for stop in liens.state(b).stops.values():
        if stop["resolved"]:
            continue
        lease = b.leases[stop["lease"]]
        out.append(Cond(f"lien:stop:{stop['id']}", "lien stop", stop["id"], "legal stop counsel review",
                        "Legal stop: counsel review", f"{liens.STOP_WORDS[stop['kind']]}: {stop['detail']}",
                        "The legal stop is lifted on record after counsel review.", OFFICE, local(stop["at"]).date(), "act",
                        lease.unit, stop["tenant"], lease.id, blocked=True, closed_by="The legal stop was lifted on record."))
    return out


def _leads(b: Books, rent: renting.Rent, now: datetime) -> list[Cond]:
    out = []
    for lead in leads.state(b).records.values():
        proof = leads.conversion_evidence(b, rent, lead)
        if lead.status == "converted" and not proof:
            out.append(Cond(f"lead:{lead.id}:missing-proof", "lead", lead.id, "conversion needs review", "Conversion needs review",
                            f"{lead.name} is marked converted, but a signed rental and verified payment are not both on record.",
                            "Staff check the rental and payment.", FRONT, local(now).date(), "act"))
        elif proof and lead.status not in ("converted", "duplicate", "unqualified"):
            out.append(Cond(f"lead:{lead.id}:rented", "lead", lead.id, "rental needs review", "Inquiry has a rental",
                            f"{lead.name} has a signed rental and verified payment.", "Record the conversion.", FRONT, local(now).date(), "act"))
        else:
            if lead.status not in ("converted", "duplicate", "unqualified") and any((lead.phone and leads.normal_phone(tenant.phone) == lead.phone) or (lead.email and getattr(tenant, "email", "").strip().lower() == lead.email) for tenant in b.tenants.values()):
                out.append(Cond(f"lead:{lead.id}:rented", "lead", lead.id, "rental needs review", "Inquiry has a rental",
                                f"{lead.name} may match " + ("one of several renters who share this contact." if len(leads.matching_renters(b, lead)) > 1 else "an existing renter."), "Confirm the match on the inquiry.", FRONT, local(now).date(), "act"))
            for reservation in rent.reservations.values():
                tenant = b.tenants.get(reservation.tenant)
                matched = tenant and ((lead.phone and leads.normal_phone(tenant.phone) == lead.phone) or
                                      (lead.email and getattr(tenant, "email", "").strip().lower() == lead.email))
                reminder = f"reservation reminder {reservation.id}"
                if matched and lead.status not in ("converted", "unqualified", "duplicate") and reservation.state in ("held", "awaiting_checkout", "confirmed") and reservation.expires_at > now and local(now).date() == reservation.start - timedelta(days=1) and reminder not in lead.completed:
                    out.append(Cond(f"lead:{lead.id}:{reminder}", "lead", lead.id, "reservation reminder", "Move-in reminder due",
                                    f"The reserved unit is due for move-in tomorrow for {lead.name}.", "Record the reminder.", FRONT, local(now).date(), "act"))
            due = leads.due(lead, now)
            for step, when in [max(due, key=lambda item: item[1])] if due else []:
                label = {"first contact": "First contact due", "escalation": "Escalation due"}.get(step, "Follow-up due")
                words = lead.words.strip()
                tried = sum(h["kind"] == "contacted" for h in lead.history)
                why = (f"{lead.source.capitalize()} on {day(lead.arrived)}" + (f" about a {lead.size}" if lead.size else "")
                       + (f': "{words}"' + ("" if words[-1] in ".?!" else ".") if words else ".")
                       + (f" {tried} contact attempt{'s' if tried > 1 else ''} recorded." if tried else " No contact recorded yet."))
                out.append(Cond(f"lead:{lead.id}:{step}", "lead", lead.id, step, label, why, "Record the contact attempt.", FRONT, local(when).date(), "act"))
    return out


def _shop(b: Books) -> list[Cond]:
    st = shop.state(b)
    out = []
    if st.checks and st.checks[-1]['differences']:
        check = st.checks[-1]
        since = check['day']
        for prior in reversed(st.checks[:-1]):
            if not prior['differences']:
                break
            since = prior['day']
        out.append(Cond("shop:check", "shop", since, "shop reconciliation", "Shop records need review",
                        "; ".join(check['differences']) + ".", "Staff resolve the differences in the shop records.",
                        OFFICE, date.fromisoformat(since), "act"))
    for quote, payment in st.payments.items():
        if quote in st.cancelled or quote in st.write_offs:
            continue
        # a retry that has not been answered keeps the same item, waiting: the money is not recovered until the retry comes in or staff settle it
        retry = bool(st.attempts.get(quote)) and payment['status'] in ('open', 'processing') and not payment.get('problem')
        if payment['status'] in ('returned', 'failed') or (payment.get('problem') and payment['status'] in ('open', 'processing')) or retry:
            description = {'returned': 'was returned', 'failed': 'failed'}.get(payment['status'], 'is not confirmed after the processor refused a request')
            if retry:
                description = 'was tried again and the card processor has not answered yet'
            q = st.quotes[quote]
            out.append(Cond(f"shop:payment:{quote}", "shop", quote, "shop payment needs review", "Shop payment needs review",
                            f"The shop payment for {q['quantity']} {q['product']} {description}; staff need to settle the money and any handover.",
                            "A new payment is collected, the unpaid sale is cancelled, or the lost payment is written off.",
                            OFFICE, local(payment['at']).date(), "wait" if retry else "act", waits=retry))
    for quote, a in st.refunds_owed():
        q = st.quotes[quote]
        if quote in st.cancelled:
            why = (f"A card payment of {money(a['cents'])} for {q['quantity']} {q['product']} came in after the sale was cancelled. "
                   "No sale was posted for it, so the money is owed back to the buyer.")
        elif quote in st.write_offs:
            why = (f"A card payment of {money(a['cents'])} for {q['quantity']} {q['product']} came in after the sale's payment was written off. "
                   "The money is owed back to the buyer.")
        else:           # an attempt a newer one replaced: the sale stands on the other payment, so this is an extra charge
            why = (f"A card payment of {money(a['cents'])} for {q['quantity']} {q['product']} came in on an earlier attempt that a newer payment "
                   "had replaced. It is an extra charge and is owed back to the buyer.")
        out.append(Cond(f"shop:refund:{quote}:{a['key']}", "shop", quote, "shop refund owed", "Shop payment owed back", why,
                        "The refund is recorded.", OFFICE, local(a['at']).date(), "act"))
    for c in st.counts.values():
        # only a record settles a count: its difference is posted to stock, or a recount was asked for and a newer count of the product exists
        if c['variance'] and not any(m['kind'] == 'count variance' and m.get('reference') == c['id'] for m in st.moves) and not st.superseded(c['id']):
            out.append(Cond(f"shop:count:{c['id']}", "shop", c['id'], "stock count variance", "Stock count needs review",
                            f"{c['product']}: book quantity {c['book']}, counted {c['counted']}, difference {c['variance']}.",
                            "The difference is posted to stock after review, or a recount is asked for and a new count is recorded.",
                            OFFICE, local(c['at']).date() + timedelta(days=2), "act"))
    return out



def _street_rates(b: Books) -> list[Cond]:
    return [Cond(f"street-rate:{stop['id']}", "street_rate", stop["id"], "rate proposal stopped",
                 f"Review the {stop['size']} rate proposal", stop["reason"],
                 "Staff review the reason and record what they checked.", OFFICE,
                 local(stop["at"]).date(), "act", attest=True)
            for stop in b.street_rate_stops.values()]

def conditions(b: Books, rent: renting.Rent, now: datetime) -> dict[str, Cond]:
    """Everything staff have to do right now, by key, read off the books and the renting records."""
    today = local(now).date()
    return {c.key: c for c in _collections(b, today) + _overlocks(b, now, today) + _lien_steps(b, now, today) + _renting(b, rent, now, today) + _walk(b, rent, now) + _maintenance(rent)
            + _street_rates(b) + _protection(b, today) + _lien_evidence(b) + _lien_files(b, now) + _legal_stops(b) + _leads(b, rent, now) + _shop(b)}


# the folded record -----------------------------------------------------------------------------------------------------------
@dataclass
class Rec:
    key: str
    snap: dict                                  # the condition as it was when this cycle opened
    open: bool = True
    cycle: int = 1                              # how many times it has been opened
    phase: str = "open"                         # open, reopened, assigned, in progress: where staff have taken it
    assignee: str | None = None
    acknowledged: tuple | None = None           # (who, when) in this cycle
    started: tuple | None = None
    notes: list[tuple] = field(default_factory=list)
    attested: dict | None = None
    closed: dict | None = None                  # how, evidence, at
    moves: int = 0                              # opened, closed and reopened so far: each move has its own event key


class State:
    def __init__(self):
        self.items: dict[str, Rec] = {}

    def apply(self, kind: str, at: datetime, p: dict) -> None:
        if not kind.startswith("work."):
            return
        rec = self.items.get(p["key"])
        if kind == "work.opened":
            self.items[p["key"]] = Rec(p["key"], p["cond"], moves=1)
            return
        if kind == "work.reopened":
            rec.snap, rec.open, rec.cycle, rec.phase, rec.closed, rec.acknowledged, rec.started, rec.attested = p["cond"], True, rec.cycle + 1, "reopened", None, None, None, None
            rec.moves += 1
        elif kind == "work.changed":
            rec.snap, rec.moves = p["cond"], rec.moves + 1
        elif kind == "work.closed":
            rec.open, rec.closed, rec.moves = False, {"how": p["how"], "evidence": p["evidence"], "at": at}, rec.moves + 1
        elif kind == "work.assigned":
            rec.assignee = p["to"]
            rec.phase = "assigned" if rec.phase in ("open", "reopened") else rec.phase
        elif kind == "work.acknowledged":
            rec.acknowledged = (p["by"], at)
        elif kind == "work.started":
            rec.started, rec.phase = (p["by"], at), "in progress"
        elif kind == "work.noted":
            rec.notes.append((at, p["by"], p["text"]))
        elif kind == "work.attested":
            rec.attested = {"by": p["by"], "text": p["text"], "at": at}
        elif kind == "work.cleared":         # the condition staff said they checked has gone, so their word no longer holds it
            rec.attested, rec.moves = None, rec.moves + 1


def load(store: Store, stream: str) -> tuple[Books, renting.Rent, State]:
    """The stream's books, its renting state and its work record, folded as they stand."""
    books, rent = renting.load(store, stream)
    wk = State()
    for e in store.stream_events(stream):
        wk.apply(e.kind, e.at, e.payload)
    return books, rent, wk


# the queue ----------------------------------------------------------------------------------------------------------------------
@dataclass
class Item:
    key: str
    source: str
    ref: str
    kind: str
    what: str
    why: str
    closes: str
    tone: str
    role: str                                   # whose work it is by default; the assignee, when there is one, holds it instead
    assignee: str | None
    unit: str | None
    tenant: str | None
    lease: str | None
    due: date
    state: str
    cycle: int
    waits: bool
    attest: bool
    overdue: bool
    acknowledged: tuple | None = None
    started: tuple | None = None
    notes: list[tuple] = field(default_factory=list)
    evidence: str | None = None
    closed_at: datetime | None = None


def _closing(b: Books, rent: renting.Rent, snap: dict) -> tuple[str, str]:
    """How an item whose condition is gone ended, and what the record shows."""
    key, kind = snap["key"], snap["kind"]
    if key.startswith("lead:"):
        lead = leads.state(b).records.get(snap["ref"])
        if lead and lead.status == "converted":
            if leads.conversion_evidence(b, rent, lead):
                return "cancelled", "The person rented, so the follow-up was cancelled."
            return "cancelled", "The inquiry is marked converted; staff must check the rental and payment."
    if key.startswith("overlock:"):
        held = bool(col.state(b).overlocks.get(snap["lease"]))
        if kind == "lift overlock":
            return "done", "The tenant owes again, so the overlock stays on the unit." if held else "The overlock is lifted on the unit."
        return "done", "The overlock is recorded on the unit." if held else "The overlock is no longer due."
    if key.startswith("rental:"):
        r = rent.rentals.get(snap["ref"])
        return ("done", "The rental started.") if r and r.state in ("active", "ending", "ended") else ("cancelled", "The hold ended or the rental was cancelled.")
    if key.startswith("reservation:"):
        started = any(r.reservation == snap["ref"] and r.state not in ("cancelled",) for r in rent.rentals.values())
        return ("done", "A rental started from this hold.") if started else ("cancelled", "The hold ended.")
    if key.startswith("access:"):
        r = rent.rentals.get(snap["ref"])
        return ("done", "The code was read back from the access system.") if r and r.state in ("active", "ending") else (
            "cancelled", "The rental ended; the unit is listed for the old code to be revoked instead.")
    if key.startswith("protection:review:"):
        e = protection.state(b).evidence.get(snap["ref"])
        if e is not None and e.status == "expired" and e.review is None:      # the daily check expired a document nobody read: no review happened
            return "cancelled", "The policy ended before staff reviewed it, so it is recorded as expired."
    if key.startswith("lien:evidence:"):      # only the advertisement item closes on the file's evidence check; other lien review items keep their own rule
        case = liens.state(b).cases.get(snap["ref"])
        if case and case.closed:
            return "cancelled", "The lien file closed before the advertisement was verified."
        return "done", "The lien file verifies the newspaper advertisement."
    if key.startswith("collections:"):
        t = next((t for t in col.state(b).tasks.values() if t.id == snap["ref"]), None)
        if t and t.acknowledged and (t.ref.split(":")[0] not in CHECKED or t.ref.split(":")[0] in ATTESTED):
            return "done", "Staff acknowledged it."
    if key.startswith("maintenance:"):              # a joined order was never worked: it ends as the same fault as an open one
        o = rent.floor.orders.get(snap["ref"])
        if o and o.joined_into and o.joined_into in rent.floor.orders:
            kept = rent.floor.orders[o.joined_into]
            return "cancelled", f"Staff said it is the same fault as the order reported {clock(kept.reported)} ({kept.problem}); that order carries both reports."
    return "done", snap["closed_by"]


def _live(b: Books, rent: renting.Rent, wk: State, now: datetime) -> tuple[dict[str, Cond], dict[str, dict]]:
    """The conditions that still stand, and those staff finished by attestation this cycle (they count as gone)."""
    conds, said = conditions(b, rent, now), {}
    for key, c in list(conds.items()):
        rec = wk.items.get(key)
        if c.attest and rec and rec.attested and not (c.stale_through and local(rec.attested["at"]).date().isoformat() <= c.stale_through):
            # said done for this condition: it stays done while the books still show it
            said[key] = conds.pop(key).__dict__
    return conds, said


def _changed(rec: Rec, c: Cond) -> bool:
    """Whether the condition under an open item now means something else (an overlock paid before the check ran now asks to be lifted)."""
    return any(rec.snap[k] != getattr(c, k) for k in ("kind", "closes", "attest", "closed_by"))


def _snap(c: Cond) -> dict:
    return {**asdict(c), "due": c.due.isoformat()}


def _item(c: dict, rec: Rec | None, state: str, today: date, **extra) -> Item:
    due = date.fromisoformat(c["due"]) if isinstance(c["due"], str) else c["due"]
    return Item(c["key"], c["source"], c["ref"], c["kind"], c["what"], c["why"], c["closes"], c["tone"], c["role"],
                rec.assignee if rec else None, c["unit"], c["tenant"], c["lease"], due, state, extra.get("cycle") or (rec.cycle if rec else 1), c["waits"], c["attest"],
                state not in CLOSED and due < today, rec.acknowledged if rec else None, rec.started if rec else None,
                list(rec.notes) if rec else [], extra.get("evidence"), extra.get("closed_at"))


def queue(b: Books, rent: renting.Rent, wk: State, now: datetime) -> list[Item]:
    """Every item of work, open ones first (overdue, then by due date), then those finished. Read as the records stand now, so it
    is right before the daily check has run; the check only keeps what this shows."""
    today, out = local(now).date(), []
    conds, said = _live(b, rent, wk, now)
    for key, c in conds.items():
        rec, snap = wk.items.get(key), _snap(c)
        extra = {}
        if rec and not rec.open:                        # its problem is back and the check has not run: it reads as reopened now
            state, extra = "reopened", {"cycle": rec.cycle + 1}
            rec = replace(rec, acknowledged=None, started=None, notes=list(rec.notes))
        elif rec is None:
            state = "waiting for evidence" if c.waits else "blocked" if c.blocked else "open"
        else:
            state = "waiting for evidence" if c.waits else "blocked" if c.blocked else rec.phase
            if not _changed(rec, c):                    # the same condition keeps its first reading; a changed one is read afresh
                snap = rec.snap | {k: v for k, v in snap.items() if k in ("what", "why", "waits", "tone", "blocked", "role")}
        out.append(_item({**snap, "key": key}, rec, state, today, **extra))
    for key, rec in wk.items.items():
        if key in conds:
            continue
        snap = rec.snap
        if key in said:
            how, evidence, at = "done", f"Staff checked: {rec.attested['text']}", rec.attested["at"]
        elif rec.open:
            (how, evidence), at = _closing(b, rent, {**snap, "key": key}), now
        else:
            how, evidence, at = rec.closed["how"], rec.closed["evidence"], rec.closed["at"]
        out.append(_item({**snap, "key": key}, rec, how, today, evidence=evidence, closed_at=at))
    return sorted(out, key=lambda i: (i.state in CLOSED, i.due, i.tone != "act", i.source, i.key))


def open_items(items: list[Item]) -> list[Item]:
    return [i for i in items if i.state not in CLOSED]


def mine(items: list[Item], role: str, person: str | None = None) -> list[Item]:
    """The open items that are this role's or this person's: by assignment when there is one, else by the item's own role."""
    return [i for i in open_items(items) if (i.assignee in (role, person) if i.assignee else i.role == role)]


# the daily check ---------------------------------------------------------------------------------------------------------------
def _emit(led: Ledger, wk: State, kind: str, at: datetime, payload: dict, key: str, source: str, command: str | None = None) -> None:
    led.emit(kind, at, payload, key, source=source, command=command)
    wk.apply(kind, at, payload)


def _sync(led: Ledger, rent: renting.Rent, wk: State, now: datetime) -> None:
    """Open an item for each condition that has none, reopen the one whose problem came back, close the one whose record shows it done.
    Each move is keyed by how many moves the item has had, so a second pass, or a pass after a restart, writes nothing new."""
    conds, said = _live(led.books, rent, wk, now)
    for key, c in conds.items():
        rec = wk.items.get(key)
        if rec is None:
            _emit(led, wk, "work.opened", now, {"key": key, "cond": _snap(c)}, f"work:{key}:1", "code")
        elif not rec.open:
            _emit(led, wk, "work.reopened", now, {"key": key, "cond": _snap(c)}, f"work:{key}:{rec.moves + 1}", "code")
        elif _changed(rec, c):
            _emit(led, wk, "work.changed", now, {"key": key, "cond": _snap(c)}, f"work:{key}:{rec.moves + 1}", "code")
    for key, rec in list(wk.items.items()):
        if rec.open and key not in conds:
            how, evidence = (("done", f"Staff checked: {rec.attested['text']}") if key in said else _closing(led.books, rent, {**rec.snap, "key": key}))
            _emit(led, wk, "work.closed", now, {"key": key, "how": how, "evidence": evidence}, f"work:{key}:{rec.moves + 1}", "code")
    # a staff word holds an item done only while the books still show its condition; once the condition is gone the word expires,
    # so the same problem coming back later reopens the item instead of staying hidden behind an old attestation
    for key, rec in list(wk.items.items()):
        if not rec.open and rec.attested and key not in conds and key not in said:
            _emit(led, wk, "work.cleared", now, {"key": key}, f"work:{key}:{rec.moves + 1}", "code")


def sweep(store: Store, stream: str, now: datetime) -> int:
    """Check the queue against its sources and return the number of work events written."""
    with store.write():
        books, rent, wk = load(store, stream)
        led = Ledger(books)
        leads.capture_abandoned(led, rent, now)
        leads.refresh_status(led, rent, now)
        _sync(led, rent, wk, now)
        store.append(stream, led.pending)
        return sum(event.kind.startswith("work.") for event in led.pending)


# staff commands through the gate ---------------------------------------------------------------------------------------------------
@dataclass
class Act:
    """One staff command on one item. `to` is a staff role or `person:<name>`; `text` is a note, or what staff checked."""
    id: str
    action: str
    source: str
    key: str
    to: str | None = None
    text: str | None = None


def person(to: str) -> bool:
    """Whether `to` names a person ("person:Dana"), as work and work orders are given to one."""
    name = to.removeprefix("person:")
    return to.startswith("person:") and 2 <= len(name) <= 40 and all(ch.isalpha() or ch in ".-" for ch in name)


def evaluate(item: Item | None, act: Act) -> tuple[bool, str]:
    """The checks, in the gate's order. 1. the action exists and is staff's. 2. safety, fixed in code: the item is there and open, the
    argument is well formed, only what no record can show is finished by a word. 3 and 4. no owner rule or hold applies: the commands
    move no money, unit or code."""
    if act.action not in WORK_SCOPE:
        return False, "not an action the system knows"
    who = "staff" if act.source.startswith("staff:") else act.source
    if who not in WORK_SCOPE[act.action]:
        return False, f"{WHO.get(who, who)} may not {act.action.removesuffix('_work')} work; only staff may"
    if item is None:
        return False, "there is no such item of work"
    if item.state in CLOSED:
        return False, "that item is already closed; if the problem comes back it reopens"
    text = " ".join((act.text or "").split())
    if act.action == "assign_work" and not (act.to in STAFF_ROLES or act.to and person(act.to)):
        return False, "work goes to a staff role or a named person"
    if act.action == "assign_work" and act.to == item.assignee:
        return False, "it is already with them"
    if act.action == "acknowledge_work" and item.acknowledged:
        return False, "it was already seen"
    if act.action == "start_work" and item.started:
        return False, "it is already started"
    if act.action in ("note_work", "finish_work") and len(text) > NOTE_MAX:
        return False, f"keep it under {NOTE_MAX} characters"
    if act.action == "note_work" and len(text) < 2:
        return False, "a note needs words"
    if act.action == "finish_work":
        if not item.attest:
            return False, f"the record closes this one, not a word: {item.closes[:1].lower()}{item.closes[1:]}"
        if len(text) < 3:
            return False, "say in a few words what you checked"
    return True, "recorded"


def run(store: Store, stream: str, act: Act, now: datetime) -> Decision:
    """Check and record one staff command in one write transaction. A command id already decided returns that decision and writes
    nothing. An item first seen here is opened first, so its record starts at the first thing staff did with it."""
    with store.write():
        books, rent, wk = load(store, stream)
        if act.id in books.decisions:
            p = books.decisions[act.id]
            return Decision(p["allowed"], p["action"], p["check"], command=act.id, repeated=True)
        led = Ledger(books)
        item = next((i for i in queue(books, rent, wk, now) if i.key == act.key), None)
        ok, check = evaluate(item, act)
        keep_note = (not ok and act.action == "finish_work" and item is not None and item.kind == liens.TASK
                     and item.state not in CLOSED and 3 <= len(" ".join((act.text or "").split())) <= NOTE_MAX
                     and ("staff" if act.source.startswith("staff:") else act.source) in WORK_SCOPE[act.action]
                     and check.startswith("the record closes this one"))
        if ok or keep_note:
            if act.key not in wk.items:
                conds = conditions(books, rent, now)
                _emit(led, wk, "work.opened", now, {"key": act.key, "cond": _snap(conds[act.key])}, f"work:{act.key}:1", "code")
            elif not wk.items[act.key].open:
                _emit(led, wk, "work.reopened", now, {"key": act.key, "cond": _snap(conditions(books, rent, now)[act.key])},
                      f"work:{act.key}:{wk.items[act.key].moves + 1}", "code")
            who, text = act.source, " ".join((act.text or "").split())
            kind, payload = {"assign_work": ("work.assigned", {"to": act.to}), "acknowledge_work": ("work.acknowledged", {}),
                             "start_work": ("work.started", {}), "note_work": ("work.noted", {"text": text}),
                             "finish_work": ("work.attested", {"text": text})}[act.action]
            if keep_note:
                kind, payload = "work.noted", {"text": text}
            _emit(led, wk, kind, now, {"key": act.key, "by": who, **payload}, f"work:{act.id}", who, act.id)
        led.emit("gate.decided", now, {"id": act.id, "action": act.action, "source": act.source, "key": act.key, "to": act.to, "text": act.text,
                                       "command": act.id, "allowed": ok, "check": check}, f"gate:{act.id}", source=act.source, command=act.id)
        d = Decision(ok, act.action, check, command=act.id)
        d.events = [e.id for e in store.append(stream, led.pending) if e.id is not None]
        return d
