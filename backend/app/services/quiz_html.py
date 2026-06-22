"""Render a self-contained, single-file HTML quiz page.

The page embeds its own questions and answers, scores entirely client-side, gives
immediate per-question feedback (teach's "tight feedback loop"), and on finish
calls back to retire itself — the server then deletes the file. No external
assets, no auth: the opaque token in the URL is the page's only credential.
"""
import html as html_lib
import json


def render_quiz_html(quiz: dict, week_number: int, theme: str, token: str) -> str:
    # Embed the quiz as JSON; neutralise "</" so it can't close the <script>.
    payload = json.dumps(quiz, ensure_ascii=False).replace("</", "<\\/")
    title = html_lib.escape(quiz.get("title") or f"Week {week_number} — quick check")
    subtitle = html_lib.escape(f"Week {week_number} · {theme}")
    return (
        _TEMPLATE.replace("__TITLE__", title)
        .replace("__SUBTITLE__", subtitle)
        .replace("__QUIZ_JSON__", payload)
        .replace("__TOKEN__", token)
    )


_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<meta name="robots" content="noindex" />
<title>__TITLE__</title>
<style>
  :root {
    --paper: #f7f2e7; --card: #fffdf7; --ink: #2e3326; --ink-soft: #6f6a58;
    --flame: #cd4f22; --flame-soft: #f7e4d8; --moss: #5a7d52; --moss-soft: #e7eede;
    --wrong: #b5462f; --wrong-soft: #f6e0d9; --border: #e7e0cf;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--paper); color: var(--ink);
    font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    line-height: 1.5; padding: 32px 18px 80px;
  }
  .wrap { max-width: 640px; margin: 0 auto; }
  .eyebrow {
    font-size: 11px; letter-spacing: 0.22em; text-transform: uppercase;
    color: var(--flame); font-weight: 700; margin: 0 0 6px;
  }
  h1 {
    font-family: Georgia, "Times New Roman", serif; font-weight: 600;
    font-size: 28px; line-height: 1.2; margin: 0 0 6px;
  }
  .sub { color: var(--ink-soft); font-size: 14px; margin: 0 0 26px; }
  .q {
    background: var(--card); border: 1px solid var(--border); border-radius: 18px;
    padding: 20px 20px 8px; margin-bottom: 16px;
    box-shadow: 0 1px 2px rgba(60,50,30,.05), 0 10px 26px rgba(60,50,30,.05);
  }
  .q-num {
    font-size: 11px; letter-spacing: .12em; text-transform: uppercase;
    color: var(--ink-soft); font-weight: 700; margin-bottom: 8px;
  }
  .q-text { font-size: 16px; font-weight: 600; margin: 0 0 14px; }
  .opt {
    display: block; width: 100%; text-align: left; cursor: pointer;
    background: var(--paper); border: 1.5px solid var(--border); color: var(--ink);
    border-radius: 12px; padding: 11px 14px; margin-bottom: 9px; font-size: 14.5px;
    transition: border-color .15s, background .15s;
  }
  .opt:hover:not(:disabled) { border-color: #c9bfa3; }
  .opt:disabled { cursor: default; }
  .opt.correct { border-color: var(--moss); background: var(--moss-soft); }
  .opt.wrong { border-color: var(--wrong); background: var(--wrong-soft); }
  .opt .mark { float: right; font-weight: 700; }
  .opt.correct .mark { color: var(--moss); }
  .opt.wrong .mark { color: var(--wrong); }
  .explain {
    font-size: 13.5px; color: var(--ink-soft); margin: 4px 2px 14px;
    padding-left: 12px; border-left: 3px solid var(--border); display: none;
  }
  .explain.show { display: block; }
  .footer { margin-top: 24px; text-align: center; }
  .score {
    font-family: Georgia, serif; font-size: 22px; margin-bottom: 14px; display: none;
  }
  .score.show { display: block; }
  button.finish {
    display: none; background: var(--flame); color: #fff; border: 0;
    border-radius: 999px; padding: 13px 30px; font-size: 15px; font-weight: 600;
    cursor: pointer; transition: transform .12s, opacity .15s;
  }
  button.finish.show { display: inline-block; }
  button.finish:hover { transform: translateY(-1px); }
  button.finish:disabled { opacity: .6; cursor: default; transform: none; }
  .retired { display: none; text-align: center; padding: 40px 10px; }
  .retired.show { display: block; }
  .retired h2 { font-family: Georgia, serif; font-size: 24px; margin: 0 0 8px; }
  .retired p { color: var(--ink-soft); font-size: 14.5px; margin: 0; }
  .hint { color: var(--ink-soft); font-size: 13px; margin-top: 10px; }
</style>
</head>
<body>
  <div class="wrap">
    <div id="quiz">
      <p class="eyebrow">Retrieval practice</p>
      <h1>__TITLE__</h1>
      <p class="sub">__SUBTITLE__ · answer from memory — no peeking</p>
      <div id="questions"></div>
      <div class="footer">
        <div class="score" id="score"></div>
        <button class="finish" id="finish">Finish &amp; retire this quiz</button>
        <p class="hint" id="progress"></p>
      </div>
    </div>
    <div class="retired" id="retired">
      <h2>Quiz retired ✓</h2>
      <p>This quiz has been deleted — that's the point of retrieval practice.
         Come back to your plan and keep going.</p>
    </div>
  </div>

<script id="data" type="application/json">__QUIZ_JSON__</script>
<script>
  var TOKEN = "__TOKEN__";
  var data = JSON.parse(document.getElementById("data").textContent);
  var questions = data.questions || [];
  var total = questions.length;
  var answered = 0, score = 0;

  var container = document.getElementById("questions");
  var progressEl = document.getElementById("progress");
  var scoreEl = document.getElementById("score");
  var finishEl = document.getElementById("finish");

  function updateProgress() {
    progressEl.textContent = answered + " of " + total + " answered";
    if (answered === total) {
      var pct = Math.round((score / total) * 100);
      scoreEl.textContent = "You scored " + score + " / " + total + " (" + pct + "%)";
      scoreEl.classList.add("show");
      finishEl.classList.add("show");
      progressEl.textContent = "";
    }
  }

  questions.forEach(function (q, qi) {
    var card = document.createElement("div");
    card.className = "q";
    var num = document.createElement("div");
    num.className = "q-num";
    num.textContent = "Question " + (qi + 1) + " of " + total;
    var text = document.createElement("p");
    text.className = "q-text";
    text.textContent = q.question;
    card.appendChild(num);
    card.appendChild(text);

    var explain = document.createElement("div");
    explain.className = "explain";
    explain.textContent = q.explanation || "";

    (q.options || []).forEach(function (optText, oi) {
      var btn = document.createElement("button");
      btn.className = "opt";
      btn.type = "button";
      var label = document.createElement("span");
      label.textContent = optText;
      btn.appendChild(label);
      btn.addEventListener("click", function () {
        if (card.dataset.locked) return;
        card.dataset.locked = "1";
        var correct = oi === q.answer_index;
        if (correct) score++;
        answered++;
        var opts = card.querySelectorAll(".opt");
        opts.forEach(function (b, bi) {
          b.disabled = true;
          if (bi === q.answer_index) {
            b.classList.add("correct");
            b.insertAdjacentHTML("beforeend", '<span class="mark">✓</span>');
          } else if (bi === oi) {
            b.classList.add("wrong");
            b.insertAdjacentHTML("beforeend", '<span class="mark">✗</span>');
          }
        });
        if (explain.textContent) explain.classList.add("show");
        updateProgress();
      });
      card.appendChild(btn);
    });

    card.appendChild(explain);
    container.appendChild(card);
  });

  updateProgress();

  finishEl.addEventListener("click", function () {
    finishEl.disabled = true;
    finishEl.textContent = "Retiring…";
    fetch("/api/quiz/" + TOKEN + "/complete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ score: score, total: total })
    }).catch(function () {
      /* even if the callback fails, the learner is done — show the retired view */
    }).finally(function () {
      document.getElementById("quiz").style.display = "none";
      document.getElementById("retired").classList.add("show");
    });
  });
</script>
</body>
</html>
"""
