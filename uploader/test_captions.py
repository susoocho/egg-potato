from captions import POOL, from_name, pick


def test_caption_from_file_name():
    assert from_name("그네__POV: he did it again.mp4") == ["POV: he did it again"]
    assert from_name("그네__a | b.mp4") == ["a", "b"]
    assert from_name("그네.mp4") == []
    assert pick("그네__a | b.mp4", 3) == ["a", "b", "a"]


def test_pool_picks_differ_per_variant_and_are_stable():
    got = pick("그네.mp4", 5)
    assert len(set(got)) == 5 and all(g in POOL for g in got)
    assert pick("그네.mp4", 5) == got
    assert pick("그네__.mp4", 5) == got  # empty caption text falls back to the pool


def test_ng_detection_and_pool():
    from captions import NG_POOL, is_ng
    assert is_ng("IMG_3314 NG.MOV") and is_ng("NG_그네.mp4")
    assert not is_ng("IMG_3314.MOV") and not is_ng("Ngong.mp4")
    assert is_ng("IMG_3314.MOV", ["3314"]) and not is_ng("IMG_3315.MOV", ["3314"])
    got = pick("IMG_3314.MOV", 5, NG_POOL)
    assert len(set(got)) == 5 and all(g in NG_POOL for g in got)


def test_pool_uses_egg_and_potato_and_has_no_clip_specific_lines():
    from captions import NG_POOL
    lines = POOL + NG_POOL
    assert len(POOL) >= 60 and len(set(lines)) == len(lines)
    nick = [t for t in lines if any(k in t.lower() for k in ("egg", "potato", "🥚", "🥔"))]
    assert len(nick) / len(lines) > 0.9
    for bad in ("his face", "really said", "not hungry", "didn't see that coming"):
        assert not any(bad in t for t in lines)


def test_different_originals_get_different_sets():
    sets = {tuple(sorted(pick(f"IMG_{n}.MOV", 5))) for n in range(3300, 3330)}
    assert len(sets) == 30


def test_emoji_drawn_in_colour(tmp_path):
    import pytest
    from PIL import Image
    import captions
    if not captions._can_draw_emoji():
        pytest.skip("no colour emoji font here")
    img = Image.open(captions.make_png("Egg 🥚", tmp_path / "c.png")).convert("RGBA")
    coloured = sum(1 for r, g, b, a in img.getdata() if a > 200 and abs(r - b) > 60)
    assert coloured > 200  # the egg is orange, the text is white/black


def test_parse_and_match_requests():
    from captions import match_request, parse_requests
    r = parse_requests("3318: Egg carried this one 🥚 | Tag your potato 🥔; 3320: Potato had ONE job\nbad line")
    assert r == {"3318": ["Egg carried this one 🥚", "Tag your potato 🥔"], "3320": ["Potato had ONE job"]}
    assert match_request("IMG_3318.MOV", r) == r["3318"]
    assert match_request("IMG_33180.MOV", r) == [] and match_request("IMG_3319.MOV", r) == []


def test_plan_versions():
    from captions import parse_requests, plan_versions
    assert plan_versions("IMG_1.MOV", set()) == [("IMG_1_clean.mp4", "")]
    assert plan_versions("IMG_1.MOV", {"IMG_1_clean.mp4"}) == []
    r = parse_requests("1: a | b")
    assert plan_versions("IMG_1.MOV", {"IMG_1_c1.mp4"}, r) == [("IMG_1_c2.mp4", "a"), ("IMG_1_c3.mp4", "b")]
    assert plan_versions("IMG_1__hi.MOV", set()) == [("IMG_1_c1.mp4", "hi")]
    auto = plan_versions("IMG_1.MOV", set(), auto=True)
    assert [n for n, _ in auto] == [f"IMG_1_{i}.mp4" for i in range(1, 6)] and all(t for _, t in auto)
