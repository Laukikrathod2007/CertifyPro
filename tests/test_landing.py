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


def test_site_root_is_the_landing_page_with_working_paths(client, monkeypatch):
    monkeypatch.setenv("VERIFY_BASE_URL", "https://certifypro.example")
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    html = response.text
    assert "you can prove." in html
    # relative paths were made absolute so they resolve from /
    assert 'href="/landing/assets/css/page.css' in html
    assert 'href="assets/' not in html and 'src="assets/' not in html
    assert 'href="/landing/docs/"' in html
    # in-page anchors are untouched, sign-in goes to the product
    assert 'href="#how"' in html
    assert 'href="/login"' in html
    # link previews need a full image address, search engines a canonical address
    assert 'content="https://certifypro.example/landing/assets/img/og.png"' in html
    assert '<link rel="canonical" href="https://certifypro.example/">' in html


def test_product_lives_at_login_and_dashboard(client):
    for path in ("/login", "/dashboard"):
        response = client.get(path)
        assert response.status_code in (200, 503), path
        assert "you can prove." not in response.text


def test_robots_and_sitemap(client, monkeypatch):
    monkeypatch.setenv("VERIFY_BASE_URL", "https://certifypro.example")
    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    assert "Disallow: /dashboard" in robots.text and "Disallow: /claim/" in robots.text
    assert "Sitemap: https://certifypro.example/sitemap.xml" in robots.text
    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200 and "<loc>https://certifypro.example/</loc>" in sitemap.text
    assert "/landing/docs/" in sitemap.text
