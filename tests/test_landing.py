"""The public landing page at /landing (built in CertifyPro_Landing, synced into app/static/landing)."""


def test_landing_serves_html_without_login(client):
    response = client.get("/landing/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<h1" in response.text
    assert "Certificates" in response.text and "you can prove." in response.text


def test_landing_without_trailing_slash_redirects(client):
    response = client.get("/landing", follow_redirects=False)
    assert response.status_code in (307, 308)
    assert response.headers["location"].endswith("/landing/")


def test_landing_assets_are_served(client):
    css = client.get("/landing/assets/css/page.css")
    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")
    font = client.get("/landing/assets/fonts/switzer-500.woff2")
    assert font.status_code == 200


def test_landing_does_not_expose_files_outside_its_folder(client):
    for path in ("/landing/../main.py", "/landing/%2e%2e/main.py", "/landing/..%2f..%2f.env"):
        response = client.get(path)
        assert response.status_code == 404, path


def test_app_home_still_serves_the_app(client):
    # The landing page does not replace / ; that is a separate decision.
    response = client.get("/")
    assert response.status_code in (200, 503)
    assert "Event certificates, out by dawn" not in response.text
