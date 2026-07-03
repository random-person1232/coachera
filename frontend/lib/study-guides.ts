// Hand-curated example study guides. These are real, useful weekly plans —
// not AI-filler — because they are the public, indexable face of the product:
// each page targets "study guide / study plan for <topic>" search intent and
// demonstrates exactly what the app generates. Keep the quality bar high;
// thin or templated content here does more SEO harm than good.

export interface GuideTask {
  kind: "watch" | "read" | "practice" | "review";
  title: string;
  detail?: string;
}

export interface GuideWeek {
  title: string;
  focus: string;
  tasks: GuideTask[];
}

export interface GuideResource {
  name: string;
  url: string;
  why: string;
}

export interface GuideFaq {
  q: string;
  a: string;
}

export interface StudyGuide {
  slug: string;
  topic: string;
  /** <title> for the page, under ~60 chars where possible. */
  seoTitle: string;
  metaDescription: string;
  /** The on-page H1. */
  heading: string;
  level: string;
  hoursPerWeek: string;
  summary: string[];
  resources: GuideResource[];
  weeks: GuideWeek[];
  faq: GuideFaq[];
  /** ISO date of last human review — surfaces in metadata + sitemap. */
  updated: string;
}

export const STUDY_GUIDES: StudyGuide[] = [
  {
    slug: "learn-python",
    topic: "Python",
    seoTitle: "Python Study Guide — 8-Week Plan for Beginners",
    metaDescription:
      "A free 8-week Python study guide for complete beginners: weekly goals, real resources like Automate the Boring Stuff, and practice projects. Follow it as-is or generate a personalized version.",
    heading: "Python study guide: 8 weeks from zero to first projects",
    level: "Complete beginner",
    hoursPerWeek: "5–7 hours",
    summary: [
      "This plan takes you from never having programmed to writing small, genuinely useful Python programs in eight weeks. It leans on two community favorites — the official Python tutorial and Automate the Boring Stuff — and puts practice before theory: every week ends with code you wrote yourself.",
      "The most common failure mode for self-taught Python is tutorial-hopping: watching a fourth 'Python full course' instead of writing code. The weekly structure below exists to prevent exactly that. If you finish a week early, start the project — don't start another course.",
    ],
    resources: [
      {
        name: "Automate the Boring Stuff with Python",
        url: "https://automatetheboringstuff.com",
        why: "Free online book, the most-recommended beginner resource on r/learnpython — teaches Python through tasks you actually want to automate.",
      },
      {
        name: "Official Python docs & tutorial",
        url: "https://docs.python.org/3/tutorial/",
        why: "The canonical reference; reading small sections early builds the habit of checking docs instead of guessing.",
      },
      {
        name: "Exercism Python track",
        url: "https://exercism.org/tracks/python",
        why: "Free mentored exercises — the fastest feedback loop for syntax fluency in weeks 2–5.",
      },
    ],
    weeks: [
      {
        title: "Setup and first programs",
        focus: "Install Python, run code three different ways, and write your first scripts.",
        tasks: [
          { kind: "practice", title: "Install Python 3 and VS Code; run code in the REPL, as a .py file, and in the editor" },
          { kind: "read", title: "Automate the Boring Stuff, chapters 1–2 (basics, flow control)" },
          { kind: "practice", title: "Write a number-guessing game with input(), if/else, and a while loop" },
        ],
      },
      {
        title: "Functions and loops",
        focus: "Stop copy-pasting code — factor logic into functions you can reuse.",
        tasks: [
          { kind: "read", title: "Automate the Boring Stuff, chapter 3 (functions)" },
          { kind: "practice", title: "Solve 5 easy Exercism exercises using only functions you define" },
          { kind: "practice", title: "Rewrite your guessing game: no logic outside functions" },
        ],
      },
      {
        title: "Lists and dictionaries",
        focus: "The two data structures 90% of everyday Python is built from.",
        tasks: [
          { kind: "read", title: "Automate the Boring Stuff, chapters 4–5 (lists, dictionaries)" },
          { kind: "practice", title: "Build a contact book: add, search, and delete entries stored in a dict" },
          { kind: "review", title: "Explain aloud (or in notes) when you'd pick a list vs. a dict" },
        ],
      },
      {
        title: "Strings and real input",
        focus: "Clean and reshape messy text — the most common real-world task.",
        tasks: [
          { kind: "read", title: "Automate the Boring Stuff, chapter 6 (string manipulation)" },
          { kind: "practice", title: "Write a script that takes a pasted block of text and reports word/line counts and most frequent words" },
          { kind: "practice", title: "5 more Exercism exercises, string-focused" },
        ],
      },
      {
        title: "Files and error handling",
        focus: "Programs that survive contact with the real world: files that are missing, input that is wrong.",
        tasks: [
          { kind: "read", title: "Automate the Boring Stuff, chapters 9–10 (files, organizing files)" },
          { kind: "practice", title: "Build a script that renames/organizes a messy folder of files by extension and date" },
          { kind: "read", title: "Python tutorial section on errors and exceptions; add try/except to your script" },
        ],
      },
      {
        title: "Third-party packages",
        focus: "pip, virtual environments, and standing on other people's shoulders.",
        tasks: [
          { kind: "practice", title: "Create a virtual environment; install requests" },
          { kind: "practice", title: "Fetch a public JSON API (e.g. weather) and print a readable report" },
          { kind: "read", title: "Skim the requests quickstart — notice how good docs are structured" },
        ],
      },
      {
        title: "Mini-project week",
        focus: "One project, start to finish, no tutorial holding your hand.",
        tasks: [
          { kind: "practice", title: "Pick one: expense tracker (CSV), site-change notifier (requests), or flashcard quizzer (JSON)" },
          { kind: "practice", title: "Ship it: runs from the command line, handles bad input, has a README" },
        ],
      },
      {
        title: "Consolidate and choose a direction",
        focus: "Lock in what you learned and pick your next lane: web, data, or automation.",
        tasks: [
          { kind: "review", title: "Redo the 3 hardest exercises from weeks 2–4 from scratch — note what's now easy" },
          { kind: "practice", title: "Add one feature to your week-7 project that requires something you haven't learned yet" },
          { kind: "read", title: "Survey next steps: Flask/FastAPI (web), pandas (data), or more automation — pick one" },
        ],
      },
    ],
    faq: [
      {
        q: "Is 8 weeks really enough to learn Python?",
        a: "Enough to be dangerous, yes: after 8 focused weeks (~50 hours) you can write real scripts, read other people's code, and learn independently. Professional fluency takes months more practice — but it's practice you'll be equipped to do.",
      },
      {
        q: "Do I need to know math to start Python?",
        a: "No. Arithmetic is enough for everything in this plan. Math only becomes relevant if you later specialize in data science or machine learning.",
      },
      {
        q: "What if I have less than 5 hours a week?",
        a: "Stretch each week into two. The order matters more than the pace — or generate a personalized plan in Coachera and set your real weekly hours; it will resize the plan for you.",
      },
    ],
    updated: "2026-07-03",
  },
  {
    slug: "learn-guitar",
    topic: "Guitar",
    seoTitle: "Guitar Study Guide — 8-Week Beginner Practice Plan",
    metaDescription:
      "A free 8-week beginner guitar study plan: chords, strumming, and your first three songs, built around JustinGuitar. Weekly practice schedules with real resources.",
    heading: "Guitar study guide: 8 weeks to your first three songs",
    level: "Complete beginner",
    hoursPerWeek: "3–5 hours (20–30 min/day)",
    summary: [
      "This plan follows the structure most recommended by guitar teachers and the r/guitarlessons community: short daily practice beats long weekend sessions, songs beat exercises, and JustinGuitar's free beginner course is the backbone.",
      "By week 8 you'll play three real songs with clean chord changes. That's the honest milestone — not scales, not theory. Everything in the plan serves it.",
    ],
    resources: [
      {
        name: "JustinGuitar Beginner Course (Grade 1)",
        url: "https://www.justinguitar.com",
        why: "Free, structured, and the default recommendation across every guitar community for the last decade.",
      },
      {
        name: "A clip-on tuner or tuner app",
        url: "https://www.justinguitar.com/guitar-lessons/how-to-tune-your-guitar-b1-102",
        why: "An out-of-tune guitar makes everything sound wrong and quietly kills motivation.",
      },
    ],
    weeks: [
      {
        title: "Setup, tuning, and first chord",
        focus: "Make the guitar comfortable to hold and get one chord ringing clean.",
        tasks: [
          { kind: "watch", title: "JustinGuitar Grade 1, Module 1: holding the guitar, tuning, the A chord" },
          { kind: "practice", title: "Daily: tune up, then 10 minutes making the A chord ring with no buzzing strings" },
        ],
      },
      {
        title: "A and D, and the one-minute changes",
        focus: "Chord changes are the real skill — start the counting habit early.",
        tasks: [
          { kind: "watch", title: "Module 2: the D chord and one-minute-changes exercise" },
          { kind: "practice", title: "Daily: count how many clean A→D changes you can do in 60 seconds; log the number" },
          { kind: "practice", title: "Strum along to a one-chord backing track to build rhythm" },
        ],
      },
      {
        title: "The E chord and your first song",
        focus: "Three chords is a song. Play one, badly, all the way through.",
        tasks: [
          { kind: "watch", title: "Module 3: E chord, basic down-strum patterns" },
          { kind: "practice", title: "Daily: one-minute changes for A→E and D→E" },
          { kind: "practice", title: "Learn a 3-chord song you actually like and play it start to finish, mistakes included" },
        ],
      },
      {
        title: "Rhythm and the Am/Em minors",
        focus: "Down-up strumming and the two easiest minor chords.",
        tasks: [
          { kind: "watch", title: "Module 4: Am and Em, 'old faithful' strumming pattern" },
          { kind: "practice", title: "Daily: strum pattern on muted strings with a metronome, then on chords" },
          { kind: "review", title: "Record yourself playing your week-3 song; listen for rushed changes" },
        ],
      },
      {
        title: "Song two",
        focus: "A 4-chord song with the full strumming pattern.",
        tasks: [
          { kind: "practice", title: "Pick a 4-chord song (Am or Em required) and learn the progression" },
          { kind: "practice", title: "Daily: worst chord change of the week gets its own one-minute drill" },
        ],
      },
      {
        title: "The G chord (the hard one)",
        focus: "G takes everyone weeks. Start now, expect ugly, keep going.",
        tasks: [
          { kind: "watch", title: "Module 5: the G chord and G→C-ish changes" },
          { kind: "practice", title: "Daily: 5 minutes of G chord placement drills before anything else" },
          { kind: "practice", title: "Keep both songs warm — play each once a day" },
        ],
      },
      {
        title: "Song three, with G",
        focus: "Put the hardest chord into real music before it feels ready.",
        tasks: [
          { kind: "practice", title: "Learn a song that uses G, D, and one minor chord" },
          { kind: "practice", title: "Daily: one-minute changes into and out of G" },
        ],
      },
      {
        title: "Consolidation mini-concert",
        focus: "Prove the eight weeks: all three songs, back to back, recorded.",
        tasks: [
          { kind: "practice", title: "Record all three songs in one sitting; compare with your week-4 recording" },
          { kind: "review", title: "List the three weakest points; they are the seed of your next 8 weeks" },
          { kind: "watch", title: "Preview JustinGuitar Grade 2 to see what's next" },
        ],
      },
    ],
    faq: [
      {
        q: "Acoustic or electric for a beginner?",
        a: "Whichever you'll actually pick up. Electric is physically easier (lighter strings); acoustic needs no amp. The plan is identical for both.",
      },
      {
        q: "Will my fingers hurt?",
        a: "Yes, for the first two to three weeks — fingertip soreness is normal and fades as calluses form. Sharp pain in the wrist or hand is not normal; check your posture in the Module 1 video.",
      },
      {
        q: "Can I really learn guitar in 8 weeks?",
        a: "You can learn to play songs in 8 weeks, which is what makes people continue. 'Learning guitar' is a years-long hobby — this plan gets you past the quitting zone.",
      },
    ],
    updated: "2026-07-03",
  },
  {
    slug: "learn-spanish",
    topic: "Spanish",
    seoTitle: "Spanish Study Guide — 12-Week Beginner Plan (A0 to A2)",
    metaDescription:
      "A free 12-week Spanish study plan built on comprehensible input: Language Transfer, Dreaming Spanish, and daily speaking practice. Weekly goals with real free resources.",
    heading: "Spanish study guide: 12 weeks from zero to basic conversations",
    level: "Complete beginner",
    hoursPerWeek: "6–8 hours (45–60 min/day)",
    summary: [
      "This plan combines the two approaches the language-learning community actually agrees on: Language Transfer for a fast mental model of how Spanish works, and comprehensible input (Dreaming Spanish) for hundreds of hours of listening that make the language automatic.",
      "Twelve weeks of daily contact gets a motivated beginner to solid A2: understanding slow clear speech, holding basic conversations, and — more importantly — a routine that scales to fluency.",
    ],
    resources: [
      {
        name: "Language Transfer: Complete Spanish",
        url: "https://www.languagetransfer.org",
        why: "Free 90-lesson audio course that teaches you to construct Spanish from what you already know — consistently the top recommendation on r/Spanish.",
      },
      {
        name: "Dreaming Spanish",
        url: "https://www.dreamingspanish.com",
        why: "Hundreds of free comprehensible-input videos graded from superbeginner up; input hours are the engine of acquisition.",
      },
      {
        name: "Anki (spaced repetition)",
        url: "https://apps.ankiweb.net",
        why: "Ten minutes a day keeps high-frequency vocabulary from leaking out between sessions.",
      },
    ],
    weeks: [
      {
        title: "Sound and structure",
        focus: "Spanish spelling is honest — learn the sounds once, correctly.",
        tasks: [
          { kind: "watch", title: "Language Transfer lessons 1–8" },
          { kind: "watch", title: "30 min/day of Dreaming Spanish superbeginner videos" },
          { kind: "practice", title: "Read any Spanish text aloud daily for 5 minutes, focusing on vowels" },
        ],
      },
      {
        title: "Present tense engine",
        focus: "The -ar/-er/-ir machine that powers most of what you'll say.",
        tasks: [
          { kind: "watch", title: "Language Transfer lessons 9–18" },
          { kind: "watch", title: "30 min/day superbeginner input" },
          { kind: "practice", title: "Start an Anki deck: 15 new words/day from your input, always in full sentences" },
        ],
      },
      {
        title: "Questions and negation",
        focus: "Turn statements into conversations.",
        tasks: [
          { kind: "watch", title: "Language Transfer lessons 19–28" },
          { kind: "watch", title: "35 min/day input; start mixing in beginner-level videos" },
          { kind: "practice", title: "Write 10 questions you'd ask a new friend; answer them aloud" },
        ],
      },
      {
        title: "Ser vs. estar, and describing your world",
        focus: "The famous pair — learn it from examples, not rules.",
        tasks: [
          { kind: "watch", title: "Language Transfer lessons 29–38" },
          { kind: "practice", title: "Describe your room, your day, and a friend aloud, 5 minutes daily" },
          { kind: "review", title: "Anki review streak check — the deck only works if it's daily" },
        ],
      },
      {
        title: "Past tense, part one",
        focus: "Stories unlock input: most interesting content is in the past.",
        tasks: [
          { kind: "watch", title: "Language Transfer lessons 39–48" },
          { kind: "watch", title: "40 min/day beginner input" },
          { kind: "practice", title: "Tell yesterday's story aloud each evening in 5 sentences" },
        ],
      },
      {
        title: "First real conversation",
        focus: "Speak to a human. It will be rough. That's the point.",
        tasks: [
          { kind: "practice", title: "Book a 30-min session with a tutor (iTalki or similar) or a language exchange" },
          { kind: "watch", title: "Language Transfer lessons 49–58" },
          { kind: "review", title: "Write down every phrase you reached for and couldn't find; Anki them" },
        ],
      },
      {
        title: "Past tense, part two",
        focus: "Preterite vs. imperfect — the texture of storytelling.",
        tasks: [
          { kind: "watch", title: "Language Transfer lessons 59–68" },
          { kind: "watch", title: "45 min/day input" },
          { kind: "practice", title: "Retell a Dreaming Spanish story you watched, in your own words" },
        ],
      },
      {
        title: "Future and plans",
        focus: "Talking about what's next — and the 'ir a' shortcut that gets you there today.",
        tasks: [
          { kind: "watch", title: "Language Transfer lessons 69–78" },
          { kind: "practice", title: "Second tutor session: talk about your plans for the year" },
        ],
      },
      {
        title: "Input surge",
        focus: "A deliberate volume week — comprehension compounds.",
        tasks: [
          { kind: "watch", title: "60 min/day of input; push into intermediate videos when beginner feels easy" },
          { kind: "practice", title: "Switch your phone to Spanish" },
          { kind: "review", title: "Prune your Anki deck: delete cards you never miss" },
        ],
      },
      {
        title: "Finish the course",
        focus: "Complete Language Transfer and take stock.",
        tasks: [
          { kind: "watch", title: "Language Transfer lessons 79–90" },
          { kind: "practice", title: "Third tutor session: no English allowed for the first 15 minutes" },
        ],
      },
      {
        title: "Live in the language",
        focus: "Replace 'studying Spanish' with 'doing things in Spanish'.",
        tasks: [
          { kind: "watch", title: "Watch a show you already know, dubbed in Spanish with Spanish subtitles" },
          { kind: "practice", title: "Journal 5 sentences daily in Spanish" },
        ],
      },
      {
        title: "Assessment and next plan",
        focus: "Measure honestly, then set the next 12 weeks.",
        tasks: [
          { kind: "practice", title: "Fourth tutor session: ask for an honest CEFR estimate and top-3 gaps" },
          { kind: "review", title: "Re-watch a week-1 superbeginner video — feel how far you've come" },
          { kind: "review", title: "Set your next block: more input hours + weekly speaking is the proven recipe" },
        ],
      },
    ],
    faq: [
      {
        q: "Can I become fluent in Spanish in 12 weeks?",
        a: "No — and any plan that promises it is selling something. Twelve consistent weeks gets you to basic conversational ability (A2) and, crucially, a daily routine. Fluency is that routine continued for 1–2 years.",
      },
      {
        q: "Is Duolingo enough to learn Spanish?",
        a: "It's a fine warm-up but a poor main course: it under-trains listening and speaking, which are the actual skills of conversation. Use it as a streak-keeper on busy days, not as the plan.",
      },
      {
        q: "Do I need a tutor?",
        a: "The four sessions in this plan (~$40 total on most platforms) are the highest-leverage money you can spend. If that's not possible, free language exchanges (Tandem, HelloTalk) work — they just take more effort to schedule.",
      },
    ],
    updated: "2026-07-03",
  },
  {
    slug: "sql-for-data-analysis",
    topic: "SQL & Data Analysis",
    seoTitle: "SQL Study Guide — 6-Week Plan for Data Analysis",
    metaDescription:
      "A free 6-week SQL study plan for aspiring data analysts: SQLBolt, Mode's SQL tutorial, window functions, and a portfolio project with a real dataset.",
    heading: "SQL study guide: 6 weeks to job-ready data analysis queries",
    level: "Beginner (no coding required)",
    hoursPerWeek: "5–6 hours",
    summary: [
      "SQL is the highest-ROI skill in data: a focused six weeks covers everything an analyst uses daily — joins, aggregation, window functions — and ends with a portfolio analysis of a real dataset.",
      "The plan uses free interactive resources (SQLBolt, then Mode's tutorial) so you write queries from minute one, and finishes on your own machine with a real database, because interview questions come from messy data, not textbook tables.",
    ],
    resources: [
      {
        name: "SQLBolt",
        url: "https://sqlbolt.com",
        why: "The gentlest interactive introduction — 18 short lessons you complete in the browser.",
      },
      {
        name: "Mode SQL Tutorial",
        url: "https://mode.com/sql-tutorial",
        why: "Picks up where SQLBolt ends: analyst-flavored intermediate and advanced SQL with real datasets.",
      },
      {
        name: "SQLite",
        url: "https://sqlite.org",
        why: "A full database in a single file — zero setup for your portfolio project.",
      },
    ],
    weeks: [
      {
        title: "SELECT, WHERE, ORDER BY",
        focus: "Ask a table questions and trust the answers.",
        tasks: [
          { kind: "practice", title: "SQLBolt lessons 1–6" },
          { kind: "practice", title: "Write 10 questions about a table of movies, then the 10 queries that answer them" },
        ],
      },
      {
        title: "Joins",
        focus: "The concept that separates 'knows SQL' from 'used SELECT once'.",
        tasks: [
          { kind: "practice", title: "SQLBolt lessons 7–12 (joins, outer joins, NULLs)" },
          { kind: "read", title: "Sketch inner/left/right joins as Venn-ish diagrams from memory" },
          { kind: "practice", title: "Finish SQLBolt 13–18" },
        ],
      },
      {
        title: "Aggregation",
        focus: "GROUP BY is where analysis actually starts.",
        tasks: [
          { kind: "practice", title: "Mode tutorial: intermediate SQL through GROUP BY / HAVING" },
          { kind: "practice", title: "Answer 'top N per category' questions until the pattern is boring" },
        ],
      },
      {
        title: "Window functions",
        focus: "The single most valuable intermediate skill — running totals, ranks, and period-over-period deltas.",
        tasks: [
          { kind: "practice", title: "Mode tutorial: window functions section, all exercises" },
          { kind: "practice", title: "Compute a 7-day moving average and a rank-within-group on a practice dataset" },
          { kind: "review", title: "Write a one-page cheat sheet: ROW_NUMBER vs RANK vs DENSE_RANK, LAG/LEAD" },
        ],
      },
      {
        title: "Real data, real mess",
        focus: "Load a public dataset into SQLite and survive its dirt.",
        tasks: [
          { kind: "practice", title: "Pick a public dataset (NYC taxi, Kaggle exports) and load it into SQLite" },
          { kind: "practice", title: "Profile it: row counts, NULL rates, duplicates, suspicious outliers — all in SQL" },
        ],
      },
      {
        title: "Portfolio analysis",
        focus: "One question, answered end to end, written up.",
        tasks: [
          { kind: "practice", title: "Pose one business question of your dataset and answer it in 5–10 well-commented queries" },
          { kind: "practice", title: "Write it up (README with queries + findings) and publish to GitHub" },
          { kind: "review", title: "Do one mock interview: explain a window-function query line by line, out loud" },
        ],
      },
    ],
    faq: [
      {
        q: "Is SQL enough to get a data analyst job?",
        a: "SQL plus a spreadsheet and clear writing covers a large share of junior analyst work. Most job posts also list a BI tool (Tableau, Power BI) and basic statistics — natural next blocks after this plan.",
      },
      {
        q: "Which SQL dialect should I learn?",
        a: "It barely matters at this level: the core of SQLite, PostgreSQL, and MySQL is identical. This plan uses SQLite for zero-setup practice; switching dialects later is a day of adjustment, not a new language.",
      },
      {
        q: "Do I need to learn Python too?",
        a: "Not to start. SQL alone answers real business questions. Python (pandas) becomes worth learning when you hit SQL's limits — usually forecasting, complex cleaning, or automation.",
      },
    ],
    updated: "2026-07-03",
  },
  {
    slug: "ielts-preparation",
    topic: "IELTS",
    seoTitle: "IELTS Study Guide — 8-Week Preparation Plan",
    metaDescription:
      "A free 8-week IELTS study plan covering all four papers — Listening, Reading, Writing, Speaking — with official Cambridge practice tests, band-descriptor study, and a weekly mock schedule.",
    heading: "IELTS study guide: an 8-week plan for a band 7+",
    level: "Intermediate English (B1–B2) aiming for band 6.5–7.5",
    hoursPerWeek: "8–10 hours",
    summary: [
      "IELTS rewards knowing the test as much as knowing English. This plan splits every week across the four papers, drills the question types that lose the most points (True/False/Not Given, Writing Task 2 structure), and uses only official Cambridge practice material — accept no imitations, unofficial tests are consistently miscalibrated.",
      "The backbone is a weekly timed mock section plus a full mock in weeks 4 and 8, so your band estimate is evidence, not hope.",
    ],
    resources: [
      {
        name: "IELTS official site (ielts.org)",
        url: "https://www.ielts.org",
        why: "Free official practice questions, band descriptors, and test-format details straight from the source.",
      },
      {
        name: "Cambridge IELTS practice test books (15–19)",
        url: "https://www.cambridgeenglish.org",
        why: "Real past papers — the only practice tests calibrated to the actual exam.",
      },
    ],
    weeks: [
      {
        title: "Diagnose",
        focus: "A full timed mock before any studying — you can't plan without a baseline.",
        tasks: [
          { kind: "practice", title: "Take one complete Cambridge practice test under exam timing, all four papers" },
          { kind: "review", title: "Score it against the official band descriptors; write down your per-paper baseline" },
          { kind: "read", title: "Read the public band descriptors for Writing and Speaking — know what a 7 literally requires" },
        ],
      },
      {
        title: "Listening foundations",
        focus: "The paper where technique gains the fastest points.",
        tasks: [
          { kind: "practice", title: "Two listening sections daily; always read questions in the gap time first" },
          { kind: "review", title: "For every wrong answer, classify it: didn't hear, heard but misspelled, or distractor trap" },
          { kind: "practice", title: "Transcribe one minute of audio verbatim, twice this week" },
        ],
      },
      {
        title: "Reading technique",
        focus: "True/False/Not Given and matching headings — where band 6 candidates bleed points.",
        tasks: [
          { kind: "practice", title: "One timed reading passage daily, alternating question types" },
          { kind: "review", title: "Post-mortem every Not Given error: find the exact sentence that tempted you" },
          { kind: "read", title: "Learn the skim-then-scan pattern; never read the passage fully first" },
        ],
      },
      {
        title: "Writing Task 2 structure",
        focus: "A reusable 4-paragraph skeleton beats improvised brilliance.",
        tasks: [
          { kind: "read", title: "Study 3 band-9 sample essays; reverse-engineer their paragraph jobs" },
          { kind: "practice", title: "Write 3 Task 2 essays (40 min each) using the same skeleton" },
          { kind: "review", title: "Grade one essay against the descriptors, or get it marked by a teacher/tool" },
        ],
      },
      {
        title: "Mid-point mock + Writing Task 1",
        focus: "Full mock number two, plus the chart-description formula.",
        tasks: [
          { kind: "practice", title: "Full timed mock; compare each paper to week 1" },
          { kind: "read", title: "Learn the Task 1 overview-first structure (overview paragraph = the band gate)" },
          { kind: "practice", title: "Write 3 Task 1 responses: line chart, bar chart, process diagram" },
        ],
      },
      {
        title: "Speaking fluency",
        focus: "Part 2 long turn — two minutes without a lifeline.",
        tasks: [
          { kind: "practice", title: "Daily: one Part 2 cue card, recorded, exactly 2 minutes, then listen back" },
          { kind: "review", title: "Count fillers and self-corrections in your recordings; halve them by Friday" },
          { kind: "practice", title: "One mock speaking session with a partner, tutor, or AI conversation partner" },
        ],
      },
      {
        title: "Weakest-paper week",
        focus: "The plan bends: whatever scored lowest in week 5 gets doubled.",
        tasks: [
          { kind: "practice", title: "Double daily practice on your weakest paper, same error-classification routine" },
          { kind: "practice", title: "Maintain the other papers with one section each every other day" },
        ],
      },
      {
        title: "Final mock and exam week",
        focus: "Peak, don't cram.",
        tasks: [
          { kind: "practice", title: "Final full mock early in the week — then stop learning new techniques" },
          { kind: "review", title: "Re-read your error log; rehearse your Task 2 skeleton and Part 2 timing once" },
          { kind: "review", title: "Logistics: ID, location, timing — sleep beats one more practice test" },
        ],
      },
    ],
    faq: [
      {
        q: "How long does it take to improve one IELTS band?",
        a: "The commonly cited figure is 100–200 hours of study per half band for general English level — but test technique (this plan's focus) can recover 0.5–1 band in weeks if your English already supports it.",
      },
      {
        q: "Should I take Academic or General Training?",
        a: "Universities almost always require Academic; immigration programs often accept General Training. Check your specific requirement first — the Writing and Reading papers differ.",
      },
      {
        q: "Are unofficial IELTS practice tests okay?",
        a: "For technique drills, sometimes. For band estimation, no — only Cambridge past papers are calibrated. A mock score from a random website is noise.",
      },
    ],
    updated: "2026-07-03",
  },
  {
    slug: "watercolor-painting",
    topic: "Watercolor",
    seoTitle: "Watercolor Study Guide — 8-Week Beginner Plan",
    metaDescription:
      "A free 8-week watercolor study plan for absolute beginners: washes, wet-on-wet, limited palettes, and your first finished paintings — with a minimal supply list.",
    heading: "Watercolor study guide: 8 weeks from first wash to finished paintings",
    level: "Complete beginner",
    hoursPerWeek: "3–5 hours",
    summary: [
      "Watercolor has the cheapest entry and the cruelest learning curve of the popular mediums — the water does half the work and, untrained, ruins the other half. This plan front-loads water control before pictures, which is exactly backwards from how most beginners start and exactly why they quit.",
      "Supplies stay minimal on purpose: a small set of artist-grade paints in a limited palette teaches more than 36 student-grade colors. By week 8 you'll have two finished paintings and — more valuable — a sketchbook of honest studies.",
    ],
    resources: [
      {
        name: "Cotman or Van Gogh 12-half-pan set, one round brush (#8), cold-press paper pad (140lb/300gsm)",
        url: "https://www.winsornewton.com",
        why: "Paper quality matters more than paint quality — cheap paper makes every technique fail regardless of skill.",
      },
      {
        name: "r/Watercolor community",
        url: "https://www.reddit.com/r/Watercolor/",
        why: "Weekly critique threads; posting your studies is the fastest feedback loop available for free.",
      },
    ],
    weeks: [
      {
        title: "Water control: washes",
        focus: "No pictures this week. Flat, graded, and variegated washes until they're even.",
        tasks: [
          { kind: "practice", title: "Paint 10 flat washes; aim for zero streaks and no blooms" },
          { kind: "practice", title: "Paint 10 graded washes, dark to nothing" },
          { kind: "review", title: "Label each attempt with what went wrong: too much water, too little, wrong angle" },
        ],
      },
      {
        title: "Wet-on-wet vs. wet-on-dry",
        focus: "The two modes of watercolor — learn what each is for.",
        tasks: [
          { kind: "practice", title: "Fill a page with wet-on-wet blends; let colors mix on paper, not palette" },
          { kind: "practice", title: "Paint hard-edged shapes wet-on-dry; feel the difference in control" },
          { kind: "practice", title: "Simple exercise: a sky (wet-on-wet) over hills (wet-on-dry)" },
        ],
      },
      {
        title: "Value studies",
        focus: "Good paintings are good value maps — prove it in one color.",
        tasks: [
          { kind: "practice", title: "Paint a 5-step value scale in one pigment" },
          { kind: "practice", title: "Three monochrome studies of simple photos (mug, fruit, doorway)" },
        ],
      },
      {
        title: "Limited palette color mixing",
        focus: "Three primaries make more colors than your set contains.",
        tasks: [
          { kind: "practice", title: "Make a mixing chart from one red, one yellow, one blue" },
          { kind: "practice", title: "Repaint one week-3 study in color, using only those three pigments" },
        ],
      },
      {
        title: "Edges and negative space",
        focus: "Lost-and-found edges are what make watercolor look like watercolor.",
        tasks: [
          { kind: "practice", title: "Paint simple silhouettes by painting the space around them" },
          { kind: "practice", title: "One study with deliberately softened (lost) edges on the shadow side" },
        ],
      },
      {
        title: "First finished painting",
        focus: "A simple landscape, planned before painted.",
        tasks: [
          { kind: "practice", title: "Thumbnail 3 compositions; pick one; make a value sketch" },
          { kind: "practice", title: "Paint it in three sittings: washes, mid-values, darks and details" },
          { kind: "review", title: "Post it for critique (r/Watercolor or similar) and actually read the replies" },
        ],
      },
      {
        title: "Study your gaps",
        focus: "Critique week — turn feedback into drills.",
        tasks: [
          { kind: "practice", title: "Pick the two weakest skills from critique; design a drill page for each" },
          { kind: "practice", title: "Daily 15-minute sketchbook studies of small objects around you" },
        ],
      },
      {
        title: "Second painting, your call",
        focus: "Same process, your subject — the plan hands you the keys.",
        tasks: [
          { kind: "practice", title: "Choose any subject; thumbnails → value sketch → three-sitting painting" },
          { kind: "review", title: "Put weeks 1 and 8 side by side; write down three things that visibly improved" },
        ],
      },
    ],
    faq: [
      {
        q: "What supplies do I need to start watercolor?",
        a: "About $40 total: a 12-color half-pan set (Cotman or Van Gogh), one #8 round brush, and — the part not to cheap out on — 140lb/300gsm cold-press paper. Skip everything else until week 8.",
      },
      {
        q: "Why do my paintings look muddy?",
        a: "Usually overmixing (three-plus pigments) or scrubbing into damp paper. The limited-palette week and wash drills target exactly this — mud is a water-and-patience problem, not a talent problem.",
      },
      {
        q: "Is watercolor harder than acrylic?",
        a: "It's less forgiving — you can't paint over mistakes — but faster to set up and clean. If you practice water control first (week 1), the 'hard' reputation mostly evaporates.",
      },
    ],
    updated: "2026-07-03",
  },
];

export function getGuide(slug: string): StudyGuide | undefined {
  return STUDY_GUIDES.find((g) => g.slug === slug);
}
