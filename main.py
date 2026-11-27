import unicodedata
import joblib
import pandas as pd
import httpx
import mysql.connector
import asyncio
import time

from pathlib import Path
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from db import get_connection


# -----------------------------------------
# APPLICATION CONFIGURATION
# -----------------------------------------

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="CropMitra",
    description="AI-Based Crop Recommendation and Weather Information System",
    version="2.1"
)

if STATIC_DIR.is_dir():
    app.mount(
        "/static",
        StaticFiles(directory=STATIC_DIR),
        name="static"
    )


# -----------------------------------------
# LOAD MACHINE LEARNING MODEL
# -----------------------------------------

model = joblib.load(BASE_DIR / "crop_model.pkl")


# -----------------------------------------
# INPUT VALIDATION
# -----------------------------------------

class CropInput(BaseModel):
    N: float = Field(ge=0, le=140)
    P: float = Field(ge=5, le=145)
    K: float = Field(ge=5, le=205)
    temperature: float = Field(ge=8.825675, le=43.675493)
    humidity: float = Field(ge=14.258040, le=99.981876)
    ph: float = Field(ge=3.504752, le=9.935091)
    rainfall: float = Field(ge=20.211267, le=298.560117)


# -----------------------------------------
# HELPER FUNCTIONS
# -----------------------------------------

def normalize_location(value):
    value = unicodedata.normalize("NFKD", str(value))
    return value.strip().casefold()


def safe_average(value):
    if value is None:
        return None

    return round(float(value), 2)


# -----------------------------------------
# WEATHER CACHE AND REQUEST CONTROL
# -----------------------------------------

WEATHER_CACHE = {}

WEATHER_CACHE_DURATION = 900  # 15 minutes

WEATHER_LOCKS = {}

WEATHER_REQUEST_SEMAPHORE = asyncio.Semaphore(1)


# -----------------------------------------
# HOME PAGE
# -----------------------------------------

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(BASE_DIR / "index.html")


# -----------------------------------------
# PREDICTION PAGE
# -----------------------------------------

@app.get("/prediction", include_in_schema=False)
def prediction_page():
    return FileResponse(BASE_DIR / "prediction.html")


# -----------------------------------------
# DASHBOARD PAGE
# -----------------------------------------

@app.get("/dashboard", include_in_schema=False)
def dashboard_page():
    return FileResponse(BASE_DIR / "dashboard.html")


# -----------------------------------------
# HEALTH CHECK
# -----------------------------------------

@app.get("/health", include_in_schema=False)
def health():
    return {
        "status": "Backend is running",
        "model": "Crop prediction model loaded",
        "weather": "Weather API available",
        "database": "MySQL integration enabled"
    }


# -----------------------------------------
# CROP PREDICTION API
# -----------------------------------------

@app.post("/predict")
def predict_crop(data: CropInput):

    # MACHINE LEARNING PREDICTION

    try:
        input_data = pd.DataFrame([{
            "N": data.N,
            "P": data.P,
            "K": data.K,
            "temperature": data.temperature,
            "humidity": data.humidity,
            "ph": data.ph,
            "rainfall": data.rainfall
        }])

        prediction = model.predict(input_data)

        predicted_crop = str(prediction[0])

    except Exception as e:
        print("PREDICTION ERROR:", repr(e), flush=True)

        raise HTTPException(
            status_code=500,
            detail=f"Crop prediction failed: {str(e)}"
        )

    # DATABASE STORAGE

    connection = None
    cursor = None

    try:
        connection = get_connection()

        if connection is None:
            raise RuntimeError("Database connection returned None.")

        cursor = connection.cursor()

        query = """
            INSERT INTO predictions (
                nitrogen,
                phosphorus,
                potassium,
                temperature,
                humidity,
                ph,
                rainfall,
                predicted_crop
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """

        values = (
            data.N,
            data.P,
            data.K,
            data.temperature,
            data.humidity,
            data.ph,
            data.rainfall,
            predicted_crop
        )

        cursor.execute(query, values)

        connection.commit()

        record_id = cursor.lastrowid

        return {
            "success": True,
            "predicted_crop": predicted_crop,
            "saved_to_database": True,
            "record_id": record_id
        }

    except mysql.connector.Error as e:

        print("DATABASE ERROR:", repr(e), flush=True)

        if connection and connection.is_connected():
            connection.rollback()

        raise HTTPException(
            status_code=503,
            detail=f"Database error: {str(e)}"
        )

    except Exception as e:

        print("DATABASE STORAGE ERROR:", repr(e), flush=True)

        if connection and connection.is_connected():
            connection.rollback()

        raise HTTPException(
            status_code=503,
            detail=f"Database storage failed: {str(e)}"
        )

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# -----------------------------------------
# WEATHER REQUEST WITH RETRY
# -----------------------------------------

async def get_weather_response(client, url, params):

    for attempt in range(3):

        try:

            response = await client.get(
                url,
                params=params
            )

            response.raise_for_status()

            return response.json()

        except httpx.HTTPStatusError as e:

            if e.response.status_code != 429 or attempt == 2:
                raise

            retry_after = e.response.headers.get("Retry-After")

            try:
                wait_time = float(retry_after)
            except (TypeError, ValueError):
                wait_time = 2 ** (attempt + 1)

            wait_time = max(1, min(wait_time, 30))

            print(
                f"Weather API rate limited. Retrying in {wait_time} seconds.",
                flush=True
            )

            await asyncio.sleep(wait_time)


# -----------------------------------------
# WEATHER API
# -----------------------------------------

@app.get("/weather")
async def get_weather(
    place: Optional[str] = Query(None, min_length=2),
    city: Optional[str] = Query(None, min_length=2)
):

    search_location = place or city

    if not search_location:
        raise HTTPException(
            status_code=400,
            detail="Please enter a city name."
        )

    cache_key = normalize_location(search_location)

    # CHECK CACHE FIRST

    cached_weather = WEATHER_CACHE.get(cache_key)

    if cached_weather:

        cache_age = time.monotonic() - cached_weather["time"]

        if cache_age < WEATHER_CACHE_DURATION:

            print(
                f"Returning cached weather for {search_location}",
                flush=True
            )

            return cached_weather["data"]

    # CREATE LOCK FOR LOCATION

    if cache_key not in WEATHER_LOCKS:
        WEATHER_LOCKS[cache_key] = asyncio.Lock()

    async with WEATHER_LOCKS[cache_key]:

        # CHECK CACHE AGAIN AFTER WAITING

        cached_weather = WEATHER_CACHE.get(cache_key)

        if cached_weather:

            cache_age = time.monotonic() - cached_weather["time"]

            if cache_age < WEATHER_CACHE_DURATION:
                return cached_weather["data"]

        try:

            location_parts = [
                part.strip()
                for part in search_location.split(",")
            ]

            city_name = location_parts[0]

            requested_state = (
                location_parts[1]
                if len(location_parts) > 1
                else None
            )

            if not city_name:

                raise HTTPException(
                    status_code=400,
                    detail="Please enter a valid city name."
                )

            async with WEATHER_REQUEST_SEMAPHORE:

                async with httpx.AsyncClient(timeout=30.0) as client:

                    # LOCATION SEARCH

                    geo_url = (
                        "https://geocoding-api.open-meteo.com/v1/search"
                    )

                    geo_params = {
                        "name": city_name,
                        "count": 10,
                        "language": "en",
                        "format": "json",
                        "countryCode": "IN"
                    }

                    geo_data = await get_weather_response(
                        client,
                        geo_url,
                        geo_params
                    )

                    locations = geo_data.get("results", [])

                    indian_locations = [
                        location
                        for location in locations
                        if location.get("country_code") == "IN"
                    ]

                    if not indian_locations:

                        raise HTTPException(
                            status_code=404,
                            detail="City not found. Please enter a valid Indian city."
                        )

                    # FIND EXACT CITY MATCH

                    exact_matches = [
                        location
                        for location in indian_locations
                        if normalize_location(location.get("name", ""))
                        == normalize_location(city_name)
                    ]

                    if requested_state:

                        state_matches = [
                            location
                            for location in exact_matches
                            if normalize_location(location.get("admin1", ""))
                            == normalize_location(requested_state)
                        ]

                        if state_matches:
                            exact_matches = state_matches

                        else:

                            raise HTTPException(
                                status_code=404,
                                detail="City and state combination not found. Please check your location."
                            )

                    if not exact_matches:

                        raise HTTPException(
                            status_code=404,
                            detail="Exact city match not found. Please check the city name."
                        )

                    # SELECT MOST POPULATED MATCH

                    selected_location = max(
                        exact_matches,
                        key=lambda location: location.get("population") or 0
                    )

                    latitude = selected_location["latitude"]

                    longitude = selected_location["longitude"]

                    # WEATHER SEARCH

                    weather_url = (
                        "https://api.open-meteo.com/v1/forecast"
                    )

                    weather_params = {
                        "latitude": latitude,
                        "longitude": longitude,
                        "current": (
                            "temperature_2m,"
                            "relative_humidity_2m,"
                            "precipitation"
                        ),
                        "daily": (
                            "temperature_2m_max,"
                            "temperature_2m_min,"
                            "precipitation_sum,"
                            "et0_fao_evapotranspiration"
                        ),
                        "forecast_days": 7,
                        "timezone": "auto"
                    }

                    weather_data = await get_weather_response(
                        client,
                        weather_url,
                        weather_params
                    )

            current = weather_data.get("current", {})

            daily = weather_data.get("daily", {})

            if not current or not daily:

                raise HTTPException(
                    status_code=502,
                    detail="Weather information is currently unavailable."
                )

            city_name = selected_location.get("name")

            state = selected_location.get("admin1")

            country = selected_location.get("country")

            temperature = current.get("temperature_2m")

            humidity = current.get("relative_humidity_2m")

            precipitation = current.get("precipitation")

            # FORECAST DATA

            forecast = {

                "dates": daily.get("time", []),

                "max_temperature": daily.get(
                    "temperature_2m_max", []
                ),

                "min_temperature": daily.get(
                    "temperature_2m_min", []
                ),

                "rainfall": daily.get(
                    "precipitation_sum", []
                ),

                "et0": daily.get(
                    "et0_fao_evapotranspiration", []
                )
            }

            # FINAL WEATHER RESPONSE

            result = {

                "success": True,

                "city": city_name,
                "state": state,
                "country": country,

                "temperature": temperature,
                "humidity": humidity,
                "current_precipitation": precipitation,

                "location": {
                    "city": city_name,
                    "state": state,
                    "country": country
                },

                "current_weather": {
                    "temperature": temperature,
                    "humidity": humidity,
                    "precipitation": precipitation,
                    "date": current.get("time")
                },

                "forecast": forecast
            }

            # SAVE WEATHER DATA IN CACHE

            WEATHER_CACHE[cache_key] = {
                "time": time.monotonic(),
                "data": result
            }

            print(
                f"Weather data cached for {search_location}",
                flush=True
            )

            return result

        except HTTPException:

            raise

        except httpx.HTTPStatusError as e:

            print(
                "WEATHER HTTP ERROR:",
                repr(e),
                flush=True
            )

            if e.response.status_code == 429:

                raise HTTPException(
                    status_code=503,
                    detail="Weather service is busy. Please try again in a few minutes."
                )

            raise HTTPException(
                status_code=503,
                detail="Weather service is temporarily unavailable."
            )

        except httpx.HTTPError as e:

            print(
                "WEATHER CONNECTION ERROR:",
                repr(e),
                flush=True
            )

            raise HTTPException(
                status_code=503,
                detail="Unable to connect to the weather service. Please try again."
            )

        except Exception as e:

            print(
                "WEATHER API ERROR:",
                repr(e),
                flush=True
            )

            raise HTTPException(
                status_code=500,
                detail="Something went wrong while retrieving weather information."
            )


# -----------------------------------------
# DASHBOARD SUMMARY API
# -----------------------------------------

@app.get("/api/dashboard/summary")
def dashboard_summary():

    connection = None
    cursor = None

    try:

        connection = get_connection()

        if connection is None:
            raise RuntimeError("Database connection returned None.")

        cursor = connection.cursor(dictionary=True)

        # TOTAL PREDICTIONS

        cursor.execute("""
            SELECT COUNT(*) AS total_predictions
            FROM predictions
        """)

        total_result = cursor.fetchone()

        total_predictions = total_result["total_predictions"]

        # AVERAGE VALUES

        cursor.execute("""
            SELECT
                AVG(nitrogen) AS avg_nitrogen,
                AVG(phosphorus) AS avg_phosphorus,
                AVG(potassium) AS avg_potassium,
                AVG(ph) AS avg_ph,
                AVG(temperature) AS avg_temperature,
                AVG(humidity) AS avg_humidity,
                AVG(rainfall) AS avg_rainfall
            FROM predictions
        """)

        avg_data = cursor.fetchone()

        soil_averages = {

            "nitrogen": safe_average(avg_data["avg_nitrogen"]),

            "phosphorus": safe_average(avg_data["avg_phosphorus"]),

            "potassium": safe_average(avg_data["avg_potassium"]),

            "ph": safe_average(avg_data["avg_ph"]),

            "temperature": safe_average(avg_data["avg_temperature"]),

            "humidity": safe_average(avg_data["avg_humidity"]),

            "rainfall": safe_average(avg_data["avg_rainfall"])
        }

        # CROP DISTRIBUTION

        cursor.execute("""
            SELECT
                predicted_crop AS crop,
                COUNT(*) AS count
            FROM predictions
            GROUP BY predicted_crop
            ORDER BY count DESC
        """)

        crop_distribution = cursor.fetchall()

        return {

            "success": True,

            "total_predictions": total_predictions,

            "average_values": soil_averages,

            "crop_distribution": [
                {
                    "crop": item["crop"] or "Unknown",
                    "count": item["count"]
                }
                for item in crop_distribution
            ]
        }

    except Exception as e:

        print(
            "DASHBOARD SUMMARY DATABASE ERROR:",
            repr(e),
            flush=True
        )

        raise HTTPException(
            status_code=503,
            detail=f"Unable to retrieve dashboard information: {str(e)}"
        )

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# -----------------------------------------
# RECENT PREDICTIONS API
# -----------------------------------------

@app.get("/api/dashboard/recent")
def recent_predictions(
    limit: int = Query(10, ge=1, le=100)
):

    connection = None
    cursor = None

    try:

        connection = get_connection()

        if connection is None:
            raise RuntimeError("Database connection returned None.")

        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT
                nitrogen,
                phosphorus,
                potassium,
                temperature,
                humidity,
                ph,
                rainfall,
                predicted_crop,
                created_at
            FROM predictions
            ORDER BY created_at DESC
            LIMIT %s
        """

        cursor.execute(query, (limit,))

        records = cursor.fetchall()

        for record in records:

            if isinstance(record.get("created_at"), datetime):

                record["created_at"] = (
                    record["created_at"].isoformat()
                )

        return {

            "success": True,

            "records": records
        }

    except Exception as e:

        print(
            "RECENT PREDICTIONS DATABASE ERROR:",
            repr(e),
            flush=True
        )

        raise HTTPException(
            status_code=503,
            detail=f"Unable to retrieve recent prediction records: {str(e)}"
        )

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()