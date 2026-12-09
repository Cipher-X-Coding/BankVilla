import datetime as dt
import http.client
from concurrent.futures import ThreadPoolExecutor
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from PIL import Image
import server


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_db_path = server.DB_PATH
        cls.original_admin_password = server.ADMIN_PASSWORD
        server.ADMIN_PASSWORD = "unit-test-password"
        cls.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.BankVillaHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "test.sqlite3"
        server.DB_PATH = self.db_path
        server.init_db(self.db_path)
        server.SESSIONS.clear()
        server.LOGIN_ATTEMPTS.clear()
        server.BOOKING_ATTEMPTS.clear()

    def tearDown(self):
        self.temp.cleanup()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=2)
        server.DB_PATH = cls.original_db_path
        server.ADMIN_PASSWORD = cls.original_admin_password

    def request(self, method, path, payload=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        if isinstance(payload, (bytes, bytearray)):
            body = bytes(payload)
        else:
            body = json.dumps(payload).encode() if payload is not None else None
        request_headers = dict(headers or {})
        if payload is not None and not isinstance(payload, (bytes, bytearray)):
            request_headers.setdefault("Content-Type", "application/json")
            request_headers.setdefault("Origin", f"http://127.0.0.1:{self.port}")
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        data = response.read()
        result = (response.status, response.headers, data)
        connection.close()
        return result

    def future_slot(self):
        day = dt.date.today() + dt.timedelta(days=1)
        while day.weekday() == 4:
            day += dt.timedelta(days=1)
        return day.isoformat(), "10:00"

    def test_property_link_has_property_specific_open_graph(self):
        status, _, body = self.request("GET", "/villa/forest-house", headers={"Host": f"127.0.0.1:{self.port}"})
        self.assertEqual(status, 200)
        text = body.decode()
        self.assertIn('property="og:title" content="خانه‌ی جنگل‌نشین در رامسر — بانک ویلا"', text)
        self.assertIn('property="og:image"', text)
        self.assertIn("/assets/og/forest-house.jpg", text)

    def test_availability_and_atomic_booking_conflict(self):
        day, time = self.future_slot()
        status, _, body = self.request("GET", f"/api/availability?slug=forest-house&date={day}")
        self.assertEqual(status, 200)
        self.assertIn(time, json.loads(body)["slots"])
        payload = {"slug": "forest-house", "name": "آزمایش کاربر", "phone": "۰۹۱۲۱۲۳۴۵۶۷", "date": day, "time": time, "appointment": "visit"}
        first = self.request("POST", "/api/bookings", payload)
        second = self.request("POST", "/api/bookings", payload)
        self.assertEqual(first[0], 201)
        self.assertEqual(second[0], 409)

    def test_iranian_phone_formats_and_persian_digits(self):
        self.assertEqual(server.normalize_phone("09123456789"), "09123456789")
        self.assertEqual(server.normalize_phone("+989123456789"), "+989123456789")
        self.assertEqual(server.normalize_phone("۰۹۱۲۳۴۵۶۷۸۹"), "09123456789")
        self.assertEqual(server.normalize_phone("+۹۸۹۱۲۳۴۵۶۷۸۹"), "+989123456789")
        with self.assertRaises(ValueError):
            server.normalize_phone("0912345678")

    def test_bad_phone_and_unavailable_property_are_rejected(self):
        day, time = self.future_slot()
        invalid = {"slug": "forest-house", "name": "آزمایش کاربر", "phone": "123", "date": day, "time": time, "appointment": "visit"}
        self.assertEqual(self.request("POST", "/api/bookings", invalid)[0], 400)
        missing = {**invalid, "slug": "missing-house", "phone": "09121234567"}
        self.assertEqual(self.request("POST", "/api/bookings", missing)[0], 404)

    def test_concurrent_requests_cannot_take_the_same_slot(self):
        day, time = self.future_slot()
        payload = {"slug": "forest-house", "name": "کاربر آزمایش", "phone": "09121234567", "date": day, "time": time, "appointment": "visit"}
        def submit():
            try:
                return server.create_booking(payload)
            except FileExistsError:
                return "conflict"
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: submit(), range(2)))
        self.assertEqual(sum(isinstance(item, dict) for item in outcomes), 1)
        self.assertEqual(outcomes.count("conflict"), 1)

    def test_cancelling_booking_releases_the_slot(self):
        day, time = self.future_slot()
        payload = {"slug": "forest-house", "name": "کاربر آزمایش", "phone": "09121234567", "date": day, "time": time, "appointment": "visit"}
        created = self.request("POST", "/api/bookings", payload)
        booking_id = json.loads(created[2])["id"]
        login = self.request("POST", "/api/admin/login", {"password": "unit-test-password"})
        cookie = login[1].get("Set-Cookie").split(";", 1)[0]
        status, _, _ = self.request("PUT", f"/api/admin/booking/{booking_id}", {"status": "cancelled"}, {"Cookie": cookie})
        self.assertEqual(status, 200)
        available = self.request("GET", f"/api/availability?slug=forest-house&date={day}")
        self.assertIn(time, json.loads(available[2])["slots"])
        self.assertEqual(self.request("POST", "/api/bookings", payload)[0], 201)

    def test_admin_requires_password_and_cookie_session(self):
        self.assertEqual(self.request("GET", "/api/admin/properties")[0], 401)
        cross_origin = self.request("POST", "/api/admin/login", {"password": "unit-test-password"}, {"Origin": "https://another-site.example"})
        self.assertEqual(cross_origin[0], 403)
        login = self.request("POST", "/api/admin/login", {"password": "unit-test-password"})
        self.assertEqual(login[0], 200)
        cookie = login[1].get("Set-Cookie").split(";", 1)[0]
        status, _, body = self.request("GET", "/api/admin/properties", headers={"Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["properties"]), 6)

    def test_admin_upload_is_reencoded_to_webp_with_jpeg_social_card(self):
        login = self.request("POST", "/api/admin/login", {"password": "unit-test-password"})
        cookie = login[1].get("Set-Cookie").split(";", 1)[0]
        image_buffer = io.BytesIO()
        Image.new("RGB", (2400, 1200), (30, 120, 210)).save(image_buffer, format="PNG")
        headers = {
            "Cookie": cookie,
            "Origin": f"http://127.0.0.1:{self.port}",
            "Content-Type": "image/png",
            "X-Create-Og-Preview": "true",
        }
        previous_root, previous_data_dir = server.ROOT, server.DATA_DIR
        server.ROOT = Path(self.temp.name)
        server.DATA_DIR = server.ROOT / "data"
        try:
            status, _, body = self.request("POST", "/api/admin/upload", image_buffer.getvalue(), headers)
            self.assertEqual(status, 201)
            response = json.loads(body)
            self.assertEqual(response["format"], "image/webp")
            self.assertTrue(response["url"].endswith(".webp"))
            self.assertTrue(response["og_url"].endswith("-og.jpg"))
            webp_path = server.ROOT / response["url"].lstrip("/")
            og_path = server.ROOT / response["og_url"].lstrip("/")
            with Image.open(webp_path) as uploaded:
                self.assertEqual(uploaded.format, "WEBP")
                self.assertEqual(uploaded.size, (1800, 900))
            with Image.open(og_path) as social_card:
                self.assertEqual(social_card.format, "JPEG")
                self.assertEqual(social_card.size, (1200, 630))
        finally:
            server.ROOT, server.DATA_DIR = previous_root, previous_data_dir

    def test_admin_can_publish_property_and_open_availability(self):
        login = self.request("POST", "/api/admin/login", {"password": "unit-test-password"})
        cookie = login[1].get("Set-Cookie").split(";", 1)[0]
        headers = {"Cookie": cookie}
        property_data = {
            "slug": "sample-new-villa", "title": "ویلای آزمایشی", "city": "رامسر", "province": "مازندران", "kind": "ویلای مستقل",
            "tag": "جدید", "price": "تماس بگیرید", "price_note": "تومان", "type": "villa", "area": "200", "land": "400",
            "rooms": "3", "baths": "2", "year": "1405", "description": "توضیح آزمایشی", "amenities": ["پارکینگ"],
            "address": "رامسر", "note": "با هماهنگی", "latitude": "36.9031", "longitude": "50.6584", "google_maps_url": "https://maps.app.goo.gl/example", "neshan_url": "https://neshan.org/maps/@36.9031,50.6584,16z,0p", "images": ["/assets/images/villa-forest.webp"], "og_image": "/assets/og/forest-house.jpg", "active": True
        }
        status, _, body = self.request("POST", "/api/admin/property", property_data, headers)
        self.assertEqual(status, 201)
        created = json.loads(body)
        self.assertEqual(created["url"], "/villa/sample-new-villa")
        self.assertEqual(created["property"]["latitude"], "36.9031")
        status, _, public_body = self.request("GET", "/api/properties/sample-new-villa")
        self.assertEqual(status, 200)
        public_property = json.loads(public_body)
        self.assertEqual(public_property["longitude"], "50.6584")
        self.assertEqual(public_property["google_maps_url"], "https://maps.app.goo.gl/example")
        self.assertTrue(public_property["neshan_url"].startswith("https://neshan.org/maps/"))
        invalid_map_link = {**property_data, "slug": "unsafe-map-link", "google_maps_url": "https://not-google.example/location"}
        self.assertEqual(self.request("POST", "/api/admin/property", invalid_map_link, headers)[0], 400)
        invalid_location = {**property_data, "slug": "partial-location-villa", "longitude": ""}
        self.assertEqual(self.request("POST", "/api/admin/property", invalid_location, headers)[0], 400)
        outside_location = {**property_data, "slug": "outside-location-villa", "latitude": "91"}
        self.assertEqual(self.request("POST", "/api/admin/property", outside_location, headers)[0], 400)
        day, time = self.future_slot()
        status, _, _ = self.request("POST", "/api/admin/availability", {"slug": "sample-new-villa", "date": day, "time": time}, headers)
        self.assertEqual(status, 200)
        status, _, body = self.request("GET", f"/api/availability?slug=sample-new-villa&date={day}")
        self.assertEqual(status, 200)
        self.assertIn(time, json.loads(body)["slots"])

    def test_old_query_link_redirects_to_pretty_slug(self):
        status, headers, _ = self.request("GET", "/?villa=ridge-villa")
        self.assertEqual(status, 302)
        self.assertEqual(headers.get("Location"), "/villa/ridge-villa")

    def test_head_and_reverse_proxy_metadata(self):
        status, headers, body = self.request("HEAD", "/villa/ridge-villa", headers={"Host": f"127.0.0.1:{self.port}", "X-Forwarded-Host": "preview.example", "X-Forwarded-Proto": "https"})
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        self.assertGreater(int(headers.get("Content-Length")), 0)
        # Verify secure cookies work behind the HTTPS preview proxy.
        login = self.request("POST", "/api/admin/login", {"password": "unit-test-password"}, {"Origin": "https://preview.example", "X-Forwarded-Host": "preview.example:443", "X-Forwarded-Proto": "https"})
        self.assertEqual(login[0], 200)
        self.assertIn("Secure", login[1].get("Set-Cookie"))

    def test_cross_origin_booking_is_rejected(self):
        day, time = self.future_slot()
        payload = {"slug": "forest-house", "name": "کاربر آزمایش", "phone": "09121234567", "date": day, "time": time, "appointment": "visit"}
        response = self.request("POST", "/api/bookings", payload, {"Origin": "https://another-site.example"})
        self.assertEqual(response[0], 403)


if __name__ == "__main__":
    unittest.main()
