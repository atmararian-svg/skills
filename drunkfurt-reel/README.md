# DRUNKFURT showreel

Шоурил сайта [drunkfurt.arianatmar.com](https://drunkfurt.arianatmar.com/): сцены сайта играют на CRT-экране 3D игрового
автомата в тёмной комнате с красным светом. Без звука и надписей, 4:5 (1080×1350), 30 к/с.

Сцена рендерится покадрово в headless Chrome (three.js + HTML-слои экрана), кадры собираются в MP4 через ffmpeg.

## Что в папке

| Файл | Что делает |
|------|------------|
| `index3d.html`, `t3d.js` | Сцена: автомат, свет, камера, CRT-экран (сканлайны, расслоение цвета, помехи на склейках, включение и выключение кинескопа). `window.__seek(t)` ставит кадр на время `t`. |
| `teaser.json` | Тизер без спойлеров: атмосфера и завязка, экшен только вспышками, пещера есть, перехода в портфолио нет. `node render.cjs teaser.json out/teaser.mp4`. |
| `reel.json` | Монтаж: какие отрезки записи идут на экран (`in`, `dur`, `rate`, `soft` = склейка без помех) и где камера наезжает в экран (`zooms`: пары индексов клипов). |
| `render.cjs` | Рендер: `node render.cjs reel.json out/reel.mp4`, проверка кадров: `--still 4,20.5`. |
| `tex.html`, `tex.cjs`, `logo.svg` | Новая текстура корпуса: логотип DRUNKFURT из хедера сайта вместо ARCADE, царапины, сколы, грязь. |
| `extract-texture.py` | Достаёт исходную текстуру из `.glb`. |
| `prep.sh` | Готовит запись экрана: срезает рамку, 1920 px, 30 к/с, частые ключевые кадры. |
| `capture/cap.cjs` | Запасной способ снять сайт без записи экрана: покадровая съёмка с виртуальным временем (для машин без видеокарты). |

## Чего здесь нет (лежит в `assets/`, в git не попадает)

- `assets/cab.glb`: модель «Arcade machine standup», автор circuitbone,
  [Sketchfab](https://sketchfab.com/3d-models/arcade-machine-standup-ed479edc5363482e9b03ec67d6f3694a), лицензия Sketchfab Standard.
  Выкладывать её в открытый репозиторий нельзя, поэтому её и текстуры из неё здесь нет.
- `assets/rec.mp4`: запись экрана сайта (слишком большая для git).

## Как собрать заново

```bash
npm install
npx playwright install chromium        # если Chromium для Playwright ещё не стоит
# нужен ffmpeg и python3

mkdir -p assets && cp /path/to/arcade_machine_standup.glb assets/cab.glb
npm run texture                         # assets/tex-orig.png -> assets/tex-new.png
./prep.sh "/path/to/Запись экрана.mp4"  # -> assets/rec.mp4
npm run stills                          # пара кадров в out/ для проверки
npm run render                          # out/reel.mp4
```

Тайминги в `reel.json` привязаны к записи от 21.12.2026 (185,8 с). С новой записью поправь `in` у клипов.

## Музыка

`music_dnb.py` — драм-н-бейс версия (170 BPM, рис-бас, брейк-статтер на быстрых склейках, полутемп в пещере).
Сейчас `teaser.json` разложен по сетке 170 BPM: `python3 music_dnb.py teaser.json out/teaser-dnb.wav`.
`music.py` — первая версия (128 BPM, синтвейв), для неё нужна сетка 128.

`music.py` синтезирует саундтрек кодом (без сэмплов): 128 BPM, ля минор, бочка/хлопки/хэты, бас с сайдчейном,
арпеджио, пэд, райзеры, удары на склейках, звук включения/выключения CRT. Тайминги читаются из того же JSON,
длины клипов в `teaser.json` кратны доле (60/128 с), поэтому каждая склейка падает на бит.

```bash
pip install numpy scipy soundfile
python3 music.py teaser.json out/teaser-music.wav
ffmpeg -i out/teaser.mp4 -i out/teaser-music.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 320k -shortest out/teaser-music.mp4
```
