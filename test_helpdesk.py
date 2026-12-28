from concurrent.futures import ThreadPoolExecutor

import pytest
from helpdesk import ONBOARDING_STEPS, Helpdesk


@pytest.fixture
def desk():
    return Helpdesk(":memory:")


def test_urgent_tickets_come_first(desk):
    desk.create_ticket("New mouse", "Ana", "low")
    desk.create_ticket("Cannot sign in", "Tom", "urgent")
    assert [t["title"] for t in desk.list_tickets()] == ["Cannot sign in", "New mouse"]


def test_resolved_ticket_leaves_the_queue_and_keeps_its_note(desk):
    ticket = desk.create_ticket("Printer offline", "Ana")
    desk.update_ticket(ticket["id"], "resolved", "Restarted the print queue")
    assert desk.list_tickets() == []
    assert desk.get_ticket(ticket["id"])["notes"][0]["text"] == "Restarted the print queue"


def test_status_change_needs_a_note(desk):
    ticket = desk.create_ticket("Printer offline", "Ana")
    with pytest.raises(ValueError):
        desk.update_ticket(ticket["id"], "resolved", " ")
    assert desk.get_ticket(ticket["id"])["status"] == "open"


def test_search_puts_best_match_first(desk):
    assert desk.search_articles("wifi drops on mac")[0]["title"] == "Wi-Fi drops on a Mac"
    assert desk.search_articles("payroll") == []


def test_onboarding_assigns_laptop_and_opens_tickets(desk):
    result = desk.onboard("Sara", "LT-001")
    assert result["laptop"]["assigned_to"] == "Sara"
    assert len(result["tickets"]) == len(ONBOARDING_STEPS)


def test_taken_laptop_creates_no_tickets(desk):
    desk.onboard("Sara", "LT-001")
    with pytest.raises(ValueError):
        desk.onboard("Tom", "LT-001")
    assert len(desk.list_tickets()) == len(ONBOARDING_STEPS)


def test_simultaneous_requests_do_not_collide(desk):
    with ThreadPoolExecutor(20) as pool:
        made = list(pool.map(lambda n: desk.create_ticket(f"Ticket {n}", "Ana"), range(500)))
    assert [t["title"] for t in made] == [f"Ticket {n}" for n in range(500)]
    assert len({t["id"] for t in made}) == 500


def test_failed_onboarding_leaves_nothing_behind(desk, monkeypatch):
    create_ticket, calls = desk.create_ticket, []

    def fail_on_third(*args):
        calls.append(args)
        if len(calls) == 3:
            raise RuntimeError("disk full")
        return create_ticket(*args)

    monkeypatch.setattr(desk, "create_ticket", fail_on_third)
    with pytest.raises(RuntimeError):
        desk.onboard("Sara", "LT-001")
    assert desk.list_tickets() == []
    assert len(desk.list_laptops(only_free=True)) == 3
    monkeypatch.undo()
    assert desk.onboard("Sara", "LT-001")["laptop"]["assigned_to"] == "Sara"


@pytest.mark.parametrize("query, title", [
    ("wifi", "Wi-Fi drops on a Mac"),
    ("wi-fi", "Wi-Fi drops on a Mac"),
    ("connection drop", "Wi-Fi drops on a Mac"),
    ("MFA", "Reset multi-factor authentication"),
    ("2FA", "Reset multi-factor authentication"),
    ("two-factor", "Reset multi-factor authentication"),
    ("sound?", "No sound in a meeting room"),
])
def test_search_understands_common_wording(desk, query, title):
    assert [a["title"] for a in desk.search_articles(query)] == [title]


@pytest.mark.parametrize("query", ["the printer is on fire", "the", "machine"])
def test_search_ignores_filler_words_and_partial_matches(desk, query):
    assert desk.search_articles(query) == []


def test_blank_details_are_rejected(desk):
    for action in (
        lambda: desk.create_ticket(" ", "Ana"),
        lambda: desk.create_ticket("New mouse", ""),
        lambda: desk.onboard("  ", "LT-001"),
        lambda: desk.search_articles(" "),
    ):
        with pytest.raises(ValueError, match="cannot be blank"):
            action()
    assert desk.list_tickets() == []
    assert len(desk.list_laptops(only_free=True)) == 3


def test_names_are_trimmed(desk):
    assert desk.create_ticket(" New mouse ", " Ana ")["requester"] == "Ana"
    assert desk.onboard(" Sara ", "LT-001")["laptop"]["assigned_to"] == "Sara"


def test_laptop_tag_works_in_any_case(desk):
    assert desk.onboard("Sara", " lt-001 ")["laptop"]["tag"] == "LT-001"


def test_laptop_errors_say_what_is_wrong(desk):
    desk.onboard("Sara", "LT-001")
    with pytest.raises(ValueError, match="LT-001 is already assigned to Sara"):
        desk.onboard("Tom", "lt-001")
    with pytest.raises(ValueError, match="There is no laptop LT-999"):
        desk.onboard("Tom", "LT-999")
