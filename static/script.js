// ==========================================
// CROPMITRA - UPDATED JAVASCRIPT
// ==========================================


// ==========================================
// 1. CROP INPUT VALIDATION
// ==========================================

const cropFields = {
    N: { name: "Nitrogen", min: 0, max: 140 },
    P: { name: "Phosphorus", min: 5, max: 145 },
    K: { name: "Potassium", min: 5, max: 205 },
    temperature: { name: "Temperature", min: 8.825675, max: 43.675493 },
    humidity: { name: "Humidity", min: 14.258040, max: 99.981876 },
    ph: { name: "Soil pH", min: 3.504752, max: 9.935091 },
    rainfall: { name: "Rainfall", min: 20.211267, max: 298.560117 }
};

let latestWeatherData = null;


// ==========================================
// 2. WATER CALCULATOR DATA
// ==========================================

const cropKcValues = {
    rice: [1.05, 1.15, 1.20, 0.90],
    maize: [0.30, 0.70, 1.20, 0.60],
    cotton: [0.35, 0.70, 1.15, 0.70],
    wheat: [0.30, 0.70, 1.15, 0.40],
    chickpea: [0.40, 0.70, 1.00, 0.35],
    kidneybeans: [0.40, 0.75, 1.05, 0.50],
    blackgram: [0.40, 0.75, 1.05, 0.50],
    lentil: [0.40, 0.70, 1.10, 0.35],
    mothbeans: [0.35, 0.70, 1.00, 0.40],
    mungbean: [0.35, 0.70, 1.05, 0.45],
    pigeonpeas: [0.40, 0.75, 1.10, 0.70],
    jute: [0.40, 0.80, 1.10, 0.90],
    muskmelon: [0.40, 0.75, 1.00, 0.75],
    watermelon: [0.40, 0.75, 1.00, 0.75],
    apple: [0.45, 0.75, 0.95, 0.75],
    banana: [0.50, 0.85, 1.10, 1.00],
    coconut: [0.70, 0.85, 1.00, 0.90],
    coffee: [0.60, 0.80, 1.00, 0.80],
    grapes: [0.30, 0.70, 0.85, 0.70],
    mango: [0.50, 0.75, 0.95, 0.80],
    orange: [0.60, 0.75, 0.85, 0.75],
    papaya: [0.50, 0.80, 1.00, 0.90],
    pomegranate: [0.40, 0.70, 0.90, 0.70]
};

const growthStages = {
    initial: 0,
    development: 1,
    mid: 2,
    late: 3
};

const irrigationEfficiency = {
    drip: 0.90,
    sprinkler: 0.75,
    surface: 0.60
};


// ==========================================
// 3. DISPLAY PREDICTION MESSAGE
// ==========================================

function showMessage(title, message, isError = false) {

    const resultBox = document.getElementById("result");

    if (!resultBox) return;

    resultBox.style.display = "block";

    resultBox.style.borderLeftColor =
        isError ? "var(--error)" : "var(--olive)";

    const resultTitle = document.getElementById("result-title");
    const cropName = document.getElementById("crop-name");
    const resultMessage = document.getElementById("result-message");

    if (resultTitle) {
        resultTitle.innerText = isError ? "Error" : "Your Recommended Crop";
    }

    if (cropName) {
        cropName.innerText = title;
        cropName.style.color =
            isError ? "var(--error)" : "var(--olive-dark)";
    }

    if (resultMessage) {
        resultMessage.innerText = message;
    }
}


// ==========================================
// 4. CROP PREDICTION
// ==========================================

async function predictCrop() {

    const inputData = {};

    for (const [field, rules] of Object.entries(cropFields)) {

        const input = document.getElementById(field);

        if (!input) {
            showMessage("Error", `Input field ${field} was not found.`, true);
            return;
        }

        const val = input.value.trim();

        if (val === "") {
            showMessage("Error", `Please enter ${rules.name}.`, true);
            input.focus();
            return;
        }

        const numberValue = Number(val);

        if (!Number.isFinite(numberValue)) {
            showMessage(
                "Invalid Input",
                `Enter a valid number for ${rules.name}.`,
                true
            );

            input.focus();
            return;
        }

        if (numberValue < rules.min || numberValue > rules.max) {

            showMessage(
                "Invalid Input",
                `${rules.name} must be between ${rules.min} and ${rules.max}.`,
                true
            );

            input.focus();
            return;
        }

        inputData[field] = numberValue;
    }

    const predictButton = document.querySelector(".predict-btn");

    if (predictButton) {
        predictButton.disabled = true;
        predictButton.innerText = "Predicting...";
    }

    showMessage(
        "Please wait...",
        "Analyzing your soil and environmental conditions."
    );

    try {

        const response = await fetch("/predict", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(inputData)
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Unable to predict crop.");
        }

        if (!data.predicted_crop) {
            throw new Error("No crop prediction received from server.");
        }

        showMessage(
            data.predicted_crop,
            "Recommended crop based on your soil and environmental conditions."
        );

    } catch (error) {

        console.error("Prediction error:", error);

        showMessage(
            "Prediction Failed",
            error.message || "Unable to connect to the server.",
            true
        );

    } finally {

        if (predictButton) {
            predictButton.disabled = false;
            predictButton.innerText = "Predict Crop";
        }
    }
}


// ==========================================
// 5. SAMPLE VALUES
// ==========================================

function sampleValues() {

    const sampleData = {
        N: 90,
        P: 42,
        K: 43,
        temperature: 20.8,
        humidity: 82,
        ph: 6.5,
        rainfall: 202.9
    };

    Object.entries(sampleData).forEach(([field, value]) => {

        const input = document.getElementById(field);

        if (input) {
            input.value = value;
        }

    });

    const result = document.getElementById("result");

    if (result) {
        result.style.display = "none";
    }
}


// ==========================================
// 6. CLEAR FORM
// ==========================================

function clearForm() {

    Object.keys(cropFields).forEach(field => {

        const input = document.getElementById(field);

        if (input) {
            input.value = "";
        }

    });

    const result = document.getElementById("result");

    if (result) {
        result.style.display = "none";
    }
}


// ==========================================
// 7. WEATHER INFORMATION
// ==========================================

async function getWeather() {

    const cityInput = document.getElementById("city");
    const message = document.getElementById("weather-message");
    const weatherResult = document.getElementById("weather-result");

    if (!cityInput || !message || !weatherResult) return;

    const city = cityInput.value.trim();

    if (!city) {

        message.innerText = "Please enter a city name.";
        weatherResult.style.display = "none";

        latestWeatherData = null;

        updateDailyWaterEstimate();

        return;
    }

    message.innerText = "Fetching weather information...";
    weatherResult.style.display = "none";

    latestWeatherData = null;

    updateDailyWaterEstimate();

    try {

        const response = await fetch(
            `/weather?place=${encodeURIComponent(city)}`
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Unable to fetch weather.");
        }

        const forecast = data.forecast;

        if (
            !data.city ||
            !forecast ||
            !Array.isArray(forecast.dates) ||
            !Array.isArray(forecast.max_temperature) ||
            !Array.isArray(forecast.min_temperature) ||
            !Array.isArray(forecast.rainfall) ||
            !Array.isArray(forecast.et0) ||
            forecast.dates.length === 0
        ) {
            throw new Error("Weather information is incomplete.");
        }

        latestWeatherData = {
            location: {
                city: data.city,
                state: data.state,
                country: data.country
            },

            current_weather: {
                temperature: data.temperature,
                humidity: data.humidity,
                precipitation: data.current_precipitation
            },

            forecast: forecast
        };

        message.innerText = "";
        weatherResult.style.display = "block";

        const weatherCity = document.getElementById("weather-city");
        const weatherTemp = document.getElementById("weather-temp");
        const weatherHumidity = document.getElementById("weather-humidity");
        const weatherRain = document.getElementById("weather-rain");

        if (weatherCity) {
            weatherCity.innerText =
                `${data.city}, ${data.state || data.country}`;
        }

        if (weatherTemp) {
            weatherTemp.innerText = data.temperature ?? "--";
        }

        if (weatherHumidity) {
            weatherHumidity.innerText = data.humidity ?? "--";
        }

        if (weatherRain) {
            weatherRain.innerText = data.current_precipitation ?? "--";
        }

        const forecastList = document.getElementById("forecast-list");

        if (forecastList) {

            forecastList.innerHTML = "";

            for (let i = 0; i < forecast.dates.length; i++) {

                const card = document.createElement("div");
                card.className = "forecast-card";

                const date = document.createElement("h4");
                date.textContent = forecast.dates[i];

                const max = document.createElement("p");
                max.textContent = `Max: ${forecast.max_temperature[i]} °C`;

                const min = document.createElement("p");
                min.textContent = `Min: ${forecast.min_temperature[i]} °C`;

                const rain = document.createElement("p");
                rain.textContent = `Rain: ${forecast.rainfall[i]} mm`;

                const et0 = document.createElement("p");
                et0.textContent = `ET₀: ${forecast.et0[i]} mm`;

                card.append(date, max, min, rain, et0);

                forecastList.appendChild(card);
            }
        }

        updateDailyWaterEstimate();

    } catch (error) {

        console.error("Weather error:", error);

        message.innerText = error.message;
        weatherResult.style.display = "none";

        latestWeatherData = null;

        updateDailyWaterEstimate();
    }
}


// ==========================================
// 8. DAILY WATER REQUIREMENT CALCULATOR
// ==========================================

function updateDailyWaterEstimate() {

    const cropElement = document.getElementById("water-crop");
    const stageElement = document.getElementById("growth-stage");
    const areaElement = document.getElementById("farm-area");
    const unitElement = document.getElementById("area-unit");
    const methodElement = document.getElementById("irrigation-method");

    const dailyET0Element = document.getElementById("daily-et0");
    const dailyETcElement = document.getElementById("daily-etc");
    const effectiveRainElement = document.getElementById("daily-effective-rain");
    const irrigationElement = document.getElementById("daily-irrigation-mm");
    const litresElement = document.getElementById("daily-water-litres");
    const adviceElement = document.getElementById("water-advice-message");

    if (
        !cropElement ||
        !stageElement ||
        !areaElement ||
        !unitElement ||
        !methodElement
    ) {
        return;
    }

    if (dailyET0Element) dailyET0Element.innerText = "--";
    if (dailyETcElement) dailyETcElement.innerText = "--";
    if (effectiveRainElement) effectiveRainElement.innerText = "--";
    if (irrigationElement) irrigationElement.innerText = "--";
    if (litresElement) litresElement.innerText = "--";

    if (!latestWeatherData) {

        if (adviceElement) {
            adviceElement.innerText =
                "Please search for a city and fetch weather information first.";
        }

        return;
    }

    const crop = cropElement.value;
    const stage = stageElement.value;
    const area = Number(areaElement.value);
    const areaUnit = unitElement.value;
    const irrigationMethod = methodElement.value;

    if (!cropKcValues[crop]) {

        if (adviceElement) {
            adviceElement.innerText = "Please select a valid crop.";
        }

        return;
    }

    if (growthStages[stage] === undefined) {

        if (adviceElement) {
            adviceElement.innerText = "Please select a valid growth stage.";
        }

        return;
    }

    if (
        areaElement.value.trim() === "" ||
        !Number.isFinite(area) ||
        area <= 0
    ) {

        if (adviceElement) {
            adviceElement.innerText = "Please enter a valid farm area.";
        }

        return;
    }

    if (!["acre", "hectare"].includes(areaUnit)) {

        if (adviceElement) {
            adviceElement.innerText = "Please select a valid area unit.";
        }

        return;
    }

    if (!irrigationEfficiency[irrigationMethod]) {

        if (adviceElement) {
            adviceElement.innerText = "Please select an irrigation method.";
        }

        return;
    }

    const forecast = latestWeatherData.forecast;

    const et0 = Number(forecast.et0?.[0]);
    const rainfall = Number(forecast.rainfall?.[0]);

    if (
        !Number.isFinite(et0) ||
        !Number.isFinite(rainfall) ||
        et0 < 0 ||
        rainfall < 0
    ) {

        if (adviceElement) {
            adviceElement.innerText =
                "Today's weather information is unavailable.";
        }

        return;
    }

    const stageIndex = growthStages[stage];
    const kc = cropKcValues[crop][stageIndex];

    const etc = et0 * kc;

    const effectiveRainfall = rainfall * 0.80;

    const netWaterRequirement = Math.max(
        0,
        etc - effectiveRainfall
    );

    const efficiency = irrigationEfficiency[irrigationMethod];

    const grossIrrigation = netWaterRequirement / efficiency;

    let areaInSquareMetres;

    if (areaUnit === "acre") {
        areaInSquareMetres = area * 4046.8564224;
    } else {
        areaInSquareMetres = area * 10000;
    }

    const waterLitres =
        grossIrrigation * areaInSquareMetres;

    if (dailyET0Element) {
        dailyET0Element.innerText = et0.toFixed(2);
    }

    if (dailyETcElement) {
        dailyETcElement.innerText = etc.toFixed(2);
    }

    if (effectiveRainElement) {
        effectiveRainElement.innerText =
            effectiveRainfall.toFixed(2);
    }

    if (irrigationElement) {
        irrigationElement.innerText =
            grossIrrigation.toFixed(2);
    }

    if (litresElement) {
        litresElement.innerText =
            waterLitres.toLocaleString("en-IN", {
                maximumFractionDigits: 0
            });
    }

    if (adviceElement) {

        if (waterLitres === 0) {

            adviceElement.innerText =
                "The estimated effective rainfall covers today's calculated crop water requirement. Check actual soil moisture before deciding whether irrigation is needed.";

        } else {

            adviceElement.innerText =
                `Estimated daily irrigation water: ${waterLitres.toLocaleString("en-IN", {
                    maximumFractionDigits: 0
                })} litres for ${area} ${areaUnit}(s). This is an approximate estimate.`;
        }
    }
}


// ==========================================
// 9. DASHBOARD - LOAD DATA
// ==========================================

async function loadDashboard() {

    const connectionStatus = document.getElementById("connectionStatus");

    if (!connectionStatus) return;

    connectionStatus.innerText = "Connecting to database...";

    connectionStatus.classList.remove("connected", "disconnected");

    try {

        const [summaryResponse, recentResponse] = await Promise.all([
            fetch("/api/dashboard/summary"),
            fetch("/api/dashboard/recent?limit=10")
        ]);

        if (!summaryResponse.ok || !recentResponse.ok) {
            throw new Error("Unable to fetch dashboard information.");
        }

        const summary = await summaryResponse.json();
        const recent = await recentResponse.json();

        if (summary.success === false || recent.success === false) {
            throw new Error("Dashboard data could not be loaded.");
        }

        displayDashboardSummary(summary);

        const records = Array.isArray(recent)
            ? recent
            : recent.records || recent.predictions || [];

        displayRecentPredictions(records);

        connectionStatus.innerText = "Database Connected";
        connectionStatus.classList.add("connected");

    } catch (error) {

        console.error("Dashboard error:", error);

        connectionStatus.innerText = "Database Connection Failed";
        connectionStatus.classList.add("disconnected");

        displayDashboardError();
    }
}


// ==========================================
// 10. DASHBOARD SUMMARY
// ==========================================

function displayDashboardSummary(data) {

    setDashboardValue(
        "totalPredictions",
        data.total_predictions ?? 0
    );

    const distribution = data.crop_distribution || [];

    setDashboardValue(
        "differentCrops",
        distribution.length
    );

    const mostRecommendedCrop = distribution.length > 0
        ? (distribution[0].crop || distribution[0]._id || "--")
        : "--";

    setDashboardValue(
        "mostRecommendedCrop",
        formatCropName(mostRecommendedCrop)
    );

    const averages = data.average_values || {};

    setDashboardValue(
        "avgNitrogen",
        formatDashboardNumber(averages.nitrogen)
    );

    setDashboardValue(
        "avgPhosphorus",
        formatDashboardNumber(averages.phosphorus)
    );

    setDashboardValue(
        "avgPotassium",
        formatDashboardNumber(averages.potassium)
    );

    setDashboardValue(
        "avgPH",
        formatDashboardNumber(averages.ph ?? averages.pH)
    );

    setDashboardValue(
        "avgTemperature",
        formatDashboardNumber(averages.temperature)
    );

    setDashboardValue(
        "avgHumidity",
        formatDashboardNumber(averages.humidity)
    );

    setDashboardValue(
        "avgRainfall",
        formatDashboardNumber(averages.rainfall)
    );

    setDashboardValue(
        "chartTotal",
        data.total_predictions ?? 0
    );

    displayCropDistribution(distribution);
}


// ==========================================
// 11. SET DASHBOARD VALUES
// ==========================================

function setDashboardValue(id, value) {

    const element = document.getElementById(id);

    if (element) {
        element.textContent = value;
    }
}


// ==========================================
// 12. FORMAT NUMBERS
// ==========================================

function formatDashboardNumber(value) {

    if (
        value === null ||
        value === undefined ||
        value === "" ||
        !Number.isFinite(Number(value))
    ) {
        return "--";
    }

    return Number(value).toFixed(2);
}


// ==========================================
// 13. FORMAT CROP NAME
// ==========================================

function formatCropName(name) {

    if (!name || name === "--") return "--";

    return String(name)
        .replace(/_/g, " ")
        .replace(/\b\w/g, letter => letter.toUpperCase());
}


// ==========================================
// 14. CROP DISTRIBUTION CHART
// ==========================================

function displayCropDistribution(distribution) {

    const chart = document.getElementById("cropChart");

    if (!chart) return;

    chart.innerHTML = "";

    if (!distribution || distribution.length === 0) {

        const emptyMessage = document.createElement("p");

        emptyMessage.className = "dashboard-empty";

        emptyMessage.textContent =
            "No crop predictions available yet.";

        chart.appendChild(emptyMessage);

        return;
    }

    const maximum = Math.max(
        ...distribution.map(
            item => Number(item.count ?? item.total) || 0
        ),
        1
    );

    distribution.forEach(item => {

        const cropName = formatCropName(
            item.crop || item._id || "Unknown"
        );

        const count = Number(item.count ?? item.total) || 0;

        const percentage = (count / maximum) * 100;

        const row = document.createElement("div");

        row.className = "crop-chart-row";

        const name = document.createElement("div");

        name.className = "crop-chart-name";

        name.textContent = cropName;

        const barArea = document.createElement("div");

        barArea.className = "crop-chart-bar-area";

        const barContainer = document.createElement("div");

        barContainer.className = "crop-chart-bar-container";

        const bar = document.createElement("div");

        bar.className = "crop-chart-bar";

        bar.style.width = `${percentage}%`;

        const countLabel = document.createElement("span");

        countLabel.className = "crop-chart-count";

        countLabel.textContent = count;

        barContainer.appendChild(bar);

        barArea.append(barContainer, countLabel);

        row.append(name, barArea);

        chart.appendChild(row);
    });
}


// ==========================================
// 15. RECENT PREDICTION HISTORY
// ==========================================

function displayRecentPredictions(records) {

    const tableBody = document.getElementById("recentTableBody");

    const recordCount = document.getElementById("recordCount");

    if (!tableBody) return;

    tableBody.innerHTML = "";

    if (!records || records.length === 0) {

        if (recordCount) {
            recordCount.textContent = 0;
        }

        const row = document.createElement("tr");

        const cell = document.createElement("td");

        cell.colSpan = 9;

        cell.className = "dashboard-empty";

        cell.textContent = "No prediction records found.";

        row.appendChild(cell);

        tableBody.appendChild(row);

        return;
    }

    if (recordCount) {
        recordCount.textContent = records.length;
    }

    records.forEach(record => {

        const row = document.createElement("tr");

        const values = [
            formatCropName(record.predicted_crop),
            formatDashboardNumber(record.nitrogen),
            formatDashboardNumber(record.phosphorus),
            formatDashboardNumber(record.potassium),
            formatDashboardNumber(record.ph),
            formatDashboardNumber(record.temperature),
            formatDashboardNumber(record.humidity),
            formatDashboardNumber(record.rainfall),
            formatDashboardDate(record.created_at)
        ];

        values.forEach(value => {

            const cell = document.createElement("td");

            cell.textContent = value;

            row.appendChild(cell);
        });

        tableBody.appendChild(row);
    });
}


// ==========================================
// 16. FORMAT DATE
// ==========================================

function formatDashboardDate(value) {

    if (!value) return "--";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "--";
    }

    return date.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit"
    });
}


// ==========================================
// 17. DASHBOARD ERROR HANDLING
// ==========================================

function displayDashboardError() {

    const tableBody = document.getElementById("recentTableBody");

    const chart = document.getElementById("cropChart");

    if (tableBody) {

        tableBody.innerHTML = "";

        const row = document.createElement("tr");

        const cell = document.createElement("td");

        cell.colSpan = 9;

        cell.className = "dashboard-empty";

        cell.textContent = "Unable to load prediction history.";

        row.appendChild(cell);

        tableBody.appendChild(row);
    }

    if (chart) {

        chart.innerHTML = "";

        const message = document.createElement("p");

        message.className = "dashboard-empty";

        message.textContent = "Unable to load crop distribution.";

        chart.appendChild(message);
    }
}


// ==========================================
// 18. REFRESH DASHBOARD
// ==========================================

function refreshDashboard() {

    const refreshButton = document.getElementById("refreshBtn");

    if (refreshButton) {

        refreshButton.disabled = true;

        refreshButton.textContent = "Refreshing...";
    }

    loadDashboard().finally(() => {

        if (refreshButton) {

            refreshButton.disabled = false;

            refreshButton.textContent = "Refresh Dashboard";
        }
    });
}


// ==========================================
// 19. INITIALIZE WEBSITE
// ==========================================

document.addEventListener("DOMContentLoaded", function () {

    // Water calculator inputs

    const waterInputs = [
        "water-crop",
        "growth-stage",
        "farm-area",
        "area-unit",
        "irrigation-method"
    ];

    waterInputs.forEach(id => {

        const element = document.getElementById(id);

        if (element) {

            element.addEventListener("input", updateDailyWaterEstimate);

            element.addEventListener("change", updateDailyWaterEstimate);
        }
    });


    // Weather search using Enter key

    const cityInput = document.getElementById("city");

    if (cityInput) {

        cityInput.addEventListener("keydown", function (event) {

            if (event.key === "Enter") {
                getWeather();
            }
        });
    }


    // Dashboard refresh button

    const refreshButton = document.getElementById("refreshBtn");

    if (refreshButton) {

        refreshButton.addEventListener("click", refreshDashboard);
    }


    // Initial water calculator message

    updateDailyWaterEstimate();


    // Load dashboard only when dashboard elements exist

    if (document.getElementById("connectionStatus")) {

        loadDashboard();

        setInterval(loadDashboard, 30000);
    }

});