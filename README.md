# wow-video

Maakt van de WoW! Investing-slides een verticale video (1080x1920, 30 fps) met muziek, en laadt
elke nacht de openbare jaarcijfers van Europese bedrijven (filings.xbrl.org) in de database van
[wow-investing.com](https://wow-investing.com).

**Video's (`render.py`)**: Supabase zet een opdracht in `render_jobs` (`{"video": {"slides": [{"url", "sec"}], "pad"}}`)
en stuurt een `repository_dispatch` (type `video`, `client_payload.job`). De video komt in
Storage `recap/<pad>`; `render_jobs.resultaat.video_url` krijgt de publieke link.

De muziek ("Corporate Today" van The_Mountain, Pixabay Content License) staat niet in deze map:
de licentie laat los verspreiden niet toe. `render.py` haalt ze uit een niet-openbare opslag.

**Europese jaarcijfers (`eu_laden.py`)**: elke nacht via `.github/workflows/eu-laden.yml`.

Nodig: repository-secret `SUPABASE_SERVICE_KEY`.
