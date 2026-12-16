"""Offline regression tests; no HA install, credentials, or network required."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "orlen_test_integration"
pkg = types.ModuleType(PACKAGE)
pkg.__path__ = [str(ROOT / "custom_components" / "polish_shipment_tracking")]
sys.modules[PACKAGE] = pkg
const = types.ModuleType(PACKAGE + ".const")
const.DOMAIN = "polish_shipment_tracking"
sys.modules[const.__name__] = const
api_helpers = types.ModuleType(PACKAGE + ".api_helpers")
api_helpers.request_json = AsyncMock()
sys.modules[api_helpers.__name__] = api_helpers

from orlen_test_integration import api_orlen as api, helpers


def account():
    # Only the fields needed to reproduce the stale account feed; no PIN/contact.
    return {"barcode": "TEST123", "statusid": "intransit",
            "statusname": "Paczka w transporcie",
            "lastUpdate": "2026-11-25T08:42:51.217", "archiveshipment": False}


def public():
    return {"status": "OK", "truckNo": "TEST123", "history": [
        {"date": "25-11-2026, 14:00", "code": "680",
         "label": "Twoja paczka jest już w drodze do punktu odbioru"},
        {"date": "25-11-2026, 14:32", "code": "690",
         "label": "Twoja paczka czeka na odbiór w punkcie"}]}


class StatusTests(unittest.TestCase):
    def parcel(self):
        return api.OrlenApi._normalize(account())

    def assert_unchanged(self, data, parcel=None):
        parcel = self.parcel() if parcel is None else parcel
        before = copy.deepcopy(parcel)
        api._apply_public_status(parcel, data)
        self.assertEqual(parcel, before)

    def test_reproduces_issue_and_fixes_pickup(self):
        parcel = self.parcel()
        self.assertEqual(helpers.normalize_status(helpers.get_raw_status(parcel, "orlen"), "orlen"), "in_transport")
        api._apply_public_status(parcel, public())
        self.assertEqual(helpers.normalize_status(helpers.get_raw_status(parcel, "orlen"), "orlen"), "waiting_for_pickup")
        self.assertEqual(parcel["statusname"], public()["history"][-1]["label"])
        self.assertEqual(parcel["_raw_response"], account())
        self.assertFalse(helpers.is_delivered(parcel, "orlen"))

    def test_history_order_does_not_matter(self):
        data = public()
        data["history"].reverse()
        parcel = self.parcel()
        api._apply_public_status(parcel, data)
        self.assertEqual(parcel["public_tracking"]["code"], "690")

    def test_exact_reported_account_status_without_public_api(self):
        for label in ["Paczka w drodze do punktu odbioru",
                      "Twoja paczka jest już w drodze do punktu odbioru",
                      "  PACZKA W DRODZE DO PUNKTU ODBIORU.  "]:
            with self.subTest(label=label):
                parcel = api.OrlenApi._normalize({**account(), 'statusname': label,
                                                  'lastUpdate': '2026-12-16T12:00:00'})
                self.assertEqual(helpers.normalize_status(helpers.get_raw_status(parcel, 'orlen'), 'orlen'),
                                 'handed_out_for_delivery')
                data = public()
                data['history'] = data['history'][:1]  # Older public event cannot be applied.
                api._apply_public_status(parcel, data)
                self.assertEqual(helpers.normalize_status(helpers.get_raw_status(parcel, 'orlen'), 'orlen'),
                                 'handed_out_for_delivery')

    def test_other_account_transport_and_terminal_states_are_preserved(self):
        for sid, label, expected in [
            ('intransit', 'Paczka w transporcie', 'in_transport'),
            ('intransit', 'Paczka w sortowni', 'in_transport'),
            ('intransit', 'Paczka w drodze do sortowni', 'in_transport'),
            ('intransit', None, 'in_transport'),
            ('deposited', 'Paczka w drodze do punktu odbioru', 'waiting_for_pickup'),
            ('collected', 'Paczka w drodze do punktu odbioru', 'delivered'),
            ('returned', 'Paczka w drodze do punktu odbioru', 'returned'),
        ]:
            with self.subTest(sid=sid, label=label):
                parcel = {'statusid': sid, 'statusname': label}
                self.assertEqual(helpers.normalize_status(helpers.get_raw_status(parcel, 'orlen'), 'orlen'), expected)

    def test_code_680_is_delivery_but_general_transport_is_not(self):
        for code, label, expected in [
            ("680", "Twoja paczka jest już w drodze do punktu odbioru", "handed_out_for_delivery"),
            (680, "Twoja paczka jest już w drodze do punktu odbioru", "handed_out_for_delivery"),
            ("100", "Twoja paczka została przyjęta w sortowni Rzeszów", "in_transport"),
            ("653", "Twoja paczka znajduje się w sortowni Katowice", "in_transport"),
        ]:
            with self.subTest(code=code):
                data = public()
                data["history"] = [{"date": "25-11-2026, 14:00", "code": code, "label": label}]
                parcel = self.parcel()
                api._apply_public_status(parcel, data)
                self.assertEqual(helpers.normalize_status(helpers.get_raw_status(parcel, "orlen"), "orlen"), expected)
                self.assertEqual(parcel["statusname"], label)
                self.assertFalse(helpers.is_delivered(parcel, "orlen"))

    def test_delivery_same_minute_and_stale_delivery(self):
        data = public()
        data["history"] = data["history"][:1]
        for update, status, expected in [
            ("2026-11-25T14:00:51.217", "intransit", "handed_out_for_delivery"),
            ("2026-11-25T13:00:51Z", "intransit", "handed_out_for_delivery"),
            ("2026-11-25T14:01:00", "intransit", "in_transport"),
            ("2026-11-25T14:00:51.217", "deposited", "waiting_for_pickup"),
            ("2026-11-25T14:00:51.217", "collected", "delivered"),
        ]:
            with self.subTest(update=update, status=status):
                parcel = self.parcel()
                parcel.update(last_update=update, statusid=status)
                api._apply_public_status(parcel, data)
                self.assertEqual(helpers.normalize_status(helpers.get_raw_status(parcel, "orlen"), "orlen"), expected)

    def test_pickup_replaces_delivery(self):
        parcel = self.parcel()
        data = public()
        data["history"] = data["history"][:1]
        api._apply_public_status(parcel, data)
        self.assertEqual(helpers.normalize_status(helpers.get_raw_status(parcel, "orlen"), "orlen"), "handed_out_for_delivery")
        api._apply_public_status(parcel, public())
        self.assertEqual(helpers.normalize_status(helpers.get_raw_status(parcel, "orlen"), "orlen"), "waiting_for_pickup")

    def test_older_equal_and_newer_account_updates(self):
        for date in ["2026-11-25T14:32:00", "2026-11-25T15:00:00",
                     "2026-11-25T13:32:00Z", None, "invalid"]:
            with self.subTest(date=date):
                parcel = self.parcel()
                parcel["last_update"] = date
                self.assert_unchanged(public(), parcel)

    def test_wrong_number_and_bad_status(self):
        for field, value in [("truckNo", "OTHER"), ("status", "guest"),
                             ("status", "logged"), ("history", []), ("history", None)]:
            with self.subTest(field=field, value=value):
                data = public()
                data[field] = value
                self.assert_unchanged(data)

    def test_latest_unknown_is_not_replaced_by_older_pickup(self):
        data = public()
        data["history"].append({"date": "25-11-2026, 15:00", "label": "Nowy nieznany status"})
        self.assert_unchanged(data)

    def test_ambiguous_or_invalid_dates(self):
        for event in [public()["history"][-1], {"date": "invalid", "label": "Paczka odebrana"}, None]:
            with self.subTest(event=event):
                data = public()
                data["history"].append(event)
                self.assert_unchanged(data)

    def test_actual_history_descriptions(self):
        cases = [
            ("Twoja paczka jest w trakcie przygotowania przez nadawcę", "created"),
            ("Z przyjemnością informujemy, że Twoja paczka została nadana", "in_transport"),
            ("Twoja paczka została odebrana przez kuriera i ruszyła w drogę", "in_transport"),
            ("Twoja paczka została przyjęta w sortowni Poznań", "in_transport"),
            ("Twoja paczka znajduje się w sortowni Katowice", "in_transport"),
            ("Twoja paczka jest już w drodze do punktu odbioru", "handed_out_for_delivery"),
            ("Twoja paczka czeka na odbiór w punkcie", "waiting_for_pickup"),
            ("Paczka odebrana przez odbiorcę", "delivered"),
            ("Paczka nie została odebrana", "returned"),
            ("Paczka anulowana", "cancelled"),
        ]
        for label, expected in cases:
            with self.subTest(label=label):
                self.assertEqual(helpers.normalize_status(label, "orlen"), expected)

    def test_jsonp_and_json(self):
        body = json.dumps(public())
        for text in [body, "callback(" + body + ");"]:
            self.assertEqual(api._decode_public_tracking(text), public())
        for text in ["alert(1)", "[]", "callback({});alert(1);"]:
            with self.assertRaises((ValueError, json.JSONDecodeError)):
                api._decode_public_tracking(text)


class Response:
    def __init__(self, body=None, error=None):
        self.body, self.error = body, error

    async def __aenter__(self):
        if self.error:
            raise self.error
        return self

    async def __aexit__(self, *args):
        pass

    def raise_for_status(self):
        pass

    async def text(self):
        return self.body


class Session:
    def __init__(self, response):
        self.response, self.calls = response, []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_reported_delivery_survives_public_timeout(self):
        client = api.OrlenApi(Session(Response(error=asyncio.TimeoutError())))
        parcel = api.OrlenApi._normalize({**account(), 'statusname': 'Paczka w drodze do punktu odbioru'})
        await client._refresh_public_status(parcel)
        self.assertEqual(helpers.normalize_status(helpers.get_raw_status(parcel, 'orlen'), 'orlen'),
                         'handed_out_for_delivery')

    async def test_incoming_feed_and_refresh(self):
        session = Session(Response("callback(" + json.dumps(public()) + ");"))
        client = api.OrlenApi(session, phone="TEST_PHONE", device_id="TEST_DEVICE")
        incoming = account()
        incoming["receiver"] = {"phone": "TEST_PHONE"}
        outgoing = dict(incoming, receiver={"phone": "OTHER"}, barcode="OUTGOING")
        client._request = AsyncMock(return_value={"data": {"data": [incoming, outgoing]}})
        parcels = await client.get_parcels()
        self.assertEqual(len(parcels), 1)
        self.assertEqual(helpers.normalize_status(helpers.get_raw_status(parcels[0], "orlen"), "orlen"), "waiting_for_pickup")
        self.assertEqual(len(session.calls), 1)
        _, kwargs = session.calls[0]
        self.assertEqual(kwargs["params"], {"id": "TEST123", "jsonp": "callback"})
        self.assertNotIn("Authorization", kwargs["headers"])

    async def test_failure_keeps_original_parcel(self):
        for response in [Response(error=asyncio.TimeoutError()), Response("bad json"),
                         Response(error=RuntimeError("HTTP failure"))]:
            client = api.OrlenApi(Session(response))
            parcel = api.OrlenApi._normalize(account())
            before = copy.deepcopy(parcel)
            await client._refresh_public_status(parcel)
            self.assertEqual(parcel, before)

    async def test_terminal_and_archived_not_requested(self):
        session = Session(Response("must not be read"))
        client = api.OrlenApi(session)
        for field, value in [("archived", True), ("statusid", "collected"),
                             ("statusid", "returned"), ("statusid", "cancelled")]:
            parcel = api.OrlenApi._normalize(account())
            parcel[field] = value
            await client._refresh_public_status(parcel)
        self.assertEqual(session.calls, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
