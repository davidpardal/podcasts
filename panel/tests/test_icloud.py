"""Desde panel, ejecutar python -m unittest discover -s tests -p test_icloud.py"""
import threading
import unittest
from http.client import HTTPConnection
from unittest.mock import Mock
from icloud import Calendar, LocalHandler, ThreadingHTTPServer


class ICloudTest(unittest.TestCase):
    def test_read(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), LocalHandler)
        self.addCleanup(server.server_close)
        server.dav_lock = threading.Lock()
        cal = Mock()
        cal.search.return_value = [Mock(data="""BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:test
DTSTART:20261213T080000Z
SUMMARY:Reunión
RRULE:FREQ=WEEKLY
END:VEVENT
END:VCALENDAR""")]
        server.selected = {"/icloud/test": cal}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)

        def get(path="test", **headers):
            with_connection = HTTPConnection(*server.server_address, timeout=3)
            try:
                with_connection.request("GET", "/icloud/" + path, headers=headers)
                response = with_connection.getresponse()
                return response.status, response.read()
            finally:
                with_connection.close()

        token = {"X-Panel": "icloud"}
        self.assertEqual(get()[0], 403)
        self.assertEqual(get(Host="example.org", **token)[0], 403)
        self.assertEqual(get("other", **token)[0], 404)
        cal.search.assert_not_called()
        status, body = get(**token)
        self.assertEqual(status, 200)
        event = Calendar.from_ical(body).walk("VEVENT")[0]
        self.assertEqual(event["SUMMARY"], "Reunión")
        self.assertEqual(event["RRULE"]["FREQ"], ["WEEKLY"])
        cal.search.return_value = []
        self.assertFalse(Calendar.from_ical(get(**token)[1]).walk("VEVENT"))
        cal.search.side_effect = ValueError("private details")
        status, body = get(**token)
        self.assertEqual(status, 502)
        self.assertNotIn(b"private details", body)
