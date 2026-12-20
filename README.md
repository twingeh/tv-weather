# tv-weather

Живой фон для Projectivy Launcher (плагин Overflight): погода в Москве поверх ролика, который подобран под текущую погоду и время суток.

- `weather.py` — погода из пула полных источников по очереди: Open-Meteo и MET Norway + wttr.in (вероятность осадков). Неполный ответ не берётся; не ответил никто — сборка пропускается, на сайте остаётся прошлая картинка.
- `render.py` — берёт погоду из `weather.py`, выбирает ролик Mixkit, накладывает слой с погодой и выкладывает `wall_<время>.mp4` и `videos.json` для Overflight.
- `.github/workflows/build.yml` — запускает `render.py` в 13 и 43 минуты каждого часа и публикует результат на GitHub Pages. Расписание GitHub теряет запуски, поэтому каждая сборка сама заказывает следующую; расписание — запасное.
- Источник для Overflight: `https://twingeh.github.io/tv-weather/videos.json`
- Ролики — Mixkit (Mixkit Stock Video Free License). Иконки погоды — Meteocons monochrome (MIT, `meteocons.json`). Шрифт — Commissioner (SIL OFL, `OFL-Commissioner.txt`).
