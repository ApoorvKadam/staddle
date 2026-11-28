"""The pages agree with each other on the same facts: what was paid this month, a late tenant's overlock, lien step and
rent-increase row, and what is on file for a lease adopted from the books."""
import re

from tests.test_fms import seen, sign_in, site
from tests.test_fms_renting_pages import desk_of
from desk.fms import Facility


def test_home_and_billing_show_the_same_paid_figure(fms_url, sim):
    with sign_in(site(fms_url)) as client:
        home = seen(client.get('/home').text)
        billing = seen(client.get('/billing').text)
        paid_home = re.search(r'bills paid (\$[\d,]+\.\d\d)', home).group(1)
        paid_billing = re.search(r'Paid (\$[\d,]+\.\d\d)', billing).group(1)
        assert paid_home == paid_billing


def test_an_overlocked_tenant_reads_the_same_on_gate_collections_and_rent_increases(fms_url, sim):
    with sign_in(site(fms_url)) as client:
        gate = seen(client.get('/gate').text)
        assert re.search(r'Gus Walsh [A-C]\d+ Code still opens the gate; overlocked since \w+ \d+', gate)
        assert not re.search(r'Gus Walsh [A-C]\d+ Code set and read back', gate)
        collections = seen(client.get('/collections').text)
        assert re.search(r'Gus Walsh .{0,80}?Overlock: recorded Since .{0,40}?Lien eligibility: due', collections)
        increases = seen(client.get('/rent-increases').text)
        assert re.search(r'Gus Walsh Past due \$[\d,]+\.\d\d, \d+ days, overlocked', increases)


def test_an_adopted_lease_names_its_start_not_a_staddle_date(fms_url, sim):
    app = site(fms_url)
    with sign_in(app) as client:
        fd, ident = desk_of(app, client)
        people = Facility(fd, ident).people
        nora = next(p for p in people.values() if p['name'] == 'Nora Feld')
        text = seen(client.get('/tenants/' + nora['slug']).text)
        assert 'before Staddle' not in text and re.search(r'Terms on file since Oct \d+', text)
