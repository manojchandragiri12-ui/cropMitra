import unicodedata
import joblib
import pandas as pd
import httpx
import mysql.connector
import asyncio
import time
import math

from pathlib import Path
from datetime import datetime, date
from typing import Optional
from urllib.parse import quote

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
    version="2.2"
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
# HARGREAVES-SAMANI ET0 CALCULATION
# -----------------------------------------

def calculate_extraterrestrial_radiation(latitude, target_date):

    latitude_rad = math.radians(latitude)

    day_number = target_date.timetuple().tm_yday

    solar_constant = 0.0820

    inverse_relative_distance = (
        1 + 0.033 * math.cos(
            (2 * math.pi / 365) * day_number
        )
    )

    solar_declination = (
        0.409 * math.sin(
            (2 * math.pi / 365) * day_number - 1.39
        )
    )

    sunset_angle_value = (
        -math.tan(latitude_rad)
        * math.tan(solar_declination)
    )

    sunset_angle_value = max(
        -1,
        min(1, sunset_angle_value)
    )

    sunset_hour_angle = math.acos(
        sunset_angle_value
    )

    radiation = (
        (24 * 60 / math.pi)
        * solar_constant
        * inverse_relative_distance
        * (
            sunset_hour_angle
            * math.sin(latitude_rad)
            * math.sin(solar_declination)
            +
            math.cos(latitude_rad)
            * math.cos(solar_declination)
            * math.sin(sunset_hour_angle)
        )
    )

    return radiation


def calculate_hargreaves_et0(
    max_temperature,
    min_temperature,
    mean_temperature,
    latitude,
    target_date
):

    try:

        if any(
            value is None
            for value in [
                max_temperature,
                min_temperature,
                mean_temperature,
                latitude
            ]
        ):
            return None

        tmax = float(max_temperature)
        tmin = float(min_temperature)
        tmean = float(mean_temperature)
        latitude = float(latitude)

        if not all(
            math.isfinite(value)
            for value in [tmax, tmin, tmean, latitude]
        ):
            return None

        if tmax < tmin:
            return None

        if tmax == tmin:
            return 0.0

        if not -90 <= latitude <= 90:
            return None

        radiation_mj = calculate_extraterrestrial_radiation(
            latitude,
            target_date
        )

        radiation_mm = radiation_mj / 2.45

        et0 = (
            0.0023
            * (tmean + 17.8)
            * math.sqrt(tmax - tmin)
            * radiation_mm
        )

        return round(max(0.0, et0), 2)

    except (ValueError, TypeError, OverflowError):

        return None


# -----------------------------------------
# WEATHER CACHE AND REQUEST CONTROL
# -----------------------------------------

WEATHER_CACHE = {}

WEATHER_CACHE_DURATION = 900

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
        "weather": "Visual Crossing Weather API",
        "et0_calculation": "Hargreaves-Samani method",
        "database": "MySQL integration enabled"
    }


# -----------------------------------------
# CROP PREDICTION API
# -----------------------------------------

@app.post("/predict")
def predict_crop(data: CropInput):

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
# VISUAL CROSSING WEATHER REQUEST
# -----------------------------------------

async def get_visual_crossing_weather(client, location):

    encoded_location = quote(location, safe=",")

    weather_url = (
        "https://weather.visualcrossing.com/"
        "VisualCrossingWebServices/rest/services/timeline/"
        f"{encoded_location}"
    )

    params = {
        "unitGroup": "metric",
        "include": "current,days",
        "source": "llms"
    }

    response = await client.get(
        weather_url,
        params=params
    )

    response.raise_for_status()

    return response.json()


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

        # CHECK CACHE AGAIN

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

            if not city_name:

                raise HTTPException(
                    status_code=400,
                    detail="Please enter a valid city name."
                )

            # ADD INDIA WHEN COUNTRY IS NOT PROVIDED

            if not any(
                part.casefold() == "india"
                for part in location_parts
            ):

                visual_location = (
                    search_location + ", India"
                )

            else:

                visual_location = search_location

            async with WEATHER_REQUEST_SEMAPHORE:

                async with httpx.AsyncClient(
                    timeout=45.0,
                    follow_redirects=True
                ) as client:

                    weather_data = await get_visual_crossing_weather(
                        client,
                        visual_location
                    )

            # EXTRACT CURRENT WEATHER

            current = weather_data.get(
                "currentConditions", {}
            )

            days = weather_data.get(
                "days", []
            )

            if not current or not days:

                raise HTTPException(
                    status_code=502,
                    detail="Weather information is currently unavailable."
                )

            # LOCATION INFORMATION

            resolved_address = weather_data.get(
                "resolvedAddress",
                visual_location
            )

            address_parts = [
                part.strip()
                for part in resolved_address.split(",")
            ]

            resolved_city = address_parts[0]

            state = (
                address_parts[1]
                if len(address_parts) > 2
                else None
            )

            country = address_parts[-1]

            # GET LOCATION LATITUDE

            latitude = weather_data.get("latitude")

            # CURRENT WEATHER VALUES

            temperature = current.get("temp")

            humidity = current.get("humidity")

            precipitation = current.get("precip")

            # FORECAST DATA

            forecast_days = days[:7]

            dates = []

            max_temperature = []

            min_temperature = []

            rainfall = []

            et0 = []

            for day in forecast_days:

                day_date = day.get("datetime")

                tmax = day.get("tempmax")

                tmin = day.get("tempmin")

                tmean = day.get("temp")

                dates.append(day_date)

                max_temperature.append(tmax)

                min_temperature.append(tmin)

                rainfall.append(
                    day.get("precip")
                )

                # USE PROVIDER ET0 IF AVAILABLE

                provider_et0 = day.get("et0")

                if provider_et0 is not None:

                    daily_et0 = round(
                        float(provider_et0),
                        2
                    )

                else:

                    # CALCULATE ET0 USING HARGREAVES-SAMANI

                    try:

                        parsed_date = datetime.strptime(
                            day_date,
                            "%Y-%m-%d"
                        ).date()

                    except (ValueError, TypeError):

                        parsed_date = None

                    if parsed_date and latitude is not None:

                        daily_et0 = calculate_hargreaves_et0(
                            max_temperature=tmax,
                            min_temperature=tmin,
                            mean_temperature=tmean,
                            latitude=latitude,
                            target_date=parsed_date
                        )

                    else:

                        daily_et0 = None

                et0.append(daily_et0)

            forecast = {

                "dates": dates,

                "max_temperature": max_temperature,

                "min_temperature": min_temperature,

                "rainfall": rainfall,

                "et0": et0
            }

            # FINAL WEATHER RESPONSE

            result = {

                "success": True,

                "city": resolved_city,

                "state": state,

                "country": country,

                "temperature": temperature,

                "humidity": humidity,

                "current_precipitation": precipitation,

                "location": {

                    "city": resolved_city,

                    "state": state,

                    "country": country
                },

                "current_weather": {

                    "temperature": temperature,

                    "humidity": humidity,

                    "precipitation": precipitation,

                    "date": (
                        current.get("datetime")
                        or days[0].get("datetime")
                    ),

                    "conditions": current.get("conditions"),

                    "icon": current.get("icon")
                },

                "forecast": forecast
            }

            # SAVE WEATHER DATA IN CACHE

            WEATHER_CACHE[cache_key] = {

                "time": time.monotonic(),

                "data": result
            }

            print(
                f"Visual Crossing weather cached for {search_location}",
                flush=True
            )

            return result

        except HTTPException:

            raise

        except httpx.HTTPStatusError as e:

            print(
                "VISUAL CROSSING HTTP ERROR:",
                repr(e),
                flush=True
            )

            raise HTTPException(
                status_code=503,
                detail="Weather service is temporarily unavailable."
            )

        except httpx.HTTPError as e:

            print(
                "VISUAL CROSSING CONNECTION ERROR:",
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

        cursor.execute("""
            SELECT COUNT(*) AS total_predictions
            FROM predictions
        """)

        total_result = cursor.fetchone()

        total_predictions = total_result["total_predictions"]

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