"""Погода в Москве из пула источников, в виде ответа Open-Meteo (его ждёт render.py).

Open-Meteo отвечает общим адресам GitHub «429 Too Many Requests»: с 19 ноября по 17 декабря 2026
из-за этого упало 28 сборок. Поэтому источники берутся по очереди — каждая сборка начинает
со следующего, — а если источник не ответил или ответил неполно, берётся следующий.

    python3 weather.py              — данные по очереди, как в сборке
    python3 weather.py met          — только один источник (open-meteo, met+wttr)
"""
import datetime, json, math, sys, time, urllib.request

LAT, LON = 55.7558, 37.6173
TZ = datetime.timezone(datetime.timedelta(hours=3))   # Москва, без перехода на летнее время
UA = {"User-Agent": "tv-weather/1.0 github.com/twingeh/tv-weather"}   # MET Norway требует представиться


def get(url):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read())


def now_msk():
    return datetime.datetime.now(TZ).replace(tzinfo=None)


def sun(date):
    """Рассвет и закат в Москве по формулам NOAA, местное время; точность — около минуты."""
    n = date.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1 + 0.5)
    eq = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                   - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    dec = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
           + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    lat = math.radians(LAT)
    ha = math.degrees(math.acos(math.cos(math.radians(90.833)) / (math.cos(lat) * math.cos(dec))
                                - math.tan(lat) * math.tan(dec)))
    noon = 720 - 4 * LON - eq + 180          # минуты от полуночи по Москве (UTC+3)
    mid = datetime.datetime.combine(date, datetime.time())
    return mid + datetime.timedelta(minutes=noon - 4 * ha), mid + datetime.timedelta(minutes=noon + 4 * ha)


def is_day(t):
    rise, set_ = sun(t.date())
    return int(rise <= t <= set_)


def stamp(t):
    return t.strftime("%Y-%m-%dT%H:%M")


def daily_block(dates, codes, tmin, tmax):
    rs = [sun(x) for x in dates]
    return {"time": [x.isoformat() for x in dates], "weather_code": codes,
            "temperature_2m_min": tmin, "temperature_2m_max": tmax,
            "sunrise": [stamp(r) for r, _ in rs], "sunset": [stamp(s) for _, s in rs]}


# ── Open-Meteo: формат, под который написан render.py ──────────────────────────────────────
def open_meteo():
    return get("https://api.open-meteo.com/v1/forecast?latitude=55.7558&longitude=37.6173"
               "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,is_day"
               "&hourly=temperature_2m,weather_code,is_day,precipitation_probability"
               "&daily=weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset"
               "&forecast_days=4&timezone=Europe/Moscow&wind_speed_unit=ms")


# ── MET Norway (api.met.no): без ключа, нужен User-Agent ──────────────────────────────────
MET = {"clearsky": 0, "fair": 1, "partlycloudy": 2, "cloudy": 3, "fog": 45,
       "lightrain": 61, "rain": 63, "heavyrain": 65,
       "lightrainshowers": 80, "rainshowers": 81, "heavyrainshowers": 82,
       "lightsleet": 66, "sleet": 66, "heavysleet": 67,
       "lightsleetshowers": 66, "sleetshowers": 66, "heavysleetshowers": 67,
       "lightsnow": 71, "snow": 73, "heavysnow": 75,
       "lightsnowshowers": 85, "snowshowers": 85, "heavysnowshowers": 86}


def met_code(symbol):
    s = symbol.split("_")[0]
    return 95 if "thunder" in s else MET.get(s, 3)


def met():
    ts = get(f"https://api.met.no/weatherapi/locationforecast/2.0/complete?lat={LAT}&lon={LON}")
    ts = ts["properties"]["timeseries"]
    rows = []
    for e in ts:
        t = datetime.datetime.fromisoformat(e["time"].replace("Z", "+00:00")).astimezone(TZ).replace(tzinfo=None)
        dd = e["data"]
        nxt = dd.get("next_1_hours") or dd.get("next_6_hours") or dd.get("next_12_hours")
        p = (dd.get("next_1_hours") or {}).get("details", {}).get("probability_of_precipitation")
        rows.append((t, dd["instant"]["details"], met_code(nxt["summary"]["symbol_code"]) if nxt else None, p,
                     (dd.get("next_6_hours") or {}).get("summary", {}).get("symbol_code")))
    now = now_msk()
    cur_t, cur, cur_code, _, _ = min(rows, key=lambda r: abs((r[0] - now).total_seconds()))
    hourly = [r for r in rows if r[2] is not None]
    dates = [now.date() + datetime.timedelta(days=i) for i in range(4)]
    codes, tmin, tmax = [], [], []
    for x in dates:
        day = [r for r in rows if r[0].date() == x]
        temps = [r[1]["air_temperature"] for r in day]
        noon = [r for r in day if r[4]]   # погода дня — шестичасовой прогноз, ближайший к полудню
        sym = min(noon, key=lambda r: abs(r[0].hour - 12))[4] if noon else None
        codes.append(met_code(sym) if sym else (day[len(day) // 2][2] if day else 3))
        tmin.append(min(temps) if temps else None); tmax.append(max(temps) if temps else None)
    return {"source": "met",
            "current": {"time": stamp(now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0)),
                        "temperature_2m": cur["air_temperature"],
                        "apparent_temperature": cur.get("apparent_air_temperature", cur["air_temperature"]),
                        "weather_code": cur_code if cur_code is not None else 3,
                        "wind_speed_10m": cur.get("wind_speed", 0), "is_day": is_day(now)},
            "hourly": {"time": [stamp(r[0]) for r in hourly],
                       "temperature_2m": [r[1]["air_temperature"] for r in hourly],
                       "weather_code": [r[2] for r in hourly],
                       "is_day": [is_day(r[0]) for r in hourly],
                       "precipitation_probability": [r[3] for r in hourly]},   # MET для Москвы её не даёт: None
            "daily": daily_block(dates, codes, tmin, tmax)}


# ── wttr.in: без ключа, прогноз на 3 дня (сегодня и два следующих) ────────────────────────
def wwo(c):
    c = int(c)
    if c == 113: return 0
    if c == 116: return 2
    if c in (119, 122): return 3
    if c in (143, 248, 260): return 45
    if c in (263, 266, 293, 296, 353): return 61
    if c in (176, 299, 302, 356): return 63
    if c in (305, 308, 359): return 65
    if c in (185, 281, 284, 311, 314, 182, 317, 320, 350, 362, 365, 374, 377): return 66
    if c in (179, 323, 326, 368): return 71
    if c in (329, 332, 371): return 73
    if c in (227, 230, 335, 338, 395): return 75
    if c in (200, 386, 389, 392): return 95
    return 3


def wttr():
    d = get("https://wttr.in/Moscow?format=j1")
    c = d["current_condition"][0]
    now = now_msk()
    hourly = []
    for w in d["weather"]:
        x = datetime.date.fromisoformat(w["date"])
        for h in w["hourly"]:
            t = datetime.datetime.combine(x, datetime.time(int(h["time"]) // 100))
            hourly.append((t, float(h["tempC"]), wwo(h["weatherCode"]),
                           max(int(h["chanceofrain"]), int(h["chanceofsnow"]))))
    dates = [datetime.date.fromisoformat(w["date"]) for w in d["weather"]]
    codes = [next((r[2] for r in hourly if r[0].date() == x and r[0].hour == 12), 3) for x in dates]
    return {"source": "wttr",
            "current": {"time": stamp(now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0)),
                        "temperature_2m": float(c["temp_C"]), "apparent_temperature": float(c["FeelsLikeC"]),
                        "weather_code": wwo(c["weatherCode"]),
                        "wind_speed_10m": float(c["windspeedKmph"]) / 3.6, "is_day": is_day(now)},
            "hourly": {"time": [stamp(r[0]) for r in hourly], "temperature_2m": [r[1] for r in hourly],
                       "weather_code": [r[2] for r in hourly], "is_day": [is_day(r[0]) for r in hourly],
                       "precipitation_probability": [r[3] for r in hourly]},
            "daily": daily_block(dates, codes, [float(w["mintempC"]) for w in d["weather"]],
                                 [float(w["maxtempC"]) for w in d["weather"]])}


def met_wttr():
    """MET Norway, а вероятность осадков — из wttr.in: у MET её для Москвы нет, у wttr.in нет третьего дня."""
    d, w = met(), wttr()
    probs = [(datetime.datetime.fromisoformat(t), p) for t, p in
             zip(w["hourly"]["time"], w["hourly"]["precipitation_probability"])]
    out = []
    for t in d["hourly"]["time"]:
        t = datetime.datetime.fromisoformat(t)
        near = min(probs, key=lambda x: abs((x[0] - t).total_seconds()))   # у wttr.in шаг 3 часа
        out.append(near[1] if abs((near[0] - t).total_seconds()) <= 90 * 60 else None)
    d["hourly"]["precipitation_probability"] = out
    return d


def complete(d):
    """Всё, что показывает экран: 4 дня и вероятность осадков на ближайшие сутки."""
    c = d["current"]; dl = d["daily"]; h = d["hourly"]
    if len(dl["time"]) < 4 or any(v is None for k in ("weather_code", "temperature_2m_min", "temperature_2m_max")
                                  for v in dl[k][:4]):
        return False
    end = (datetime.datetime.fromisoformat(c["time"]) + datetime.timedelta(hours=18)).strftime("%Y-%m-%dT%H:%M")
    soon = [i for i, t in enumerate(h["time"]) if c["time"] < t <= end]
    return bool(soon) and all(h[k][i] is not None for i in soon
                              for k in ("temperature_2m", "weather_code", "precipitation_probability"))


# В пуле только источники с полными данными; MET и wttr.in по отдельности неполные.
SOURCES = {"open-meteo": open_meteo, "met+wttr": met_wttr}
TEST = {"met": met, "wttr": wttr}   # для проверки: python3 weather.py met


def fetch(only=None):
    """Полная погода из пула или None. Каждые полчаса пул начинается со следующего источника;
    неполный ответ считается неответом — экран не показывает прочерков и дыр."""
    names = list(SOURCES)
    if only:
        order = [only]
    else:
        k = int(time.time() // 1800) % len(names)
        order = names[k:] + names[:k]
    for rnd in range(2):
        for name in order:
            try:
                d = {**SOURCES, **TEST}[name]()
                d["source"] = name
                if not complete(d):
                    print("погода:", name, "— неполные данные")
                    continue
                print("погода:", name)
                return d
            except Exception as e:
                print("погода:", name, "не ответил:", e)
        if rnd == 0 and not only:
            time.sleep(30)
    return None


if __name__ == "__main__":
    d = fetch(sys.argv[1] if len(sys.argv) > 1 else None)
    if d:
        c = d["current"]
        print("сейчас", c["time"], c["temperature_2m"], "код", c["weather_code"], "ветер", round(c["wind_speed_10m"], 1))
        print("рассвет", d["daily"]["sunrise"][0], "закат", d["daily"]["sunset"][0])
        h = d["hourly"]
        print("часы", [(t[11:13], round(v), k, p) for t, v, k, p in zip(h["time"], h["temperature_2m"],
              h["weather_code"], h["precipitation_probability"]) if t > c["time"]][:16:3])
        dl = d["daily"]
        print("дни", list(zip(dl["time"], dl["weather_code"], dl["temperature_2m_min"], dl["temperature_2m_max"])))
