"""A generated year of one facility, Northstar Storage in Orlando, built only through the billing commands, so it exercises
the same code a real facility's history would.

Most tenants follow a payment habit drawn from a fixed seed. A cast of named tenants is scripted on top: each one carries a
situation the graded cases ask about (a late fee that stands, a fee posted twice, a fee missing from the signed schedule, a
payment that came back...). Which situation each cast member carries is known only here and in the tests; nothing in the
records marks a charge as planted. Every name, phone number and amount is made up."""
from __future__ import annotations

import hashlib
import random
import re
from datetime import date, datetime, timedelta

from . import delinquency as col
from . import leads
from . import renting
from . import liens
from . import price_law, promotions, protection, shop, street_rates
from . import walk
from .gate import Command, evaluate
from .billing import Ledger
from .books import ADMIN_FEE, LATE_FEE, LATE_FEE_CENTS, RENT, at_local, cutoff
from .evidence import month_words

SEED = 20261114
TODAY = date(2026, 11, 14)          # the fixed day the tests and the graded sets are read against
NOW = at_local(TODAY, 9, 0)
STORY_DONE = 11                     # the planted situations run from the 2nd to the 10th of their month
NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
# a month the written messages name: in full (not "may", which is also a verb), or short before a day ("Nov 5")
MONTH_WORD = re.compile(r"\b(" + "|".join(n for n in NAMES if n != "May") + r"|(?:" + "|".join(n[:3] for n in NAMES) + r")(?=\.? \d))\b", re.I)
BARE_DAY = re.compile(r"\bthe (\d{1,2})(st|nd|rd|th)\b(?! of)", re.I)       # "the 8th of November" already names it
A_LATE_FEE = re.compile(r"\ba (\$\d+ )?late fee\b(?! for)", re.I)
UNITS = [f"{row}{n}" for row, first in (("A", 101), ("B", 201), ("C", 301)) for n in range(first, first + 40)]
RENTS = {"A": (8500, 12000), "B": (14000, 19000), "C": (21000, 26000)}
SIZES = {"A": "5x10", "B": "10x10", "C": "10x20"}            # the live copy's unit sizes, by row
SIZE_RATES = {row: (lo + hi) // 2 // 500 * 500 for row, (lo, hi) in RENTS.items()}   # the live copy's asking rate for every unit of a size
FIRST = ["Ana", "Ben", "Carla", "Dev", "Elena", "Femi", "Grace", "Hugo", "Ines", "Jon", "Kemi", "Luis", "Mona", "Nate", "Olga", "Pablo",
         "Rosa", "Sam", "Tara", "Uma", "Vic", "Wes", "Yara", "Zane", "Abby", "Cole", "Dina", "Eli", "Faye", "Gus"]
LAST = ["Alvarez", "Brooks", "Chen", "Diaz", "Evans", "Foster", "Garcia", "Hayes", "Ito", "Jensen", "Khan", "Lopez", "Moreno", "Nguyen",
        "Ortiz", "Patel", "Quinn", "Rivera", "Singh", "Turner", "Usman", "Vargas", "Walsh", "Young", "Zimmer"]
SCHEDULE = [ADMIN_FEE, LATE_FEE]
PLAN_TERMS = "Simulated protection plan: a monthly fee for the plan's own listed benefits. No insurance policy is issued."
PLAN_TERMS_2 = "Simulated protection plan, new price: a monthly fee for the plan's own listed benefits. No insurance policy is issued."
STANDING_QUOTE ="My move-in special said no admin fee. Please take the $25 off."
WAIVER_RULE = ("We waive one late fee per tenant in any rolling 12 months, up to $25, when the tenant paid on time for each of the six "
               "completed billing months before the fee. It may be offered when the tenant raises the fee.")
WAIVER_TYPED = {"action": "waive_fee", "fee_kind": LATE_FEE, "per_tenant": 1, "within_days": 365, "cap_cents": 2500,
                "on_time_months": 6, "only_when_raised": True}
# the live copy's plan policy and schedule (the owner's settings, never law); the fixed books have neither
PLAN_POLICY = {"min_tenure_days": 14, "max_debt_cents": 150000, "longest_days": 90, "most_instalments": 6, "min_upfront_cents": 5000,
               "min_instalment_cents": 2500, "grace_days": 3}
OVERLOCK_DAYS, LIEN_DAYS = 10, 45
PLAN_CONSENT = "Yes, $50 today and the rest in three payments works for me."
BREACHED_CONSENT = "OK, $50 now and five payments after that. I can do that."


def months_between(a: date, b: date):
    y, m = a.year, a.month
    while (y, m) <= (b.year, b.month):
        yield f"{y:04d}-{m:02d}"
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _d(month: str, day: int) -> date:
    y, m = map(int, month.split("-"))
    return date(y, m, day)


def add_months(d: date, n: int) -> date:
    """The first of the month n months from d's month."""
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, 1)


def story_month(today: date) -> date:
    """The month the planted situations sit in: this month once its story days have passed, else the month before."""
    return add_months(today, 0 if today.day >= STORY_DONE else -1)


class Year:
    """Builds the year. `cast` maps a role name to its tenant, its leases and its unit."""

    def __init__(self, seed: int = SEED, today: date = TODAY, cutoff: datetime | None = None, standing: bool = False, protected: bool = True, seed_leads: bool = True,
                 promoted: bool = True, shift: bool = False):
        # everything up to the cutoff happens: 09:00 on the fixed day; the live FMS passes midnight, so nothing is ahead of the clock
        self.today, self.now = today, cutoff or at_local(today, 9, 0)
        self.seed_leads = seed_leads
        self.promoted = standing and promoted            # the live copy's first-month deal and the one move-in that used it; the year's other figures are the same without them
        self.standing = standing                         # the live copy's open dispute from last week; never in the fixed books
        self.shift = standing and shift                  # two move-outs this morning with their starting records, for Tilden's shift; only when the shift switch is on
        self.protected = standing and protected          # the live copy's protection records; they carry no money, so the year's figures are the same without them
        self.plan_tenant: dict | None = None             # the live copy's tenant on a payment plan; kept out of the cast
        self.breached_tenant: dict | None = None         # the live copy's tenant whose plan breached; kept out of the cast
        self.walked: dict = {}                           # the live copy's walk: which unit carries which situation (never in a record)
        self.story = story_month(today)                  # every date below is counted in months from this one
        self.opened = add_months(self.story, -12)
        self.rnd = random.Random(seed)
        self.later = random.Random(seed + 1)             # the month after the story, drawn apart so it never moves the year before
        self.inquirers = random.Random(seed + 2)         # names of the seeded inquiries, drawn apart so they never move a tenant's
        self.led = Ledger()
        self.cast: dict[str, dict] = {}
        self.habit: dict[str, str] = {}          # tenant -> on_time, sometimes_late, chronic, scripted
        self.free = list(UNITS)
        self.used_names: set[str] = set()
        self.phones = iter(range(5552000, 5559999, 7))   # generated numbers stay clear of the cast's 555-01xx and 555-02xx
        self.actions: dict[date, list[tuple[datetime, int, object]]] = {}
        self.order = 0

    # helpers --------------------------------------------------------------------------------------------------------
    def at(self, when: datetime, fn) -> None:
        self.order += 1
        self.actions.setdefault(when.date(), []).append((when, self.order, fn))

    def name(self, rnd: random.Random | None = None) -> str:
        rnd = rnd or self.rnd
        while True:
            n = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
            if n not in self.used_names:
                self.used_names.add(n)
                return n

    def unit(self, row: str | None = None) -> str:
        pool = [u for u in self.free if row is None or u.startswith(row)]
        u = pool[self.rnd.randrange(len(pool))]
        self.free.remove(u)
        return u

    def rent_for(self, unit: str) -> int:
        lo, hi = RENTS[unit[0]]
        return self.rnd.randrange(lo, hi + 1, 500)

    def move_in(self, when: datetime, habit: str, name: str | None = None, phone: str | None = None, row: str | None = None,
                schedule=None, rent: int | None = None, tenant: str | None = None) -> tuple[str, str]:
        b = self.led.books
        t = tenant or self.led.add_tenant(when - timedelta(minutes=5), name or self.name(), phone or f"+1407{next(self.phones)}")
        u = self.unit(row)
        lease = self.led.sign_lease(when, t, u, rent or self.rent_for(u), list(SCHEDULE if schedule is None else schedule))
        self.habit[t] = habit
        # the move-in payment covers what was just charged, except for tenants whose script says otherwise
        if habit != "scripted":
            self.led.receive_payment(t, sum(c.open_cents for c in b.open_charges(t)), when + timedelta(minutes=10))
        return t, lease

    def balance(self, t: str) -> int:
        return sum(c.open_cents for c in self.led.books.open_charges(t, skip_held=False))

    def pay_balance(self, t: str, when: datetime, share: float = 1.0) -> None:
        owed = self.balance(t)
        cents = int(owed * share) // 100 * 100 if share < 1 else owed
        if cents > 0:
            self.led.receive_payment(t, cents, when)

    # the year ---------------------------------------------------------------------------------------------------------
    def build(self) -> "Year":
        led = self.led
        opened = self.opened
        led.set_up(at_local(opened - timedelta(days=10)), "Northstar Storage", "Orlando, FL", UNITS)
        led.adopt_rule(at_local(opened - timedelta(days=10), 9), "late_fee_waiver", 1, WAIVER_RULE, WAIVER_TYPED)
        if self.standing:
            col.adopt_policy(led, at_local(opened - timedelta(days=10), 9, 5), 1, PLAN_POLICY)
            col.adopt_schedule(led, at_local(opened - timedelta(days=10), 9, 5), 1, OVERLOCK_DAYS, LIEN_DAYS)
            self.price_units(at_local(opened - timedelta(days=10), 9, 10))
            self.owner_limits(at_local(opened - timedelta(days=10), 9, 11))
            self.emergency_check(at_local(opened - timedelta(days=10), 9, 12))
        if self.protected:
            protection.publish_version(led, protection.PRODUCT, 1200, PLAN_TERMS, opened - timedelta(days=10), "staff:office_manager",
                                       at_local(opened - timedelta(days=10), 9, 15))
        for i in range(78):        # the first tenants move in over the first two weeks
            day = opened + timedelta(days=i % 14)
            habit = self.rnd.choices(["on_time", "sometimes_late", "chronic"], [62, 28, 10])[0]
            self.at(at_local(day, 9 + i % 9, (i * 7) % 60), lambda h=habit, d=day, k=i: self.move_in(at_local(d, 9 + k % 9, (k * 7) % 60), h))
        self.plant()
        if self.protected:
            self.stale_enrolment()
        if self.standing:
            self.standing_dispute()
        for month in months_between(opened, self.story):
            self.plan_month(month, self.rnd)
        self.plan_month(self.key(1), self.later)
        day = opened - timedelta(days=10)
        while day <= self.today:
            done: set[int] = set()
            while True:         # an action may plan more actions for the same day, so the day's list is re-read each time
                todo = sorted((a for a in self.actions.get(day, []) if a[1] not in done and a[0] <= self.now), key=lambda a: (a[0], a[1]))
                if not todo:
                    break
                when, n, fn = todo[0]
                done.add(n)
                fn()
            day += timedelta(days=1)
        if self.standing:
            for action in ('open_work_order', 'link_reports', 'close_report_no_work', 'hold_unit', 'release_unit', 'request_inspection'):
                led.emit('tilden.authority.granted', self.now,
                         {'action': action, 'limits': {'objective': 'make-unit-ready'},
                          # closing a staff member's report as needing no work asks staff first on the live copy
                          'expires': (self.now + timedelta(days=365)).isoformat(), 'level': 'ask' if action == 'close_report_no_work' else 'alone', 'by': 'owner'},
                         f'tilden:demo-grant:{action}', source='owner')
            self.plan_breached()
            self.on_a_plan()
            self.cards_on_file()
            self.lien_file()
            rent = renting.Rent(self.led.books)
            for event in self.led.pending:
                rent.apply(event.kind, event.at, event.payload)
            adopted = renting.RentLedger(self.led.books, rent)
            for lease in self.led.books.leases.values():
                if lease.ended is None:
                    rental = renting.adopt_existing_lease(adopted, lease.id, "seeded_existing", self.now)
                    renting.record_baseline_access(adopted, rental, self.now)       # the code each tenant already holds on the simulated gate
            self.led.pending.extend(adopted.pending)
            self.walkthrough(rent)
            self.shop_records()
            if self.protected:
                self.protection_records()
            if self.seed_leads:
                self.lead_records(rent)
            if self.promoted:
                self.promoted_move_in(rent)
            self.lease_terms()          # after the promoted move-in, so its lease has terms too, and before the shift's records
            if self.shift:
                self.morning_move_outs(rent)
        return self

    # two move-outs this morning, for Tilden's shift (the live copy with the shift switch on) -------------------------------------------
    ROUTINE = {"tenant.added", "lease.signed", "charge.posted", "payment.received", "payment.declined", "rental.adopted", "access.baselined",
               "unit.priced", "facility.set_up", "rule.adopted", "schedule.adopted", "plan_policy.adopted", "protection.version_published",
               "price_law.terms_snapshotted"}

    def shift_leases(self, rent: renting.Rent) -> list:
        """Two active leases no other story of the live copy uses, in a stable order. A lease is free when its tenant is not in the cast
        or on a plan, rents only this unit, owes nothing and holds no credit, and no record outside the routine ones (charges, payments,
        the baseline gate codes) names its tenant, lease, rental or unit: so not the walk's units, the promoted move-in, the leads, the
        lien file, a payment plan or a protection record."""
        b = self.led.books
        named: set[str] = set()

        def strings(value) -> None:
            if isinstance(value, str):
                named.add(value)
            elif isinstance(value, dict):
                for v in value.values():
                    strings(v)
            elif isinstance(value, (list, tuple)):
                for v in value:
                    strings(v)
        for e in self.led.pending:
            if e.kind not in self.ROUTINE:
                strings(e.payload)
        cast = {t for c in self.cast.values() for t in [c["tenant"], *c["leases"]]}
        cast |= {x["tenant"] for x in (self.plan_tenant, self.breached_tenant) if x}
        rental = {r.lease: r.id for r in rent.rentals.values() if r.lease}
        found = []
        for lease in sorted(b.leases.values(), key=lambda x: x.id):
            tenant = lease.tenant
            if (lease.ended is not None or lease.id in cast or tenant in cast or self.habit.get(tenant) != "on_time"
                    or sum(1 for x in b.leases.values() if x.tenant == tenant) != 1 or b.receivable(lease.id) or b.credit.get(tenant, 0)
                    or lease.id not in rental or {lease.id, tenant, lease.unit, rental[lease.id]} & named
                    or rent.rentals[rental[lease.id]].state != "active" or lease.start >= self.today - timedelta(days=45)):
                continue
            found.append(lease)
        random.Random(f"shift:{self.today}").shuffle(found)
        return found[:2]

    def morning_move_outs(self, rent: renting.Rent) -> None:
        """Two tenants moved out this morning, recorded through the staff move-out commands after the owner's grants, each a second after the last
        so every record is dated the copy's own day. The first unit has a repair problem: two staff reports that may describe one fault. The
        second has two staff notes that leave it unclear whether it is ready. These are starting records only: no repair is finished, no
        inspection written, no hold placed and no decision made; the rest is for Tilden and the visitor's staff steps."""
        led, b = self.led, self.led.books
        picks = self.shift_leases(rent)
        if len(picks) < 2:
            return
        rl = renting.RentLedger(b, rent)
        tick = [0]

        def at() -> datetime:
            tick[0] += 1
            return self.now + timedelta(seconds=tick[0])
        for lease in picks:
            rental = next(r.id for r in rent.rentals.values() if r.lease == lease.id)
            made = rental
            for step in ("request_move_out", "review_move_out", "final_bill"):
                d = renting.apply(rent, rl, renting.Act(f"seed:shift:{step}:{lease.id}", step, "staff:front_desk", made, args={"on": self.today.isoformat()}), at())
                assert d.allowed, f"the seeded move-out was refused at {step}: {d.check}"
                made = d.made or made
        led.pending.extend(rl.pending)
        wk = walk.State()
        for e in led.pending:
            wk.apply(e.kind, e.at, e.payload)

        def do(action: str, source: str, name: str, **kw) -> str:
            act = walk.Act(f"seed:shift:{name}", action, source, **kw)
            d = walk.command(led, wk, act, at())
            assert d.allowed, f"the seeded morning record was refused: {d.check}"
            return d.made
        repair, unclear = (x.unit for x in picks)
        do("report_work_order", "staff:front_desk", "repair-1", unit=repair, text="Roll-up door sticks halfway and scrapes the track when it is raised.")
        do("report_work_order", "staff:office_manager", "repair-2", unit=repair, text="Door will not roll up smoothly; the bottom left of the track looks bent.")
        for role, name, note in (("front_desk", "first", "Two cardboard boxes by the back wall, not sure if the old tenant meant to leave them. Floor looks swept."),
                                 ("office_manager", "second", "Light works. Did not check the floor drain or the back panel, and the boxes may be the cleaners'.")):
            walk_id = do("start_walk", f"staff:{role}", f"walk-{name}", route=[unclear])
            do("observe_unit", f"staff:{role}", f"observe-{name}", about=walk_id, unit=unclear,
               form={"lock": "absent", "whose": "unknown", "tag": "absent", "door": "closed"}, text=note)
            do("finish_walk", f"staff:{role}", f"finish-{name}", about=walk_id)

    def lead_records(self, rent: renting.Rent) -> None:
        """Inquiries carry no charges and use the same records as the desk."""
        prior = self.today - timedelta(days=1)
        caller, writer = self.name(self.inquirers), self.name(self.inquirers)
        email = writer.lower().replace(" ", ".") + "@example.com"
        leads.capture(self.led, at_local(prior, 20), source="website inquiry", name=caller, phone="4075550101", size="10x10", words="Looking for storage", permissions=["phone"])
        first = leads.capture(self.led, at_local(prior, 18), source="message", name=writer, email=email, words="Do you have space?", permissions=["email"])
        leads.capture(self.led, at_local(prior, 19), source="website inquiry", name=writer, email=email, words="Following up", permissions=["email"])
        for rental in rent.rentals.values():
            lease = self.led.books.leases.get(rental.lease or "")
            tenant = self.led.books.tenants.get(rental.tenant)
            if not lease or not lease.signed_at or not tenant or not tenant.phone:
                continue
            if not any(p.tenant == tenant.id and not p.returned and p.known_at >= lease.signed_at for p in self.led.books.payments.values()):
                continue
            lead = leads.capture(self.led, lease.signed_at - timedelta(minutes=30), source="abandoned checkout", name=tenant.name, phone=tenant.phone)
            self.led.emit("lead.checkout_started", lease.signed_at - timedelta(minutes=30), {"rental": rental.id, "tenant": tenant.id, "lead": lead}, f"lead:checkout:{rental.id}")
            leads.convert(self.led, rent, self.now)
            break

    def promoted_move_in(self, rent: renting.Rent) -> None:
        """One first-month deal is live on 5x10 and 10x10 units ("$1 for the rest of this month", new customers, once each), and one new
        tenant, Maya, moved into a vacant 5x10 unit on it yesterday, so the year's one vacant 10x10 and another 5x10 stay free for a visitor: reserve, check out, pay, accept, each through renting's own command and the gate. On
        the 1st, the month's rent run had already passed before her lease existed, so her lease's rent for the new month is billed the way the run
        would have. Her gate code is held on the simulated gate like every other tenant's. Nothing is drawn, so no other part of the year moves."""
        led, b = self.led, self.led.books
        effective = self.today - timedelta(days=30)
        promotions.publish_version(led, "first-month", {
            "name": "$1 first month", "unit_types": ["5x10", "10x10"], "customers": "new", "price_cents": 100, "covers": "rest_of_first_month",
            "proration": "by_days", "expires": (self.today + timedelta(days=60)).isoformat(), "stacks_with": [], "transfer": "end",
            "max_redemptions": 10, "max_concession_cents": 150000}, effective, "staff:office_manager", at_local(effective, 9, 30))
        taken = {u for v in self.walked.values() for u in (v if isinstance(v, list) else [v])}        # the units yesterday's walk is about
        unit = next((u for u in sorted(b.units) if u.startswith("A") and u not in taken and rent._target_free(u, self.now) is None), None)
        if unit is None:
            return
        when = at_local(self.today - timedelta(days=1), 15)
        tenant = led.add_tenant(when - timedelta(minutes=30), "Maya Okafor", "+14075550401")
        rl = renting.RentLedger(b, rent)

        def do(name: str, action: str, source: str, about: str, minutes: int, **args) -> renting.Decision:
            d = renting.apply(rent, rl, renting.Act(f"seed:promotion:{name}", action, source, about, tenant, args), when + timedelta(minutes=minutes))
            assert d.allowed, f"the seeded promoted move-in was refused at {name}: {d.check}"
            return d
        reservation = do("reserve", "reserve", "renter", unit, 0, promotions=["first-month"]).made
        rental = do("checkout", "start_checkout", "renter", reservation, 1).made
        due = rent.rentals[rental].quote["total_cents"]
        payment = rl.receive_payment(tenant, due, when + timedelta(minutes=3))
        do("pay", "confirm_payment", "code", rental, 3, payment=payment)
        do("accept", "accept_agreement", "renter", rental, 4, sha256=rent.agreements[rent.rentals[rental].agreement].sha256)
        renting.record_baseline_access(rl, rental, when + timedelta(minutes=5), own=True)            # her code is already on the simulated gate, read back
        if self.today.day == 1:
            rl.post_rent(f"{self.today.year:04d}-{self.today.month:02d}")
        led.pending.extend(rl.pending)

    def price_units(self, at: datetime) -> None:
        """The live copy gives every unit a size and its size's asking rate, as renting's price_unit records them, so a vacant unit can
        be rented on a fresh copy and a rate can be proposed for the whole size. Never drawn, so no other draw of the year moves.
        (Until 2026-11-24 each unit got a different rent worked out from its number, so no size-wide rate could be proposed.)"""
        for u in UNITS:
            self.led.emit("unit.priced", at, {"unit": u, "rent_cents": SIZE_RATES[u[0]], "size": SIZES[u[0]]}, f"priced:{u}", source="staff:front_desk")

    def owner_limits(self, at: datetime) -> None:
        """The owner has set limits for every size, as the owner (street_rates.limit_event, the same record set_limits writes): the
        lowest 80 percent and the highest 125 percent of the size's rate, and a step of 10 percent either way, in whole dollars.
        Without them every proposal stops with "Use the owner's current limits for this size."."""
        for row, size in SIZES.items():
            rate = SIZE_RATES[row]
            step = rate // 10 // 100 * 100
            limits = street_rates.Limits(step, step, rate * 8 // 10 // 100 * 100, rate * 125 // 100 // 100 * 100)
            street_rates.limit_event(self.led, at, size=size, limits=limits, by="owner", number=1)

    def emergency_check(self, at: datetime) -> None:
        """The live copy's check that no declared emergency covers Florida. An increase waits until someone has checked, so the demo
        records one; it says so in its source, because it is modeled, not read from the state's page. Expires a year out."""
        price_law.record_emergency_check(self.led, at, place="FL", checked_on=at.date(), valid_until=self.today + timedelta(days=365),
                                         by="staff:office_manager", source="Demonstration copy: modeled, not read from the state's page", active=[])

    def lease_terms(self) -> None:
        """The live copy takes the terms of every active lease from a made-up signed agreement (price_law.record_terms), because the law's
        checks on a rent increase read them: 30 days' notice by first-class mail or email. Without them every increase is held with "the
        terms of the signed agreement have not been taken". The fingerprint is of a stated placeholder, never of a real document; the
        address and email are examples. Never drawn."""
        for n, lease in enumerate(sorted((x for x in self.led.books.leases.values() if x.ended is None), key=lambda x: x.id)):
            name = self.led.books.tenants[lease.tenant].name
            price_law.record_terms(
                self.led, self.now, lease=lease.id, signed_on=lease.start,
                agreement_sha256=hashlib.sha256(f"demonstration agreement for {lease.id}".encode()).hexdigest(),
                notice_methods=("first_class_mail", "email"), notice_days=30, email_notice_authorized=True,
                last_known_address=f"{100 + n} Example Street, Orlando, FL",
                last_known_email=re.sub(r"[^a-z0-9]+", ".", name.lower()).strip(".") + "@example.com")

    def plan_month(self, month: str, rnd: random.Random) -> None:
        first = _d(month, 1)
        if first > self.opened:
            self.at(at_local(first), lambda m=month: self.led.post_rent(m))
            self.at(at_local(first, 0, 1), lambda m=month: self.schedule_payments(m))
        if _d(month, 6) > self.opened:
            self.at(at_local(_d(month, 6)), lambda m=month: self.led.assess_late_fees(m))
        if first > self.opened:
            for k in range(2):               # new tenants
                day = _d(month, 3 + rnd.randrange(24))
                habit = rnd.choices(["on_time", "sometimes_late", "chronic"], [62, 28, 10])[0]
                when = at_local(day, 10 + k * 3, 15)
                self.at(when, lambda h=habit, w=when: self.free and self.move_in(w, h))
            self.at(at_local(_d(month, 24), 16), lambda m=month: self.move_out_one(m))

    def schedule_payments(self, month: str) -> None:
        """At the start of each month, each habit tenant's payment day is drawn."""
        b = self.led.books
        active = {lease.tenant for lease in b.leases.values() if lease.ended is None}
        for t in sorted(active):
            habit = self.habit.get(t)
            if habit in (None, "scripted"):
                continue
            if habit == "on_time" or (habit == "sometimes_late" and self.rnd.random() < 0.7):
                day, share = 1 + self.rnd.randrange(4), 1.0
            elif habit == "sometimes_late":
                day, share = 7 + self.rnd.randrange(8), 1.0
            else:
                day, share = 7 + self.rnd.randrange(14), (0.6 if self.rnd.random() < 0.3 else 1.0)
            when = at_local(_d(month, day), 8 + self.rnd.randrange(13), self.rnd.randrange(60))
            if self.rnd.random() < 0.04:     # a card that declines first, then goes through a day later
                self.at(when, lambda t=t, w=when: self.balance(t) and self.led.decline(w, t, self.balance(t)))
                when += timedelta(days=1)
            if when <= self.now:
                self.at(when, lambda t=t, w=when, s=share: self.pay_balance(t, w, s))

    def move_out_one(self, month: str) -> None:
        b = self.led.books
        leaving = [lease for lease in b.leases.values() if lease.ended is None and self.habit.get(lease.tenant) == "on_time"
                   and sum(1 for x in b.leases.values() if x.tenant == lease.tenant) == 1]
        if not leaving:
            return
        lease = leaving[self.rnd.randrange(len(leaving))]
        when = at_local(_d(month, 24), 16)
        self.pay_balance(lease.tenant, when)
        y, m = map(int, month.split("-"))
        last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
        self.at(at_local(last, 18), lambda lid=lease.id, d=last, u=lease.unit: (self.led.end_lease(at_local(d, 18), lid), self.free.append(u)))

    # the cast ---------------------------------------------------------------------------------------------------------
    def role(self, role: str, when: datetime, name: str, phone: str, *, row: str | None = None, schedule=None, rent: int | None = None,
             on_time_until: str | None = None, skip: tuple[str, ...] = ()) -> None:
        """A scripted tenant: moves in at `when` and pays the full balance on the 2nd of every month up to `on_time_until`
        (the story month when not given), except the months in `skip`, which its own script handles."""
        on_time_until = on_time_until or self.key(0)

        def go():
            t, lease = self.move_in(when, "scripted", name=name, phone=phone, row=row, schedule=schedule, rent=rent)
            self.led.receive_payment(t, self.balance(t), when + timedelta(minutes=10))
            self.cast[role] = {"tenant": t, "leases": [lease], "name": name, "phone": phone}
            for month in months_between(when.date() + timedelta(days=1), self.today):
                if month in skip or (on_time_until and month > on_time_until) or _d(month, 2) <= when.date():
                    continue
                self.at(at_local(_d(month, 2), 10, 30), lambda r=role, m=month: self.pay_balance(self.cast[r]["tenant"], at_local(_d(m, 2), 10, 30)))
        self.at(when, go)

    def then(self, when: datetime, fn) -> None:
        self.at(when, fn)

    def words(self, text: str) -> str:
        """A message written for the fixed day, moved to this year: each month it names moves with the story month. When the story
        month is not this month (the 1st to the 10th), a day or a late fee named without a month gets it ("the 3rd" would read
        as this month's 3rd, and from the 6th the tenant also has this month's late fee), so the message says what it meant."""
        shift = (self.story.year - TODAY.year) * 12 + self.story.month - TODAY.month

        def month(m: re.Match) -> str:
            word = m.group(0)
            name = NAMES[(NAMES.index(next(n for n in NAMES if n[:3].lower() == word[:3].lower())) + shift) % 12]
            name = name[:3] if len(word) == 3 else name
            return name.lower() if word.islower() else name
        out = MONTH_WORD.sub(month, text)
        if (self.story.year, self.story.month) != (self.today.year, self.today.month):
            name = NAMES[self.story.month - 1]
            out = BARE_DAY.sub(lambda m: f"{name} {m.group(1)}{m.group(2)}", out)
            out = A_LATE_FEE.sub(lambda m: f"a {m.group(1) or ''}late fee for {name}", out)
        return out

    def key(self, n: int) -> str:
        """The month n months from the story month, as "2026-11"."""
        return add_months(self.story, n).strftime("%Y-%m")

    def m(self, n: int, day: int, hour: int = 10, minute: int = 0) -> datetime:
        """A time in the month n months from the story month; day 0 is that month's last day."""
        first = add_months(self.story, n)
        d = add_months(first, 1) - timedelta(days=1) if day == 0 else first.replace(day=day)
        return at_local(d, hour, minute)

    def t(self, role: str) -> str:
        return self.cast[role]["tenant"]

    def lease(self, role: str, i: int = 0) -> str:
        return self.cast[role]["leases"][i]

    def plant(self) -> None:
        """Each planted situation sits in the story month (November on the fixed day), so no later payment has paid it off. Months
        are counted from it: m(-3, 9) is the 9th three months before."""
        led, m = self.led, self.m
        nov = self.key(0)

        # maria: a declined try on Nov 3, the payment through on Nov 6 after the fee; late in August, so the yearly waiver
        # does not apply and the fee stands
        self.role("maria", m(-11, 3), "Maria Lopez", "+14075550111", row="A", rent=12000, skip=(self.key(-3), nov))
        self.then(m(-3, 9, 15), lambda: self.pay_balance(self.t("maria"), m(-3, 9, 15)))
        self.then(m(0, 3, 10, 15), lambda: led.decline(m(0, 3, 10, 15), self.t("maria"), 12000))
        self.then(m(0, 6, 14, 20), lambda: led.receive_payment(self.t("maria"), 12000, m(0, 6, 14, 20)))

        # wes: the same days as maria, but on time for the six months before: the yearly waiver applies, a real choice
        self.role("wes", m(-12, 20), "Wes Young", "+14075550288", row="A", rent=11500, skip=(nov,))
        self.then(m(0, 3, 19), lambda: led.decline(m(0, 3, 19), self.t("wes"), 11500))
        self.then(m(0, 6, 8, 45), lambda: led.receive_payment(self.t("wes"), 11500, m(0, 6, 8, 45)))

        # james: November's late fee posted by billing, and the same fee posted again by hand on Nov 10
        self.role("james", m(-9, 10), "James Carter", "+14075550122", row="B", rent=16000, skip=(nov,))
        self.then(m(0, 8, 12), lambda: led.receive_payment(self.t("james"), 16000, m(0, 8, 12)))
        self.then(m(0, 10, 9, 40), lambda: led.charge_by_hand(m(0, 10, 9, 40), self.lease("james"), LATE_FEE, 2000,
                                                                    f"late_fee:{self.lease('james')}:{nov}", note=f"late fee {month_words(nov)}"))

        # priya: signed in June on a schedule without the admin fee; the front desk posted one by hand on Nov 10
        self.role("priya", m(-5, 15), "Priya Shah", "+14075550133", row="A", rent=9500, schedule=[LATE_FEE])
        self.then(m(0, 10, 11), lambda: led.charge_by_hand(m(0, 10, 11), self.lease("priya"), ADMIN_FEE, 2500,
                                                                 f"admin_fee:{self.lease('priya')}", note="admin fee missed at move-in"))

        # tom: on time March to August, nothing paid since; September's fee is the one the yearly rule allows
        self.role("tom", m(-12, 5), "Tom Becker", "+14075550144", row="C", rent=22000, on_time_until=self.key(-3))

        # gus: nothing paid since August either, three equal late fees for three months, no waiver history
        self.role("gus", m(-10, 6), "Gus Walsh", "+14075550211", row="A", rent=8500, on_time_until=self.key(-3))

        # ines: November's rent paid on Nov 3, and a late fee posted by hand on Nov 4 anyway
        self.role("ines", m(-10, 12), "Ines Moreno", "+14075550155", row="A", rent=10000, skip=(nov,))
        self.then(m(0, 3, 9), lambda: self.pay_balance(self.t("ines"), m(0, 3, 9)))
        self.then(m(0, 4, 16), lambda: led.charge_by_hand(m(0, 4, 16), self.lease("ines"), LATE_FEE, 2000,
                                                                f"late_fee:{self.lease('ines')}:{nov}", note="late fee"))

        # hugo: confirmed by the processor on Nov 5, learned on Nov 7; billing posted the fee on what it knew
        self.role("hugo", m(-8, 20), "Hugo Brooks", "+14075550166", row="B", rent=15000, skip=(nov,))
        self.then(m(0, 7, 9), lambda: led.receive_payment(self.t("hugo"), 15000, m(0, 5, 15), m(0, 7, 9)))

        # cole: paid Nov 2, the payment came back Nov 9, so November's late fee posted then
        self.role("cole", m(-10, 25), "Cole Jensen", "+14075550199", row="B", rent=14500, skip=(nov,))
        self.then(m(0, 2, 13), lambda: led.receive_payment(self.t("cole"), 14500, m(0, 2, 13)))
        self.then(m(0, 9, 10), lambda: led.return_payment(m(0, 9, 10), max(p for p, x in led.books.payments.items() if x.tenant == self.t("cole"))))

        # tara: paid part of November before the cutoff
        self.role("tara", m(-9, 17), "Tara Singh", "+14075550277", row="B", rent=18000, skip=(nov,))
        self.then(m(0, 4, 18), lambda: led.receive_payment(self.t("tara"), 10000, m(0, 4, 18)))

        # rosa: one late fee in November, on time for the six months before: the yearly waiver applies
        self.role("rosa", m(-11, 1), "Rosa Garcia", "+14075550222", row="B", rent=17000, skip=(nov,))
        self.then(m(0, 8, 17), lambda: led.receive_payment(self.t("rosa"), 17000, m(0, 8, 17)))

        # ben: a late fee waived in March; November's fee is open, so the yearly waiver is used
        self.role("ben", m(-12, 10), "Ben Hayes", "+14075550233", row="C", rent=21500, skip=(self.key(-8), nov))
        self.then(m(-8, 8, 10), lambda: led.receive_payment(self.t("ben"), 21500, m(-8, 8, 10)))
        self.then(m(-8, 12, 14), lambda: led.waive(m(-8, 12, 14), led.books.live(f"late_fee:{self.lease('ben')}:{self.key(-8)}")[0].id,
                                                        "yearly late fee waiver", "staff:office_manager"))
        self.then(m(0, 8, 10), lambda: led.receive_payment(self.t("ben"), 21500, m(0, 8, 10)))

        # faye: two card payments on Nov 2; the second became credit
        self.role("faye", m(-9, 3), "Faye Turner", "+14075550200", row="A", rent=11000, skip=(nov,))
        self.then(m(0, 2, 9, 1), lambda: led.receive_payment(self.t("faye"), 11000, m(0, 2, 9, 1)))
        self.then(m(0, 2, 9, 3), lambda: led.receive_payment(self.t("faye"), 11000, m(0, 2, 9, 3)))

        # dev: two units, two rents on the 1st, both paid
        self.role("dev", m(-12, 8), "Dev Patel", "+14075550177", row="A", rent=9000)
        self.then(m(-7, 2, 11), lambda: self.cast["dev"]["leases"].append(led.sign_lease(m(-7, 2, 11), self.t("dev"), self.unit("B"), 15500, SCHEDULE)))
        self.then(m(-7, 2, 11, 10), lambda: self.pay_balance(self.t("dev"), m(-7, 2, 11, 10)))

        # yara: moved in Oct 20, a prorated October and a full November, both paid
        self.role("yara", m(-1, 20), "Yara Quinn", "+14075550188", row="C", rent=24000)

        # luis: signed for the admin fee at move-in and paid it
        self.role("luis", m(-2, 14), "Luis Ortiz", "+14075550266", row="C", rent=23000)

        # olga: moved out on Sep 30 with September's late fee still owed
        self.role("olga", m(-12, 12), "Olga Rivera", "+14075550255", row="B", rent=14000, on_time_until=self.key(-3))
        self.then(m(-2, 25, 12), lambda: led.receive_payment(self.t("olga"), 14000, m(-2, 25, 12)))
        self.then(m(-2, 0, 18), lambda: led.end_lease(m(-2, 0, 18), self.lease("olga")))

        # kemi and femi: a family sharing one phone number
        self.role("kemi", m(-6, 4), "Kemi Usman", "+14075550244", row="A", rent=9500)
        self.role("femi", m(-6, 4, 11), "Femi Usman", "+14075550244", row="A", rent=9000)

    def standing_dispute(self) -> None:
        """The live copy opens with one fee dispute from last week, so a visitor finds a decision waiting.
        Nora moved in on a special without the admin fee; the desk posted one by hand six days ago and she disputed it at the counter
        that afternoon, so the review, ten days on, is always four days ahead. She moves in after the last cast member, so every cast
        unit stays as on the fixed day, and pays her rent on the 1st, never the held fee. Dates count from the day, not the story month."""
        led = self.led
        moved = self.m(-1, 22)
        posted = at_local(self.today - timedelta(days=6), 11, 20)
        disputed = posted.replace(hour=16, minute=40)

        def go():
            t, lease = self.move_in(moved, "scripted", name="Nora Feld", phone="+14075550299", row="C", schedule=[LATE_FEE], rent=22500)
            led.receive_payment(t, self.balance(t), moved + timedelta(minutes=10))
            self.cast["nora"] = {"tenant": t, "leases": [lease], "name": "Nora Feld", "phone": "+14075550299"}
            for month in months_between(moved.date(), self.today):
                first = at_local(_d(month, 1), 9)
                if first > moved:
                    self.at(first, lambda w=first: led.receive_payment(t, 22500, w))

        def post():
            self.cast["nora"]["fee"] = led.charge_by_hand(posted, self.lease("nora"), ADMIN_FEE, 2500, f"admin_fee:{self.lease('nora')}", note="admin fee")
        self.at(moved, go)
        self.at(posted, post)
        self.at(disputed, lambda: led.open_dispute(disputed, self.cast["nora"]["fee"], STANDING_QUOTE, True, "staff:front_desk"))

    # the live copy's tenants in collections -----------------------------------------------------------------------------
    # Each story is written after the rest of the year, every event on its own date, in a unit nobody rents in that time: it takes
    # nothing from the draws the year is made of, so every other tenant is as it would be without it.
    def _newcomer(self, moved: datetime, name: str, phone: str, rent: int) -> tuple[str, str]:
        b = self.led.books
        busy = {x.unit for x in b.leases.values() if x.ended is None or x.ended >= moved.date()}
        unit = next(u for u in sorted(UNITS, key=lambda u: u[0] != "B") if u not in busy)
        t = self.led.add_tenant(moved - timedelta(minutes=5), name, phone)
        lease = self.led.sign_lease(moved, t, unit, rent, list(SCHEDULE))
        self.led.receive_payment(t, self.balance(t), moved + timedelta(minutes=10))
        return t, lease

    def _bills(self, lease: str, rent: int, months: range) -> list:
        """Billing ran before the lease existed, so its rent (on the 1st) and late fees (from the 6th, when rent is still open)
        are posted on their own days here."""
        led, b = self.led, self.led.books

        def post(month: str, first: datetime) -> None:
            led._charge(first, lease, RENT, rent, f"rent:{lease}:{month}", first.date())

        def fee(month: str) -> None:
            if any(c.open_cents for c in b.live(f"rent:{lease}:{month}")):
                led._charge(cutoff(month), lease, LATE_FEE, LATE_FEE_CENTS, f"late_fee:{lease}:{month}", cutoff(month).date())
        steps = []
        for n in months:
            month = self.key(n)
            steps += [(self.m(n, 1, 0), lambda month=month, first=self.m(n, 1, 0): post(month, first)), (cutoff(month), lambda month=month: fee(month))]
        return steps

    def _agree(self, t: str, when: datetime, instalments: int, consent: str) -> dict:
        led = self.led
        pid = col.propose(led, t, when, "operator")
        o = col.put_offer(led, pid, instalments, None, when, "operator")
        col.accept(led, pid, o["version"], consent, when, "operator")
        led.receive_payment(t, o["upfront"], when + timedelta(minutes=20))
        col.recheck(led, t, when + timedelta(minutes=20))
        return {"plan": pid, "offer": o}

    def _play(self, steps: list) -> None:
        for when, step in sorted(steps, key=lambda s: s[0]):
            if when <= self.now:
                step()

    def plan_breached(self) -> None:
        """The live copy opens with one tenant whose plan already breached, so Today has an open staff task and her overlock waits
        for staff. Rhea moves in two months before the story month; her card declines on the 2nd of the next month, the late fee
        posts on the 6th, and on the 8th she accepts five instalments and pays the upfront part. She pays nothing more: the first
        part, due on the 22nd, is missed, and the sweep breaches the plan when its grace days end. On any day the live copy can fall
        on, that breach is behind her and at least one part is still ahead, so staff may reinstate the plan or end it."""
        m = self.m
        t, lease = self._newcomer(m(-2, 15), "Rhea Mills", "+14075550302", 16000)
        self.breached_tenant = {"tenant": t, "leases": [lease], "name": "Rhea Mills", "phone": "+14075550302"}
        when = m(-1, 8, 11)
        first_due = when.date() + timedelta(days=col.STEP_DAYS)
        sweep_at = at_local(first_due + timedelta(days=PLAN_POLICY["grace_days"] + 1), 6)
        steps = self._bills(lease, 16000, range(-1, 2)) + [
            (m(-1, 2, 9, 30), lambda: self.led.decline(m(-1, 2, 9, 30), t, 16000)),
            (when, lambda: self.breached_tenant.update(self._agree(t, when, 5, BREACHED_CONSENT))),
            (sweep_at, lambda: col.run_sweep(self.led, sweep_at))]
        self._play(steps)

    def on_a_plan(self) -> None:
        """The live copy also opens with one tenant on a payment plan, so the overlock step is due and held by the plan on every
        day. Iris moves in on the 23rd of the month before the story month; her card declines on the 2nd of the story month, the late
        fee posts on the 6th, and on the 10th she accepts three instalments and pays the upfront part. She pays each part on its day.
        On any day the live copy can fall on (the 11th of the story month to the 10th of the next) the story month's rent is still
        partly open, 10 to 40 days past due: the overlock (10 days on the owner's schedule) is due and held, and lien eligibility
        (45 days) is not yet due."""
        m, led = self.m, self.led
        t, lease = self._newcomer(m(-1, 23), "Iris Nolan", "+14075550301", 16000)
        self.plan_tenant = {"tenant": t, "leases": [lease], "name": "Iris Nolan", "phone": "+14075550301"}
        when = m(0, 10, 11)

        def pay_part(k: int, due: datetime) -> None:
            led.receive_payment(t, self.plan_tenant["offer"]["parts"][k]["cents"], due)
            col.recheck(led, t, due)
        steps = self._bills(lease, 16000, range(0, 2)) + [
            (m(0, 2, 9, 30), lambda: led.decline(m(0, 2, 9, 30), t, 16000)),
            (when, lambda: self.plan_tenant.update(self._agree(t, when, 3, PLAN_CONSENT)))]
        for k in (1, 2, 3):                 # the parts fall every two weeks from the day she agreed
            due = at_local(when.date() + timedelta(days=col.STEP_DAYS * k), 10, 30)
            steps.append((due, lambda k=k, due=due: pay_part(k, due)))
        self._play(steps)

    def lien_file(self) -> None:
        """Tom's unit is overlocked first, the day after the owner's overlock schedule fell due, as a facility does; today staff flag
        it lien-eligible and open a file for it, without inventing notice evidence."""
        lease = self.lease("tom")
        tenant = self.t("tom")
        b = self.led.books
        late, days = col.days_past_due(b, lease, self.now), (col.state(b).schedule or {}).get("overlock_days")
        if late is not None and days is not None and late > days:
            when = at_local(self.today - timedelta(days=late - days - 1), 10)
            cmd = Command(f"seed:overlock:{lease}", "overlock", tenant, "staff:office_manager", lease=lease)
            if evaluate(b, cmd, when).allowed:
                col.act(self.led, cmd, when)
        for action in ("flag_lien_eligible", "open_lien_case"):
            cmd = Command(f"seed:{action}:{lease}", action, tenant, "staff:office_manager", lease=lease)
            if not evaluate(self.led.books, cmd, self.now).allowed:
                return
            (col.act if action == "flag_lien_eligible" else liens.act)(self.led, cmd, self.now)

    def cards_on_file(self) -> None:
        """The live copy's tenants on a plan, and the first few who are past due, each have two test cards on file: one that pays and
        one the issuer declines for insufficient funds, so staff can show a payment that fails and one that goes through. Only a
        brand, the last four digits and a neutral token are kept, never a card number."""
        b = self.led.books
        plan = [x["tenant"] for x in (self.plan_tenant, self.breached_tenant) if x]
        late = [t for t in sorted(b.tenants) if t not in plan and b.past_due(t, self.now) > 0
                and any(x.tenant == t and x.ended is None for x in b.leases.values())]
        for t in plan + late[:3]:
            col.save_card(self.led, t, self.now, "Visa", "4242", "card_ok")
            col.save_card(self.led, t, self.now, "Visa", "9995", "card_declined")

    # the live copy's walk ---------------------------------------------------------------------------------------------------
    PAID_UP = ("luis", "yara", "nora", "kemi", "femi", "dev")        # cast tenants who are normally paid up; tried first

    def walkthrough(self, rent: renting.Rent) -> None:
        """The live copy opens with yesterday's walk of eight units (the year ends at midnight, so the walk is the day before), written
        through the same commands staff use and marked staff attested. Four units carry a planted situation and four agree with the
        records. The units are read off the books, so each situation is true on any day the copy opens; which is which is kept in
        `walked` and in no record. No money moves: the only record besides the walk is the FMS overlock on a tenant long past due,
        made through the collections command, which writes no journal line."""
        led, b, day = self.led, self.led.books, self.today - timedelta(days=1)
        active = {x.unit: x for x in b.leases.values() if x.ended is None}
        ended: dict[str, date] = {}
        for x in b.leases.values():
            if x.ended:
                ended[x.unit] = max(ended.get(x.unit, x.ended), x.ended)
        vacant = sorted(u for u in b.units if rent.status(u, self.now) == "vacant")
        paid = list(dict.fromkeys(                                      # nothing past due, the usual cast first (on the 1st the new rent is not yet due)
            [b.leases[self.cast[r]["leases"][0]].unit for r in self.PAID_UP if r in self.cast] + sorted(active)))
        paid = [u for u in paid if u in active and col.days_past_due(b, active[u].id, self.now) is None]
        gus = b.leases[self.lease("gus")]                               # nothing paid since August: the overlock is long due
        olga = b.leases[self.lease("olga")].unit                        # moved out earlier in the year; the unit is vacant
        repair = olga if olga in vacant else max((u for u in vacant if u in ended), key=ended.get)
        vacant.remove(repair)
        left = next((u for u in vacant if u in ended), vacant[0])        # a tenant's lock left on a unit the FMS lists as vacant
        vacant.remove(left)
        empty = next((u for u in vacant if u not in ended), vacant[0])
        paid_overlocked, ordinary = paid[0], paid[1:4]
        self.walked = {"paid_overlocked": paid_overlocked, "overlock_no_lock": gus.unit, "lock_on_vacant": left, "repair": repair,
                       "ordinary": [*ordinary, empty]}

        when = at_local(day - timedelta(days=3), 10)
        cmd = Command(f"seed:overlock:{gus.id}", "overlock", gus.tenant, "staff:office_manager", lease=gus.id)
        assert evaluate(b, cmd, when).allowed, "the seeded overlock must be due on the owner's schedule"
        col.act(led, cmd, when)

        wk = walk.State()

        def do(at: datetime, action: str, source: str = "staff:front_desk", **kw) -> str:
            act = walk.Act(f"seed:walk:{action}:{kw.get('unit') or kw.get('about') or ''}", action, source, **kw)
            ok, why = walk.evaluate(b, wk, act, at)
            assert ok, f"the seeded walk was refused: {why}"
            return walk.record(led, wk, act, at)
        # the repair: reported when the move-out was done, triaged and assigned the same morning, work not yet recorded
        first = min(at_local(ended[repair] + timedelta(days=1), 10), at_local(day, 9))
        order = do(first, "report_work_order", unit=repair, text="Door latch bent after the move-out; the door will not stay shut.")
        do(first + timedelta(minutes=30), "triage_work_order", "staff:office_manager", about=order, text="Needs a new latch.")
        do(first + timedelta(hours=1), "assign_work_order", "staff:office_manager", about=order, to="office_manager")

        start = at_local(day, 15)
        route = sorted(self.walked["ordinary"] + [paid_overlocked, gus.unit, left, repair])
        wid = do(start, "start_walk", route=route)
        saw = {gus.unit: ("absent", "unknown", "absent", "closed", "No lock on the door."),
               paid_overlocked: ("present", "facility overlock", "present", "closed", "Facility overlock and its tag on the door."),
               left: ("present", "tenant", "absent", "closed", "A padlock is on the door."),
               repair: ("absent", "unknown", "absent", "damaged", "The door will not stay shut; the latch is bent."),
               empty: ("absent", "unknown", "absent", "closed", "")}
        for i, u in enumerate(route):
            lock, whose, tag, door, note = saw.get(u, ("present", "tenant", "absent", "closed", ""))
            do(start + timedelta(minutes=9 * (i + 1)), "observe_unit", about=wid, unit=u,
               form={"lock": lock, "whose": whose, "tag": tag, "door": door}, text=note)
        do(start + timedelta(minutes=80), "finish_walk", about=wid)


    # protection plans and the tenant's own policy (the live copy only) ------------------------------------------------------------
    def _protection(self, name: str, action: str, source: str, at: datetime, **kw) -> "protection.Decision":
        """One protection command as staff would give it, decided by the gate and recorded with its decision."""
        return protection.command(self.led, protection.Act(f"seed:protection:{name}", action, source, **kw), at)

    def stale_enrolment(self) -> None:
        """olga took the plan five months before the story month, with her explicit acceptance, and moved out on Sep 30 without it ever
        being ended: the plan is still active on a lease that is over. No charge was ever posted under it."""
        when = self.m(-5, 3, 11)

        def go() -> None:
            led, lease = self.led, self.lease("olga")
            eid = protection.offer(led, lease, "staff:front_desk", when)
            protection.accept(led, eid, led.books.leases[lease].tenant, "signed agreement", "Yes, please add the protection plan.", 1, 1200, when.date(),
                              when + timedelta(minutes=20))
            d = self._protection("enrol:olga", "enroll_plan", "staff:office_manager", when + timedelta(hours=1), about=eid)
            assert d.allowed, d.check
        self.at(when, go)

    def shop_records(self) -> None:
        """Stock observations for the live copy; these records do not post money."""
        at = self.now
        def record(name, action, about=None, **form):
            d = shop.command(self.led, shop.Act('seed:shop:' + name, action, 'staff:office_manager', about, form), at)
            assert d.allowed, d.check
            return d.made
        record('product', 'publish_product', 'disc lock', price=1500, cost=500, tax_class='standard', active=True)
        delivery = record('delivery', 'record_delivery', product='disc lock', quantity=12, reason='Opening delivery')
        receipt = record('receipt', 'record_receipt', product='disc lock', quantity=12, reason='Staff counted the delivery', delivery=delivery)
        record('receive', 'receive_stock', receipt)
        record('count', 'record_count', 'disc lock', quantity=9)
        record('unmatched-delivery', 'record_delivery', product='disc lock', quantity=4, reason='Delivery expected')
        record('handover', 'record_handover', product='disc lock', quantity=1, reason='Goodwill', approval='Manager approved', handover='Staff handed over one lock')

    def protection_records(self) -> None:
        """What the tenant's own policy and the plan look like on the day the live copy opens, written through the staff commands as synthetic
        records. luis: his reviewed policy ended two weeks ago and his renewal came in two days ago, not reviewed. yara: a policy document
        with the placeholder number TEMP. dev: a reviewed policy that ended last week, no renewal. tara: on the plan since she accepted it, no
        charge posted yet, and a plan price change since then; billing proposed the new price for her and the gate refused it. No money moves."""
        led, today, front, office = self.led, self.today, "staff:front_desk", "staff:office_manager"
        at = lambda days, hour=10, minute=0: at_local(today - timedelta(days=days), hour, minute)
        review = {"outcome": "accepted", "how": "Read the declarations page: carrier, number and dates match what was typed in.",
                  "checked": ["carrier", "policy number", "dates"]}

        def policy(role: str, name: str, when: datetime, **form) -> str:
            d = self._protection(f"evidence:{name}", "record_policy_evidence", front, when, lease=self.lease(role), form={"document": "declarations page.pdf", **form})
            assert d.allowed, d.check
            return d.made

        def reviewed(ev: str, name: str, when: datetime) -> None:
            d = self._protection(f"review:{name}", "verify_policy", office, when, about=ev, form=review)
            assert d.allowed, d.check
        end = today - timedelta(days=14)                 # luis: the old policy ended, then the renewal arrived
        began = led.books.leases[self.lease("luis")].start      # the policy dates are historical, but the document came and was read after he moved in
        old = policy("luis", "luis-old", at_local(began + timedelta(days=2), 10), carrier="Sunrise Mutual", number="SM-5521077",
                     effective=(end - timedelta(days=364)).isoformat(), expires=end.isoformat())
        reviewed(old, "luis-old", at_local(began + timedelta(days=4), 10))
        protection.expire_evidence(led, old, at_local(end + timedelta(days=1), 6))
        policy("luis", "luis-renewal", at(2), carrier="Sunrise Mutual", number="SM-6630411", effective=(end + timedelta(days=1)).isoformat(),
               expires=(end + timedelta(days=365)).isoformat(), renews=old)
        policy("yara", "yara", at(1, 15), carrier="Harbor Mutual", number="TEMP", effective=(today - timedelta(days=30)).isoformat(),
               expires=(today + timedelta(days=335)).isoformat())
        end = today - timedelta(days=7)                  # dev: reviewed, then it ended and nothing replaced it
        gone = policy("dev", "dev", at(200), carrier="Coastal Mutual", number="CM-7710422", effective=(end - timedelta(days=364)).isoformat(),
                      expires=end.isoformat())
        reviewed(gone, "dev", at(198))
        protection.expire_evidence(led, gone, at_local(end + timedelta(days=1), 6))
        lease = self.lease("tara")                       # tara: accepted at the first price, and the price changed after
        eid = protection.offer(led, lease, front, at(12))
        protection.accept(led, eid, led.books.leases[lease].tenant, "signed agreement", "Yes, add the protection plan for $12 a month.", 1, 1200,
                          (today - timedelta(days=12)), at(12, 10, 20))
        assert self._protection("enrol:tara", "enroll_plan", office, at(12, 11), about=eid).allowed
        protection.publish_version(led, protection.PRODUCT, 1500, PLAN_TERMS_2, today - timedelta(days=8), office, at(8))
        d = self._protection("charge:tara", "post_plan_charge", front, at(1, 8), lease=lease, period=f"{today.year:04d}-{today.month:02d}", cents=1500)
        assert not d.allowed, "the new price was never accepted, so the gate must refuse it"


def build(seed: int = SEED, today: date = TODAY, cutoff: datetime | None = None, standing: bool = False, protected: bool = True, seed_leads: bool = True,
          promoted: bool = True, shift: bool = False) -> Year:
    return Year(seed, today, cutoff, standing, protected, seed_leads, promoted, shift).build()
