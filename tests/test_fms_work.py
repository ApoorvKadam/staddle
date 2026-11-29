"""Today as the work queue: every open piece of staff work from collections, renting and the overlock schedule is one item with its source,
why it exists and what closes it; staff acknowledge, start, assign and note through the gate; an acknowledgement never closes an
unresolved item; a refusal is said once; each copy is its own."""
import re

from fastapi.testclient import TestClient

from core import renting
from core.seed import NOW
from tests.test_fms import seen, sign_in, site
from tests.test_fms_renting_pages import desk_of, new_tenant, rent_of, start_rental, token, vacant


def keys(page: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r'name="key" value="([^"]+)"', page)))


def push(c, action, key, view="all", **data):
    page = c.get("/today").text
    return c.post("/work/step", data={"token": token(page), "view": view, "action": action, "key": key, **data}, follow_redirects=False)


def view(c, name="all") -> str:
    return seen(c.get(f"/today?view={name}").text)


def listed(page: str, words: str) -> int:
    """How many items on a Today page carry these words, each counted once as its card (the queue beside the cards repeats each title)."""
    return sum(1 for a in re.findall(r'(?s)<article class="fms-line".*?</article>', page) if words in seen(a))


def stuck_code(app, c):
    """A rental whose gate code never reads back with both groups: an item for the front desk."""
    fd, ident = desk_of(app, c)
    unit, = vacant(fd, ident)
    fd.access = renting.StandIn(hide={renting.ACCESS_LEVEL})
    tenant = new_tenant(fd, ident)
    start_rental(fd, ident, tenant, unit, card="card_ok")
    return fd, ident, unit


def test_a_fresh_copy_lists_the_years_work_in_four_views_and_the_money_figures_do_not_move(fms_url, sim):
    with sign_in(site(fms_url)) as c:
        page = c.get("/today").text
        text = seen(page)
        assert "Work for staff" in text and "Facility-wide 27" in text and "My work 18" in text and "Waiting 0" in text and "Done today 0" in text
        assert "Rhea Mills Payment plan breached since Oct 26" in text and listed(page, "Overlock due") == 11
        assert "Each item stays here until the record it is about shows the work done" in text
        assert "What closes it: Staff reinstate or end the plan." in text and "What closes it: The overlock is recorded on the unit." in text
        assert 'id="collections"' in page and 'id="overlocks"' in page          # Home's links still land on the first of each kind
        home = seen(c.get("/home").text)
        assert "$2,996.00" in home and "23 tenants" in home and "14 collections item" not in home and "1 collections item waiting for staff" in home
        assert "11 overlocks due on the owner's schedule" in home
        assert "23 tenants owe $2,996.00" in seen(c.get("/collections").text)
        assert not re.search(r"\b(?:PL|PR|EX|PI|TK|RT|L|T|C)\d{4}\b", text) and not re.search(r"simulat|sim_pay|test mode", text, re.I)


def test_acknowledging_a_due_overlock_keeps_it_listed_and_recording_it_moves_it_to_done_today(fms_url, sim):
    app = site(fms_url)
    with sign_in(app) as c, sign_in(app) as other:
        key = next(k for k in keys(c.get("/today").text) if k.startswith("overlock:"))
        r = push(c, "acknowledge", key)
        assert (r.status_code, r.headers["location"]) == (303, f"/today?view=all#item-{key}")      # the item stays open beside the queue
        after = view(c)
        assert listed(c.get("/today").text, "Overlock due") == 11 and "Seen by Office manager" in after              # seen is not done
        assert listed(c.get("/today?view=done").text, "Overlock due") == 0 and "Done today 0" in view(c, "done")
        assert "Seen by" not in view(other)                                                          # another copy keeps its own
        page = c.get("/today").text
        lease = re.search(r'name="lease" value="([A-Z0-9]+)"><input type="hidden" name="next" value="today"><button[^>]*>Record an overlock', page).group(1)
        owner = next(k for k in keys(page) if k == f"overlock:{lease}")
        who = re.search(r'href="(/tenants/[^"]+)#collections"', next(a for a in page.split("<article") if f'name="lease" value="{lease}"' in a)).group(1)
        c.post(f"{who}/collections", data={"token": token(page), "action": "overlock", "lease": lease, "next": "today"}, follow_redirects=False)
        done = view(c, "done")
        assert "Done today 1" in done and "The overlock is recorded on the unit." in done and "What closes it" not in done.split("Work for staff")[1].split("Handed to staff")[0]
        assert listed(c.get("/today").text, "Overlock due") == 10 and owner not in keys(c.get("/today?view=all").text)


def test_acknowledging_an_unconfirmed_gate_code_does_not_close_it_but_the_code_reading_back_does(fms_url, sim):
    app = site(fms_url)
    with sign_in(app) as c:
        fd, ident, unit = stuck_code(app, c)
        code = next(k for k in keys(c.get("/today").text) if k.startswith("access:"))
        assert f"Rae Quinn · unit {unit} Gate code not confirmed since Nov 14" in view(c)
        assert push(c, "acknowledge", code).status_code == 303
        text = view(c)
        assert f"unit {unit} Gate code not confirmed" in text and "Seen by Office manager" in text
        assert "Gate code not confirmed" not in view(c, "done")
        # staff retry and the code still does not read back: the renting record closes its task and opens another for the same code,
        # and the queue keeps its one item for it, still not done
        stuck = next(a for a in rent_of(fd, ident).access.values() if a.state == "failed")
        assert fd.rent_step(ident, renting.Act("retry-1", "retry_access", "staff:office_manager", stuck.id)).allowed
        assert sum(1 for t in rent_of(fd, ident).tasks.values() if t.kind == "access") == 2
        after = view(c)
        assert after.count(f"unit {unit} Gate code not confirmed") == 1 and "Seen by Office manager" in after
        assert "Done today 0" in after
        opened = [e.payload["key"] for e in fd.ready().stream_events(fd.stream(ident)) if e.kind == "work.opened" and e.payload["key"] == code]
        assert opened == [code]


def test_an_item_assigned_to_a_role_is_under_that_roles_my_work_and_overdue_ones_say_so(fms_url, sim):
    app = site(fms_url)
    with sign_in(app) as c:
        fd, ident, unit = stuck_code(app, c)
        code = next(k for k in keys(c.get("/today").text) if k.startswith("access:"))
        assert f"unit {unit}" not in view(c, "mine")                                                # the front desk's, by default
        assert push(c, "assign", code, to="office_manager").status_code == 303
        mine = view(c, "mine")
        assert f"unit {unit} Gate code not confirmed" in mine and "Assigned to Office manager" in mine and "My work 19" in mine
        assert push(c, "assign", code, to="front_desk").status_code == 303
        assert f"unit {unit}" not in view(c, "mine") and "Assigned to Front desk" in view(c)
        assert push(c, "assign", code, to="person:dana.reyes").status_code == 303
        assert "Assigned to Dana Reyes" in view(c, "mine")
        assert "Overdue" in view(c) and view(c).count("Overdue") >= 1                                # the breached plan fell due Oct 26


def test_starting_and_noting_an_item_are_kept_and_the_item_stays_until_its_record_changes(fms_url, sim):
    with sign_in(site(fms_url)) as c:
        plan = next(k for k in keys(c.get("/today").text) if k.startswith("collections:breached:"))
        assert push(c, "start", plan).status_code == 303 and push(c, "note", plan, text="Left a message for her").status_code == 303
        text = view(c)
        assert "In progress" in text and "Left a message for her" in text and "Rhea Mills" in text
        assert "Nothing changed" not in text
        refused = push(c, "finish", plan, text="I looked at it")                                      # a plan is closed by deciding it, not by a word
        assert refused.status_code == 303
        again = view(c)
        assert "Nothing changed. The record closes this one, not a word: staff reinstate or end the plan." in again
        assert "Nothing changed" not in view(c)                                                       # said once
        assert "Rhea Mills Payment plan breached" in view(c)


def test_a_refusal_is_said_once_and_a_visitor_not_signed_in_is_refused(fms_url, sim):
    app = site(fms_url)
    with sign_in(app) as c:
        key = keys(c.get("/today").text)[0]
        push(c, "assign", key, to="janitor")
        first = view(c)
        assert "Nothing changed. Work goes to a staff role or a named person." in first
        assert "Nothing changed" not in view(c)
        assert push(c, "nonsense", key).status_code == 422
        r = c.post("/work/step", data={"token": "not-a-token", "action": "start", "key": key})
        assert r.status_code == 422
    stranger = TestClient(app)
    r = stranger.post("/work/step", data={"token": "a" * 12, "action": "start", "key": key}, follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, "/sign-in")
    with sign_in(app) as fresh:
        assert "In progress" not in view(fresh)                                                       # nothing leaked into a new copy


def test_visiting_today_again_makes_no_second_item(fms_url, sim):
    app = site(fms_url)
    with sign_in(app) as c:
        fd, ident = desk_of(app, c)
        c.get("/today"), c.get("/today")
        fd.sweep()
        c.get("/today")
        opened = [e.payload["key"] for e in fd.ready().stream_events(fd.stream(ident)) if e.kind == "work.opened"]
        assert len(opened) == len(set(opened)) == 28            # the year's items, the protection items, a lien due, a lien file step, three leads and the shop check
        assert sum(key.startswith("lead:") for key in opened) == 3
        assert opened.count('shop:check') == 1
        assert NOW.date() == fd.today()


def test_lien_work_links_to_the_file_and_staff_words_do_not_close_it(fms_url, sim):
    from tests.test_fms import record_of
    from tests.test_fms_lien_pages import step

    with sign_in(site(fms_url)) as c:
        url = record_of(c, "Tom Becker")
        page = c.get(url).text
        section = page.split('id="lien"', 1)[1]
        lease = re.search(r'name="lease" value="([A-Z0-9]+)"', section).group(1)
        case = re.search(r'name="case" value="([A-Z0-9]+)"', section).group(1)
        assert step(c, url, page, action="record_lien_address", lease=lease, case=case,
                    address="123 Main Street, Orlando, FL", basis="written change of address").status_code == 303
        page = c.get(url).text
        assert step(c, url, page, action="prepare_lien_notice", lease=lease, case=case).status_code == 303
        page = c.get(url).text
        assert step(c, url, page, action="record_lien_stop", lease=lease, case=case,
                    kind="court_order", detail="Court order reported", source="Court letter").status_code == 303

        page = c.get("/today").text
        articles = [a for a in page.split("<article") if 'name="key"' in a]
        for words in ("Publisher affidavit needed", "Legal stop: counsel review"):
            item = next(a for a in articles if words in a)
            text = seen(item)
            assert "Tom Becker" in text and "What closes it:" in text
            assert not re.search(r"\b(?:LS|LC|L|T|C)\d{4}\b|waiting for evidence", text, re.I)
            link = re.search(r'href="(/tenants/[^"#]+#lien)"', item).group(1)
            destination = c.get(link)
            assert destination.status_code == 200 and 'id="lien"' in destination.text
            assert "Lien file" in seen(destination.text.split('id="lien"', 1)[1])
            key = re.search(r'name="key" value="([^"]+)"', item).group(1)
            assert push(c, "finish", key, text="I checked it").status_code == 303
            assert words in view(c)


def test_today_lists_the_seeded_shop_count(fms_url, sim):
    with sign_in(site(fms_url)) as c:
        response = c.get('/today')
        assert response.status_code == 200
        text = seen(response.text)
        assert 'Stock count needs review' in text
        assert 'disc lock: book quantity 12, counted 9, difference -3' in text


def test_today_renders_each_shop_work_kind(fms_url, sim):
    from core import shop

    app = site(fms_url)
    with sign_in(app) as c:
        fd, ident = desk_of(app, c)
        store, stream = fd.ready(), fd.stream(ident)
        quote = shop.run(store, stream, shop.Act('today-shop-quote', 'quote_sale', 'staff:office_manager',
                                                 'disc lock', {'quantity': 1}), NOW)
        assert quote.allowed
        assert shop.pay(store, stream, fd.processor, quote.made, 'card_declined', NOW)['status'] == 'failed'
        fd.sweep()
        response = c.get('/today')
        assert response.status_code == 200
        text = seen(response.text)
        assert 'Stock count needs review' in text
        assert 'Shop payment needs review' in text
        assert 'Shop records need review' in text
        assert 'id="shop"' in response.text


def test_the_work_list_shows_each_heading_once_with_its_rows_and_the_counts_add_up(fms_url, sim):
    order = ("overdue", "due", "upcoming")
    with sign_in(site(fms_url)) as c:
        for name in ("all", "mine"):
            page = c.get(f"/today?view={name}").text
            total = int(re.search(rf'view={name}#work"[^>]*>[^<]*<span class="muted">(\d+)</span>', page).group(1))
            ol = page.split('id="today-list"', 1)[1].split("</ol>", 1)[0]
            heads = re.findall(r'<li class="today-group" data-group="(\w+)"><h3>[^<]*</h3><span data-total="(\d+)">', ol)
            rows = re.findall(r'<li data-group="(\w+)"><a', ol)
            assert len(rows) == total and rows == sorted(rows, key=order.index)          # each group's rows together, in order
            assert [g for g, _ in heads] == [g for g in order if g in rows]               # one heading per group
            assert {g: int(n) for g, n in heads} == {g: rows.count(g) for g in set(rows)}
            for g, when in re.findall(r'(?s)<li data-group="(\w+)"><a.*?<span class="desk-when">(\w+) ', ol):
                assert (when == "due") == (g == "upcoming")


def test_a_unit_due_for_a_lien_is_on_today_as_on_collections_and_staff_flag_it_then_open_the_file_from_the_list(fms_url, sim):
    with sign_in(site(fms_url)) as c:
        rows = [r for r in re.findall(r'(?s)<tr>.*?</tr>', c.get("/collections").text) if "Lien eligibility: due" in seen(r)]
        due = [re.search(r'<a href="/tenants/[^"]+">([^<]+)</a>', r).group(1) for r in rows]
        page = c.get("/today").text
        cards = [a for a in page.split("<article") if 'name="key"' in a and "Lien eligibility due" in seen(a)]
        assert due and sorted(re.search(r'<a href="/tenants/[^"#]+#collections">([^<]+)</a>', a).group(1) for a in cards) == sorted(due)
        card = cards[0]
        who = re.search(r'href="(/tenants/[^"#]+)#collections"', card).group(1)       # no lien file yet: the unit's lien step sits with collections
        lease = re.search(r'name="next" value="today"><input type="hidden" name="lease" value="([A-Z0-9]+)">', card).group(1)
        for action, words, after in (("flag_lien_eligible", "Lien eligibility due", "Lien file to open"), ("open_lien_case", "Lien file to open", None)):
            r = c.post(f"{who}/lien", data={"token": token(page), "action": action, "lease": lease, "next": "today"}, follow_redirects=False)
            assert (r.status_code, r.headers["location"]) == (303, "/today#lien")
            page = c.get("/today").text
            mine = [seen(a) for a in page.split("<article") if 'name="key"' in a and f'name="lease" value="{lease}"' in a]
            assert not any(words in a for a in mine)
            assert any(after in a for a in mine) if after else not any("Lien eligibility due" in a or "Lien file to open" in a for a in mine)
        assert "Lien file" in seen(c.get(who).text.split('id="lien"', 1)[1])


def test_an_open_lien_file_shows_its_next_staff_step_on_today_and_the_row_moves_on_with_the_file(fms_url, sim):
    from tests.test_fms import record_of
    from tests.test_fms_lien_pages import step

    def rows(c):
        return [seen(a) for a in c.get("/today").text.split("<article") if 'name="key" value="lien:file:' in a]

    with sign_in(site(fms_url)) as c:
        first = rows(c)
        assert len(first) == 1 and "Tom Becker" in first[0] and "Lien address to record" in first[0] and "Open the lien file" in first[0]
        url = record_of(c, "Tom Becker")
        page = c.get(url).text
        section = page.split('id="lien"', 1)[1]
        lease = re.search(r'name="lease" value="([A-Z0-9]+)"', section).group(1)
        case = re.search(r'name="case" value="([A-Z0-9]+)"', section).group(1)
        step(c, url, page, action="record_lien_address", lease=lease, case=case, address="123 Main Street, Orlando, FL", basis="written change of address")
        now = rows(c)
        assert len(now) == 1 and "Lien notice copy to prepare" in now[0] and "Lien address to record" not in now[0]
        step(c, url, c.get(url).text, action="prepare_lien_notice", lease=lease, case=case)
        now = rows(c)
        assert len(now) == 1 and "Lien records to add" in now[0] and "delivery of the notice" in now[0]
        assert "newspaper advertisement" not in now[0]          # the publisher affidavit has its own row
        done = view(c, "done")
        assert "A written address is on the lien file." in done and "A notice copy is prepared on the lien file." in done
        assert "Prepared the notice copy. The notice copy is prepared" in done and "Recorded the written address. " in done
        assert not re.search(r"\b[a-z]+_[a-z_]+\b", done.split("Decided by staff")[1].split("Closed by")[0])      # no step code


def test_home_lists_todays_first_six_items_in_todays_order_with_how_long_each_has_waited(fms_url, sim):
    with sign_in(site(fms_url)) as c:
        ol = c.get("/today").text.split('id="today-list"', 1)[1].split("</ol>", 1)[0]
        order = re.findall(r'<a href="#item-([^"]+)">', ol)
        rail = c.get("/home").text.split('class="panel desk-needs"', 1)[1].split("</aside>", 1)[0]
        assert re.findall(r'href="/today#item-([^"]+)"', rail) == order[:6]        # one order: Today's, never a second one
        assert f"{len(order) - 6} more on Today" in seen(rail)
        lates = re.findall(r'class="desk-late (act|wait|plain)">([^<]+)<', rail)
        assert len(lates) == 6 and all((tone == "act") == words.endswith(" overdue") for tone, words in lates)


def test_message_counts_use_the_labels_messages_shows():
    from desk.fms import Facility

    class Copy:
        def waiting(self, cases):
            return ["one", "two"]
    cases = [{"handed": False, "waits": False}, {"handed": False, "waits": True}, {"handed": True, "waits": False}, {"handed": False, "waits": False}]
    # closed, answered with a dispute open, handed to staff: each message counted once, as Messages labels it
    assert Facility.message_counts(Copy(), cases) == {"closed": 2, "dispute": 1, "handed": 1, "unread": 2}
