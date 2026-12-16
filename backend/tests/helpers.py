"""Shared test helpers."""

PASSWORD = "correct-horse-9"


def auth(client, email="seller@example.com", password=PASSWORD):
    """Register (if needed) and log in; return the Authorization header."""
    client.post("/api/auth/register", json=dict(email=email, password=password))
    response = client.post("/api/auth/login", json=dict(email=email, password=password))
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}
