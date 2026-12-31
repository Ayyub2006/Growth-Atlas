import pytest

from atlas_platform.ads import tokens

NOW = 1_800_000_000
H = "ab" * 16  # a view's hold id


def test_sign_verify_roundtrip_and_page_normalisation():
    t = tokens.sign(5, "A/B/", "strip", NOW, H)
    assert tokens.verify(5, "a/b", "strip", NOW, H, t, now=NOW)


@pytest.mark.parametrize("delta", [0, tokens.TTL_S])
def test_valid_until_the_ttl(delta):
    t = tokens.sign(5, "a", "strip", NOW, H)
    assert tokens.verify(5, "a", "strip", NOW, H, t, now=NOW + delta)


def test_expired_future_and_tampered_tokens_fail():
    t = tokens.sign(5, "a", "strip", NOW, H)
    assert not tokens.verify(5, "a", "strip", NOW, H, t, now=NOW + tokens.TTL_S + 1)
    assert not tokens.verify(5, "a", "strip", NOW, H, t, now=NOW - 120)  # issued in the future
    assert not tokens.verify(6, "a", "strip", NOW, H, t, now=NOW)
    assert not tokens.verify(5, "a", "strip", NOW, "cd" * 16, t, now=NOW)  # another view's hold
    assert not tokens.verify(
        5, "a", "strip", NOW, H, t[:-1] + ("0" if t[-1] != "0" else "1"), now=NOW
    )
    assert not tokens.verify(5, "a", "strip", NOW, H, "", now=NOW)


def test_missing_key_raises_on_sign_and_fails_verify(monkeypatch):
    monkeypatch.delenv("ATLAS_AD_TOKEN_KEY")
    with pytest.raises(tokens.TokenKeyMissing):
        tokens.sign(5, "a", "strip", NOW, H)
    assert not tokens.verify(5, "a", "strip", NOW, H, "x" * 64, now=NOW)
