"""Pure rendering checks for the optional local redirect helper."""

import re

import pytest

from app.auth.recovery_page import page


def test_recovery_callback_pins_project_and_removes_fragment():
    body, policy = page("synthetic", "sb_publishable_example")
    html = body.decode()
    assert "connect-src https://synthetic.supabase.co;" in policy
    assert "form-action 'none'" in policy and "frame-ancestors 'none'" in policy
    assert 'history.replaceState(null, "", "/")' in html
    assert html.index("history.replaceState") < html.index("await auth(")
    assert 'fragment.get("type") !== "recovery"' in html
    assert "localStorage" not in html and "sessionStorage" not in html
    assert "refresh_token" not in html
    assert "https://synthetic.supabase.co/auth/v1" in html
    assert "__SCRIPT__" not in html and "__KEY__" not in html
    nonces = re.findall(r'nonce="([^"]+)"', html)
    assert len(nonces) == 2 and nonces[0] == nonces[1]
    assert f"script-src 'nonce-{nonces[0]}'" in policy
    assert policy != page("synthetic", "sb_publishable_example")[1]


@pytest.mark.parametrize(
    "ref,key",
    [
        ("test.example.com", "sb_publishable_example"),
        ("synthetic", "sb_secret_private"),
        ("synthetic", "sb_publishable_</script>"),
    ],
)
def test_refuses_private_or_malformed_configuration(ref, key):
    with pytest.raises(ValueError):
        page(ref, key)
