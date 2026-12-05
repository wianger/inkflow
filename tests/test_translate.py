import json
from unittest.mock import Mock

import pytest

from rssbuild import translate


@pytest.fixture
def model(monkeypatch):
    """Replace the API with a function of each segment; returns the segments sent."""
    sent: list[str] = []

    def use(transform):
        def chat(content, system, json_mode):
            if not json_mode:
                return "中文标题"
            segments = json.loads(content)["segments"]
            sent.extend(segments)
            return json.dumps({"segments": [transform(s) for s in segments]}, ensure_ascii=False)

        monkeypatch.setattr(translate, "_chat", chat)
        monkeypatch.setattr(translate.time, "sleep", lambda _: None)
        return sent

    return use


def test_code_math_and_charts_never_reach_the_model(model):
    protected = [
        '<pre><code>print("original")</code></pre>',
        '<math display="block"><mi>x</mi></math>',
        '<svg viewBox="0 0 10 10"><text>Chart</text></svg>',
    ]
    sent = model(lambda s: "中文：" + s)
    title, body = translate.translate_article(
        "Example", "<p>English prose with <code>f(x)</code> inside</p>" + "".join(protected)
    )
    assert title == "中文标题"
    assert "中文：English prose with <code>f(x)</code> inside" in body
    for markup in protected:
        assert markup in body  # byte for byte
    assert sent == ["English prose with <t0/> inside"]


def test_one_wrapper_around_the_whole_article_is_split_into_paragraphs(model):
    # The bug this design fixes: a body wrapped in one <div> went out as one huge chunk.
    html = "<div><div>" + "".join(f"<p>Paragraph number {i} of a long article.</p>" for i in range(100)) + "</div></div>"
    sent = model(lambda s: "中文段落")
    body = translate.translate_html(html)
    assert len(sent) == 100
    assert body.count("<p>中文段落</p>") == 100
    assert body.startswith("<div><div><p>")


def test_links_keep_their_targets_when_the_model_reorders_them(model):
    html = '<p>See <a href="https://a.org/x?y=1&amp;z=2">the paper</a> and <em>the code</em> for details.</p>'
    model(lambda s: "详见<t1>代码</t1>和<t0>论文</t0>。")
    assert translate.translate_html(html) == '<p>详见<em>代码</em>和<a href="https://a.org/x?y=1&amp;z=2">论文</a>。</p>'


def test_whitespace_is_collapsed_and_empty_formatting_gets_no_marker(model):
    sent = model(lambda s: "中文")
    translate.translate_html("<p>\n   Some   text <span>&nbsp;</span><b></b>in a\n   paragraph here.</p>")
    assert sent == ["Some text in a paragraph here."]


def test_lost_markers_fall_back_to_plain_text(model):
    html = '<p>A sentence with <a href="u">a link</a> and <code>x</code> in it.</p>'
    model(lambda s: "丢了链接，保留<t1/>。" if "<t0>" not in s else "丢了链接")
    assert translate.translate_html(html) == "<p>丢了链接，保留<code>x</code>。</p>"


def test_english_replies_fail_the_article(model):
    model(lambda s: "Something else entirely, said in English words.")
    with pytest.raises(translate.TranslationError):
        translate.translate_html("<p>This English sentence has more than six words in it.</p>")


@pytest.mark.parametrize(
    ("html", "reply"),
    [
        ("<p>Jared Kaplan, Sam McCandlish, Tom Henighan, Tom Brown, Benjamin Chess</p>", lambda s: s),
        (
            "<p>[3] Smith, J. &amp; Doe, A. “Scaling laws for neural language models.” arXiv, 2020.</p>",
            lambda s: s.replace("&amp;", "&").replace("“", '"').replace("”", '"'),
        ),
    ],
    ids=["names", "reference"],
)
def test_names_and_references_may_come_back_unchanged(model, html, reply):
    model(reply)
    assert "Kaplan" in translate.translate_html(html) or "Scaling laws" in translate.translate_html(html)


def reply(status, text="中文"):
    r = Mock(status_code=status, text="error")
    r.json.return_value = {"model": "m", "choices": [{"message": {"content": text}}]}
    r.raise_for_status.side_effect = None if status == 200 else Exception(f"HTTP {status}")
    return r


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    monkeypatch.setattr(translate.time, "sleep", lambda _: None)

    def respond(*replies):
        post = Mock(side_effect=list(replies))
        monkeypatch.setattr(translate.niquests, "post", post)
        return post

    return respond


def test_client_errors_fail_at_once(api):
    post = api(reply(401))
    with pytest.raises(translate.TranslationError):
        translate.translate_title("Hello")
    assert post.call_count == 1


def test_rate_limits_and_server_errors_are_retried(api):
    post = api(reply(429), reply(503), reply(200))
    assert translate.translate_title("Hello") == "中文"
    assert post.call_count == 3
