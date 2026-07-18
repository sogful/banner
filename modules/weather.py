import requests

def get_weather_summary(lat, lon):
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        f"&current_weather=true"
    )
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    data = r.json()
    cw = data.get("current_weather", {})
    temp = cw.get("temperature", "N/A")
    wind = cw.get("windspeed", "N/A")
    return f"{temp}°C, wind speed: {wind}km/hr"
