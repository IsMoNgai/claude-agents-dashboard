---
name: add-character
description: Add a new pixel character to the dashboard, or change how one looks. Use when asked for a new animal, sea creature, eye, pose or suit.
---

1. Read "How the characters work" in CLAUDE.md, then look at two similar sprites in `index.html`.
2. Draw an original character on a 24 by 24 grid. Give it big round eyes: five rows, `.ee.`, `ehhe`, `ehhe`, `eeee`, `.ee.`.
3. Add it to `past` for sea life or `pets` for other animals, with its Cantonese name in `n`. Add its English name to `EN`. To put it in the food chain, move it to `chain`, give it a `job`, and update `small` or the list in `animal()`.
4. Set `s`, `e` and `x` so the boss version shows a neat shirt and tie. If the eyes sit on a colour other than the body, add it to `lids` so closed eyes match.
5. Run `python tests/preview.py` and look at the Characters page. Check it awake and asleep, with and without the suit, by day and by night.
6. If the number of characters changed, correct it in `README.md`.
