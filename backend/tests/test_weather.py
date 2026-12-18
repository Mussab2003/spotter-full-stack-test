from core.weather import HOUR, HourlyForecast, Weather

START = 1_800_000_000
FORECAST = HourlyForecast(
    start=START, wind_mph=(10, 20, 40), gust_mph=(11, 22, 44), rain_in=(0.9, 0.1, 0.2), snow_in=(9, 1, 2)
)


def test_rain_uses_the_reading_that_covers_the_arrival_hour():
    # Readings are stamped at the end of their hour: 00:00-01:00 is index 1.
    for minutes in (0, 20, 59):
        weather = FORECAST.at(START + minutes * 60)
        assert (weather.rain_in_hr, weather.snow_in_hr, weather.gust_mph) == (0.1, 1, 22)
    assert FORECAST.at(START + HOUR).rain_in_hr == 0.2


def test_wind_is_interpolated_between_hours():
    assert FORECAST.at(START).wind_mph == 10
    assert FORECAST.at(START + HOUR * 1.5).wind_mph == 30


def test_outside_the_forecast_is_missing():
    assert FORECAST.at(START - HOUR * 2) == Weather()
    assert FORECAST.at(START + HOUR * 10) == Weather()


def test_gaps_in_the_forecast_stay_missing():
    forecast = HourlyForecast(START, (10, None), (1, None), (0, None), (0, None))
    assert forecast.at(START + 60) == Weather()
