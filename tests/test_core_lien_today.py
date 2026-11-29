"""An open lien file's next staff step as Today lists it: one row per file, read from the file's own state, and no row for a step the
gate would refuse."""
from core import delinquency as col
from core import work
from tests.test_core_delinquency import NOW, do
from tests.test_core_liens import ADDRESS, approve, complete, opened, owed, staff


def rows(store, s):
    return [(c.kind, c.role, c.what) for c in work._lien_files(store.books(s), NOW)]


def test_each_step_of_an_open_file_is_one_row_through_approval_and_listing():
    s = "visitor:lt1"
    store, t, lease = opened(s)
    assert rows(store, s) == [("lien address", "office_manager", "Lien address to record")]
    assert staff(store, s, t, lease, "record_lien_address", ADDRESS).allowed
    assert rows(store, s) == [("lien notice copy", "office_manager", "Lien notice copy to prepare")]
    assert staff(store, s, t, lease, "prepare_lien_notice").allowed
    assert [r[0] for r in rows(store, s)] == ["lien records"]
    complete(store, s, t, lease)
    assert rows(store, s) == [("lien approval", "manager", "Lien file to approve")]      # only a manager approves
    assert approve(store, s, t, lease).allowed
    assert rows(store, s) == [("lien listing", "office_manager", "Lien file to list")]


def test_no_row_asks_for_a_file_step_once_the_unit_is_no_longer_due():
    s = "visitor:lt2"
    store, t, lease = opened(s)
    do(store, s, lambda led: led.receive_payment(t, owed(store, s, t), NOW))
    assert col.step_state(store.books(s), lease, "lien", NOW, ignore_recorded=True)[0] != "eligible"
    assert rows(store, s) == []
